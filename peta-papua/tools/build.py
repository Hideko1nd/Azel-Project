"""Tahap 4: bangun data ringkas untuk aplikasi web peta-papua.
Hasil biner di KERJA/out/:  base.dat (JSON gzip), dem.dat (DEM pulau int16 gzip), p/NN.dat (paket blob chunk gzip).
Lalu tools/kemas.py mengubahnya jadi teks base64 di folder data/ (*.b64.txt).

================= CONTEKAN =================
Jalankan lewat tools/jalankan_semua.sh, atau sendiri:  python3 tools/build.py [folder_keluaran/]
Folder kerja (unduhan OSM/DEM/populasi) diatur variabel lingkungan KERJA (bawaan: peta-papua/_kerja).
Cari "GANTI:" untuk angka yang bisa diubah:
1. Resolusi DEM per chunk menurut jumlah bangunan  -> cari  n = 129 if nbld
2. Toleransi penyederhanaan garis (meter)          -> cari  qpts(  /  simp_keep(
3. Ukuran maksimum satu paket                       -> cari  PACK_MAX
4. Versi data populasi Kontur                       -> cari  KONTUR_TGL
============================================
"""
import pickle, math, json, gzip, struct, os, sys, hashlib, sqlite3, collections, io
import numpy as np
from PIL import Image
import shapely
from shapely.geometry import Polygon, LineString, MultiLineString, Point, box
from shapely.prepared import prep
import h3

HERE = os.path.dirname(os.path.abspath(__file__))
S = os.environ.get('KERJA', os.path.join(HERE, '..', '_kerja')) + '/'
W = S + 'work/'
OUT = sys.argv[1] if len(sys.argv) > 1 else S + 'out/'  # biner; dikemas ke data/ oleh kemas.py
KONTUR_TGL = os.environ.get('KONTUR_TGL', '20261201')  # GANTI: versi data Kontur (nama file kontur_population_XX_<tgl>.gpkg)
os.makedirs(OUT + 'p', exist_ok=True)

R = 6378137.0
LON0, LAT0 = 140.0, -4.0
K = math.cos(math.radians(4.0))
Q = 0.25  # chunk quantization (m)
QB = 5.0  # base quantization (m)


def mxf(lon): return R * math.radians(lon)
def myf(lat): return R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


MX0, MY0 = mxf(LON0), myf(LAT0)


def proj(lon, lat):
    return ((mxf(lon) - MX0) * K, (myf(lat) - MY0) * K)


def tile_of(lon, lat, z=12):
    n = 2 ** z
    r = math.radians(lat)
    return int((lon + 180) / 360 * n), int((1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * n)


def tile_lon(x, z=12): return x / 2 ** z * 360 - 180
def tile_lat(y, z=12):
    n = math.pi - 2 * math.pi * y / 2 ** z
    return math.degrees(math.atan(math.sinh(n)))


def chunk_bounds_xy(tx, ty):
    x0, y1 = proj(tile_lon(tx), tile_lat(ty))
    x1, y0 = proj(tile_lon(tx + 1), tile_lat(ty + 1))
    return x0, y0, x1, y1


print('loading merged...', flush=True)
D = pickle.load(open(W + 'merged.pkl', 'rb'))
aoi = D['aoi']

# ---------------------------------------------------------------- DEM samplers
class Mosaic:
    def __init__(self, z, d):
        self.z, self.d, self.t = z, d, {}

    def tile(self, x, y):
        k = (x, y)
        if k not in self.t:
            f = f'{self.d}/{x}_{y}.png'
            if os.path.exists(f) and os.path.getsize(f) > 100:
                a = np.asarray(Image.open(f).convert('RGB'), dtype=np.float64)
                self.t[k] = (a[:, :, 0] * 256 + a[:, :, 1] + a[:, :, 2] / 256) - 32768
            else:
                self.t[k] = None
        return self.t[k]

    def px(self, u, v):
        x, y = int(u) >> 8, int(v) >> 8
        t = self.tile(x, y)
        if t is None:
            return None
        return t[int(v) & 255, int(u) & 255]

    def sample(self, u, v):
        """bilinear at global pixel coords (pixel centers at +0.5)"""
        u -= 0.5; v -= 0.5
        i, j = math.floor(u), math.floor(v)
        fu, fv = u - i, v - j
        a = self.px(i, j); b = self.px(i + 1, j); c = self.px(i, j + 1); d = self.px(i + 1, j + 1)
        if a is None or b is None or c is None or d is None:
            return None
        return (a * (1 - fu) + b * fu) * (1 - fv) + (c * (1 - fu) + d * fu) * fv


M12 = Mosaic(12, S + 'dem/12')
M10 = Mosaic(10, S + 'dem/10')
M8 = Mosaic(8, S + 'dem/8')


def elev_at_tilecoord(u12, v12):
    """u12,v12: continuous z12 tile coords (tile units)."""
    e = M12.sample(u12 * 256, v12 * 256)
    if e is None:
        e = M10.sample(u12 * 64, v12 * 64)
    if e is None:
        e = M8.sample(u12 * 16, v12 * 16)
    return 0.0 if e is None else e


# ---------------------------------------------------------------- binary writer helpers
class Buf:
    def __init__(s):
        s.b = bytearray()

    def u8(s, v): s.b.append(v & 255)

    def uv(s, v):
        v = int(v)
        assert v >= 0, v
        while v >= 0x80:
            s.b.append((v & 0x7f) | 0x80)
            v >>= 7
        s.b.append(v)

    def sv(s, v):
        v = int(v)
        s.uv((v << 1) if v >= 0 else ((-v << 1) - 1))

    def i16s(s, arr):
        s.b += np.asarray(arr, dtype='<i2').tobytes()


# ---------------------------------------------------------------- classification tables
BT = {}
for k in ('house', 'residential', 'detached', 'semidetached_house', 'terrace', 'bungalow', 'stilt_house', 'stilt house', 'farm'):
    BT[k] = 1
for k in ('hut', 'shed', 'cabin', 'farm_auxiliary', 'barn', 'chicken_coop', 'sty', 'cowshed', 'greenhouse', 'container'):
    BT[k] = 2
for k in ('commercial', 'retail', 'shop', 'kiosk', 'supermarket', 'market'):
    BT[k] = 3
for k in ('office', 'Office', 'government', 'government_office', 'public', 'civic', 'townhall', 'village_office', 'fire_station', 'police'):
    BT[k] = 4
for k in ('school', 'university', 'college', 'kindergarten'):
    BT[k] = 5
for k in ('hospital', 'clinic'):
    BT[k] = 6
for k in ('church', 'chapel', 'cathedral'):
    BT[k] = 7
BT['mosque'] = 8
for k in ('temple', 'religious', 'shrine', 'monastery'):
    BT[k] = 9
for k in ('industrial', 'warehouse', 'factory', 'manufacture', 'storage_tank', 'tank', 'silo', 'hangar', 'service'):
    BT[k] = 10
for k in ('apartments', 'hotel', 'dormitory', 'hostel', 'guest_house'):
    BT[k] = 11
for k in ('transportation', 'train_station', 'terminal'):
    BT[k] = 12
for k in ('stadium', 'sports_hall', 'grandstand', 'sports_centre'):
    BT[k] = 13
for k in ('military', 'barracks', 'bunker'):
    BT[k] = 14
for k in ('roof', 'carport', 'garage', 'garages', 'shelter', 'canopy'):
    BT[k] = 15
for k in ('construction', 'ruins'):
    BT[k] = 16
AM2BT = {'school': 5, 'university': 5, 'college': 5, 'kindergarten': 5, 'hospital': 6, 'clinic': 6, 'doctors': 6,
         'townhall': 4, 'police': 4, 'courthouse': 4, 'fire_station': 4, 'post_office': 4, 'marketplace': 3, 'bank': 3,
         'restaurant': 3, 'fast_food': 3, 'cafe': 3, 'fuel': 3, 'pharmacy': 3}


def btype(t):
    b = t.get('building', 'yes')
    if b in BT:
        ty = BT[b]
    else:
        ty = 0
    am = t.get('amenity')
    if am == 'place_of_worship':
        rel = t.get('religion', '')
        ty = 8 if rel == 'muslim' else (7 if rel == 'christian' else (ty if ty in (7, 8, 9) else 9))
    elif am in AM2BT and ty in (0, 1, 3, 4):
        ty = AM2BT[am]
    elif ty == 0 and ('shop' in t):
        ty = 3
    elif ty == 0 and ('office' in t or 'government' in t):
        ty = 4
    elif ty == 0 and t.get('tourism') in ('hotel', 'guest_house', 'motel', 'hostel'):
        ty = 11
    elif ty == 0 and t.get('aeroway') == 'terminal':
        ty = 12
    elif ty == 0 and t.get('military'):
        ty = 14
    elif ty == 0 and 'healthcare' in t:
        ty = 6
    return ty


def num(s):
    try:
        return float(str(s).replace(',', '.').replace('m', '').strip().split(';')[0].split(' ')[0])
    except Exception:
        return None


def bheight(t, ty, area, key):
    h = num(t['height']) if 'height' in t else None
    if h is not None and 1 <= h <= 400:
        return h, False
    lv = num(t['building:levels']) if 'building:levels' in t else None
    if lv is not None and 0.5 <= lv <= 80:
        rl = num(t.get('roof:levels', 0)) or 0
        return lv * 3.2 + rl * 1.6 + 0.8, False
    j = (int(hashlib.md5(key.encode()).hexdigest()[:6], 16) % 1000) / 1000.0
    if ty in (0, 1):
        h = 3.6 + j * 1.6 + (1.2 if area > 220 else 0) + (2.4 if area > 600 else 0)
    elif ty == 2:
        h = 2.6 + j * 0.8
    elif ty == 3:
        h = 4.2 + j + (2.8 if area > 300 else 0) + (3 if area > 1500 else 0)
    elif ty in (4, 5, 6):
        h = 4.5 + j * 1.5 + (2.8 if area > 500 else 0) + (3 if area > 2500 else 0)
    elif ty in (7, 8, 9):
        h = 7.5 + j * 2 + (3 if area > 500 else 0)
    elif ty == 10:
        h = 6.5 + j * 2
    elif ty == 11:
        h = 7.5 + j * 2 + (3.2 if area > 800 else 0)
    elif ty == 12:
        h = 7 + j * 2
    elif ty == 13:
        h = 9 + j * 3
    elif ty in (15, 16):
        h = 3 + j
    else:
        h = 4 + j
    return h, True


RC = {'motorway': 0, 'motorway_link': 0, 'trunk': 1, 'trunk_link': 1, 'primary': 2, 'primary_link': 2, 'secondary': 3,
      'secondary_link': 3, 'tertiary': 4, 'tertiary_link': 4, 'unclassified': 5, 'road': 5, 'residential': 6,
      'living_street': 7, 'service': 8, 'track': 9, 'path': 10, 'footway': 10, 'cycleway': 10, 'bridleway': 10,
      'steps': 10, 'pedestrian': 7, 'construction': 11, 'busway': 8, 'raceway': 8}
WK = {'river': 0, 'stream': 1, 'canal': 2, 'drain': 3, 'ditch': 3, 'tidal_channel': 4}
AK = {'natural=water': 0, 'waterway=riverbank': 1, 'natural=wetland': 2, 'natural=beach': 3, 'natural=sand': 3,
      'landuse=residential': 4, 'landuse=commercial': 5, 'landuse=retail': 5, 'landuse=industrial': 6,
      'landuse=cemetery': 7, 'amenity=grave_yard': 7, 'landuse=military': 8, 'landuse=port': 9, 'landuse=farmland': 10,
      'leisure=park': 11, 'leisure=pitch': 12, 'leisure=stadium': 13, 'leisure=sports_centre': 13,
      'amenity=school': 14, 'amenity=university': 14, 'amenity=college': 14, 'amenity=hospital': 15,
      'amenity=marketplace': 16, 'amenity=parking': 17, 'aeroway=aerodrome': 18, 'aeroway=apron': 19,
      'aeroway=runway': 20, 'aeroway=taxiway': 21, 'landuse=reservoir': 22, 'landuse=basin': 22, 'landuse=quarry': 23,
      'landuse=construction': 24, 'landuse=religious': 25, 'leisure=golf_course': 26, 'natural=bare_rock': 27,
      'natural=scree': 27, 'natural=glacier': 28}
LK = {'runway': 0, 'taxiway': 1, 'pier': 2, 'breakwater': 3, 'groyne': 3, 'power': 4, 'wall': 5, 'retaining_wall': 5,
      'city_wall': 5, 'ferry': 6, 'coast': 7, 'rail': 8, 'bridge': 9}

# POI categories  (code: id label)
PC = [None, 'Rumah sakit', 'Klinik & puskesmas', 'Apotek', 'Sekolah', 'Kampus', 'Gereja', 'Masjid', 'Ibadah lain',
      'Kantor pemerintah', 'Polisi', 'Militer', 'Pasar', 'Toko & belanja', 'Rumah makan', 'Kafe & bar', 'Bank & ATM',
      'SPBU', 'Hotel & penginapan', 'Wisata', 'Bandara', 'Pelabuhan', 'Terminal & transport', 'Kantor pos',
      'Olahraga', 'Pemakaman', 'Menara telekomunikasi', 'Kantor & perusahaan', 'Damkar & darurat', 'Fasilitas umum',
      'Puncak gunung', 'Alam', 'Listrik & utilitas']


def poicat(t):
    am, sh, to, hc, of = t.get('amenity'), t.get('shop'), t.get('tourism'), t.get('healthcare'), t.get('office')
    if am == 'hospital' or hc == 'hospital':
        return 1
    if am in ('clinic', 'doctors', 'health_post', 'health_centre', 'dentist') or hc in ('clinic', 'doctor', 'health_post', 'health_centre', 'centre', 'yes', 'dentist', 'midwife', 'laboratory'):
        return 2
    if am == 'pharmacy' or hc == 'pharmacy' or sh == 'chemist':
        return 3
    if am in ('school', 'kindergarten', 'childcare', 'language_school', 'training'):
        return 4
    if am in ('university', 'college', 'research_institute') or of == 'educational_institution':
        return 5
    if am == 'place_of_worship':
        r = t.get('religion', '')
        return 6 if r == 'christian' else (7 if r == 'muslim' else 8)
    if am in ('townhall', 'courthouse', 'prison', 'embassy') or of in ('government', 'diplomatic') or 'government' in t:
        return 9
    if am == 'police' or of == 'security':
        return 10
    if 'military' in t or t.get('landuse') == 'military':
        return 11
    if am == 'marketplace':
        return 12
    if sh:
        return 13
    if am in ('restaurant', 'fast_food', 'food_court'):
        return 14
    if am in ('cafe', 'bar', 'pub', 'nightclub', 'ice_cream'):
        return 15
    if am in ('bank', 'atm', 'bureau_de_change', 'money_transfer') or of == 'financial':
        return 16
    if am == 'fuel':
        return 17
    if to in ('hotel', 'guest_house', 'motel', 'hostel', 'apartment', 'chalet', 'camp_site', 'resort') or t.get('leisure') in ('resort', 'beach_resort'):
        return 18
    if to in ('attraction', 'viewpoint', 'museum', 'artwork', 'information', 'picnic_site', 'zoo', 'theme_park', 'gallery') or 'historic' in t:
        return 19
    if t.get('aeroway') in ('aerodrome', 'airstrip', 'terminal', 'helipad', 'heliport'):
        return 20
    if am in ('ferry_terminal',) or t.get('leisure') == 'marina' or t.get('landuse') == 'port' or t.get('harbour'):
        return 21
    if am in ('bus_station', 'taxi', 'motorcycle_taxi', 'car_rental', 'boat_rental') or t.get('public_transport') == 'station':
        return 22
    if am == 'post_office':
        return 23
    if t.get('leisure') in ('stadium', 'sports_centre', 'pitch', 'swimming_pool', 'golf_course', 'fitness_centre', 'sports_hall'):
        return 24
    if am == 'grave_yard' or t.get('landuse') == 'cemetery':
        return 25
    if t.get('man_made') in ('mast', 'tower', 'communications_tower', 'satellite_dish') or of == 'telecommunication':
        return 26
    if of:
        return 27
    if am in ('fire_station',) or 'emergency' in t:
        return 28
    if t.get('natural') in ('peak', 'volcano'):
        return 30
    if t.get('natural') in ('saddle', 'cave_entrance', 'waterfall', 'cape', 'bay', 'beach', 'spring') or t.get('waterway') == 'waterfall':
        return 31
    if 'power' in t or t.get('man_made') in ('water_tower', 'water_works', 'wastewater_plant', 'lighthouse', 'beacon', 'storage_tank', 'tank', 'water_well'):
        return 32
    if am or to or t.get('leisure') or t.get('man_made') or t.get('craft'):
        return 29
    return 0


# ---------------------------------------------------------------- chunk containers
class Chunk:
    __slots__ = ('tx', 'ty', 'ox', 'oy', 'strings', 'sidx', 'b', 'r', 'w', 'a', 'l', 'p', 'pop', 'bounds')

    def __init__(s, tx, ty):
        s.tx, s.ty = tx, ty
        x0, y0, x1, y1 = chunk_bounds_xy(tx, ty)
        s.bounds = (x0, y0, x1, y1)
        s.ox, s.oy = round((x0 + x1) / 2 / Q), round((y0 + y1) / 2 / Q)
        s.strings, s.sidx = [], {}
        s.b, s.r, s.w, s.a, s.l, s.p, s.pop = [], [], [], [], [], [], []

    def sid(s, txt):
        if not txt:
            return 0
        if txt not in s.sidx:
            s.sidx[txt] = len(s.strings) + 1
            s.strings.append(txt)
        return s.sidx[txt]


CH = {}


def chunk(tx, ty):
    k = (tx, ty)
    if k not in CH:
        CH[k] = Chunk(tx, ty)
    return CH[k]


def simp(pts, tol):
    if tol <= 0 or len(pts) < 3:
        return pts
    try:
        g = LineString(pts).simplify(tol, preserve_topology=False)
        c = list(g.coords)
        return c if len(c) >= 2 else pts
    except Exception:
        return pts


def qpts(pts, tol=0.0):
    """projected float pts -> global quantized int pts, dropping consecutive dups"""
    if tol > 0:
        pts = simp(pts, tol)
    out = []
    for x, y in pts:
        q = (round(x / Q), round(y / Q))
        if not out or out[-1] != q:
            out.append(q)
    return out


def clip_line_to_chunks(pxy, cb):
    """pxy projected coords list. yields (tx,ty, pts) pieces"""
    lons = [p[0] for p in cb]; lats = [p[1] for p in cb]
    t0 = tile_of(min(lons), max(lats)); t1 = tile_of(max(lons), min(lats))
    if t0 == t1:
        yield t0[0], t0[1], pxy
        return
    ls = LineString(pxy)
    for tx in range(t0[0], t1[0] + 1):
        for ty in range(t0[1], t1[1] + 1):
            x0, y0, x1, y1 = chunk_bounds_xy(tx, ty)
            g = ls.intersection(box(x0, y0, x1, y1))
            if g.is_empty:
                continue
            geoms = getattr(g, 'geoms', [g])
            for gg in geoms:
                if gg.geom_type == 'LineString' and len(gg.coords) >= 2:
                    yield tx, ty, list(gg.coords)


# ---------------------------------------------------------------- buildings
print('buildings...', flush=True)
nb = 0
named_buildings = []
for bid, outer, holes, t in D['buildings']:
    if len(outer) < 4:
        continue
    pts = [proj(lo, la) for lo, la in outer]
    q = qpts(pts, 0.12)
    if len(q) >= 2 and q[0] == q[-1]:
        q = q[:-1]
    if len(q) < 3:
        continue
    # area (m2)
    ar = 0.0
    for i in range(len(q)):
        x1, y1 = q[i]; x2, y2 = q[(i + 1) % len(q)]
        ar += x1 * y2 - x2 * y1
    ar = abs(ar) / 2 * Q * Q
    if ar < 1.0:
        continue
    cx = sum(p[0] for p in outer) / len(outer); cy = sum(p[1] for p in outer) / len(outer)
    tx, ty = tile_of(cx, cy)
    c = chunk(tx, ty)
    ty_ = btype(t)
    h, est = bheight(t, ty_, ar, bid)
    nm = t.get('name', '')
    if nm:
        named_buildings.append((nm, cx, cy, ty_))
    c.b.append((q, ty_, min(255, max(1, round(h * 2))), est, c.sid(nm), bid))
    nb += 1
print(' buildings', nb, 'chunks', len(CH), flush=True)

# ---------------------------------------------------------------- roads
print('roads...', flush=True)
street_index = collections.defaultdict(list)  # name -> list of (lon,lat,len)
base_roads = []
# junction degree over all roads: simplification must never drop a shared node (routing topology)
rdeg = collections.Counter()
for rid, coords, t in D['roads']:
    if len(coords) < 2 or RC.get(t.get('highway')) is None:
        continue
    for i, cc in enumerate(coords):
        rdeg[cc] += 1 if 0 < i < len(coords) - 1 else 2


def simp_keep(pxy, coords, tol):
    cut = [0] + [i for i in range(1, len(coords) - 1) if rdeg[coords[i]] > 1] + [len(coords) - 1]
    out = []
    for a_, b_ in zip(cut[:-1], cut[1:]):
        if b_ <= a_:
            continue
        part = simp(pxy[a_:b_ + 1], tol)
        if out:
            part = part[1:]
        out.extend(part)
    return out


for rid, coords, t in D['roads']:
    if len(coords) < 2:
        continue
    cls = RC.get(t.get('highway'))
    if cls is None:
        continue
    fl = 0
    if t.get('bridge') and t.get('bridge') != 'no': fl |= 1
    if t.get('tunnel') and t.get('tunnel') != 'no': fl |= 2
    if t.get('oneway') in ('yes', '1', 'true') or t.get('junction') == 'roundabout': fl |= 4
    sf = t.get('surface', '')
    if sf in ('unpaved', 'dirt', 'gravel', 'ground', 'earth', 'mud', 'sand', 'grass', 'compacted', 'fine_gravel', 'pebblestone', 'wood'): fl |= 8
    if t.get('highway', '').endswith('_link'): fl |= 16
    if t.get('junction') == 'roundabout': fl |= 32
    nm = t.get('name', '') or ''
    ref = t.get('ref', '') or ''
    pxy = [proj(lo, la) for lo, la in coords]
    L = sum(math.hypot(pxy[i + 1][0] - pxy[i][0], pxy[i + 1][1] - pxy[i][1]) for i in range(len(pxy) - 1))
    if nm:
        mid = coords[len(coords) // 2]
        street_index[nm].append((mid[0], mid[1], L))
    if cls <= 5 and cls != 11:
        base_roads.append((pxy, cls, nm or ref, fl, coords))
    spxy = simp_keep(pxy, coords, 0.6)  # GANTI: toleransi jalan (m) → 0.3 lebih detail | 0.6 ← dipakai | 1.5 lebih ringan
    for tx, ty, pc in clip_line_to_chunks(spxy, coords):
        q = qpts(pc, 0.0)
        if len(q) < 2:
            continue
        c = chunk(tx, ty)
        c.r.append((q, cls, fl, c.sid(nm), c.sid(ref) if ref and ref != nm else 0))
print(' chunks now', len(CH), flush=True)

# ---------------------------------------------------------------- waterways, coast, lines
print('waterways/lines...', flush=True)
base_rivers = []
for wid, coords, typ, nm in D['waterways']:
    if len(coords) < 2:
        continue
    k = WK.get(typ, 1)
    pxy = [proj(lo, la) for lo, la in coords]
    if typ == 'river':
        base_rivers.append((pxy, nm))
    for tx, ty, pc in clip_line_to_chunks(pxy, coords):
        if (tx, ty) not in CH:
            continue
        q = qpts(pc, 1.5 if k == 0 else 2.0)
        if len(q) < 2:
            continue
        c = CH[(tx, ty)]
        c.w.append((q, k, c.sid(nm)))
for wid, coords in D['coast']:
    if len(coords) < 2:
        continue
    pxy = [proj(lo, la) for lo, la in coords]
    for tx, ty, pc in clip_line_to_chunks(pxy, coords):
        if (tx, ty) not in CH:
            continue
        q = qpts(pc, 0.8)
        if len(q) < 2:
            continue
        CH[(tx, ty)].l.append((q, LK['coast'], 0))
base_ferry = []
for lid, kind, coords, t in D['lines']:
    if len(coords) < 2 or kind not in LK:
        continue
    pxy = [proj(lo, la) for lo, la in coords]
    if kind == 'ferry':
        base_ferry.append((pxy, t.get('name', '') or t.get('ref', '')))
        continue
    for tx, ty, pc in clip_line_to_chunks(pxy, coords):
        if (tx, ty) not in CH:
            continue
        q = qpts(pc, 0.5)
        if len(q) < 2:
            continue
        c = CH[(tx, ty)]
        c.l.append((q, LK[kind], c.sid(t.get('name', '') or t.get('ref', ''))))

# ---------------------------------------------------------------- areas -> boundary lines
print('areas...', flush=True)
base_lakes = []
base_airports = []
glaciers = []
for aid, kind, outers, nm, extra in D['areas']:
    k = AK.get(kind)
    if k is None:
        continue
    for outer, holes in outers:
        for ring in [outer] + holes:
            if len(ring) < 4:
                continue
            pxy = [proj(lo, la) for lo, la in ring]
            for tx, ty, pc in clip_line_to_chunks(pxy, ring):
                if (tx, ty) not in CH:
                    continue
                q = qpts(pc, 4.0 if k == 2 else 1.5)
                if len(q) < 2:
                    continue
                c = CH[(tx, ty)]
                c.a.append((q, k, c.sid(nm) if ring is outer else 0))
        if k in (0, 22) and len(outer) >= 4:
            try:
                pg = Polygon(outer)
                ar = pg.area * 111.32 * 110.57 * 1e6 * 0.997
                if ar > 400000 or (nm and ar > 60000):
                    base_lakes.append(([proj(lo, la) for lo, la in outer], nm, ar))
            except Exception:
                pass
        if k == 28:
            glaciers.append([proj(lo, la) for lo, la in outer])
    if kind == 'aeroway=aerodrome':
        o = outers[0][0]
        cx = sum(p[0] for p in o) / len(o); cy = sum(p[1] for p in o) / len(o)
        base_airports.append((cx, cy, nm, extra.get('iata', ''), extra.get('icao', ''), extra.get('ele', ''), 'a' + aid))

# ---------------------------------------------------------------- POIs
print('pois...', flush=True)
base_pois = []
peaks = []
seen_air = set(a[6] for a in base_airports)
for pid, lon, lat, t in D['pois']:
    cat = poicat(t)
    if cat == 0:
        continue
    nm = t.get('name', '')
    if t.get('natural') == 'tree':
        continue
    if cat == 30:
        e = num(t.get('ele', ''))
        peaks.append((lon, lat, nm, e))
    if cat == 20 and t.get('aeroway') == 'aerodrome' and ('a' + pid) not in seen_air:
        base_airports.append((lon, lat, nm, t.get('iata', ''), t.get('icao', ''), t.get('ele', ''), pid))
    if cat == 31 and not nm:
        continue
    base_pois.append((lon, lat, cat, nm, t))
    tx, ty = tile_of(lon, lat)
    if (tx, ty) in CH:
        c = CH[(tx, ty)]
        x, y = proj(lon, lat)
        c.p.append((round(x / Q), round(y / Q), cat, c.sid(nm)))
print(' pois', len(base_pois), 'airports', len(base_airports), 'peaks', len(peaks), flush=True)

# ---------------------------------------------------------------- population (Kontur H3 r8)
print('population...', flush=True)
aoiP = prep(aoi)
popcells = []
for f in (f'kontur_population_ID_{KONTUR_TGL}.gpkg', f'kontur_population_PG_{KONTUR_TGL}.gpkg'):
    con = sqlite3.connect(S + 'pop/' + f)
    for h, pop in con.execute('select h3, population from population'):
        lat, lon = h3.cell_to_latlng(h)
        if not (129.0 < lon < 151.1 and -11 < lat < 1.4):
            continue
        if not aoiP.contains(Point(lon, lat)):
            continue
        popcells.append((h, lon, lat, pop))
print(' pop cells', len(popcells), 'sum', sum(p[3] for p in popcells), flush=True)
par = collections.defaultdict(float)
for h, lon, lat, pop in popcells:
    par[h3.cell_to_parent(h, 6)] += pop
    tx, ty = tile_of(lon, lat)
    if (tx, ty) in CH:
        x, y = proj(lon, lat)
        CH[(tx, ty)].pop.append((round(x / Q), round(y / Q), int(round(pop))))
pop6 = []
for h, pop in par.items():
    lat, lon = h3.cell_to_latlng(h)
    x, y = proj(lon, lat)
    pop6.append((round(x / QB), round(y / QB), int(round(pop))))
pop6.sort()

# population per regency/province
provs, regs = D['provs'], D['regs']
from shapely.strtree import STRtree
rg_geoms = [r['geom'] for r in regs]
tree = STRtree(rg_geoms)
rpop = collections.defaultdict(float)
for h, lon, lat, pop in popcells:
    pt = Point(lon, lat)
    for i in tree.query(pt, predicate='within'):
        rpop[i] += pop
        break
ppop = collections.defaultdict(float)
for i, r in enumerate(regs):
    ppop[r['prov']] += rpop.get(i, 0)

# ---------------------------------------------------------------- write chunks
print('encoding chunks...', flush=True)


def enc_line_list(B, items, encode_head):
    B.uv(len(items))
    px, py = 0, 0
    for it in items:
        q = it[0]
        encode_head(B, it)
        B.uv(len(q))
        x0, y0 = q[0]
        B.sv(x0 - px); B.sv(y0 - py)
        px, py = x0, y0
        lx, ly = x0, y0
        for x, y in q[1:]:
            B.sv(x - lx); B.sv(y - ly)
            lx, ly = x, y


def dem_grid(c, n):
    g = np.zeros((n, n), dtype=np.int32)
    for j in range(n):
        v = c.ty + j / (n - 1)
        for i in range(n):
            u = c.tx + i / (n - 1)
            g[j, i] = int(round(elev_at_tilecoord(u, v)))
    return np.clip(g, -12000, 9000)


def morton(x, y):
    r = 0
    for i in range(16):
        r |= ((x >> i) & 1) << (2 * i) | ((y >> i) & 1) << (2 * i + 1)
    return r


keys = sorted(CH.keys(), key=lambda k: morton(k[0], k[1]))
index = []
pack = bytearray(); pack_id = 0; packs = []
PACK_MAX = 1_300_000  # GANTI: ukuran maksimum satu paket p/NN.dat (byte)
tot_raw = tot_z = 0
stats = collections.Counter()
for n_, k in enumerate(keys):
    c = CH[k]
    # localize coordinates
    ox, oy = c.ox, c.oy
    B = Buf()
    B.b += b'PPC2'
    B.uv(len(c.strings))
    for s in c.strings:
        e = s.encode('utf8')
        B.uv(len(e)); B.b += e
    nbld = len(c.b)
    n = 129 if nbld >= 2000 else (65 if nbld >= 100 else (33 if nbld >= 20 else 0))  # GANTI: grid DEM chunk (129=±76 m, 65=±150 m, 33=±300 m, 0=pakai DEM pulau)
    B.u8(n)
    g = dem_grid(c, n) if n else np.zeros((0, 0), dtype=np.int32)
    # delta code rows
    prev_row_first = 0
    for j in range(n):
        row = g[j]
        B.sv(int(row[0]) - prev_row_first)
        prev_row_first = int(row[0])
        for i in range(1, n):
            B.sv(int(row[i]) - int(row[i - 1]))
    # buildings (sorted by first vertex for better deltas)
    bl = sorted(c.b, key=lambda b: (b[0][0][1] // 400, b[0][0][0]))
    B.uv(len(bl))
    px, py = 0, 0
    for q, ty_, hc, est, sidn, bid in bl:
        B.uv(len(q)); B.u8(ty_); B.u8(hc)
        B.u8((1 if est else 0) | (2 if sidn else 0))
        if sidn:
            B.uv(sidn)
        x0, y0 = q[0][0] - ox, q[0][1] - oy
        B.sv(x0 - px); B.sv(y0 - py)
        px, py = x0, y0
        lx, ly = x0, y0
        for x, y in q[1:]:
            x -= ox; y -= oy
            B.sv(x - lx); B.sv(y - ly)
            lx, ly = x, y
    # helper to localize
    def loc(items):
        return [([(x - ox, y - oy) for x, y in it[0]],) + tuple(it[1:]) for it in items]

    def head_r(B, it):
        B.u8(it[1]); B.u8(it[2]); B.uv(it[3]); B.uv(it[4])
    enc_line_list(B, loc(c.r), head_r)

    def head_k(B, it):
        B.u8(it[1]); B.uv(it[2])
    enc_line_list(B, loc(c.w), head_k)
    enc_line_list(B, loc(c.a), head_k)
    enc_line_list(B, loc(c.l), head_k)
    # pois
    B.uv(len(c.p))
    px, py = 0, 0
    for x, y, cat, sidn in sorted(c.p):
        x -= ox; y -= oy
        B.u8(cat); B.uv(sidn); B.sv(x - px); B.sv(y - py)
        px, py = x, y
    B.uv(len(c.pop))
    px, py = 0, 0
    for x, y, pop in sorted(c.pop):
        x -= ox; y -= oy
        B.sv(x - px); B.sv(y - py); B.uv(pop)
        px, py = x, y
    raw = bytes(B.b)
    z = gzip.compress(raw, 9, mtime=0)
    tot_raw += len(raw); tot_z += len(z)
    if len(pack) + len(z) > PACK_MAX and len(pack) > 0:
        packs.append(bytes(pack)); pack = bytearray(); pack_id += 1
    rlen = sum(math.hypot(q[i + 1][0] - q[i][0], q[i + 1][1] - q[i][1]) for q, *_ in c.r for i in range(len(q) - 1)) * Q
    index.append([c.tx, c.ty, pack_id, len(pack), len(z), nbld, len(c.r), round(rlen), len(c.p), sum(p[2] for p in c.pop), n, ox, oy])
    pack += z
    if n_ % 250 == 0:
        print('  ', n_, len(keys), tot_raw, tot_z, flush=True)
if pack:
    packs.append(bytes(pack))
for i, p in enumerate(packs):
    open(OUT + f'p/{i:02d}.dat', 'wb').write(p)
print('chunks', len(keys), 'raw', tot_raw, 'gz', tot_z, 'packs', len(packs), flush=True)

# ---------------------------------------------------------------- island DEM
print('island dem...', flush=True)
LONW, LONE, LATN, LATS = 129.0, 151.1, 1.4, -10.95
u0 = (LONW + 180) / 360 * 256 * 256
u1 = (LONE + 180) / 360 * 256 * 256


def vpx(lat, z):
    r = math.radians(lat)
    return (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 256 * 2 ** z


v0, v1 = vpx(LATN, 8), vpx(LATS, 8)
DW = 2048
DH = int(round(DW * (v1 - v0) / (u1 - u0)))
dem = np.zeros((DH, DW), dtype=np.int16)
for j in range(DH):
    v = v0 + (j + 0.5) / DH * (v1 - v0)
    for i in range(DW):
        u = u0 + (i + 0.5) / DW * (u1 - u0)
        e = M8.sample(u, v)
        dem[j, i] = 0 if e is None else int(max(-11000, min(9000, round(e if e > -50 else round(e / 10) * 10))))
# geo extent of dem in projected coords (edges)
x0, y0 = proj(LONW, LATN)
x1, y1 = proj(LONE, LATS)
open(OUT + 'dem.dat', 'wb').write(gzip.compress(dem.astype('<i2').tobytes(), 9, mtime=0))
print(' dem', DW, DH, 'bytes gz', os.path.getsize(OUT + 'dem.dat'), flush=True)

# ---------------------------------------------------------------- base (island-level) data
print('base...', flush=True)


def qb(pts, tol):
    ls = LineString(pts)
    if tol:
        ls = ls.simplify(tol, preserve_topology=False)
    out = []
    for x, y in ls.coords:
        q = (round(x / QB), round(y / QB))
        if not out or out[-1] != q:
            out.append(q)
    return out


def dflat(q):
    """delta-flatten"""
    out = [q[0][0], q[0][1]]
    for i in range(1, len(q)):
        out.append(q[i][0] - q[i - 1][0]); out.append(q[i][1] - q[i - 1][1])
    return out


strings = []
sidx = {}


def S_(t):
    if not t:
        return -1
    if t not in sidx:
        sidx[t] = len(strings)
        strings.append(t)
    return sidx[t]


base = {'v': 2, 'proj': {'lon0': LON0, 'lat0': LAT0, 'k': K, 'R': R, 'q': Q, 'qb': QB},
        'dem': {'w': DW, 'h': DH, 'x0': x0, 'y0': y0, 'x1': x1, 'y1': y1},
        'packs': len(packs), 'chunks': index,
        'cats': PC}
# coastline (islands)
coast = []
for pg in D['islands']:
    a = pg.area
    if a < 0.00002:
        continue
    pts = [proj(lo, la) for lo, la in pg.exterior.coords]
    tol = 250 if a > 1 else (120 if a > 0.01 else 60)
    q = qb(pts, tol)
    if len(q) >= 3:
        coast.append(dflat(q))
base['coast'] = coast
# province & regency outlines
def outline(geom, tol):
    rings = []
    gs = getattr(geom, 'geoms', [geom])
    for g in gs:
        if g.geom_type != 'Polygon' or g.area < 0.0004:
            continue
        pts = [proj(lo, la) for lo, la in g.exterior.coords]
        q = qb(pts, tol)
        if len(q) >= 4:
            rings.append(dflat(q))
    return rings


base['provs'] = []
for p in provs:
    rp = p['geom'].representative_point()
    lx, ly = proj(rp.x, rp.y)
    base['provs'].append({'n': p['name'], 'iso': p['iso'], 'c': p['country'], 'popTag': p['pop'],
                          'popK': round(ppop.get(p['iso'], 0)), 'rings': outline(p['geom'], 400),
                          'lp': [round(lx / QB), round(ly / QB)], 'km2': round(shapely.area(p['geom']) * 111.32 * 110.57 * 0.997)})
base['regs'] = []
for i, r in enumerate(regs):
    rp = r['geom'].representative_point()
    lx, ly = proj(rp.x, rp.y)
    base['regs'].append({'n': r['name'], 'p': r['prov'], 'popTag': r['pop'], 'popK': round(rpop.get(i, 0)),
                         'rings': outline(r['geom'], 300), 'lp': [round(lx / QB), round(ly / QB)]})
# boundary lines (dedup shared edges) for drawing
from shapely.ops import unary_union, linemerge
def blines(geoms, tol):
    u = unary_union([g.boundary for g in geoms])
    m = linemerge(u) if u.geom_type != 'LineString' else u
    out = []
    for g in getattr(m, 'geoms', [m]):
        pts = [proj(lo, la) for lo, la in g.coords]
        q = qb(pts, tol)
        if len(q) >= 2:
            out.append(dflat(q))
    return out


# international border: intersection of ID provinces boundary with PNG provinces boundary
idu = unary_union([p['geom'] for p in provs if p['country'] == 'ID'])
pgu = unary_union([p['geom'] for p in provs if p['country'] == 'PG'])
border = idu.buffer(0.002).intersection(pgu.boundary)
bl = []
for g in getattr(border, 'geoms', [border]):
    if g.geom_type == 'LineString' and g.length > 0.01:
        bl.append(dflat(qb([proj(lo, la) for lo, la in g.coords], 150)))
base['border'] = bl
base['provLines'] = blines([p['geom'] for p in provs], 300)
base['regLines'] = blines([r['geom'] for r in regs], 250)
# rivers merged by name
rv = collections.defaultdict(list)
for pxy, nm in base_rivers:
    rv[nm].append(LineString(pxy))
rivers = []
for nm, ls in rv.items():
    m = linemerge(ls)
    for g in getattr(m, 'geoms', [m]):
        if g.length < (4000 if nm else 12000):
            continue
        q = qb(list(g.coords), 220)
        if len(q) >= 2:
            rivers.append([S_(nm)] + dflat(q))
base['rivers'] = rivers
base['lakes'] = [[S_(nm), round(ar)] + dflat(qb(p, 90)) for p, nm, ar in base_lakes if len(p) >= 4 and (ar > 900000 or nm)]
base['glaciers'] = [dflat(qb(p, 10)) for p in glaciers]
base['ferry'] = [[S_(nm)] + dflat(qb(p, 200)) for p, nm in base_ferry if len(p) >= 2]
# major road network graph (topology from shared coordinates)
print(' road graph...', flush=True)
nodekey = {}
deg = collections.Counter()
for pxy, cls, nm, fl, coords in base_roads:
    for i, (lo, la) in enumerate(coords):
        deg[(lo, la)] += 1 if 0 < i < len(coords) - 1 else 2
nodes = []
edges = []


def nid(c):
    if c not in nodekey:
        x, y = proj(c[0], c[1])
        nodekey[c] = len(nodes)
        nodes.append((round(x / QB), round(y / QB)))
    return nodekey[c]


for pxy, cls, nm, fl, coords in base_roads:
    seg = [0]
    for i in range(1, len(coords) - 1):
        if deg[coords[i]] > 1:
            seg.append(i)
    seg.append(len(coords) - 1)
    for a, b in zip(seg[:-1], seg[1:]):
        if b <= a:
            continue
        part = pxy[a:b + 1]
        L = sum(math.hypot(part[i + 1][0] - part[i][0], part[i + 1][1] - part[i][1]) for i in range(len(part) - 1))
        na, nb_ = nid(coords[a]), nid(coords[b])
        if na == nb_ and L < 1:
            continue
        q = qb(part, 45)
        edges.append([na, nb_, round(L), cls, S_(nm), fl & 4] + dflat(q))
base['rnodes'] = dflat(nodes) if nodes else []
base['redges'] = edges
print(' graph nodes', len(nodes), 'edges', len(edges), flush=True)
# places
PK = {'city': 0, 'town': 1, 'village': 3, 'hamlet': 4, 'suburb': 2, 'quarter': 2, 'neighbourhood': 5, 'locality': 6,
      'island': 7, 'islet': 7, 'archipelago': 7, 'isolated_dwelling': 6, 'farm': 6, 'county': 8, 'district': 8, 'state': 9, 'country': 9}
pl = []
for pid, lon, lat, t in D['places']:
    k = PK.get(t.get('place'))
    if k is None or k == 9:
        continue
    x, y = proj(lon, lat)
    pop = num(t.get('population', '')) if 'population' in t else None
    cap = t.get('capital', '')
    pl.append([k, S_(t.get('name')), round(x / QB), round(y / QB), int(pop) if pop else 0, cap])
base['places'] = pl
# peaks
base['peaks'] = []
for lon, lat, nm, e in peaks:
    x, y = proj(lon, lat)
    base['peaks'].append([S_(nm), round(x / QB), round(y / QB), int(e) if e else 0])
# airports
ap = []
seen = set()
for lon, lat, nm, iata, icao, ele, pid in base_airports:
    key = (nm, round(lon, 2), round(lat, 2))
    if key in seen:
        continue
    seen.add(key)
    x, y = proj(lon, lat)
    ap.append([S_(nm), round(x / QB), round(y / QB), iata, icao, ele])
base['airports'] = ap
# pois (all)
pp = []
for lon, lat, cat, nm, t in base_pois:
    x, y = proj(lon, lat)
    pp.append([cat, S_(nm), round(x / QB), round(y / QB)])
pp.sort(key=lambda p: (p[0], p[2], p[3]))
base['pois'] = pp
base['pop6'] = dflat(pop6) + [0] * 0
base['pop6v'] = [p[2] for p in pop6]
base['popTotal'] = round(sum(p[3] for p in popcells))
# street index: per name, cluster mentions by 3km
si = []
for nm, lst in street_index.items():
    clusters = []
    for lon, lat, L in sorted(lst, key=lambda z: -z[2]):
        for cl in clusters:
            if abs(cl[0] - lon) < 0.03 and abs(cl[1] - lat) < 0.03:
                cl[2] += L
                break
        else:
            clusters.append([lon, lat, L])
    for lon, lat, L in clusters:
        x, y = proj(lon, lat)
        si.append([S_(nm), round(x / QB), round(y / QB), round(L)])
base['streets'] = si
nb2 = []
for nm, lon, lat, ty_ in named_buildings:
    x, y = proj(lon, lat)
    nb2.append([S_(nm), round(x / QB), round(y / QB), ty_])
base['bnames'] = nb2
base['strings'] = strings
base['stats'] = {'buildings': nb, 'roads': len(D['roads']), 'pois': len(base_pois), 'places': len(pl),
                 'chunks': len(keys), 'streetNames': len(street_index), 'popCells': len(popcells)}
js = json.dumps(base, separators=(',', ':'), ensure_ascii=False)
open(OUT + 'base.dat', 'wb').write(gzip.compress(js.encode('utf8'), 9, mtime=0))
print('base json', len(js), 'gz', os.path.getsize(OUT + 'base.dat'))
print(json.dumps(base['stats']))
print('prov pops', {p['n']: (p['popTag'], p['popK']) for p in base['provs']})
