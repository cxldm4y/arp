import json, math, os, re, sys, urllib.request, urllib.parse
W = {"motorway": 14, "trunk": 14, "primary": 12, "secondary": 10, "tertiary": 9, "unclassified": 7,
     "residential": 7, "living_street": 5, "service": 4, "motorway_link": 7, "trunk_link": 7, "primary_link": 7, "secondary_link": 6, "tertiary_link": 6}
MIRRORS = ("https://overpass.private.coffee/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
           "https://overpass.openstreetmap.fr/api/interpreter", "https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter")
def fetch(lat0, lon0, path="osm_r.json"):
    d = 0.0018; bb = f"{lat0-d},{lon0-d*1.27},{lat0+d},{lon0+d*1.27}"
    q = f'[out:json][timeout:60];way["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link)$"]({bb});out geom tags;'
    for u in MIRRORS:
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, urllib.parse.urlencode({"data": q}).encode(), {"User-Agent": "ash-gta-mod/1.0 (personal hobby project)"}), timeout=90).read()
            json.loads(r); open(path, "wb").write(r); return True
        except Exception as e: print("сбой", u, e)
    return False
def pick(wanted, fallback_pat, names):
    for w in wanted:
        if w.lower() in names: return names[w.lower()]
    for k, v in sorted(names.items()):
        if re.match(fallback_pat, k): return v
    return wanted[0]
def textures():
    names = {}
    for p in ("assets/texdb/gta3/gta3.txt",):
        if os.path.exists(p):
            for t in re.findall(r"[A-Za-z0-9_]+", open(p, errors="ignore").read()): names[t.lower()] = t
    return names
def clip(a, b, H):
    t0, t1 = 0.0, 1.0; dx, dy = b[0]-a[0], b[1]-a[1]
    for p, q in ((-dx, a[0]+H), (dx, H-a[0]), (-dy, a[1]+H), (dy, H-a[1])):
        if p == 0:
            if q < 0: return None
        else:
            r = q / p
            if p < 0: t0 = max(t0, r)
            else: t1 = min(t1, r)
            if t0 > t1: return None
    return (a[0]+dx*t0, a[1]+dy*t0), (a[0]+dx*t1, a[1]+dy*t1)
def dseg(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]; L = dx*dx + dy*dy
    t = 0 if L == 0 else max(0, min(1, ((p[0]-a[0])*dx + (p[1]-a[1])*dy) / L))
    return math.hypot(p[0]-a[0]-t*dx, p[1]-a[1]-t*dy)
def add(V, T, UV, mats, z, lat0, lon0, H, path="osm_r.json"):
    if not os.path.exists(path) and not fetch(lat0, lon0, path): raise RuntimeError("дороги OSM не скачались")
    nm = textures()
    road_t = os.environ.get("ASH_ROAD") or pick(["roadnew4_256", "hiwayinside_256", "roadblank256"], r"^road.*256$", nm)
    walk_t = os.environ.get("ASH_WALK") or pick(["pavegen256", "sidewalk_256", "pavemiddirty256"], r"^(pave|sidewalk)", nm)
    print("текстуры дорог:", road_t, "| тротуаров:", walk_t)
    mats += [{"tex": road_t}, {"tex": walk_t}]; MR, MW = len(mats)-2, len(mats)-1
    kx, ky = 111320*math.cos(math.radians(lat0)), 110574
    segs = []   # (a, b, hw, way, hasWalk)
    for wi, e in enumerate(json.load(open(path))["elements"]):
        g = e.get("geometry"); t = e.get("tags", {}); hw_ = t.get("highway")
        if not g or hw_ not in W: continue
        w = float(W[hw_])
        try: w = max(w, min(float(t["lanes"]), 8) * 3.3)
        except Exception: pass
        pts = [((q["lon"]-lon0)*kx, (q["lat"]-lat0)*ky) for q in g]
        for a, b in zip(pts, pts[1:]):
            c = clip(a, b, H)
            if c and math.dist(*c) > 0.5: segs.append((c[0], c[1], w/2, wi, w >= 7))
        for p in pts:
            if abs(p[0]) < H and abs(p[1]) < H: segs.append((p, p, w/2, wi, False))   # круг-заплатка на стыке
    zr, zs = z + 0.10, z + 0.25
    def quad(p, uv, m):
        b = len(V); V.extend(p); UV.extend(uv); T.append((b, b+1, b+2, m)); T.append((b, b+2, b+3, m))
    nr = nw = 0
    for a, b, hw, wi, walk in segs:
        zri = zr + min(hw, 8.0) * 0.004
        if a == b:
            c = len(V); V.append((a[0], a[1], zr - 0.01)); UV.append((.12, .12))
            for k in range(8):
                an = k * math.pi / 4; V.append((a[0]+hw*math.cos(an), a[1]+hw*math.sin(an), zr - 0.01)); UV.append((.12, .12))
            for k in range(8): T.append((c, c+1+k, c+1+(k+1) % 8, MR))
            continue
        L = math.dist(a, b); d = ((b[0]-a[0])/L, (b[1]-a[1])/L); n = (-d[1], d[0]); nr += 1
        quad([(a[0]-n[0]*hw, a[1]-n[1]*hw, zri), (b[0]-n[0]*hw, b[1]-n[1]*hw, zri), (b[0]+n[0]*hw, b[1]+n[1]*hw, zri), (a[0]+n[0]*hw, a[1]+n[1]*hw, zri)],
             [(0, 0), (0, L/10), (1, L/10), (1, 0)], MR)
        if not walk: continue
        sw = 2.5; steps = max(1, int(L)); runs = []; cur = None
        for s in range(steps):
            t0 = s / steps; tm = (s + .5) / steps
            pm = (a[0]+(b[0]-a[0])*tm, a[1]+(b[1]-a[1])*tm); free = []
            for side in (1, -1):
                q = (pm[0]+side*n[0]*(hw+sw/2), pm[1]+side*n[1]*(hw+sw/2))
                free.append(not any(o[3] != wi and dseg(q, o[0], o[1]) < o[2]+1.0 for o in segs))
            runs.append(free)
        for si, side in enumerate((1, -1)):
            s = 0
            while s < steps:
                if not runs[s][si]: s += 1; continue
                e2 = s
                while e2 < steps and runs[e2][si]: e2 += 1
                ta, tb = s / steps, e2 / steps; s = e2
                pa = (a[0]+(b[0]-a[0])*ta, a[1]+(b[1]-a[1])*ta); pb = (a[0]+(b[0]-a[0])*tb, a[1]+(b[1]-a[1])*tb); l2 = L * (tb - ta)
                o1, o2 = hw, hw + sw
                P = lambda p, o, zz: (p[0]+side*n[0]*o, p[1]+side*n[1]*o, zz)
                quad([P(pa, o1, zs), P(pb, o1, zs), P(pb, o2, zs), P(pa, o2, zs)], [(0, 0), (0, l2/4), (1, l2/4), (1, 0)], MW)
                quad([P(pa, o1, zr), P(pb, o1, zr), P(pb, o1, zs), P(pa, o1, zs)], [(0, 0), (l2/4, 0), (l2/4, .1), (0, .1)], MW); nw += 1
    print("дорог (сегментов):", nr, "| кусков тротуара:", nw)
