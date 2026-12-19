"""Patch base.dat: land-only province/regency lines + land areas (OSM Indonesian boundaries include 12nm sea)."""
import pickle, gzip, json, math, os, sys
import shapely
from shapely.geometry import LineString
from shapely.ops import unary_union, linemerge
HERE=os.path.dirname(os.path.abspath(__file__))
S=os.environ.get('KERJA', os.path.join(HERE,'..','_kerja'))+'/'
OUT=sys.argv[1] if len(sys.argv)>1 else os.path.join(HERE,'..','data')+'/'
D=pickle.load(open(S+'work/merged.pkl','rb'))
base=json.loads(gzip.decompress(open(OUT+'base.dat','rb').read()))
R=6378137.0; LON0,LAT0=140.0,-4.0; K=math.cos(math.radians(4.0)); QB=5.0
MX0=R*math.radians(LON0); MY0=R*math.log(math.tan(math.pi/4+math.radians(LAT0)/2))
def proj(lon,lat): return ((R*math.radians(lon)-MX0)*K, (R*math.log(math.tan(math.pi/4+math.radians(lat)/2))-MY0)*K)
def qb(pts,tol):
    ls=LineString(pts)
    if tol: ls=ls.simplify(tol, preserve_topology=False)
    out=[]
    for x,y in ls.coords:
        q=(round(x/QB),round(y/QB))
        if not out or out[-1]!=q: out.append(q)
    return out
def dflat(q):
    out=[q[0][0],q[0][1]]
    for i in range(1,len(q)): out+= [q[i][0]-q[i-1][0], q[i][1]-q[i-1][1]]
    return out
land=unary_union([p for p in D['islands']]).buffer(0)
landE=land.buffer(-0.0008)
print('land ok', land.area)
def km2(g):
    a=0.0
    for p in getattr(g,'geoms',[g]):
        if p.is_empty: continue
        c=p.centroid
        a+=p.area*111.32*111.32*math.cos(math.radians(c.y))
    return a
def lines_of(geoms,tol):
    u=unary_union([g.boundary for g in geoms])
    u=u.intersection(landE)
    m=linemerge(u) if u.geom_type in ('MultiLineString','GeometryCollection') else u
    out=[]
    for g in getattr(m,'geoms',[m]):
        if g.geom_type!='LineString' or g.length<0.003: continue
        q=qb([proj(lo,la) for lo,la in g.coords],tol)
        if len(q)>=2: out.append(dflat(q))
    return out
provs=D['provs']; regs=D['regs']
base['provLines']=lines_of([p['geom'] for p in provs],300)
base['regLines']=lines_of([r['geom'] for r in regs],250)
for bp,p in zip(base['provs'],provs):
    assert bp['n']==p['name']
    bp['km2']=round(km2(p['geom'].intersection(land)))
for br,r in zip(base['regs'],regs):
    br['km2']=round(km2(r['geom'].intersection(land)))
idu=unary_union([p['geom'] for p in provs if p['country']=='ID'])
pgu=unary_union([p['geom'] for p in provs if p['country']=='PG'])
border=idu.buffer(0.002).intersection(pgu.boundary).intersection(land.buffer(0.01))
bl=[]
for g in getattr(border,'geoms',[border]):
    if g.geom_type=='LineString' and g.length>0.01:
        bl.append(dflat(qb([proj(lo,la) for lo,la in g.coords],150)))
base['border']=bl
js=json.dumps(base,separators=(',',':'),ensure_ascii=False)
open(OUT+'base.dat','wb').write(gzip.compress(js.encode('utf8'),9,mtime=0))
print('provLines',len(base['provLines']),'regLines',len(base['regLines']),'border',len(bl),'size',len(js))
print([(p['n'],p['km2']) for p in base['provs']])
print([(r['n'],r['km2']) for r in base['regs'] if r['p'].startswith('ID')][:12])
