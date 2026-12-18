"""The inflated 3D view: a cloth simulation of what the flat pieces make when sewn.

Copied from ../fabric-pattern/sim_polyp.py (the one behind the original pictures), reading its sizes from five_finger.py
and writing mesh.json for the app's turnable view. One finger is simulated and copied round. It takes about a minute.
It ignores gravity, fabric thickness, seam bulk, the air inlet, the string guides and fingers pressing on each other.

Run:  python3 five_inflate.py --out some-folder   (settings come from FIVEFINGER="NAME=value,...")
"""
import argparse
import json
import math
import os
import numpy as np
import matplotlib.tri as mtri
from shapely.geometry import Polygon
from shapely import contains_xy

import five_finger as P

BASE_STEP = 0.13          # mesh spacing in inches at full size
H_STEP = BASE_STEP


def _resample(path, step):
    seg = np.linalg.norm(np.diff(path, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    n = max(2, int(math.ceil(s[-1] / step)) + 1)
    t = np.linspace(0, s[-1], n)
    return np.column_stack([np.interp(t, s, path[:, 0]), np.interp(t, s, path[:, 1])])


def flat_piece():
    """Mesh of one version B piece, in unbent coordinates (u, v), with its seam edges.
    Seam edges, all running in a fixed direction so mirrored pieces line up:
      centre: wrist, up the outside, over the tip, down the inside, to the centre point
      v_top:  centre point to crotch;  v_cuff: crotch down to the wrist;  hem: wrist edge"""
    H, W, T = P.CUFF_HEIGHT, P.W0, P.TRI_DEPTH
    th = P.thumb_outline(200)
    centre = _resample(np.vstack([[(-W / 2, -H)], th, [(W / 2, -T)]]), H_STEP)
    v_top = _resample(np.array([(W / 2, -T), (0, 0)]), H_STEP)
    v_cuff = _resample(np.array([(0, 0), (0, -H)]), H_STEP)
    hem = _resample(np.array([(0, -H), (-W / 2, -H)]), H_STEP)
    boundary = np.vstack([centre[:-1], v_top[:-1], v_cuff[:-1], hem[:-1]])
    nc, nt, nk = len(centre) - 1, len(v_top) - 1, len(v_cuff) - 1
    nb = len(boundary)
    idx = np.arange(nb + 1) % nb
    edges = dict(centre=idx[:nc + 1], v_top=idx[nc:nc + nt + 1],
                 v_cuff=idx[nc + nt:nc + nt + nk + 1], hem=idx[nc + nt + nk:])
    poly = Polygon(boundary)
    # interior points on a triangular grid, kept away from the edge
    xs = np.arange(-W, W + 1, H_STEP)
    ys = np.arange(-H - 0.5, P.THUMB_LENGTH + 0.5, H_STEP * math.sqrt(3) / 2)
    gx, gy = np.meshgrid(xs, ys)
    gx = gx + (np.arange(len(ys))[:, None] % 2) * H_STEP / 2
    g = np.column_stack([gx.ravel(), gy.ravel()])
    g = g[contains_xy(poly, g[:, 0], g[:, 1])]
    g = g[np.array([poly.exterior.distance(_pt(p)) for p in g]) > 0.55 * H_STEP]
    pts = np.vstack([boundary, g])
    tri = mtri.Triangulation(pts[:, 0], pts[:, 1]).triangles
    cen = pts[tri].mean(axis=1)
    keep = contains_xy(poly, cen[:, 0], cen[:, 1])
    tri = tri[keep]
    # make every triangle counter-clockwise in the flat
    a, b, c = pts[tri[:, 0]], pts[tri[:, 1]], pts[tri[:, 2]]
    cw = ((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]) < 0
    tri[cw] = tri[cw][:, [0, 2, 1]]
    return pts, tri, edges


def _pt(p):
    from shapely.geometry import Point
    return Point(p)


def _embed(uv, k, side):
    """Rough first guess at where each point of a piece sits in 3D."""
    n = P.THUMBS
    R = P.CIRC / (2 * math.pi)
    r0 = P.W0 / math.pi
    a = 2 * math.pi * (k + 0.5) / n
    e = np.array([math.cos(a), math.sin(a), 0.0])
    t = np.array([-math.sin(a), math.cos(a), 0.0])
    u, v = uv[:, 0], uv[:, 1]
    out = np.zeros((len(uv), 3))
    # cuff strip
    m = (v < 0) & (u <= 0)
    ang = a + side * (u[m] + P.W0 / 2) / (P.W0 / 2) * math.pi / n
    out[m] = np.column_stack([R * np.cos(ang), R * np.sin(ang), v[m]])
    # triangle on the top: affine map of crotch, inner base, centre point
    m = (v < 0) & (u > 0)
    crotch = R * np.array([math.cos(a + side * math.pi / n), math.sin(a + side * math.pi / n), 0])
    inner = (R - 2 * r0) * e
    A = np.array([[0, 0, 1], [P.W0 / 2, 0, 1], [P.W0 / 2, -P.TRI_DEPTH, 1]], float)
    B = np.vstack([crotch, inner, np.zeros(3)])
    M = np.linalg.solve(A, B)
    out[m] = np.column_stack([u[m], v[m], np.ones(m.sum())]) @ M
    # finger: half a tube around its axis
    m = v >= 0
    vv = v[m]
    hw = P.finger_half_width(vv)
    hw = np.maximum(hw, 1e-3)
    psi = np.pi * np.clip((u[m] + hw) / (2 * hw), 0, 1)
    rr = 2 * hw / math.pi
    # start the finger already curved the way the pattern intends, so the solver
    # settles near the intended shape instead of getting stuck straight
    grid = np.linspace(0, P.FINGER_LENGTH, 400)
    phi = P._bend_angle(grid)
    ds = grid[1] - grid[0]
    ce = np.concatenate([[0], np.cumsum(np.sin(phi[:-1]) * ds)])
    cz = np.concatenate([[0], np.cumsum(np.cos(phi[:-1]) * ds)])
    sv = np.minimum(vv, 0.9 * P.FINGER_LENGTH)
    ph = np.interp(sv, grid, phi)
    zh = np.array([0, 0, 1.0])
    c = (R - r0 + np.interp(sv, grid, ce))[:, None] * e + np.interp(sv, grid, cz)[:, None] * zh
    nrm = np.cos(ph)[:, None] * e - np.sin(ph)[:, None] * zh
    out[m] = c + rr[:, None] * (np.cos(psi)[:, None] * nrm + side * np.outer(np.sin(psi), t))
    return out


def build(single=False):
    """single=True: only one finger (its two halves). Its side edges are held on the planes
    where the neighbouring fingers would join it, so it behaves as if the rest were there."""
    uv, tri, edges = flat_piece()
    rest2d = P.bend(uv)                       # true flat shape (finger curved)
    n = P.THUMBS
    npts = len(uv)
    X, F, seam_pairs, flat_edges, bend_pairs = [], [], [], [], []
    hem_idx = []
    # flat edge lengths and "flatness" pairs, per piece (no stiffness across seams)
    e_all = np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    e_sorted = np.sort(e_all, axis=1)
    uniq, inv, cnt = np.unique(e_sorted, axis=0, return_inverse=True, return_counts=True)
    opp = np.concatenate([tri[:, 2], tri[:, 0], tri[:, 1]])
    order = np.argsort(inv)
    inv_s, opp_s = inv[order], opp[order]
    first = np.searchsorted(inv_s, np.arange(len(uniq)))
    inner_e = np.nonzero(cnt == 2)[0]
    bp = np.column_stack([opp_s[first[inner_e]], opp_s[first[inner_e] + 1]])
    ks = [0] if single else range(n)
    for k in ks:
        for side in (-1, 1):
            off = len(X) * npts
            X.append(_embed(uv * [1, 1], k, side))
            f = tri + off
            if side == 1:                      # mirrored piece: flip winding
                f = f[:, [0, 2, 1]]
            F.append(f)
            flat_edges.append(uniq + off)
            bend_pairs.append(bp + off)
            hem_idx.append(edges["hem"] + off)
    X = np.vstack(X)
    F = np.vstack(F)
    E = np.vstack(flat_edges)
    BP = np.vstack(bend_pairs)
    L = np.linalg.norm(rest2d[E[:, 0] % npts] - rest2d[E[:, 1] % npts], axis=1)
    LB = np.linalg.norm(rest2d[BP[:, 0] % npts] - rest2d[BP[:, 1] % npts], axis=1)
    # stitch seams: piece index = 2k + (side == 1)
    parent = np.arange(len(X))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def join(a, b):
        for i, j in zip(a, b):
            ri, rj = find(i), find(j)
            if ri != rj:
                parent[rj] = ri

    seam_vertices = []
    for k in ks:
        Lp, Rp = 2 * k * npts, (2 * k + 1) * npts
        Ln = (2 * ((k + 1) % n)) * npts
        join(edges["centre"] + Lp, edges["centre"] + Rp)       # down the middle of a finger
        if not single:
            join(edges["v_top"] + Rp, edges["v_top"] + Ln)     # to the next finger
            join(edges["v_cuff"] + Rp, edges["v_cuff"] + Ln)
        for o in (Lp, Rp):
            seam_vertices += list(edges["centre"] + o) + list(edges["v_top"] + o) + list(edges["v_cuff"] + o)
    roots = np.array([find(i) for i in range(len(X))])
    uniq_roots, newid = np.unique(roots, return_inverse=True)
    Xm = np.zeros((len(uniq_roots), 3))
    np.add.at(Xm, newid, X)
    Xm /= np.bincount(newid)[:, None]
    F = newid[F]
    E = newid[E]
    BP = newid[BP]
    seam = np.zeros(len(Xm), bool)
    seam[newid[np.array(seam_vertices)]] = True
    hem = np.unique(newid[np.concatenate(hem_idx)])
    # drop duplicate edges created by stitching (keep one)
    Es = np.sort(E, axis=1)
    _, ui = np.unique(Es, axis=0, return_index=True)
    E, L = E[ui], L[ui]
    # outward orientation
    vol = np.einsum("ij,ij->i", Xm[F[:, 0]], np.cross(Xm[F[:, 1]], Xm[F[:, 2]])).sum()
    if vol < 0:
        F = F[:, [0, 2, 1]]
    # the string seam: down the inside of the finger, from the tip to the centre point
    seam_edges = set()
    for k in ks:
        for o in (2 * k * npts, (2 * k + 1) * npts):
            for name in ("centre", "v_top", "v_cuff"):
                run = newid[edges[name] + o].tolist()
                seam_edges.update((min(a, b), max(a, b)) for a, b in zip(run, run[1:]))
    ce = edges["centre"]
    k_tip = int(np.argmax(uv[ce][:, 1]))
    string_path = newid[ce[k_tip:]]
    string_s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(rest2d[ce[k_tip:]], axis=0), axis=1))])
    tip_local = np.argmin(np.linalg.norm(uv - [0, P.THUMB_LENGTH], axis=1))
    tips = newid[[2 * k * npts + tip_local for k in ks]]
    centre = newid[np.argmin(np.linalg.norm(uv - [P.W0 / 2, -P.TRI_DEPTH], axis=1))]
    planes = []
    if single:
        a = math.pi / n                      # finger 0 is centred at angle pi/n
        for side, off in ((-1, 0), (1, npts)):
            b = a + side * math.pi / n       # where the neighbour would be sewn on
            idx = np.unique(newid[np.concatenate([edges["v_top"], edges["v_cuff"]]) + off])
            planes.append((idx, np.array([-math.sin(b), math.cos(b), 0.0])))
    return dict(X=Xm, F=F, E=E, L=L, BP=BP, LB=LB, seam=seam, hem=hem, tips=tips, centre=centre,
                seam_edges=seam_edges, planes=planes, single=single, string_path=string_path, string_s=string_s, cuff=Xm[:, 2] < -0.05)


def _scatter(n, idx, vals):
    out = np.zeros((n, 3))
    for d in range(3):
        out[:, d] = np.bincount(idx, weights=vals[:, d], minlength=n)
    return out


def string_energy(X, string):
    """Energy and gradient of one taut string: it is anchored at the fingertip, runs along the
    seam to the centre point, then straight to the hitch. It can't get longer than its length
    (a stiff spring pulls back if it would), but it goes slack freely."""
    p, c, H = string["path"], string["centre"], string["hitch"]
    d = X[p[1:]] - X[p[:-1]]
    l = np.linalg.norm(d, axis=1) + 1e-12
    hv = X[c] - H
    lh = np.linalg.norm(hv) + 1e-12
    viol = l.sum() + lh - string["length"]
    g = np.zeros_like(X)
    if viol <= 0:
        return 0.0, g
    coef = 2 * string["k"] * viol
    np.add.at(g, p[1:], coef * d / l[:, None])
    np.add.at(g, p[:-1], -coef * d / l[:, None])
    g[c] += coef * hv / lh
    return string["k"] * viol ** 2, g


def relax(m, iters=4000, pressure=1.0, stiff=60.0, log=False, tie=None, x0=None, hollow=False, string=None, soft=1.0):
    """Find the resting shape: minimise (stretch energy + tube contact - pressure x volume).
    tie: if set, the centre of the top is tied down to this height (a cord to the tube end).
    x0: start from this shape instead of the pattern's first guess.
    hollow: the tube is open (a thin wall, no cap): the top can be pulled down into it.
    string: dict for string_energy(), a taut string from the fingertip to a hitch point.
    soft: how floppy the fabric is. 1 = as before; smaller numbers make it bend and bunch up more
    easily compared with the air pressure (real nylon is very floppy)."""
    from scipy.optimize import minimize
    F, E, L, BP, LB = m["F"], m["E"], m["L"], m["BP"], m["LB"]
    N = len(m["X"])
    tube_r = P.TUBE_DIAMETER / 2
    hem = m["hem"]
    ref = np.array([0, 0, -P.CUFF_HEIGHT])
    kc = 0.02 * stiff * soft   # fabric bunches up much more easily than it stretches
    kb = 0.02 * soft                 # slight body within each piece, none across seams
    kt = 400.0                 # tube contact
    kh = 400.0                 # hem stays at the bottom

    def f(x):
        X = x.reshape(-1, 3)
        g = np.zeros_like(X)
        d = X[E[:, 1]] - X[E[:, 0]]
        l = np.linalg.norm(d, axis=1) + 1e-12
        eps = l / L - 1
        k = np.where(eps > 0, stiff, kc)
        en = np.sum(k * L * eps ** 2)
        gl = (2 * k * eps)[:, None] * d / l[:, None]
        g -= _scatter(N, E[:, 0], gl)
        g += _scatter(N, E[:, 1], gl)
        d = X[BP[:, 1]] - X[BP[:, 0]]
        l = np.linalg.norm(d, axis=1) + 1e-12
        en += kb * np.sum((l - LB) ** 2)
        gl = (2 * kb * (l - LB))[:, None] * d / l[:, None]
        g -= _scatter(N, BP[:, 0], gl)
        g += _scatter(N, BP[:, 1], gl)
        a, b, c = X[F[:, 0]] - ref, X[F[:, 1]] - ref, X[F[:, 2]] - ref
        vol = np.einsum("ij,ij->", a, np.cross(b, c)) / 6
        en -= pressure * vol
        g -= pressure / 6 * (_scatter(N, F[:, 0], np.cross(b, c)) + _scatter(N, F[:, 1], np.cross(c, a))
                             + _scatter(N, F[:, 2], np.cross(a, b)))
        rho = np.hypot(X[:, 0], X[:, 1]) + 1e-12
        pen_side = np.clip(tube_r - rho, 0, None)
        pen_top = np.clip(-X[:, 2], 0, None)
        inside = (pen_side > 0) & (pen_top > 0)
        use_side = inside & (pen_side <= pen_top)
        use_top = inside & ~use_side
        if hollow:                      # open tube: only the cuff, which started outside, meets the wall
            use_side = inside & m["cuff"]
            use_top = np.zeros_like(inside)
        en += kt * np.sum(pen_side[use_side] ** 2) + kt * np.sum(pen_top[use_top] ** 2)
        g[use_side, 0] -= 2 * kt * pen_side[use_side] * X[use_side, 0] / rho[use_side]
        g[use_side, 1] -= 2 * kt * pen_side[use_side] * X[use_side, 1] / rho[use_side]
        g[use_top, 2] -= 2 * kt * pen_top[use_top]
        dz = X[hem, 2] + P.CUFF_HEIGHT
        en += kh * np.sum(dz ** 2)
        g[hem, 2] += 2 * kh * dz
        for idx, nrm in m.get("planes", []):
            dpl = X[idx] @ nrm
            en += kh * np.sum(dpl ** 2)
            g[idx] += 2 * kh * dpl[:, None] * nrm[None, :]
        if tie is not None:
            c = m["centre"]
            dc = X[c] - np.array([0, 0, tie])
            en += kh * np.sum(dc ** 2)
            g[c] += 2 * kh * dc
        if string is not None:
            es, gs = string_energy(X, string)
            en += es
            g += gs
        return en, g.ravel()

    res = minimize(f, (m["X"] if x0 is None else x0).ravel(), jac=True, method="L-BFGS-B",
                   options=dict(maxiter=iters, maxcor=20))
    X = res.x.reshape(-1, 3)
    if log:
        d = np.linalg.norm(X[E[:, 1]] - X[E[:, 0]], axis=1)
        print(res.message, res.nit, "stretch max %.3f mean %.4f" % ((d / L).max(), (d / L).mean()))
    return X


def replicate(m, X):
    """Copy a single simulated finger around the polyp."""
    n = P.THUMBS
    Xs, Fs = [], []
    for k in range(n):
        c, sn = math.cos(2 * math.pi * k / n), math.sin(2 * math.pi * k / n)
        R = np.array([[c, -sn, 0], [sn, c, 0], [0, 0, 1]])
        Xs.append(X @ R.T)
        Fs.append(m["F"] + k * len(X))
    edges = {(a + k * len(X), b + k * len(X)) for k in range(n) for a, b in m["seam_edges"]}
    full = dict(m, F=np.vstack(Fs), seam=np.tile(m["seam"], n), seam_edges=edges)
    return full, np.vstack(Xs)


def inflate(iters=6000):
    """Simulate with the sizes currently set in five_finger. Returns (points in mm, triangles, seam bits, size)."""
    global H_STEP
    H_STEP = BASE_STEP * P.SCALE
    m = build(single=True)
    X = relax(m, iters=iters)
    m, X = replicate(m, X)
    edges = m["seam_edges"]
    bits = [sum(1 << i for i in range(3) if (min(f[i], f[(i + 1) % 3]), max(f[i], f[(i + 1) % 3])) in edges)
            for f in m["F"].tolist()]
    size = dict(height=float(X[:, 2].max() * P.IN), width=float(2 * np.hypot(X[:, 0], X[:, 1]).max() * P.IN))
    return X * P.IN, m["F"], np.array(bits), size


def tube(n=40):
    """The tube under the cuff, for the picture only (grey: marked with -1)."""
    r, z0, z1 = P.TUBE_DIAMETER / 2 * P.IN * 0.985, -(P.CUFF_HEIGHT + 2.5 * P.SCALE) * P.IN, -P.CUFF_HEIGHT * P.IN
    pts, tris = [], []
    for i in range(n):
        a = 2 * math.pi * i / n
        pts += [(r * math.cos(a), r * math.sin(a), z0), (r * math.cos(a), r * math.sin(a), z1)]
        j, k = 2 * i, 2 * ((i + 1) % n)
        tris += [(j, k, k + 1), (j, k + 1, j + 1)]
    return np.array(pts), np.array(tris)


def write_mesh(out):
    X, F, bits, size = inflate()
    tp, tt = tube()
    V = np.vstack([X, tp])
    with open(os.path.join(out, "mesh.json"), "w") as f:
        json.dump(dict(v=np.round(V, 1).tolist(), f=F.tolist() + (tt + len(X)).tolist(),
                       s=bits.tolist() + [-1] * len(tt), size=size), f, separators=(",", ":"))
    return size


def main():
    ap = argparse.ArgumentParser(description="Simulate the inflated polyp.")
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    P.configure(P.apply_overrides(os.environ.get("FIVEFINGER")))
    size = write_mesh(a.out)
    print(f"inflated: {size['height']:.0f} mm tall above the tube end, {size['width']:.0f} mm across")


if __name__ == "__main__":
    main()
