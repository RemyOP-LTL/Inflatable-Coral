"""The inflated shape, worked out from the flat pattern pieces themselves (not drawn by hand).

1. The two halves and the star are filled with small triangles.
2. Seam edges are stitched by joining their points (side seams, and each star arm to its finger).
3. The bottom edge is held on a circle (where it goes over the air tube). Then the fabric relaxes: it keeps its
   flat length (it can't stretch, but it can wrinkle) while air pressure pushes outward.
Same method as ../fabric-pattern/sim_polyp.py. It shows the resting inflated shape only: no weight, wind or string.
"""
import math
import numpy as np
import matplotlib.tri as mtri
from scipy.optimize import minimize
from scipy.spatial import cKDTree
from shapely import contains_xy
from shapely.geometry import Polygon

STEP = 8.0            # mesh spacing, mm
BEND = 4.0            # how much the fabric resists folding; very low values give jagged, pointed folds that hide the shape


def resample(path, n):
    path = np.asarray(path, float)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    t = np.linspace(0, s[-1], n)
    return np.column_stack([np.interp(t, s, path[:, 0]), np.interp(t, s, path[:, 1])])


def count(path):
    return max(3, int(math.ceil(np.linalg.norm(np.diff(path, axis=0), axis=1).sum() / STEP)) + 1)


def mesh(segments):
    """segments: the edges of one piece in order round its outline, each already resampled. Returns points, triangles and
    the point numbers of each segment (in the segment's own direction)."""
    boundary, ids, n = [], [], 0
    for seg in segments:
        ids.append(np.arange(n, n + len(seg)))
        boundary.append(seg[:-1])
        n += len(seg) - 1
    boundary = np.vstack(boundary)
    ids = [i % len(boundary) for i in ids]
    poly = Polygon(boundary)
    x0, y0, x1, y1 = poly.bounds
    ys = np.arange(y0, y1, STEP * math.sqrt(3) / 2)
    gx, gy = np.meshgrid(np.arange(x0, x1, STEP), ys)
    gx = gx + (np.arange(len(ys))[:, None] % 2) * STEP / 2
    g = np.column_stack([gx.ravel(), gy.ravel()])
    g = g[contains_xy(poly, g[:, 0], g[:, 1])]
    fine = np.vstack([resample(np.vstack([a, b]), 9) for a, b in zip(boundary, np.roll(boundary, -1, axis=0))])
    g = g[cKDTree(fine).query(g)[0] > 0.55 * STEP]
    pts = np.vstack([boundary, g])
    tri = mtri.Triangulation(pts[:, 0], pts[:, 1]).triangles
    cen = pts[tri].mean(axis=1)
    tri = tri[contains_xy(poly, cen[:, 0], cen[:, 1])]
    a, b, c = pts[tri[:, 0]], pts[tri[:, 1]], pts[tri[:, 2]]
    cw = ((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]) < 0
    tri[cw] = tri[cw][:, [0, 2, 1]]
    return pts, tri, ids


def half_width(v, geo):
    """Half the flat width of a finger face, v mm above its base (read off the body-half finger outline)."""
    prof = geo["halves"][0]["fingers"][0].profile
    left = prof[: len(prof) // 2]
    left = left[: int(np.argmax(left[:, 1])) + 1]
    top = prof[np.argmax(prof[:, 1]), 1]
    t2 = geo["t"] / 2
    cap = np.sqrt(np.clip(t2 * t2 - (v - (top - t2)) ** 2, 0, None))
    low = left[left[:, 1] <= top - t2 + 1e-6]
    w = np.interp(v, low[:, 1], -low[:, 0])
    return np.maximum(np.where(v > top - t2, cap, w), 0.5)


def finger_guess(u, v, k, inner, geo):
    """Rough starting place in 3D for points on finger k (u across, v up from the base)."""
    c, F, t, R, H = geo["c"], geo["F"], geo["t"], geo["R"], geo["H"]
    a = math.radians(60 * k + 30)
    e, side = np.array([math.cos(a), math.sin(a), 0]), np.array([-math.sin(a), math.cos(a), 0])
    hw = half_width(v, geo)
    rr = 2 * hw / math.pi
    psi = np.clip(u / hw, -1, 1) * math.pi / 2
    lean = math.radians(15)
    axis = e * math.sin(lean) + np.array([0, 0, math.cos(lean)])
    centre = e * (R - c / math.pi) + np.array([0, 0, H]) + np.outer(v, axis)
    return centre + (rr * np.cos(psi) * (-1 if inner else 1))[:, None] * e + (rr * np.sin(psi))[:, None] * side


def build(geo):
    c, F, t, H, R, Rb = geo["c"], geo["F"], geo["t"], geo["H"], geo["R"], geo["Rb"]
    X, U, Tr, halves, arms_ids = [], [], [], [], []
    total = 0
    nb, ns, nf = count(geo["halves"][0]["bottom"]), count(geo["halves"][0]["left"]), count(geo["halves"][0]["fingers"][0].edge)
    hem, hem_to = [], []
    for h, half in enumerate(geo["halves"]):
        fingers = half["fingers"]
        segs = [resample(half["bottom"], nb), resample(half["right"], ns)]
        segs += [resample(fingers[k].edge[::-1], nf) for k in (2, 1, 0)]
        segs.append(resample(half["left"][::-1], ns))
        pts, tri, ids = mesh(segs)
        # starting guess: body wrapped round as half a tube, fingers as half tubes above it
        a0 = math.pi * h
        xyz = np.zeros((len(pts), 3))
        right, left = half["right"], half["left"]
        oy, ox = np.argsort(right[:, 1]), np.argsort(left[:, 1])
        xr = np.interp(pts[:, 1], right[oy, 1], right[oy, 0])
        xl = np.interp(pts[:, 1], left[ox, 1], left[ox, 0])
        frac = np.clip((pts[:, 0] - xl) / np.maximum(xr - xl, 1), 0, 1)
        ybot, ytop = left[0, 1], left[-1, 1]
        z = np.clip((ybot - pts[:, 1]) / (ybot - ytop), 0, 1) * H
        rad = (xr - xl) / math.pi
        ang = a0 + frac * math.pi
        xyz[:] = np.column_stack([rad * np.cos(ang), rad * np.sin(ang), z])
        for k, f in enumerate(fingers):
            d = pts - f.M
            u, v = d @ f.right, d @ f.up
            m = (v > 0) & (np.abs(u) <= half_width(v, geo) + 2) & (v <= F + 1)
            xyz[m] = finger_guess(u[m], v[m], 3 * h + k, False, geo)
        hem.append(ids[0] + total)
        s = np.linspace(0, 1, nb)
        hem_to.append(np.column_stack([Rb * np.cos(a0 + s * math.pi), Rb * np.sin(a0 + s * math.pi), np.zeros(nb)]))
        xyz[ids[0]] = hem_to[-1]
        halves.append(dict(right=ids[1] + total, fingers={k: ids[2 + i] + total for i, k in enumerate((2, 1, 0))},   # finger edges run right to left here
                           left=ids[5][::-1] + total))
        X.append(xyz); U.append(pts); Tr.append(tri + total)
        total += len(pts)
    arms = geo["arms"]
    pts, tri, ids = mesh([resample(f.edge, nf) for f in arms[::-1]])
    s = R / c
    xyz = np.column_stack([pts[:, 0] * s, -pts[:, 1] * s, np.full(len(pts), H)])
    for k, f in enumerate(arms):
        d = pts - f.M
        u, v = d @ f.right, d @ f.up
        m = (v > 0) & (np.abs(u) <= half_width(v, geo) + 2)
        xyz[m] = finger_guess(-u[m], v[m], k, True, geo)
    arm_ids = [ids[5 - k] + total for k in range(6)]
    X.append(xyz); U.append(pts); Tr.append(tri + total)

    X, U, Tr = np.vstack(X), np.vstack(U), np.vstack(Tr)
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

    join(halves[0]["right"], halves[1]["left"])
    join(halves[1]["right"], halves[0]["left"])
    for h in range(2):
        for k in range(3):
            # halves[h]["fingers"][k] runs right corner -> left corner; the star arm runs left -> right in its own view, which
            # is right -> left seen from outside, so the same index matches
            join(halves[h]["fingers"][k], arm_ids[3 * h + k])
    Tr = Tr[:, [0, 2, 1]]                   # the flat pieces were meshed seen from the back; turn them so every face points outward
    roots = np.array([find(i) for i in range(len(X))])
    _, new = np.unique(roots, return_inverse=True)
    Xm = np.zeros((new.max() + 1, 3))
    np.add.at(Xm, new, X)
    Xm /= np.bincount(new)[:, None]

    # edges and "stays flat" pairs, with lengths taken from the flat pieces
    e = np.vstack([Tr[:, [0, 1]], Tr[:, [1, 2]], Tr[:, [2, 0]]])
    uniq, inv, cnt = np.unique(np.sort(e, axis=1), axis=0, return_inverse=True, return_counts=True)
    opp = np.concatenate([Tr[:, 2], Tr[:, 0], Tr[:, 1]])
    order = np.argsort(inv.ravel(), kind="stable")
    first = np.searchsorted(inv.ravel()[order], np.arange(len(uniq)))
    two = np.nonzero(cnt == 2)[0]
    bp = np.column_stack([opp[order][first[two]], opp[order][first[two] + 1]])
    L = np.linalg.norm(U[uniq[:, 0]] - U[uniq[:, 1]], axis=1)
    LB = np.linalg.norm(U[bp[:, 0]] - U[bp[:, 1]], axis=1)
    E = new[uniq]
    _, ui = np.unique(np.sort(E, axis=1), axis=0, return_index=True)
    hem = new[np.concatenate(hem)]
    seam_edges = set()
    for h in halves:
        for ids_ in [h["right"], h["left"], *h["fingers"].values()]:
            run = new[ids_].tolist()
            seam_edges.update((min(a, b), max(a, b)) for a, b in zip(run, run[1:]))
    return dict(X=Xm, F=new[Tr], E=E[ui], L=L[ui], BP=new[bp], LB=LB, hem=hem, hem_to=np.vstack(hem_to), seam_edges=seam_edges)


def relax(m, iters=2500, stiff=250.0, pressure=1.0):
    """Minimise stretch energy minus pressure x volume. Works in inches, like the 5-finger simulator."""
    k_in = 25.4
    X0 = m["X"] / k_in
    F, E, L, BP, LB = m["F"], m["E"], m["L"] / k_in, m["BP"], m["LB"] / k_in
    hem, hem_to = m["hem"], m["hem_to"] / k_in
    N = len(X0)

    def scatter(idx, vals):
        return np.column_stack([np.bincount(idx, weights=vals[:, d], minlength=N) for d in range(3)])

    def f(x):
        X = x.reshape(-1, 3)
        d = X[E[:, 1]] - X[E[:, 0]]
        l = np.linalg.norm(d, axis=1) + 1e-12
        eps = l / L - 1
        k = np.where(eps > 0, stiff, 0.02 * stiff)          # fabric wrinkles far more easily than it stretches
        en = np.sum(k * L * eps ** 2)
        gl = (2 * k * eps / l)[:, None] * d
        g = scatter(E[:, 1], gl) - scatter(E[:, 0], gl)
        d = X[BP[:, 1]] - X[BP[:, 0]]
        l = np.linalg.norm(d, axis=1) + 1e-12
        en += BEND * np.sum((l - LB) ** 2)
        gl = (2 * BEND * (l - LB) / l)[:, None] * d
        g += scatter(BP[:, 1], gl) - scatter(BP[:, 0], gl)
        a, b, c = X[F[:, 0]], X[F[:, 1]], X[F[:, 2]]
        en -= pressure * np.einsum("ij,ij->", a, np.cross(b, c)) / 6        # the open bottom is at height 0, so this is the volume
        g -= pressure / 6 * (scatter(F[:, 0], np.cross(b, c)) + scatter(F[:, 1], np.cross(c, a)) + scatter(F[:, 2], np.cross(a, b)))
        dh = X[hem] - hem_to
        en += 400 * np.sum(dh ** 2)
        g += scatter(hem, 800 * dh)
        return en, g.ravel()

    res = minimize(f, X0.ravel(), jac=True, method="L-BFGS-B", options=dict(maxiter=iters, maxcor=20))
    X = res.x.reshape(-1, 3)
    stretch = np.linalg.norm(X[E[:, 1]] - X[E[:, 0]], axis=1) / L - 1
    return X * k_in, float(np.quantile(stretch, 0.99))


def inflate(geo):
    m = build(geo)
    X, stretch = relax(m)
    F = m["F"]
    on = m["seam_edges"]
    bits = np.array([sum(1 << i for i in range(3) if (min(f[i], f[(i + 1) % 3]), max(f[i], f[(i + 1) % 3])) in on) for f in F.tolist()])
    size = dict(height=float(X[:, 2].max()), width=float(2 * np.hypot(X[:, 0], X[:, 1]).max()), stretch=stretch)
    return X, F, bits, size


def draw(path, X, F, bits, bg):
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    fig = plt.figure(figsize=(11, 6), facecolor=bg)
    tri = X[F]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    mid, half = (X.max(axis=0) + X.min(axis=0)) / 2, (X.max(axis=0) - X.min(axis=0)).max() / 2
    for i, (el, az) in enumerate([(15, -75), (65, -75)]):
        ax = fig.add_axes([0.5 * i - 0.04, -0.1, 0.58, 1.2], projection="3d", facecolor="none")
        e, a = math.radians(el), math.radians(az)
        view = np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])
        light = view * 0.6 + np.array([0, 0, 0.8]) + 0.4 * np.array([-math.sin(a), math.cos(a), 0])
        light /= np.linalg.norm(light)
        shade = 0.35 + 0.65 * np.abs(n @ light)
        col = np.clip(np.array([0.94, 0.90, 0.86]) * shade[:, None], 0, 1)
        ax.add_collection3d(Poly3DCollection(tri, facecolors=col, edgecolors=col, linewidths=0.3))
        ax.set_xlim(mid[0] - half, mid[0] + half); ax.set_ylim(mid[1] - half, mid[1] + half); ax.set_zlim(mid[2] - half, mid[2] + half)
        ax.set_box_aspect((1, 1, 1)); ax.view_init(elev=el, azim=az); ax.axis("off")
    fig.savefig(path, dpi=115, facecolor=bg)
    plt.close(fig)
