"""Tahap 5: kemas data biner (KERJA/out/*.dat) menjadi teks base64 (*.b64.txt) di folder data/.
Teks base64 bisa dilayani di mana saja (Live Server, GitHub Pages, artifact claude.ai), sedangkan
ekstensi biner seperti .dat ditolak sebagian hosting. Halaman mendekode base64 lalu gzip-nya sendiri.
Jalankan: python3 tools/kemas.py [folder_sumber_biner/] [folder_data/]"""
import os, sys, glob, base64

HERE = os.path.dirname(os.path.abspath(__file__))
S = os.environ.get('KERJA', os.path.join(HERE, '..', '_kerja'))
SRC = (sys.argv[1] if len(sys.argv) > 1 else os.path.join(S, 'out')).rstrip('/') + '/'
DST = (sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, '..', 'data')).rstrip('/') + '/'
os.makedirs(DST + 'p', exist_ok=True)
names = ['base.dat', 'dem.dat'] + sorted('p/' + os.path.basename(f) for f in glob.glob(SRC + 'p/*.dat'))
for f in glob.glob(DST + 'p/*.b64.txt'):
    os.remove(f)  # buang paket lama agar tidak ada sisa
tot = 0
for n in names:
    raw = open(SRC + n, 'rb').read()
    txt = base64.encodebytes(raw)  # baris 76 karakter, ramah editor
    out = DST + n[:-4] + '.b64.txt'
    open(out, 'wb').write(txt)
    assert base64.decodebytes(open(out, 'rb').read()) == raw, out
    tot += len(txt)
print(len(names), 'file dikemas,', round(tot / 1048576, 1), 'MiB')
