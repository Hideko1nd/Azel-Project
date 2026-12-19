"""Tahap 2: rangkai garis pantai OSM (natural=coastline) menjadi poligon daratan. Hasil: work/coast_poly.pkl
Poligon terbesar = daratan utama Pulau Papua (dipakai merge.py untuk membatasi wilayah)."""
import pickle, os
from shapely.geometry import LineString, Polygon
from shapely.ops import linemerge

W = os.environ.get('KERJA', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '_kerja')) + '/work/'
EXTRACTS = ['papua', 'west_papua', 'highland_papua', 'central_papua', 'southwest_papua', 'south_papua', 'papua_new_guinea']

coast = {}
for p in EXTRACTS:
    d = pickle.load(open(W + p + '.pkl', 'rb'))
    for wid, c in d['coast']:
        if len(c) >= 2:
            coast[wid] = c
print('ruas pantai', len(coast))
m = linemerge([LineString(c) for c in coast.values()])
geoms = list(m.geoms) if hasattr(m, 'geoms') else [m]
closed = [g for g in geoms if g.coords[0] == g.coords[-1]]
openl = [g for g in geoms if g.coords[0] != g.coords[-1]]
polys = sorted((Polygon(g.coords) for g in closed if len(g.coords) >= 4), key=lambda p: -p.area)
print('tertutup', len(closed), 'terbuka', len(openl), 'daratan utama (deg2)', round(polys[0].area, 2))
pickle.dump({'polys': polys, 'open': openl}, open(W + 'coast_poly.pkl', 'wb'))
