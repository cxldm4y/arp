import struct, math
P = struct.pack
def ch(t, body, ver=0x1803FFFF): return P("<III", t, len(body), ver) + body
def st(s):
    b = s.encode() + b"\0"; b += b"\0" * (-len(b) % 4); return ch(2, b)

def normals(V, T):
    N = [[0.0, 0.0, 0.0] for _ in V]
    for a, b, c, *_ in T:
        u = [V[b][i] - V[a][i] for i in range(3)]; w = [V[c][i] - V[a][i] for i in range(3)]
        n = (u[1]*w[2]-u[2]*w[1], u[2]*w[0]-u[0]*w[2], u[0]*w[1]-u[1]*w[0])
        for k in (a, b, c):
            for i in range(3): N[k][i] += n[i]
    for n in N:
        l = math.sqrt(sum(x*x for x in n)) or 1.0
        n[:] = [x / l for x in n]
    return N

def mesh_dff(V, T, mats, UV=None, name="mesh", flip=False, double=True):
    """V:[(x,y,z)], T:[(a,b,c,mat)] (CCW снаружи), mats:[{'tex':имя|None,'color':(r,g,b,a)}],
    UV:[(u,v)] на вершину. Вершины не общие между материалами с разными UV - дублируй сам."""
    nv, nt = len(V), len(T)
    assert nv < 65536 and all(0 <= t[3] < len(mats) for t in T)
    UV = UV or [(0.0, 0.0)] * nv
    if flip: T = [(a, c, b, m) for a, b, c, m in T]
    N = normals(V, T)
    if double: T = T + [(a, c, b, m) for a, b, c, m in T]   # двусторонние грани, как у box_dff
    nt = len(T)
    cx, cy, cz = [(min(v[i] for v in V) + max(v[i] for v in V)) / 2 for i in range(3)]
    r = max(math.dist((cx, cy, cz), v) for v in V)
    g = P("<IIII", 0x0001007E, nt, nv, 1) + b"\xff" * (4 * nv)   # как в box_dff: prelit (белый)
    g += b"".join(P("<ff", *uv) for uv in UV)
    g += b"".join(P("<HHHH", b, a, m, c) for a, b, c, m in T)
    g += P("<ffff", cx, cy, cz, r) + P("<II", 1, 1)
    g += b"".join(P("<fff", *v) for v in V) + b"".join(P("<fff", *n) for n in N)
    ml = P("<I", len(mats)) + P("<i", -1) * len(mats)
    mb = b""
    for m in mats:
        col = m.get("color", (255, 255, 255, 255)); tex = m.get("tex")
        s = P("<IBBBBII", 0, *col, 0, 1 if tex else 0) + P("<fff", 1, 0, 1)
        body = ch(1, s)
        if tex: body += ch(6, ch(1, P("<HH", 0x1106, 0)) + st(tex) + st("") + ch(3, b""))
        mb += ch(7, body + ch(3, b""))
    ml = ch(1, ml); ml = ch(8, ml + mb)
    bm = b""; idx = [[] for _ in mats]
    for a, b, c, m in T: idx[m] += [a, b, c]
    used = [(i, x) for i, x in enumerate(idx) if x]
    bm = P("<III", 0, len(used), sum(len(x) for _, x in used))
    for i, x in used: bm += P("<II", len(x), i) + b"".join(P("<I", k) for k in x)
    geo = ch(0xF, ch(1, g) + ml + ch(3, ch(0x50E, bm)))
    gl = ch(0x1A, ch(1, P("<I", 1)) + geo)
    fr = ch(1, P("<I", 1) + P("<9f", 1,0,0, 0,1,0, 0,0,1) + P("<fff", 0,0,0) + P("<iI", -1, 0x00020003))
    fn = ch(0x253F2FE, name.encode()); fl = ch(0xE, fr + ch(3, fn))
    at = ch(0x14, ch(1, P("<IIII", 0, 0, 5, 0)) + ch(3, b""))
    return ch(0x10, ch(1, P("<III", 1, 0, 0)) + fl + gl + at + ch(3, b""))

def mesh_col3(name, mid, V, T, mat=0):
    """COL3 по треугольникам. Координаты в int16/128 -> |x|<256 м от центра модели."""
    assert all(abs(c) < 255 for v in V for c in v), "вершина дальше 255 м от начала"
    lo = [min(v[i] for v in V) for i in range(3)]; hi = [max(v[i] for v in V) for i in range(3)]
    ce = [(a + b) / 2 for a, b in zip(lo, hi)]; r = max(math.dist(ce, v) for v in V)
    vs = b"".join(P("<hhh", *(round(c * 128) for c in v)) for v in V)
    if len(vs) % 4: vs += b"\0\0"
    fs = b"".join(P("<HHHBB", a, b, c, mat, 0) for a, b, c, *_ in T)
    offV = 120 - 4; offF = offV + len(vs)
    h = b"COL3" + P("<I", 0) + name.encode()[:22].ljust(22, b"\0") + P("<H", mid)
    h += P("<10f", *lo, *hi, *ce, r)[:0] + P("<3f3f3ff", *lo, *hi, *ce, r)
    h += P("<HHHBB", 0, 0, len(T), 0, 0) + P("<I", 2)           # flags=2: не пустая (как в box_col3)
    h += P("<6I", 0, 0, 0, offV, offF, 0) + P("<3I", 0, 0, 0)
    assert len(h) == 120
    out = h + vs + fs
    return out[:4] + P("<I", len(out) - 8) + out[8:]

def extrude(poly, h, z0=0.0, tile=8.0):
    """Контур (CCW, простой) -> (V, T, UV). Стены mat 0 (свои вершины, UV по длине), крыша mat 1 (ear clipping)."""
    n = len(poly); V, T, UV = [], [], []
    cr = lambda o, a, b: (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0])
    s = 0.0
    for i in range(n):
        (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % n]; L = math.hypot(x1 - x0, y1 - y0); b = len(V)
        V += [(x0, y0, z0), (x1, y1, z0), (x1, y1, z0 + h), (x0, y0, z0 + h)]
        UV += [(s/tile, -z0/tile), ((s+L)/tile, -z0/tile), ((s+L)/tile, -(z0+h)/tile), (s/tile, -(z0+h)/tile)]
        T += [(b, b+1, b+2, 0), (b, b+2, b+3, 0)]; s += L
    rb = len(V); V += [(x, y, z0 + h) for x, y in poly]; UV += [(x/tile, -y/tile) for x, y in poly]
    idx = list(range(n))
    while len(idx) > 3:
        for k in range(len(idx)):
            i, j, l = idx[k-1], idx[k], idx[(k+1) % len(idx)]
            a, b, c = poly[i], poly[j], poly[l]
            if cr(a, b, c) <= 0: continue
            if any(m not in (i, j, l) and cr(a, b, poly[m]) >= 0 and cr(b, c, poly[m]) >= 0 and cr(c, a, poly[m]) >= 0 for m in idx): continue
            T.append((rb+i, rb+j, rb+l, 1)); idx.pop(k); break
        else: raise ValueError("контур не простой/не CCW")
    T.append((rb+idx[0], rb+idx[1], rb+idx[2], 1))
    return V, T, UV
