"""Validasi: dekode setiap chunk dan pastikan panjangnya pas.
Jalankan: python3 tools/decode.py [folder]   (bawaan KERJA/out/ biner; bisa juga data/ berisi *.b64.txt)"""
import gzip, json, sys, struct, collections, os
OUT=sys.argv[1] if len(sys.argv)>1 else os.environ.get('KERJA',os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','_kerja'))+'/out/'
import base64
def rd(name):  # biner (.dat) atau teks base64 hasil kemas.py (.b64.txt)
    return open(OUT+name+'.dat','rb').read() if os.path.exists(OUT+name+'.dat') else base64.decodebytes(open(OUT+name+'.b64.txt','rb').read())
base=json.loads(gzip.decompress(rd('base')))
class R:
    def __init__(s,b): s.b=b; s.i=0
    def u8(s): v=s.b[s.i]; s.i+=1; return v
    def uv(s):
        r=0; sh=0
        while True:
            c=s.b[s.i]; s.i+=1; r|=(c&0x7f)<<sh; sh+=7
            if c<0x80: return r
    def sv(s):
        v=s.uv(); return (v>>1) ^ -(v&1)
def decode(blob, sizes):
    r=R(gzip.decompress(blob)); assert r.b[:4]==b'PPC2'; r.i=4
    st=r.i
    ns=r.uv(); strs=[]
    for _ in range(ns):
        l=r.uv(); strs.append(r.b[r.i:r.i+l].decode()); r.i+=l
    sizes['strings']+=r.i-st; st=r.i
    n=r.u8()
    for _ in range(n*n): r.sv()
    sizes['dem']+=r.i-st; st=r.i
    nb=r.uv(); nv=0
    for _ in range(nb):
        k=r.uv(); r.u8(); r.u8(); f=r.u8()
        if f&2: r.uv()
        for _ in range(k): r.sv(); r.sv()
        nv+=k
    sizes['bld']+=r.i-st; st=r.i; sizes['nbld']+=nb; sizes['nbv']+=nv
    for sec,head in (('roads',4),('water',2),('areas',2),('lines',2)):
        c=r.uv()
        for _ in range(c):
            if head==4: r.u8(); r.u8(); r.uv(); r.uv()
            else: r.u8(); r.uv()
            k=r.uv()
            for _ in range(k): r.sv(); r.sv()
            sizes[sec+'_v']+=k
        sizes[sec]+=r.i-st; st=r.i
    c=r.uv()
    for _ in range(c): r.u8(); r.uv(); r.sv(); r.sv()
    sizes['poi']+=r.i-st; st=r.i
    c=r.uv()
    for _ in range(c): r.sv(); r.sv(); r.uv()
    sizes['pop']+=r.i-st
    assert r.i==len(r.b), (r.i,len(r.b))
sizes=collections.Counter()
packs={}
for row in base['chunks']:
    tx,ty,pid,off,ln=row[:5]
    if pid not in packs: packs[pid]=rd('p/%02d'%pid)
    decode(packs[pid][off:off+ln], sizes)
tot=sum(v for k,v in sizes.items() if k in ('strings','dem','bld','roads','water','areas','lines','poi','pop'))
for k,v in sizes.most_common(): print(k, v, '%.1f%%'%(100*v/tot) if k in ('strings','dem','bld','roads','water','areas','lines','poi','pop') else '')
print('total raw', tot)
print('base keys sizes:', {k: len(json.dumps(v,separators=(',',':'))) for k,v in base.items()})
