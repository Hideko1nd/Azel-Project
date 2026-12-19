"""Tahap 3b: tentukan tile DEM detail yang perlu diunduh (z12 untuk chunk >=2000 bangunan, z10 untuk semua chunk).
Hasil: work/demlist.json, work/dl12.txt, work/dl10.txt (baris "x y")."""
import pickle, math, collections, json, os

W = os.environ.get('KERJA', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '_kerja')) + '/work/'
MIN_Z12 = 2000  # GANTI: jumlah bangunan minimum per chunk agar memakai DEM z12 (lebih tajam)


def tile(lon, lat, z):
    n = 2 ** z; r = math.radians(lat)
    return int((lon + 180) / 360 * n), int((1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * n)


d = pickle.load(open(W + 'merged.pkl', 'rb'))
cb, cr = collections.Counter(), collections.Counter()
for b in d['buildings']:
    x, y = b[1][0]; cb[tile(x, y, 12)] += 1
for r in d['roads']:
    for c in (r[1][0], r[1][len(r[1]) // 2], r[1][-1]):
        cr[tile(c[0], c[1], 12)] += 1
chunks = set(cb) | set(cr)
z12 = sorted(c for c in chunks if cb.get(c, 0) >= MIN_Z12)
z10 = sorted({(x >> 2, y >> 2) for x, y in chunks})
print('chunk', len(chunks), 'tile z12', len(z12), 'tile z10', len(z10))
json.dump({'z12': z12, 'z10': z10, 'cb': {f'{k[0]}_{k[1]}': v for k, v in cb.items()}}, open(W + 'demlist.json', 'w'))
open(W + 'dl12.txt', 'w').write('\n'.join(f'{x} {y}' for x, y in z12) + '\n')
open(W + 'dl10.txt', 'w').write('\n'.join(f'{x} {y}' for x, y in z10) + '\n')
