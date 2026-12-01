import json, math, os, sys, urllib.request, urllib.parse
from mesh_gen import mesh_dff, mesh_col3, extrude
def _cr(o,a,b): return (a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0])
def _area(p): return sum(p[i][0]*p[(i+1)%len(p)][1]-p[(i+1)%len(p)][0]*p[i][1] for i in range(len(p)))/2
def clean(p):
    """Убрать дубли и коллинеарные точки; None, если контур самопересекается или вырожден."""
    q=[]
    for pt in p:
        if not q or math.hypot(pt[0]-q[-1][0],pt[1]-q[-1][1])>0.1: q.append(pt)
    if len(q)>1 and math.hypot(q[0][0]-q[-1][0],q[0][1]-q[-1][1])<=0.1: q.pop()
    ch=True
    while ch and len(q)>=3:
        ch=False
        for i in range(len(q)):
            a,b,c=q[i-1],q[i],q[(i+1)%len(q)]
            if abs(_cr(a,b,c))<0.05*max(1.0,math.hypot(c[0]-a[0],c[1]-a[1])): q.pop(i); ch=True; break
    if len(q)<3 or abs(_area(q))<15: return None
    n=len(q)
    for i in range(n):
        a,b=q[i],q[(i+1)%n]
        for j in range(i+1,n):
            if j==i or (j+1)%n==i or j==(i+1)%n: continue
            c,d=q[j],q[(j+1)%n]
            if (_cr(a,b,c)*_cr(a,b,d)<0) and (_cr(c,d,a)*_cr(c,d,b)<0): return None
    if _area(q)<0: q.reverse()
    return q
def _inside(pt,p):
    x,y=pt; r=False
    for i in range(len(p)):
        (x0,y0),(x1,y1)=p[i],p[(i+1)%len(p)]
        if (y0>y)!=(y1>y) and x<(x1-x0)*(y-y0)/(y1-y0)+x0: r=not r
    return r
def roof_ok(p,V,T):
    """Крыша (mat 1) должна точно покрывать контур: площадь сходится и каждая грань внутри."""
    a=0.0
    for i,j,k,m in T:
        if m!=1: continue
        A,B,C=V[i],V[j],V[k]
        a+=abs(_cr(A,B,C))/2
        ce=((A[0]+B[0]+C[0])/3,(A[1]+B[1]+C[1])/3)
        if not _inside(ce,p): return False
    return abs(a-abs(_area(p)))<=0.01*abs(_area(p))+0.5

LAT0, LON0, HALF = float(os.environ.get("ASH_LAT0", "37.93750")), float(os.environ.get("ASH_LON0", "58.39709")), 150.0
def xy(lat, lon): return ((lon-LON0)*111320*math.cos(math.radians(LAT0)), (lat-LAT0)*110574)
def fetch(path="osm_q.json"):
    d = 0.00145  # ~160 м по широте
    bb = f"{LAT0-d},{LON0-d*1.27},{LAT0+d},{LON0+d*1.27}"
    q = f'[out:json][timeout:60];way["building"]({bb});out geom tags;'
    for u in ("https://overpass.private.coffee/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass.openstreetmap.fr/api/interpreter", "https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"):
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, urllib.parse.urlencode({"data": q}).encode(), {"User-Agent": "ash-gta-mod/1.0 (personal hobby project)", "Accept": "*/*"}), timeout=90).read()
            open(path, "wb").write(r); return
        except Exception as e: print("сбой", u, e)
    sys.exit("OSM не скачался")
def area(p): return sum(p[i][0]*p[(i+1)%len(p)][1]-p[(i+1)%len(p)][0]*p[i][1] for i in range(len(p)))/2
def height(t):
    if "height" in t:
        try: return float(t["height"].split()[0])
        except: pass
    if "building:levels" in t:
        try: return float(t["building:levels"])*3.3+1
        except: pass
    return {"apartments":24,"residential":12,"house":5,"commercial":18,"retail":10,"industrial":8,"garage":3,"garages":3}.get(t.get("building"), 12)
def load(path="osm_q.json"):
    B = []
    for e in json.load(open(path))["elements"]:
        g = e.get("geometry")
        if e.get("type") != "way" or not g or len(g) < 4: continue
        p = [xy(a["lat"], a["lon"]) for a in g[:-1]] if (g[0]==g[-1]) else None
        if not p or abs(area(p)) < 15: continue
        p = clean(p)
        if p is None: continue
        if any(abs(x) > HALF or abs(y) > HALF for x, y in p): continue
        B.append((p, min(height(e.get("tags", {})), 120.0)))
    return B
def build(B, tex="bigbrick", roof="concretenewb256"):
    V, T, UV = [], [], []; skipped = 0
    for p, h in B:
        try: v, t, uv = extrude(p, h, 11.0)
        except ValueError: skipped += 1; continue
        if not roof_ok(p, v, t): skipped += 1; continue
        o = len(V); V += v; UV += uv; T += [(a+o, b+o, c+o, m) for a, b, c, m in t]
    if skipped: print("пропущено зданий с плохим контуром:", skipped)
    mats = [{"tex": tex}, {"tex": roof}]
    try:
        import roads; roads.add(V, T, UV, mats, 11.0, LAT0, LON0, HALF)
    except Exception as e: print("дороги не добавлены:", e)
    return V, T, UV, mats
if __name__ == "__main__":
    if not os.path.exists("osm_q.json"): fetch()
    B = load(); V, T, UV, mats = build(B)
    print("зданий:", len(B), "вершин:", len(V), "граней:", len(T))
    open("tile.dff", "wb").write(mesh_dff(V, T, mats, UV, "ash_tile"))
    open("tile.col", "wb").write(mesh_col3("ash_tile", 0, V, T))
    print("tile.dff, tile.col записаны")
