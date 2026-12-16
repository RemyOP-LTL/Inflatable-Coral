"""A picture of the finished, inflated cone worm (no motion): white shaded fabric on a dark background.

What it shows:
  * The cone at the radius the pattern gives (cuff included), with the flat tip sewn straight across and the allowance inside.
  * The two lap seams as darker lines (straight, or twisted).
  * The fringe of each half: one strand per strand width along its seam. Each strand leaves the seam lying over the other half,
    then is blown out and up by the air. Randomly spread, with the pattern's wave and true length.
It is a drawing, not a physics simulation. Drawn by hand (project each patch, sort far to near, paint), as in the sea anemone tool.
"""
import math
import numpy as np
from matplotlib.collections import PolyCollection


def _smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def mesh(c, F, strand, n_strands, wave, wave_len, s0, s1, cuff_h, cuff_d, seed=11):
    """Every patch of the worm in 3D: (corners (n, 4, 3), grey level per patch (n,), how many of them are the body)."""
    rng = np.random.default_rng(seed)
    z_lo = -cuff_h
    nz, nt = 200, 220
    zg = np.linspace(z_lo, c.L, nz)
    if c.built_in:
        R = np.asarray(c.radius(zg), float)
    else:
        R = np.where(zg >= 0, c.radius(np.maximum(zg, 0)), cuff_d / 2 + (c.r0 - cuff_d / 2) * (zg + cuff_h) / max(cuff_h, 1e-6))
    pinch = max(30.0, 2.6 * c.r1)                                        # the tip closes into a flat seam over this height
    top_dir = float(c.theta_a(c.L))                                      # the flat seam runs from one side seam to the other
    e1 = np.array([math.cos(top_dir), math.sin(top_dir), 0.0])
    e2 = np.array([-math.sin(top_dir), math.cos(top_dir), 0.0])

    def surf(theta, z, r):
        t = np.clip((z - (c.L - pinch)) / pinch, 0, 1)
        a = theta - top_dir
        wide = r * (1 + 0.3 * _smooth(t)) * (1 - 0.22 * _smooth((t - 0.75) / 0.25))     # corners tuck in: the allowance is inside
        deep = r * math.sqrt(max(1 - float(t) ** 2.6, 0.0))                               # both faces round over into the seam
        p = wide * np.cos(a)[..., None] * e1 + deep * np.sin(a)[..., None] * e2
        p[..., 2] = z - 5.0 * float(_smooth((t - 0.6) / 0.4)) * np.abs(np.cos(a)) ** 6    # soft, rounded corners
        return p

    th = np.linspace(0, 2 * math.pi, nt + 1)
    P = np.stack([surf(th, z, r) for z, r in zip(zg, R)])

    quads, greys = [], []
    A, B, C, D = P[:-1, :-1], P[1:, :-1], P[1:, 1:], P[:-1, 1:]
    corners = np.stack([A, B, C, D], axis=-2)
    zc, thc = (zg[:-1] + zg[1:]) / 2, (th[:-1] + th[1:]) / 2
    for i in range(nz - 1):
        r = max(float((R[i] + R[i + 1]) / 2), 1.0)
        slant = r * c.twist / c.L                                        # a twisted seam slants: measure its width across the line
        across = 1.0 / math.sqrt(1.0 + slant ** 2)
        seam = float(c.theta_a(zc[i]))
        d = np.abs((thc - seam + math.pi / 2) % math.pi - math.pi / 2) * r * across     # distance from the nearer of the two seams
        for j in range(nt):
            k = 1.0 - 0.28 * math.exp(-(d[j] / 1.2) ** 2)
            if abs(zc[i]) < 1.2 and not c.built_in:
                k = min(k, 0.78)
            if zc[i] > c.L - 0.7:
                k = min(k, 0.78)                                          # only a faint crease where the tip is sewn
            quads.append(corners[i, j]); greys.append(k)
    n_body = len(quads)

    n_str = max(4, min(int(n_strands), 220))
    nseg = 16
    ds = F / nseg
    for edge in (0, 1):
        lowfreq = sum(rng.normal() * np.sin(2 * math.pi * (f * np.arange(n_str) / n_str) + rng.uniform(0, 6.28)) for f in (2, 3, 5)) / 2.5
        for i in range(n_str):
            s = s0 + (i + 0.5) * (s1 - s0) / n_str
            z = c.z_of_s(s)
            a = float(c.theta_a(z)) + edge * math.pi
            r = float(np.interp(z, zg, R))
            pos = surf(np.array(a), z, r + 0.8)
            tang = np.array([-math.sin(a), math.cos(a), 0.0])            # round the cone, toward the half underneath
            beta_max = np.clip(math.radians(44 + 15 * lowfreq[i] + 12 * rng.normal()), math.radians(10), math.radians(80))
            lean0 = math.radians(68 + 8 * rng.random())                  # starts lying over the other half ...
            lean1 = math.radians(16 + 8 * lowfreq[i] + 6 * rng.normal())  # ... and is blown out from it
            pts, tans = [pos.copy()], []
            for k in range(nseg):
                u = (k + 0.5) / nseg
                lean = lean0 + (lean1 - lean0) * _smooth(u * 1.3)
                beta = beta_max * _smooth(u * 1.1)
                psi = a + lean
                t = np.array([math.cos(beta) * math.cos(psi), math.cos(beta) * math.sin(psi), math.sin(beta)])
                pos = pos + t * ds
                lat = wave * math.sin(2 * math.pi * (k + 1) * ds / max(wave_len, 5.0)) * _smooth(u * 4) * _smooth((1 - u) * 4)
                side = np.cross(t, tang); side /= np.linalg.norm(side) + 1e-12
                pts.append(pos + np.array([0, 0, 1.0]) * lat)
                tans.append(t)
            tans.append(tans[-1])
            base = 0.84 + 0.16 * rng.random()
            hw = 0.46 * strand
            wd = []
            for t in tans:
                w = np.array([0, 0, 1.0]) - t * t[2]                     # strands are flat ribbons standing along the seam
                wd.append(w / (np.linalg.norm(w) + 1e-12))
            for k in range(nseg):
                q = np.array([pts[k] - wd[k] * hw, pts[k + 1] - wd[k + 1] * hw, pts[k + 1] + wd[k + 1] * hw, pts[k] + wd[k] * hw])
                quads.append(q); greys.append(base)
    return np.array(quads), np.array(greys), n_body


def normals(Q):
    n = np.cross(Q[:, 2] - Q[:, 0], Q[:, 3] - Q[:, 1])
    return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)


def write_mesh(path, Q, greys):
    """For the spinnable view in the page: raw 32-bit floats, two triangles per patch, per corner x y z, normal, grey."""
    idx = [0, 1, 2, 0, 2, 3]
    V = Q[:, idx, :]
    N = np.repeat(normals(Q)[:, None, :], 6, axis=1)
    G = np.repeat(greys[:, None, None], 6, axis=1)
    np.concatenate([V, N, G], axis=2).astype("<f4").tofile(path)


def draw(ax, Q, greys, n_body, azim=-62, elev=20):
    """The still picture: project each patch, sort far to near, paint."""
    a_rad, e_rad = math.radians(azim), math.radians(elev)
    cam = np.array([math.cos(e_rad) * math.cos(a_rad), math.cos(e_rad) * math.sin(a_rad), math.sin(e_rad)])
    right = np.array([-math.sin(a_rad), math.cos(a_rad), 0.0])
    up = np.cross(cam, right)
    light = cam * 0.55 + up * 0.85 - right * 0.55
    light /= np.linalg.norm(light)
    polys = np.stack([Q @ right, Q @ up], axis=-1)
    depth = Q.mean(axis=1) @ cam
    depth[n_body:] += 0.8
    g = np.clip(greys * (0.5 + 0.5 * np.abs(normals(Q) @ light)), 0, 1)
    colors = np.repeat(g[:, None], 3, axis=1)
    widths = np.where(np.arange(len(Q)) < n_body, 0.5, 0.4)
    order = np.argsort(depth)
    ax.add_collection(PolyCollection(polys[order], facecolors=colors[order], edgecolors=colors[order], linewidths=widths[order], antialiaseds=True))
    allp = polys.reshape(-1, 2)
    pad = 0.04 * np.ptp(allp, axis=0).max()
    ax.set_xlim(allp[:, 0].min() - pad, allp[:, 0].max() + pad)
    ax.set_ylim(allp[:, 1].min() - pad, allp[:, 1].max() + pad)
    ax.set_aspect("equal")
    ax.axis("off")
