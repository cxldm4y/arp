import json, math, os
W = {"motorway": 15, "trunk": 14, "primary": 13, "secondary": 10, "tertiary": 8.5, "unclassified": 7, "residential": 6.5}
MIRRORS = ("https://overpass.private.coffee/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
           "https://overpass.openstreetmap.fr/api/interpreter", "https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter")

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
    kx, ky = 111320 * math.cos(math.radians(lat0)), 110574.0
    segs = []; nodes_hw = {}
    for wi, e in enumerate(json.load(open(path))["elements"]):
        g = e.get("geometry"); t = e.get("tags", {}); hw_ = t.get("highway")
        if not g or hw_ not in W: continue
        w = float(W[hw_])
        try: w = max(w, min(float(t["lanes"]), 6) * 3.2)
        except Exception: pass
        pts = [((q["lon"]-lon0)*kx, (q["lat"]-lat0)*ky) for q in g]
        for a, b in zip(pts, pts[1:]):
            c = clip(a, b, H - 0.1)
            if c and math.dist(*c) > 0.5:
                segs.append((c[0], c[1], w/2, wi, hw_))
        if hw_ in ("trunk", "primary", "secondary", "tertiary"):
            for p in pts:
                if abs(p[0]) < H - 6 and abs(p[1]) < H - 6:
                    k = (round(p[0], 1), round(p[1], 1))
                    nodes_hw.setdefault(k, [p, w/2, set()])[2].add(wi)
                    nodes_hw[k][1] = max(nodes_hw[k][1], w/2)

    def quad(p, uv, m):
        b = len(V); V.extend(p); UV.extend(uv); T.append((b, b+1, b+2, m)); T.append((b, b+2, b+3, m))
    def box(cx, cy, z0, z1, rx, ry, m):
        b = len(V)
        V += [(cx-rx,cy-ry,z0),(cx+rx,cy-ry,z0),(cx+rx,cy+ry,z0),(cx-rx,cy+ry,z0),
              (cx-rx,cy-ry,z1),(cx+rx,cy-ry,z1),(cx+rx,cy+ry,z1),(cx-rx,cy+ry,z1)]
        UV += [(0,0)] * 8
        for a, c, d, e in ((0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7),(4,5,6,7)):
            T.append((b+a, b+c, b+d, m)); T.append((b+a, b+d, b+e, m))
    def tree(x, y, z0, h=4.5, r=1.1):
        box(x, y, z0, z0 + 0.8, 0.18, 0.18, 4)
        c = len(V); V.append((x, y, z0 + h)); UV.append((0.5, 0))
        for k in range(6):
            an = k * math.pi / 3
            V.append((x + r*math.cos(an), y + r*math.sin(an), z0 + 0.7)); UV.append((k/6, 1))
        for k in range(6): T.append((c, c+1+k, c+1+(k+1)%6, 12))
    def lamp(x, y, z0, nx, ny):
        box(x, y, z0, z0 + 5.8, 0.11, 0.11, 11)
        box(x, y, z0 + 1.4, z0 + 1.65, 0.16, 0.16, 13)
        box(x + nx*0.6, y + ny*0.6, z0 + 5.65, z0 + 5.85, 0.45, 0.12, 11)
        box(x + nx*1.0, y + ny*1.0, z0 + 5.50, z0 + 5.65, 0.16, 0.16, 13)

    MR, MW, MG, MC, MF, ML = 9, 10, 2, 3, 8, 11
    zs = z + 0.22
    for a, b, hw, wi, hwt in segs:
        L = math.dist(a, b); d = ((b[0]-a[0])/L, (b[1]-a[1])/L); n = (-d[1], d[0])
        zri = z + 0.08 + min(hw, 8.0) * 0.003
        qpts = [(a[0]-n[0]*hw, a[1]-n[1]*hw), (b[0]-n[0]*hw, b[1]-n[1]*hw),
                (b[0]+n[0]*hw, b[1]+n[1]*hw), (a[0]+n[0]*hw, a[1]+n[1]*hw)]
        quad([(max(-H+.02, min(H-.02, x)), max(-H+.02, min(H-.02, y)), zri) for x, y in qpts],
             [(0, 0), (0, L/8), (1, L/8), (1, 0)], MR)

        # прерывистая белая разметка на проспектах и улицах
        if hwt in ("motorway", "trunk", "primary", "secondary", "tertiary"):
            offsets = (-hw*0.45, hw*0.45) if hw >= 6.0 else (0.0,)
            for off in offsets:
                s = 2.0
                while s + 3.0 < L - 2.0:
                    p0 = (a[0]+d[0]*s+n[0]*off, a[1]+d[1]*s+n[1]*off)
                    p1 = (a[0]+d[0]*(s+3.0)+n[0]*off, a[1]+d[1]*(s+3.0)+n[1]*off)
                    if not any(o[3] != wi and dseg(p0, o[0], o[1]) < o[2]+0.5 for o in segs):
                        quad([(p0[0]-n[0]*0.09, p0[1]-n[1]*0.09, zri+0.015), (p1[0]-n[0]*0.09, p1[1]-n[1]*0.09, zri+0.015),
                              (p1[0]+n[0]*0.09, p1[1]+n[1]*0.09, zri+0.015), (p0[0]+n[0]*0.09, p0[1]+n[1]*0.09, zri+0.015)],
                             [(0,0)]*4, ML)
                    s += 7.0

        # зелёный разделитель, бордюр и ограждение по центру широких проспектов
        if hw >= 6.0 and L > 12.0:
            mw = 0.65; s = 3.0
            while s + 8.0 <= L:
                e2 = min(L - 3.0, s + 10.0)
                pm = (a[0]+d[0]*(s+e2)/2, a[1]+d[1]*(s+e2)/2)
                if not any(o[3] != wi and dseg(pm, o[0], o[1]) < o[2]+2.5 for o in segs):
                    pa = (a[0]+d[0]*s, a[1]+d[1]*s); pb = (a[0]+d[0]*e2, a[1]+d[1]*e2)
                    c1 = clip((pa[0]-n[0]*mw, pa[1]-n[1]*mw), (pb[0]-n[0]*mw, pb[1]-n[1]*mw), H-0.05)
                    c2 = clip((pa[0]+n[0]*mw, pa[1]+n[1]*mw), (pb[0]+n[0]*mw, pb[1]+n[1]*mw), H-0.05)
                    if c1 and c2:
                        quad([(*c1[0], zs), (*c1[1], zs), (*c2[1], zs), (*c2[0], zs)], [(0,0),(0,1),(1,1),(1,0)], MG)
                        quad([(*c1[0], zri), (*c1[1], zri), (*c1[1], zs), (*c1[0], zs)], [(0,0)]*4, MC)
                        quad([(*c2[1], zri), (*c2[0], zri), (*c2[0], zs), (*c2[1], zs)], [(0,0)]*4, MC)
                        quad([(pa[0]-n[0]*0.06, pa[1]-n[1]*0.06, zs+0.55), (pb[0]-n[0]*0.06, pb[1]-n[1]*0.06, zs+0.55),
                              (pb[0]+n[0]*0.06, pb[1]+n[1]*0.06, zs+0.55), (pa[0]+n[0]*0.06, pa[1]+n[1]*0.06, zs+0.55)], [(0,0)]*4, MF)
                        lamp(pm[0], pm[1], zs, 0.0, 0.0)
                s += 10.0

        # тротуары, бордюры, туи и фонари вдоль проспектов
        if hw < 3.8: continue
        sw = 2.4
        for side in (1, -1):
            o1, o2 = hw, hw + sw
            e1 = clip((a[0]+side*n[0]*o1, a[1]+side*n[1]*o1), (b[0]+side*n[0]*o1, b[1]+side*n[1]*o1), H-0.03)
            e2 = clip((a[0]+side*n[0]*o2, a[1]+side*n[1]*o2), (b[0]+side*n[0]*o2, b[1]+side*n[1]*o2), H-0.03)
            if not (e1 and e2): continue
            pm = ((e1[0][0]+e1[1][0])/2, (e1[0][1]+e1[1][1])/2)
            if any(o[3] != wi and dseg(pm, o[0], o[1]) < o[2]+1.8 for o in segs): continue
            quad([(*e1[0], zs), (*e1[1], zs), (*e2[1], zs), (*e2[0], zs)], [(0,0),(0,L/4),(1,L/4),(1,0)], MW)
            quad([(*e1[0], zri), (*e1[1], zri), (*e1[1], zs), (*e1[0], zs)], [(0,0),(L/4,0),(L/4,0.1),(0,0.1)], MC)
            if hwt in ("trunk", "primary", "secondary") and L > 14.0:
                s = 5.0
                while s < L - 5.0:
                    pt = (a[0]+d[0]*s + side*n[0]*(o2-0.5), a[1]+d[1]*s + side*n[1]*(o2-0.5))
                    if abs(pt[0]) < H-2 and abs(pt[1]) < H-2 and not any(o[3] != wi and dseg(pt, o[0], o[1]) < o[2]+2.5 for o in segs):
                        if int(s) % 24 < 12: tree(pt[0], pt[1], zs)
                        else: lamp(pt[0], pt[1], zs, -side*n[0], -side*n[1])
                    s += 12.0

    # светофоры на крупных перекрёстках
    for k, (p, hw, wset) in nodes_hw.items():
        if len(wset) < 2: continue
        sx, sy = p[0] + hw + 0.5, p[1] + hw + 0.5
        if abs(sx) < H - 2 and abs(sy) < H - 2:
            box(sx, sy, zs, zs + 4.8, 0.12, 0.12, MF)
            box(sx, sy, zs + 4.0, zs + 4.9, 0.20, 0.20, MF)
            box(sx - 0.22, sy, zs + 4.65, zs + 4.82, 0.04, 0.10, 14)
            box(sx - 0.22, sy, zs + 4.38, zs + 4.55, 0.04, 0.10, 13)
            box(sx - 0.22, sy, zs + 4.10, zs + 4.28, 0.04, 0.10, 15)
