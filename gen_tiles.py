import json, math, os, sys, time, struct, zlib, io, contextlib, urllib.request, urllib.parse
import osm, roads
from mesh_gen import extrude_ash

LAT0, LON0 = osm.LAT0, osm.LON0
AX, AY = [float(v) for v in os.environ.get("ASH_AT", "0,0").split(",")]
CLEAR = float(os.environ.get("ASH_CLEAR", "70"))
KX = 111320 * math.cos(math.radians(LAT0)); KY = 110574.0
WORLD, TILE, BLK, Z0 = 3000.0, 300.0, 2000.0, 11.0
N = int(2 * WORLD / TILE)
OUT = os.environ.get("ASH_OUT", "city"); CACHE = os.environ.get("ASH_CACHE", "osm_cache")
HW = "motorway|trunk|primary|secondary|tertiary|unclassified|residential"

MATS = [
    {"tex": "ws_hotel1", "color": (235, 235, 235, 255)},
    {"tex": "ws_rooftarmac1", "color": (200, 200, 200, 255)},
    {"tex": "Grass_128HV", "color": (210, 220, 210, 255)},
    {"tex": "concretebig3_256", "color": (220, 220, 220, 255)},
    {"tex": "ws_blackmarble", "color": (190, 190, 195, 255)},
    {"tex": "beigehotel_128", "color": (235, 235, 230, 255)},
    {"tex": "ws_oldoffice4", "color": (235, 240, 245, 255)},
    {"tex": "Marble2", "color": (240, 240, 238, 255)},
    {"tex": "ws_blackmarble", "color": (75, 80, 88, 255)},
    {"tex": "ws_asphalt", "color": (165, 168, 175, 255)},
    {"tex": "Pave02_128", "color": (215, 215, 215, 255)},
    {"tex": "white", "color": (235, 235, 235, 255)},
    {"tex": "Grass_128HV", "color": (45, 100, 45, 255)},
    {"tex": "white", "color": (230, 190, 70, 255)},
    {"tex": "white", "color": (220, 50, 50, 255)},
    {"tex": "white", "color": (50, 210, 80, 255)},
]

def loc(q): return ((q["lon"] - LON0) * KX, (q["lat"] - LAT0) * KY)

def fetch_block(i, j, path):
    x0, y0 = -WORLD + i * BLK, -WORLD + j * BLK
    bb = f"{LAT0+y0/KY:.6f},{LON0+x0/KX:.6f},{LAT0+(y0+BLK)/KY:.6f},{LON0+(x0+BLK)/KX:.6f}"
    q = f'[out:json][timeout:180];(way["building"]({bb});way["highway"~"^({HW})$"]({bb}););out geom tags;'
    for _ in range(3):
        for u in roads.MIRRORS:
            try:
                r = urllib.request.urlopen(urllib.request.Request(u, urllib.parse.urlencode({"data": q}).encode(), {"User-Agent": "ash-gta-mod/1.0 (personal hobby project)"}), timeout=200).read()
                json.loads(r); open(path, "wb").write(r); return True
            except Exception as e: print("сбой", u.split("/")[2], str(e)[:50])
        time.sleep(10)
    return False

def pack_tile(V, UV, T):
    b = struct.pack("<4sII", b"ATL1", len(V), len(T))
    b += struct.pack(f"<{3*len(V)}f", *[c for v in V for c in v]) + struct.pack(f"<{2*len(UV)}f", *[c for u in UV for c in u])
    return zlib.compress(b + struct.pack(f"<{4*len(T)}H", *[c for t in T for c in t]), 6)

def add_hills(V, T, UV, ix):
    h = TILE / 2
    pts = [(-h, -120, 0), (-50, -130, 95 + (ix%3)*25), (50, -135, 130 + ((ix+1)%3)*30), (h, -120, 0),
           (-h, -40, 0), (-50, -50, 150 + ((ix+2)%3)*35), (50, -55, 180 + (ix%2)*35), (h, -40, 0)]
    b = len(V)
    for x, y, z in pts: V.append((x, y, Z0 + z)); UV.append((x/40, y/40))
    for k in range(3):
        T.append((b+k, b+k+1, b+k+5, 3)); T.append((b+k, b+k+5, b+k+4, 3))

def build_tile(cx, cy, ix, iy, Bs, rways):
    mats = [dict(m) for m in MATS]; V, T, UV = [], [], []
    if rways:
        tmp = os.path.join(OUT, "_r.json"); json.dump({"elements": rways}, open(tmp, "w"))
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                roads.add(V, T, UV, mats, Z0, LAT0 + cy / KY, LON0 + cx / KX, TILE / 2, path=tmp)
        except Exception as e: print("дороги не добавлены:", e); V, T, UV = [], [], []
    h = TILE / 2
    g = len(V); V += [(-h, -h, Z0), (h, -h, Z0), (h, h, Z0), (-h, h, Z0)]; UV += [(-h/12, -h/12), (h/12, -h/12), (h/12, h/12), (-h/12, h/12)]
    T += [(g, g+1, g+2, 2), (g, g+2, g+3, 2)]
    if iy == 0: add_hills(V, T, UV, ix)
    nb = skipped = 0
    for p, bh in Bs:
        if len(V) + 15 * len(p) > 54000 or len(T) + 20 * len(p) > 58000: skipped += 1; continue
        try: v, t, uv = extrude_ash(p, bh, Z0)
        except ValueError: skipped += 1; continue
        if not any(m == 1 for _, _, _, m in t): skipped += 1; continue
        o = len(V); V += v; UV += uv; T += [(a+o, b+o, c+o, m) for a, b, c, m in t]; nb += 1
    return V, T, UV, mats, nb, skipped

def main():
    os.makedirs(OUT, exist_ok=True); os.makedirs(CACHE, exist_ok=True)
    c = int(WORLD // TILE); R = os.environ.get("ASH_R")
    tiles = [(i, j) for i in range(N) for j in range(N)] if R is None else [(i, j) for i in range(c - int(R), c + int(R) + 1) for j in range(c - int(R), c + int(R) + 1)]
    xs = [-WORLD + TILE * i for i, _ in tiles]; ys = [-WORLD + TILE * j for _, j in tiles]
    bi = range(int((min(xs) + WORLD) // BLK), int((max(xs) + TILE - 1e-6 + WORLD) // BLK) + 1)
    bj = range(int((min(ys) + WORLD) // BLK), int((max(ys) + TILE - 1e-6 + WORLD) // BLK) + 1)
    ways = {}
    for i in bi:
        for j in bj:
            pth = os.path.join(CACHE, f"b_{LAT0:.5f}_{LON0:.5f}_{i}_{j}.json")
            if not os.path.exists(pth):
                print("качаю блок", i, j)
                if not fetch_block(i, j, pth): sys.exit("OSM не скачался")
            for e in json.load(open(pth)).get("elements", []):
                if e.get("type") == "way" and e.get("geometry"): ways[e["id"]] = e
    bld = {}; rd = {}; far = 0
    for e in ways.values():
        g = e["geometry"]; t = e.get("tags", {})
        if "building" in t:
            if len(g) < 4 or g[0] != g[-1]: continue
            p = [loc(q) for q in g[:-1]]
            if abs(osm.area(p)) < 15: continue
            p = osm.clean(p)
            if p is None: continue
            mx, my = sum(q[0] for q in p)/len(p), sum(q[1] for q in p)/len(p)
            ix, iy = int((mx + WORLD)//TILE), int((my + WORLD)//TILE)
            if not (0 <= ix < N and 0 <= iy < N): continue
            cx, cy = -WORLD + TILE*(ix+.5), -WORLD + TILE*(iy+.5)
            q = [(x - cx, y - cy) for x, y in p]
            if any(abs(x) > 240 or abs(y) > 240 for x, y in q): far += 1; continue
            bld.setdefault((ix, iy), []).append((q, min(osm.height(t), 120.0)))
        elif t.get("highway") in roads.W:
            pts = [loc(q) for q in g]
            for ix in range(max(0, int((min(x for x,_ in pts)-10+WORLD)//TILE)), min(N-1, int((max(x for x,_ in pts)+10+WORLD)//TILE))+1):
                for iy in range(max(0, int((min(y for _,y in pts)-10+WORLD)//TILE)), min(N-1, int((max(y for _,y in pts)+10+WORLD)//TILE))+1):
                    rd.setdefault((ix, iy), []).append(e)
    best = None
    for e in ways.values():
        if e.get("tags", {}).get("highway") not in ("primary", "secondary", "tertiary", "residential", "unclassified"): continue
        for q in e["geometry"]:
            x, y = loc(q); d = math.hypot(x, y)
            if d > 500 or (best and d >= best[0]): continue
            ix, iy = int((x+WORLD)//TILE), int((y+WORLD)//TILE); cx, cy = -WORLD+TILE*(ix+.5), -WORLD+TILE*(iy+.5)
            if any(osm._inside((x-cx, y-cy), p) for p, _ in bld.get((ix, iy), [])): continue
            best = (d, x, y)
    sx, sy = (best[1], best[2]) if best else (0.0, 0.0)
    start = {"x": round(sx + AX, 2), "y": round(sy + AY, 2), "z": Z0 + 1.5}
    man = {"lat0": LAT0, "lon0": LON0, "tile": TILE, "z": Z0, "start": start, "tiles": [], "mats": MATS}; tv = tb = 0
    for ix, iy in tiles:
        cx, cy = -WORLD + TILE*(ix+.5), -WORLD + TILE*(iy+.5)
        if abs(cx + AX) + TILE/2 > WORLD or abs(cy + AY) + TILE/2 > WORLD: continue
        Bs = [(p, h) for p, h in bld.get((ix, iy), []) if math.hypot(cx + sum(q[0] for q in p)/len(p) - sx, cy + sum(q[1] for q in p)/len(p) - sy) >= CLEAR]
        V, T, UV, mats, nb, sk = build_tile(cx, cy, ix, iy, Bs, rd.get((ix, iy), []))
        if not T: continue
        V = [(x, y, z - Z0) for x, y, z in V]; fn = f"t_{ix}_{iy}.atl"
        open(os.path.join(OUT, fn), "wb").write(pack_tile(V, UV, T))
        tv += len(V); tb += nb
        man["tiles"].append({"ix": ix, "iy": iy, "cx": cx + AX, "cy": cy + AY, "f": fn, "nb": nb, "nv": len(V)})
    json.dump(man, open(os.path.join(OUT, "manifest.json"), "w"))
    try: os.remove(os.path.join(OUT, "_r.json"))
    except OSError: pass
    print(f"плиток: {len(man['tiles'])} | зданий: {tb} | вершин: {tv} | старт: {start['x']}, {start['y']}")
main()
