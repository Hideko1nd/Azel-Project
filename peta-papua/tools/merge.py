"""Tahap 3: gabungkan ekstrak, buang duplikat per id OSM, saring ke wilayah Pulau Papua. Hasil: work/merged.pkl"""
import pickle, math, sys, os
import shapely
from shapely.geometry import Polygon, MultiPolygon, Point, LineString
from shapely.prepared import prep
from shapely.ops import unary_union

W = os.environ.get('KERJA', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '_kerja')) + '/work/'
EXTRACTS = ['papua', 'west_papua', 'highland_papua', 'central_papua', 'southwest_papua', 'south_papua', 'papua_new_guinea']

coast = pickle.load(open(W + 'coast_poly.pkl', 'rb'))
mainland = coast['polys'][0]
print('mainland verts', len(mainland.exterior.coords))

# --- admin
adm = {}
for p in EXTRACTS:
    d = pickle.load(open(W + p + '.pkl', 'rb'))
    for a in d['admin']:
        if a[0] not in adm:
            adm[a[0]] = a


def mpoly(outers):
    ps = []
    for r in outers:
        if len(r) >= 4:
            pg = Polygon(r)
            if not pg.is_valid:
                pg = pg.buffer(0)
            ps.append(pg)
    return unary_union(ps)


ID_PROV = {'ID-PA', 'ID-PB', 'ID-PD', 'ID-PE', 'ID-PS', 'ID-PT'}
PNG_MAIN = {'PG-CPM', 'PG-ESW', 'PG-EHG', 'PG-EPW', 'PG-GPK', 'PG-HLA', 'PG-JWK', 'PG-MPM', 'PG-MBA', 'PG-MPL', 'PG-NCD',
            'PG-NPP', 'PG-SAN', 'PG-CPK', 'PG-SHM', 'PG-WPD', 'PG-WHM'}
provs = []
for aid, lvl, name, outers, tags in adm.values():
    if lvl == '4' and tags.get('ISO3166-2') in (ID_PROV | PNG_MAIN):
        g = mpoly(outers)
        provs.append({'id': aid, 'name': name, 'iso': tags['ISO3166-2'], 'pop': tags.get('population', ''),
                      'geom': g, 'country': 'ID' if tags['ISO3166-2'].startswith('ID') else 'PG'})
print('provinces', len(provs))
idgeom = unary_union([p['geom'] for p in provs if p['country'] == 'ID'])
aoi = unary_union([idgeom.buffer(0.02), mainland.buffer(0.12)])
aoi = aoi.simplify(0.005)
aoiP = prep(aoi)
print('aoi bounds', aoi.bounds)

regs = []
for aid, lvl, name, outers, tags in adm.values():
    if lvl == '5':
        g = mpoly(outers)
        if g.is_empty:
            continue
        c = g.representative_point()
        if not aoiP.contains(c):
            continue
        # assign province
        pv = None
        for p in provs:
            if p['geom'].contains(c):
                pv = p['iso']
                break
        if pv is None:
            continue
        regs.append({'id': aid, 'name': name, 'prov': pv, 'geom': g, 'pop': tags.get('population', ''), 'wikidata': tags.get('wikidata', '')})
# Kota vs Kabupaten disambiguation
from collections import defaultdict
byname = defaultdict(list)
for r in regs:
    byname[r['name']].append(r)
for nm, lst in byname.items():
    if len(lst) == 2 and lst[0]['prov'].startswith('ID'):
        lst.sort(key=lambda r: r['geom'].area)
        lst[0]['name'] = 'Kota ' + nm
        lst[1]['name'] = 'Kabupaten ' + nm
for r in regs:
    if r['prov'].startswith('ID') and not r['name'].startswith(('Kota ', 'Kabupaten ')):
        r['name'] = 'Kabupaten ' + r['name']
    r['name'] = r['name'].replace('Kabupaten Kabupaten ', 'Kabupaten ')
print('regencies', len(regs), sum(1 for r in regs if r['prov'].startswith('ID')))


def inside(lon, lat):
    return aoiP.contains(Point(lon, lat))


out = {'provs': provs, 'regs': regs, 'aoi': aoi, 'mainland': mainland, 'islands': [p for p in coast['polys'] if aoi.intersects(p)]}
seen = set()
for key in ('buildings', 'roads', 'waterways', 'coast', 'areas', 'lines', 'pois', 'places'):
    out[key] = []
for p in EXTRACTS:
    d = pickle.load(open(W + p + '.pkl', 'rb'))
    for b in d['buildings']:
        k = ('b', b[0], b[1][0])
        if k in seen:
            continue
        seen.add(k)
        r = b[1]
        if inside(r[0][0], r[0][1]):
            out['buildings'].append(b)
    for kind in ('roads', 'waterways', 'coast', 'lines'):
        for f in d[kind]:
            k = (kind, f[0])
            if k in seen:
                continue
            seen.add(k)
            c = f[1] if kind != 'lines' else f[2]
            mid = c[len(c) // 2]
            if inside(c[0][0], c[0][1]) or inside(c[-1][0], c[-1][1]) or inside(mid[0], mid[1]):
                out[kind].append(f)
    for a in d['areas']:
        k = ('a', a[0])
        if k in seen:
            continue
        seen.add(k)
        r = a[2][0][0]
        if inside(r[0][0], r[0][1]):
            out['areas'].append(a)
    for kind in ('pois', 'places'):
        for f in d[kind]:
            k = (kind, f[0])
            if k in seen:
                continue
            seen.add(k)
            if inside(f[1], f[2]):
                out[kind].append(f)
    print(p, {k: len(out[k]) for k in ('buildings', 'roads', 'waterways', 'coast', 'areas', 'lines', 'pois', 'places')}, flush=True)
pickle.dump(out, open(W + 'merged.pkl', 'wb'), protocol=5)
