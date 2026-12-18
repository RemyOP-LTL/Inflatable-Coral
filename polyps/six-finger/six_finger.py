"""Flat sewing pattern for the six-finger polyp.

What it makes (all lengths in millimetres):
  1. TWO BODY HALVES (cut 2). Each is half of an hourglass-shaped tube (lower cone + upper cone, as in the sea anemone's
     "hourglass halves" method) with THREE finger shapes continuing off its top edge. These are the outer faces of the fingers.
  2. STAR (cut 1). A hexagon with a finger shape on each side. These are the inner faces of the six fingers, and the
     hexagon closes the top of the body.
Sewing: each star arm is sewn to one outer finger, edge to edge. The two halves are sewn together down their two sides.
The bottom edge is open (air goes in there) and has no seam allowance.

The star arms and the outer fingers are the same shape, so their edges match exactly. The body halves are NOT an exact
flat pattern (same as the anemone): the fabric bunches a little round the neck.

Run:  python3 six_finger.py --out some-folder
Change a setting:  SIXFINGER="HEIGHT=250,FINGER_LENGTH=130" python3 six_finger.py ...
"""
import argparse
import json
import math
import os
import re
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

# ----------------------------------------------------------------------------- settings (millimetres). All defaults ASSUMED
HEIGHT = 200.0              # body height, bottom opening to the base of the fingers
DIAMETER_BOTTOM = 150.0
MID_HEIGHT = 100.0          # the neck: how far up from the bottom
MID_DIAMETER = 130.0
DIAMETER_TOP = 150.0        # the six finger bases share this circle, so each finger is about a third of it across
FINGER_LENGTH = 100.0       # base of the finger to its tip
FINGER_TIP_WIDTH = 40.0     # flat width of the bulb at the tip (a half circle of this width); may be wider than the finger's neck
WEB_ROUND = 18.0            # radius of the webbing between fingers; each finger's neck is (base width - 2 x this)
SEAM = 12.0                 # seam allowance
NOTCH_DEPTH = 6.0           # V match marks on the finger seams (0 = none)
TAB_SIZE = 12.0
TAB_LENGTH = 12.0
STRING_HOLE = 4.0           # hole in the middle of the star for the 3D-printed string anchor (diameter; 0 = none)
FINGER_NOTCHES = 4.0        # match notches along each side of a finger (two more sit round the tip)
TABS_HALF_SEAM = 3.0        # tabs along each side seam edge of a half
FABRIC_WIDTH = 1470.0
LASER_BED_SHORT = 609.6
LASER_BED_LONG = 914.4
NEST_GAP = 3.0

NAMES = ["HEIGHT", "DIAMETER_BOTTOM", "MID_HEIGHT", "MID_DIAMETER", "DIAMETER_TOP", "FINGER_LENGTH", "FINGER_TIP_WIDTH", "WEB_ROUND",
         "SEAM", "NOTCH_DEPTH", "TAB_SIZE", "TAB_LENGTH", "TABS_HALF_SEAM", "STRING_HOLE", "FINGER_NOTCHES", "FABRIC_WIDTH", "LASER_BED_SHORT",
         "LASER_BED_LONG", "NEST_GAP"]


def settings():
    g = globals()
    return {n: g[n] for n in NAMES}


def apply_overrides(text):
    """Read 'NAME=value,NAME=value' (the SIXFINGER environment variable) and change those settings."""
    for part in filter(None, (text or "").split(",")):
        k, v = part.split("=")
        k = k.strip().upper()
        if k not in NAMES:
            raise SystemExit(f"Unknown setting {k}. Known: {', '.join(NAMES)}")
        globals()[k] = float(v)


def cumtrapz(y, x):
    return np.concatenate([[0.0], np.cumsum((y[1:] + y[:-1]) / 2 * np.diff(x))])


def unit(v):
    return v / (np.hypot(*v) or 1.0)


# ----------------------------------------------------------------------------- the tube: two stacked cones
class Frustum:
    """One cut-off cone (bottom radius r_a, top radius r_b, axial height h) flattened EXACTLY: a sector of a ring with straight
    side edges (the seam) and arcs for the top and bottom edges, like a paper party hat with the tip cut off. A cylinder
    (r_a = r_b) is a plain rectangle."""

    def __init__(self, r_a, r_b, h, frac=1.0):
        self.r_a, self.r_b, self.h, self.frac = r_a, r_b, h, frac     # frac = the part of the way round the cone this piece covers (1 = all, 0.5 = a half)
        self.L = math.hypot(h, r_b - r_a)                          # slant length = length of the straight seam
        d = r_b - r_a
        self.cyl = abs(d) < 1e-6
        if self.cyl:
            self.theta, self.rho_a, self.rho_b = None, None, None
        else:
            self.rho_a = r_a * self.L / abs(d)                     # flat distance from the cone's tip to the bottom ring
            self.rho_b = r_b * self.L / abs(d)
            self.theta = 2 * math.pi * abs(d) / self.L * frac      # angle of the sector

    def ring_point(self, which, f, dist=0.0):
        """Flat position of the point a fraction f (0..1) of the way round the bottom ('a') or top ('b') ring, optionally `dist` mm
        along the cone surface from that ring toward the other ring."""
        r = self.r_a if which == "a" else self.r_b
        if self.cyl:
            y = self.h - dist if which == "a" else dist
            return np.array([-math.pi * r * self.frac + f * 2 * math.pi * r * self.frac, y])
        rho = self.rho_a if which == "a" else self.rho_b
        other = self.rho_b if which == "a" else self.rho_a
        rho = rho + (dist if other > rho else -dist)
        phi = -self.theta / 2 + f * self.theta
        sgn = -1.0 if self.r_b > self.r_a else 1.0                   # widening upward: the tip is below the piece, so "up" is -y
        return np.array([rho * math.sin(phi), sgn * rho * math.cos(phi)])

    def ring_frame(self, which, f):
        d = 1e-4
        p0, p1 = self.ring_point(which, f - d), self.ring_point(which, f + d)
        return self.ring_point(which, f), unit(p1 - p0)

    def side_point(self, side, lam):
        """Point on the straight seam edge (side -1 left, +1 right), lam mm along it from the bottom ring."""
        f = 0.0 if side < 0 else 1.0
        pa, pb = self.ring_point("a", f), self.ring_point("b", f)
        return pa + (pb - pa) * (lam / self.L)

    def side_frame(self, side, lam):
        f = 0.0 if side < 0 else 1.0
        pa, pb = self.ring_point("a", f), self.ring_point("b", f)
        return self.side_point(side, lam), unit(pb - pa)

    def outline(self, n=400):
        fs = np.linspace(0, 1, n)
        bottom = np.array([self.ring_point("a", f) for f in fs])
        top = np.array([self.ring_point("b", f) for f in fs])
        return np.vstack([bottom, top[::-1]])                          # bottom left to right, up the right edge, top right to left, down the left edge

    def flush_bottom(self, body):
        """Remove the seam allowance beyond the bottom ring (the open bottom edge has none)."""
        if self.cyl:
            return body.intersection(Polygon([(-1e4, self.h), (1e4, self.h), (1e4, -1e4), (-1e4, -1e4)]))
        disc = Point(0, 0).buffer(self.rho_a, 1024)
        return body.difference(disc) if self.r_b > self.r_a else body.intersection(disc)


class HourglassHalf:
    """One half of the whole tube (half the circumference at every height) as a single hourglass-shaped piece: the half of the lower
    cone and the half of the upper cone, each flattened exactly, joined at the middle of the neck. The two neck arcs curve
    opposite ways, so at the sides they overlap a little: that fabric is lost, the seam edges come out shorter than the centre line
    and the fabric bunches round the neck. NOT exact, by design. The seam edges are straight up to where the two cones' edges cross
    (the pinch of the neck) and then straight again."""

    def __init__(self, rb, rm, rt, h1, h2):
        self.lo, self.up = Frustum(rb, rm, h1, 0.5), Frustum(rm, rt, h2, 0.5)
        self.shift = np.array([0.0, self.lo.ring_point("b", 0.5)[1] - self.up.ring_point("a", 0.5)[1]])       # upper half moved so the middles of the neck arcs touch
        self.r_a, self.r_b, self.h, self.cyl = rb, rt, h1 + h2, False
        self.left, self.right = self._edge(0.0), self._edge(1.0)
        seg = np.hypot(*np.diff(self.left, axis=0).T)
        self.cum = np.concatenate([[0.0], np.cumsum(seg)])
        self.L = float(self.cum[-1])                                    # length of a seam edge
        self.S_centre = self.lo.L + self.up.L                           # length up the middle of the half
        self.overlap = float(abs(self.lo.ring_point("b", 0.0)[1] - (self.up.ring_point("a", 0.0) + self.shift)[1]))   # how far the two neck arcs overlap at the sides

    def _edge(self, f):
        bl, n1 = self.lo.ring_point("a", f), self.lo.ring_point("b", f)
        n2, tl = self.up.ring_point("a", f) + self.shift, self.up.ring_point("b", f) + self.shift
        d1, d2 = n1 - bl, tl - n2
        den = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(den) > 1e-12:
            t = ((n2[0] - bl[0]) * d2[1] - (n2[1] - bl[1]) * d2[0]) / den
            u = ((n2[0] - bl[0]) * d1[1] - (n2[1] - bl[1]) * d1[0]) / den
            if 0 <= t <= 1 and 0 <= u <= 1:
                return np.array([bl, bl + d1 * t, tl])                  # the two edges cross: the pinch of the neck
        pts = [bl, n1, n2, tl]
        return np.array([q for k, q in enumerate(pts) if k == 0 or np.hypot(*(q - pts[k - 1])) > 1e-9])

    def ring_point(self, which, f, dist=0.0):
        return self.lo.ring_point("a", f, dist) if which == "a" else self.up.ring_point("b", f, dist) + self.shift

    def ring_frame(self, which, f):
        d = 1e-4
        p0, p1 = self.ring_point(which, f - d), self.ring_point(which, f + d)
        return self.ring_point(which, f), unit(p1 - p0)

    def _at(self, side, lam):
        pl = self.left if side < 0 else self.right
        lam = min(max(lam, 0.0), self.L)
        k = min(int(np.searchsorted(self.cum, lam, side="right")) - 1, len(pl) - 2)
        seg = pl[k + 1] - pl[k]
        return pl[k] + seg * ((lam - self.cum[k]) / max(self.cum[k + 1] - self.cum[k], 1e-12)), unit(seg)

    def side_point(self, side, lam):
        return self._at(side, lam)[0]

    def side_frame(self, side, lam):
        return self._at(side, lam)

    def outline(self, n=400):
        fs = np.linspace(0, 1, n)
        bottom = [self.ring_point("a", f) for f in fs]
        top = [self.ring_point("b", f) for f in fs][::-1]
        return np.array(bottom + list(self.right[1:]) + top[1:] + list(self.left[::-1][1:-1]))

    def flush_bottom(self, body):
        return self.lo.flush_bottom(body)


def tab_square(p, t, n, off, size, length=None):
    """A tab on the side n of the edge point p (tangent t): `size` wide along the edge, reaching `length` (default: size) beyond
    `off` from the edge."""
    a, b = off - 5, off + (size if length is None else length)
    h = size / 2
    return Polygon([p + t * -h + n * a, p + t * h + n * a, p + t * h + n * b, p + t * -h + n * b])


def outward(p, t, poly):
    n = np.array([-t[1], t[0]])
    return -n if poly.contains(Point(p + n * 0.8)) else n


def v_notch(p, t, n, depth, half_w, out=2.0):
    """A V cut into the seam allowance: tip `depth` in from the cut edge, opening beyond it. p = point on the sew line,
    n = outward direction, t = along the edge."""
    return Polygon([p + n * (SEAM - depth), p + n * (SEAM + out) - t * half_w * (depth + out) / depth,
                    p + n * (SEAM + out) + t * half_w * (depth + out) / depth])


class Piece:
    def __init__(self, name):
        self.name, self.items = name, []

    def add(self, kind, pts, text=None):
        self.items.append((kind, np.asarray(pts, float), text))


# ----------------------------------------------------------------------------- the finger shape
STAR_BETA = math.radians(30)        # half the angle between neighbouring arms of the star


def bezier(p0, p1, p2, p3, n):
    u = np.linspace(0, 1, n)[:, None]
    return ((1 - u) ** 3 * p0 + 3 * (1 - u) ** 2 * u * p1 + 3 * (1 - u) * u ** 2 * p2 + u ** 3 * p3)


def path_length(pts):
    return float(np.hypot(*np.diff(pts, axis=0).T).sum())


def web_size(c, F, t):
    """The webbing radius actually used, and the height where the web curve ends (the finger's neck)."""
    w = max(1.0, min(WEB_ROUND, c / 2 - 8.0))
    Y = min(1.7 * w, F - t / 2 - 8.0)
    if Y < 0.7 * w:
        w = max(1.0, (F - t / 2 - 8.0) / 0.9)
        Y = F - t / 2 - 8.0
    return w, Y


def web_curve(w, Y, beta, k, n=28):
    """One side of the webbing, from the corner between two fingers (0, 0) up to the neck (w, Y), x toward the finger.
    It leaves the corner square to the line that splits the two fingers (so the neighbour's curve carries straight on
    from it, with no point) and arrives at the neck running along the finger."""
    a = w / math.cos(beta)
    b = Y - w * math.tan(beta)
    p0, p3 = np.array([0.0, 0.0]), np.array([w, Y])
    p1 = p0 + k * a * np.array([math.cos(beta), math.sin(beta)])
    p2 = p3 - np.array([0.0, k * b])
    return bezier(p0, p1, p2, p3, n)


def web_match(w, Y, beta, target):
    """The curve fullness that gives this web curve the wanted length, so the two seam edges sew together."""
    lo, hi = 0.05, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if path_length(web_curve(w, Y, beta, mid, 200)) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def side_curve(c, F, t, w, Y, n=30):
    """The finger's side above the web: a smooth S from the neck out (or in) to the widest point of the round tip."""
    r = t / 2
    p0, p3 = np.array([-c / 2 + w, Y]), np.array([-r, F - r])
    h = (p3[1] - p0[1]) * 0.5
    return bezier(p0, p0 + [0, h], p3 - [0, h], p3, n)


def finger_edge(c, F, t, beta, half_beta, n_arc=48):
    """The sewn outline of one finger face, from the left base corner over the tip to the right base corner, in its own
    (across, up) coordinates. Base width c (corner to corner), length F, a round webbing curve at each corner, a smooth
    neck, and a half circle of width t at the tip. beta is half the angle to the neighbouring finger on this piece;
    half_beta is that angle on the body halves, which sets the seam length the other pieces must match."""
    w, Y = web_size(c, F, t)
    k = 0.55
    if abs(beta - half_beta) > 1e-6:
        k = web_match(w, Y, beta, path_length(web_curve(w, Y, half_beta, 0.55, 200)))
    web = web_curve(w, Y, beta, k) + [-c / 2, 0.0]
    left = np.vstack([web, side_curve(c, F, t, w, Y)[1:]])
    r = t / 2
    a = np.linspace(math.pi, 0, n_arc)
    arc = np.column_stack([r * np.cos(a), (F - r) + r * np.sin(a)])
    return np.vstack([left, arc[1:-1], left[::-1] * np.array([-1, 1])])


class Finger:
    """A finger face placed on the flat piece: base middle M, direction `up` it points (unit vector)."""

    def __init__(self, M, up, c, F, t, beta, half_beta):
        self.M, self.up = np.asarray(M, float), np.asarray(up, float)
        self.right = np.array([-self.up[1], self.up[0]])        # to the finger's right, seen with the finger pointing up (y points down)
        self.c, self.F, self.t = c, F, t
        self.beta, self.half_beta = beta, half_beta
        self.profile = finger_edge(c, F, t, beta, half_beta)
        self.edge = self.place(self.profile)
        self.base = (self.edge[0], self.edge[-1])

    def place(self, uv):
        uv = np.atleast_2d(uv)
        return self.M + np.outer(uv[:, 0], self.right) + np.outer(uv[:, 1], self.up)

    def marks(self):
        """Where the match notches go: (point, tangent, outward direction). FINGER_NOTCHES on each side, evenly spaced along
        the seam from the webbing corner to the start of the round tip, plus two round the tip. They are spaced by length, and
        both faces of a finger have the same seam length, so the notches meet."""
        c, F, t = self.c, self.F, self.t
        r = t / 2
        out = []
        side = self.profile[: int(np.argmax(np.all(np.isclose(self.profile, [-r, F - r]), axis=1))) + 1]
        s = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(side, axis=0).T))])
        at = lambda x: np.array([np.interp(x, s, side[:, 0]), np.interp(x, s, side[:, 1])])
        n_side = max(0, int(round(FINGER_NOTCHES)))
        for i in range(n_side):
            x = s[-1] * (i + 1) / (n_side + 1)
            p, d = at(x), unit(at(x + 1.0) - at(x - 1.0))
            n = np.array([-d[1], d[0]])
            out.append((p, d, n))
            out.append((p * [-1, 1], d * [-1, 1], n * [-1, 1]))
        for deg in (45, 135):                                    # two round the tip
            a = math.radians(deg)
            n = np.array([math.cos(a), math.sin(a)])
            out.append((np.array([0.0, F - r]) + r * n, np.array([-n[1], n[0]]), n))
        O = self.place([0.0, 0.0])[0]
        return [(self.place(p)[0], unit(self.place(d)[0] - O), unit(self.place(n)[0] - O)) for p, d, n in out]


def valley_slit(cut, P, d, length):
    """The snip between two fingers as ONE open line: from just past the cut edge down to just short of the sew-line corner P,
    along direction d. (It was a 0.8 mm wide wedge, which made the laser trace two nearly touching lines and crawl round the
    point.) Returns None if there is no seam allowance to snip."""
    start = P + d * 1.5
    ray = LineString([start, P + d * length])
    inside = ray.intersection(cut)
    parts = [g for g in getattr(inside, "geoms", [inside]) if g.geom_type == "LineString" and g.length > 0.5]
    parts = [g for g in parts if Point(start).distance(g) < 0.1]
    if not parts:
        return None
    reach = parts[0].length + 0.5                                  # a hair past the edge, so the snip is sure to open
    return np.array([start + d * reach, start])


def finish_piece(name, sew, fingers, numbers, valleys, extra_tabs, flush=None):
    """Add seam allowance, tabs, match notches and valley slits to a sew outline, and make the cut piece."""
    warn = []
    outline = Polygon(sew).buffer(0)
    body = outline.buffer(SEAM, join_style=2, mitre_limit=2.5)
    if flush is not None:
        body = flush(body)
    squares, labels = [], []
    for p, t, n, text in extra_tabs:
        squares.append(tab_square(p, t, n, SEAM, TAB_SIZE, TAB_LENGTH))
        labels.append((p + n * (SEAM + TAB_SIZE / 2), text))
    for f, num in zip(fingers, numbers):                         # a numbered tab on the very tip of every finger face
        p = f.place([0.0, f.F])[0]
        squares.append(tab_square(p, f.right, f.up, SEAM, TAB_SIZE, TAB_LENGTH))
        labels.append((p + f.up * (SEAM + TAB_SIZE / 2), str(num)))
        labels.append((f.place([0.0, f.F * 0.5])[0], f"finger {num}"))
    cut = unary_union([body] + squares)
    cutters = []
    depth = min(NOTCH_DEPTH, SEAM - 2.0)
    n_notch = 0
    if depth > 0.5:
        half_w = depth * math.tan(math.radians(25))
        for f in fingers:
            for p, t, n in f.marks():
                cutters.append(v_notch(p, t, n, depth, half_w))
                n_notch += 1
    if cutters:
        cut = cut.difference(unary_union(cutters))
    if cut.geom_type != "Polygon":
        warn.append(f"The {name} piece's cut outline falls apart. Make the seam allowance or notches smaller.")
        cut = max(cut.geoms, key=lambda g: g.area)
    cut = cut.simplify(0.05)                                       # drop the tiny steps left by the offset, which slow a laser
    if len(cut.interiors) > 0:
        warn.append(f"The {name} piece has a closed gap in its seam allowance (fingers or tabs overlapping). Make the fingers narrower at the tip or the allowance smaller.")
    pc = Piece(name)
    pc.add("cut", np.array(cut.exterior.coords))
    for hole in cut.interiors:
        pc.add("cut", np.array(hole.coords))
    for P, d in valleys:                                           # after the outline: the first cut line is taken as the outline
        snip = valley_slit(cut, P, d, FINGER_LENGTH + 2 * SEAM)
        if snip is not None:
            pc.add("cut", snip)
    pc.add("sew", np.array(outline.exterior.coords))
    for f in fingers:                                            # the fold / join line across the base of each finger (not sewn)
        pc.add("mark", np.array(f.base))
    for p, text in labels:
        pc.add("label", [p], text)
    return pc, cut, outline, warn, n_notch


def bulbs_clash(pairs, c, F, t):
    """True if, with a tip bulb this wide, the seam allowances of any two neighbouring fingers overlap above the neck."""
    try:
        _, Y = web_size(c, F, t)
        def zone(f):
            g = Finger(f.M, f.up, c, F, t, f.beta, f.half_beta)
            uv = g.profile[g.profile[:, 1] >= Y - 1e-6]
            return Polygon(g.place(uv)).buffer(0).buffer(SEAM)
        return any(zone(a).intersection(zone(b)).area > 1.0 for a, b in pairs)
    except (ValueError, ZeroDivisionError):
        return True


def widest_tip(pairs, c, F):
    """The widest tip bulb whose seam allowances still stay clear of the neighbours'."""
    lo, hi = 8.0, max(8.0, min(2.5 * c, 2 * (F - 25)))
    if bulbs_clash(pairs, c, F, lo):
        return 0.0
    for _ in range(14):
        mid = (lo + hi) / 2
        if bulbs_clash(pairs, c, F, mid):
            hi = mid
        else:
            lo = mid
    return lo


# ----------------------------------------------------------------------------- build
def build():
    H, rb, rm, rt = HEIGHT, DIAMETER_BOTTOM / 2, MID_DIAMETER / 2, DIAMETER_TOP / 2
    F, t = FINGER_LENGTH, FINGER_TIP_WIDTH
    if H <= 40:
        raise SystemExit("The height must be more than 40 mm.")
    if min(rb, rm, rt) < 10:
        raise SystemExit("Every diameter must be at least 20 mm.")
    if not (20 <= MID_HEIGHT <= H - 20):
        raise SystemExit(f"The neck must be at least 20 mm from the bottom and the top (height between 20 and {H - 20:g} mm).")
    HG = HourglassHalf(rb, rm, rt, MID_HEIGHT, H - MID_HEIGHT)

    def top(f):
        return HG.ring_point("b", f)
    c = float(np.hypot(*(top(1 / 3) - top(0.0))))                 # base width of one finger face: a sixth of the top circle
    if t < 8:
        raise SystemExit("The finger tip width must be at least 8 mm.")
    if F < t / 2 + 25:
        raise SystemExit(f"The finger must be at least {t / 2 + 25:.0f} mm long for this tip width.")
    warn = []
    n_side = int(round(TABS_HALF_SEAM))
    pieces, parts, n_notch = [], [], 0
    pts3 = [top(k / 3) for k in range(3)]
    ups = []
    for k in range(2):
        d = unit(pts3[k + 1] - pts3[k])
        ups.append(np.array([d[1], -d[0]]))
    beta_h = math.acos(float(np.clip(ups[0] @ ups[1], -1, 1))) / 2
    geo = dict(c=c, F=F, t=t, H=H, R=rt, Rb=rb, halves=[], arms=[])
    for half, first in ((1, 1), (2, 4)):
        corners = [top(k / 3) for k in range(4)]
        fingers = []
        for k in range(3):
            P0, P1 = corners[k], corners[k + 1]
            d = unit(P1 - P0)
            fingers.append(Finger((P0 + P1) / 2, np.array([d[1], -d[0]]), c, F, t, beta_h, beta_h))
        bottom = [HG.ring_point("a", f) for f in np.linspace(0, 1, 300)]
        tops = [q for f in fingers[::-1] for q in f.edge[::-1]]
        sew = np.array(bottom + list(HG.right[1:]) + tops[1:-1] + list(HG.left[::-1][:-1]))
        body_only = Polygon(HG.outline()).buffer(0)
        geo["halves"].append(dict(bottom=np.array(bottom), right=HG.right, left=HG.left, fingers=fingers))
        side_tabs = []
        for i in range(n_side):
            lam = HG.L * (i + 0.5) / n_side
            for side, letter in ((-1, "P"), (1, "Q")):
                p, tg = HG.side_frame(side, lam)
                side_tabs.append((p, tg, outward(p, tg, body_only), f"{letter}{i + 1}"))
        valleys = []
        for k in (1, 2):
            a, b = fingers[k - 1], fingers[k]
            d = unit(unit(a.edge[-2] - a.edge[-1]) + unit(b.edge[1] - b.edge[0]))
            valleys.append((corners[k], d))
        pc, cut, outline, w, nn = finish_piece(f"half{half}", sew, fingers, range(first, first + 3), valleys, side_tabs, HG.flush_bottom)
        pieces.append(pc); parts.append((f"half {half}", cut)); warn += w; n_notch += nn

    # the star: a hexagon with sides c, one finger on each side, numbered anticlockwise like the outer faces
    apothem = c * math.sqrt(3) / 2
    arms = []
    for k in range(6):
        a = math.radians(60 * k)
        up = np.array([math.cos(a), -math.sin(a)])
        arms.append(Finger(up * apothem, up, c, F, t, STAR_BETA, beta_h))
    geo["arms"] = arms
    pairs = [(h["fingers"][k], h["fingers"][k + 1]) for h in geo["halves"] for k in (0, 1)]
    pairs += [(arms[k], arms[(k + 1) % 6]) for k in range(6)]
    w_web, _ = web_size(c, F, t)
    t_max = widest_tip(pairs, c, F)
    if bulbs_clash(pairs, c, F, t):
        warn.append(f"The seam allowances of neighbouring finger tips overlap. Make the tip width {math.floor(t_max)} mm or less.")
    if w_web < WEB_ROUND - 0.05:
        warn.append(f"The webbing radius was limited to {w_web:.0f} mm to leave a finger neck at least 16 mm wide and room below the tip.")
    if w_web < SEAM:
        warn.append(f"The webbing radius ({w_web:.0f} mm) is smaller than the seam allowance ({SEAM:g} mm), so the cut edge between fingers will close up.")
    sew = []
    for f in arms[::-1]:                                           # each arm runs from its left corner to its right corner
        sew += list(f.edge)
    keep = [sew[0]]
    for q in sew[1:]:
        if np.hypot(*(q - keep[-1])) > 1e-6:
            keep.append(q)
    valleys = []
    for k in range(6):
        a = math.radians(60 * k + 30)
        d = np.array([math.cos(a), -math.sin(a)])
        valleys.append((d * c, d))
    pc, cut, outline, w, nn = finish_piece("star", np.array(keep), arms, range(1, 7), valleys, [])
    if STRING_HOLE > 0:                                            # after the outline: the first cut line is taken as the outline
        if STRING_HOLE > c:
            raise SystemExit(f"The string hole must be {c:.0f} mm or less.")
        a = np.linspace(0, 2 * math.pi, max(24, int(math.pi * STRING_HOLE / 1.5)) + 1)   # no tiny steps for the laser to crawl through
        pc.add("cut", STRING_HOLE / 2 * np.column_stack([np.cos(a), np.sin(a)]))
    pieces.append(pc); parts.append(("star", cut)); warn += w; n_notch += nn

    for name, cut in parts:
        xs, ys = np.array(cut.minimum_rotated_rectangle.exterior.coords).T
        narrow = min(math.hypot(xs[1] - xs[0], ys[1] - ys[0]), math.hypot(xs[2] - xs[1], ys[2] - ys[1]))
        if narrow > FABRIC_WIDTH:
            warn.append(f"The {name} piece does not fit the {FABRIC_WIDTH:.0f} mm fabric.")
    sheets = nest_sheets(pieces)
    fits = all(x[4] for x in sheets)
    ew, eh = sheets[0][2], sheets[0][3]
    if not fits:
        warn.append(f"The nested pieces need {ew:.0f} x {eh:.0f} mm and will not fit the laser bed in one go.")
    edge = float(np.hypot(*np.diff(arms[0].edge, axis=0).T).sum())
    info = dict(web=w_web, neck=c - 2 * w_web, tip_max=t_max, geo=geo, warnings=warn, c=c, edge=edge, n_notch=n_notch, sheets=[(x[2], x[3]) for x in sheets], laser_extent=(ew, eh), fits_bed=fits, pieces=len(pieces),
                hg_edge=HG.L, hg_centre=HG.S_centre, hg_overlap=HG.overlap,
                sizes=[(n, g.bounds[2] - g.bounds[0], g.bounds[3] - g.bounds[1]) for n, g in parts])
    return pieces, info


def report(info):
    L = ["SIX-FINGER POLYP: flat pattern numbers (millimetres)", "", "Settings:"]
    L += [f"  {k:<20} {v:g}" for k, v in settings().items()]
    c, t = info["c"], FINGER_TIP_WIDTH
    L += ["", "Results:",
          f"  Body                            {HEIGHT:g} mm tall, two halves; {DIAMETER_BOTTOM:g} mm across at the bottom, {MID_DIAMETER:g} at the neck, {DIAMETER_TOP:g} at the finger bases",
          f"  Fingers                         6, each {FINGER_LENGTH:g} mm long; about {2 * info['neck'] / math.pi:.0f} mm across at the neck and {2 * t / math.pi:.0f} mm at the tip when inflated",
          f"  Webbing                         {info['web']:.0f} mm radius between fingers; widest tip that keeps seam allowances apart: {info['tip_max']:.0f} mm",
          f"  Finger seam                     {info['edge']:.0f} mm per finger, {6 * info['edge'] / 1000:.2f} m in all",
          f"  Side seams                      2 of {info['hg_edge']:.0f} mm (middle of a half {info['hg_centre']:.0f} mm; the neck arcs overlap {info['hg_overlap']:.0f} mm, so expect some bunching)"]
    for n, w, h in info["sizes"]:
        L.append(f"  {n.capitalize():<31} cut size {w:.0f} x {h:.0f} mm")
    if "inflated" in info:
        z = info["inflated"]
        L.append(f"  Simulated inflated size         {z['height']:.0f} mm tall, {z['width']:.0f} mm across at the widest (fabric stretch in the simulation {100 * z['stretch']:.1f}%)")
    L += [f"  String hole                     " + (f"{STRING_HOLE:g} mm across, middle of the star" if STRING_HOLE > 0 else "none"),
          f"  Match notches                   {info['n_notch']}",
          f"  Laser sheets                    {len(info['sheets'])} ({', '.join(f'{w:.0f} x {h:.0f} mm' for w, h in info['sheets'])}): " + ("fits" if info["fits_bed"] else "DOES NOT FIT"), ""]
    L += ["Checks:"] + (["  " + w for w in info["warnings"]] or ["  none"])
    return "\n".join(L)


# ----------------------------------------------------------------------------- layout and drawing
def piece_box(p):
    a = np.vstack([a for k, a, t in p.items if k == "cut"])
    return a.min(axis=0), a.max(axis=0)


def layout(pieces):
    """Offsets (dx, dy) of each piece, and the title position, packed in rows. Returns {name: (dx, dy, tx, ty)}."""
    gap, title_h = 30.0, 22.0
    boxes = [piece_box(p) for p in pieces]
    sizes = [b[1] - b[0] for b in boxes]
    limit = max(sizes[0][0], sum(s[0] for s in sizes[1:]) + gap * (len(sizes) - 2))
    place = {}
    x, y, rowh = 0.0, title_h, 0.0
    for p, (lo, hi), sz in zip(pieces, boxes, sizes):
        if x > 0 and x + sz[0] > limit + 1e-6:
            x, y, rowh = 0.0, y + rowh + gap + title_h, 0.0
        place[p.name] = (x - lo[0], y - lo[1], x, y - 6)
        x += sz[0] + gap
        rowh = max(rowh, sz[1])
    return place


def title(name):
    return {"half1": "HALF 1 (cut 1): fingers 1-3. Sew P and Q edges to half 2",
            "half2": "HALF 2 (cut 1): fingers 4-6",
            "star": "STAR (cut 1): inner faces. Sew each arm to the finger with the same number"}[name]


def _fits(w, h):
    a, b = LASER_BED_LONG - 10.0, LASER_BED_SHORT - 10.0
    return (w <= a and h <= b) or (w <= b and h <= a)


def _nest_one(pieces):
    """Pack these pieces close on one sheet (see six_nest.py). Returns (pieces, transforms or None, width, height, fits)."""
    import six_nest
    from shapely.geometry import Polygon as _P
    from shapely.validation import make_valid as _mv
    shapes = {p.name: [a for k, a, t in p.items if k == "cut"][0] for p in pieces}
    tr = six_nest.nest(shapes, NEST_GAP, (LASER_BED_LONG - 10.0, LASER_BED_SHORT - 10.0))
    # check the real outlines really are at least (nearly) the gap apart; if not, give up on nesting
    polys = {n: _mv(_P(six_nest.apply(shapes[n], tr[n]))) for n in shapes}
    names = list(polys)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if polys[names[i]].distance(polys[names[j]]) < min(NEST_GAP, 2.0) * 0.5 and NEST_GAP > 0:
                tr = None
    place = layout(pieces)
    allp = np.vstack([six_nest.apply(a, tr[p.name]) if tr else a + np.array(place[p.name][:2])
                      for p in pieces for k, a, t in p.items if k == "cut"])
    w, h = float(np.ptp(allp[:, 0])), float(np.ptp(allp[:, 1]))
    return pieces, tr, w, h, _fits(w, h)


def nest_sheets(pieces):
    """The pieces on as few laser sheets as they fit on: all on one if possible, otherwise largest first, each onto the first
    sheet with room. A piece too big for the bed by itself can't be split, so then everything is shown on one sheet."""
    key = (NEST_GAP, LASER_BED_SHORT, LASER_BED_LONG, id(pieces[0]))
    cached = getattr(pieces[0], "_nest", None)
    if cached and cached[0] == key:
        return cached[1]
    sheets = [_nest_one(pieces)]
    if not sheets[0][4] and len(pieces) > 1:
        def area(p):
            a = [a for k, a, t in p.items if k == "cut"][0]
            return float(np.prod(np.ptp(a, axis=0)))
        split = []
        for p in sorted(pieces, key=area, reverse=True):
            for i, sheet in enumerate(split):
                trial = _nest_one(sheet[0] + [p])
                if trial[4]:
                    split[i] = trial
                    break
            else:
                alone = _nest_one([p])
                if not alone[4]:
                    split = None
                    break
                split.append(alone)
        if split:
            sheets = split
    pieces[0]._nest = (key, sheets)
    return sheets


def export_items(pieces, detailed, sheet=0):
    """Everything an export file draws, at true size in mm, y pointing down, shifted so the drawing starts 10 mm in from
    the corner. detailed=False keeps only the cut lines (what the laser follows): one closed outline per piece, with the pieces
    nested close together (turned as needed); the Detailed view keeps its readable layout.
    Returns (items, width, height); items are (kind, points, text) with kind cut / sew / mark / label / title."""
    tr = None
    if not detailed:
        pieces, tr = nest_sheets(pieces)[sheet][:2]           # only what is on this laser sheet
    place = layout(pieces)
    items = []
    for p in pieces:
        dx, dy, tx, ty = place[p.name]
        for k, a, t in p.items:
            if k != "cut" and not detailed:
                continue
            if tr is not None:
                import six_nest
                items.append((k, six_nest.apply(a, tr[p.name]), t))
            else:
                items.append((k, a + np.array([dx, dy]), t))
        if detailed:
            items.append(("title", np.array([[tx, ty]]), title(p.name)))
    allp = np.vstack([a for k, a, t in items])
    lo = allp.min(axis=0) - 10.0
    hi = allp.max(axis=0) + 10.0
    if detailed:
        hi[0] = max(hi[0], lo[0] + 90.0)
    items = [(k, a - lo, t) for k, a, t in items]
    return items, float(hi[0] - lo[0]), float(hi[1] - lo[1])


def write_svg(path, pieces, detailed, sheet=0):
    items, w, h = export_items(pieces, detailed, sheet)
    style = {"cut": 'stroke="#d00000" stroke-width="0.5" fill="none"',
             "sew": 'stroke="#1d4ed8" stroke-width="0.4" stroke-dasharray="3 2" fill="none"',
             "mark": 'stroke="#777" stroke-width="0.4" stroke-dasharray="1.2 3" fill="none"'}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.2f}mm" height="{h:.2f}mm" viewBox="0 0 {w:.3f} {h:.3f}">',
           "<!-- Units are millimetres, true size. " + ("Red = cut, blue dashed = sew line, grey dotted = solid band edge. Squares are alignment tabs. -->"
                                                       if detailed else "Only the cut lines. -->")]
    for k, a, t in items:
        if k == "label":
            out.append(f'<text x="{a[0][0]:.2f}" y="{a[0][1] + 1.8:.2f}" font-size="5" text-anchor="middle" font-family="sans-serif" fill="#d00000">{t}</text>')
        elif k == "title":
            out.append(f'<text x="{a[0][0]:.2f}" y="{a[0][1]:.2f}" font-size="9" font-family="sans-serif" fill="#555">{t}</text>')
        else:
            out.append(f'<polyline points="{" ".join(f"{x:.3f},{y:.3f}" for x, y in a)}" {style[k]}/>')
    out.append("</svg>")
    with open(path, "w") as f:
        f.write("\n".join(out))


def write_pdf(path, pieces, detailed, sheet=0):
    """True-size PDF: the page is exactly as big as the drawing (1 PDF point = 1/72 inch), no grid, no scales.
    Laser version: black 0.001 in lines, nothing else."""
    items, w, h = export_items(pieces, detailed, sheet)
    fig = plt.figure(figsize=(w / 25.4, h / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w); ax.set_ylim(h, 0); ax.axis("off")
    fig.patch.set_visible(False)                      # no white background rectangle for the laser software to pick up
    sty = {"cut": ("#d00000", "-", 0.5) if detailed else ("#000000", "-", 0.001 * 72), "sew": ("#1d4ed8", (0, (4, 3)), 0.4), "mark": ("#777777", ":", 0.4)}
    for k, a, t in items:
        if k == "label":
            ax.text(a[0][0], a[0][1], t, fontsize=5, ha="center", va="center", color="#d00000")
        elif k == "title":
            ax.text(a[0][0], a[0][1], t, fontsize=7, ha="left", va="baseline", color="#555555")
        else:
            c_, ls, lw = sty[k]
            ax.plot(a[:, 0], a[:, 1], color=c_, ls=ls, lw=lw, solid_capstyle="butt")
    fig.savefig(path, format="pdf")
    plt.close(fig)


def write_dxf(path, pieces, detailed, sheet=0):
    """Laser/CAD file, true size, units = millimetres. Plain ASCII DXF (R12 style), no extra libraries.
    Layer CUT (one closed outline per piece, the single-line snips between fingers, the string hole); detailed adds SEW, MARK, LABELS, TITLES. The y axis points up."""
    items, w, h = export_items(pieces, detailed, sheet)
    code = []

    def put(c, v):
        code.append(f"{c}\n{v}")

    ents = []
    for k, a, t in items:
        if k == "label" or k == "title":
            ents.append(("LABELS" if k == "label" else "TITLES", "text", a[0], t))
            continue
        closed = len(a) > 3 and np.allclose(a[0], a[-1])
        layer = {"cut": "CUT", "sew": "SEW", "mark": "MARK"}[k]
        ents.append((layer, "poly", a[:-1] if closed else a, closed))
    put(0, "SECTION"); put(2, "HEADER")
    put(9, "$ACADVER"); put(1, "AC1009")
    put(9, "$INSUNITS"); put(70, 4)                                     # 4 = millimetres
    put(9, "$MEASUREMENT"); put(70, 1)                                  # 1 = metric
    put(9, "$EXTMIN"); put(10, "0.0"); put(20, f"{-h:.4f}"); put(30, 0)
    put(9, "$EXTMAX"); put(10, f"{w:.4f}"); put(20, "0.0"); put(30, 0)
    put(0, "ENDSEC")
    layers = {"CUT": 1, "SEW": 5, "MARK": 8, "LABELS": 1, "TITLES": 8}
    put(0, "SECTION"); put(2, "TABLES"); put(0, "TABLE"); put(2, "LAYER"); put(70, len(layers))
    for nm, col in layers.items():
        put(0, "LAYER"); put(2, nm); put(70, 0); put(62, col); put(6, "CONTINUOUS")
    put(0, "ENDTAB"); put(0, "ENDSEC")
    put(0, "SECTION"); put(2, "ENTITIES")
    for layer, kind, g, extra in ents:
        if kind == "text":
            put(0, "TEXT"); put(8, layer); put(10, f"{g[0]:.4f}"); put(20, f"{-g[1]:.4f}"); put(30, 0)
            put(40, 5 if layer == "LABELS" else 9); put(1, extra)
            if layer == "LABELS":
                put(72, 1); put(11, f"{g[0]:.4f}"); put(21, f"{-g[1]:.4f}"); put(31, 0)
        else:
            put(0, "POLYLINE"); put(8, layer); put(66, 1); put(70, 1 if extra else 0)
            for x, y in g:
                put(0, "VERTEX"); put(8, layer); put(10, f"{x:.4f}"); put(20, f"{-y:.4f}"); put(30, 0)
            put(0, "SEQEND"); put(8, layer)
    put(0, "ENDSEC"); put(0, "EOF")
    with open(path, "w") as f:
        f.write("\n".join(code) + "\n")


BG = "#1c1b1a"            # the dark background of the previews in the app (exports for the laser are not affected)


def _axes(ax):
    ax.set_aspect("equal")
    ax.grid(alpha=.12, color="#ffffff")
    ax.set_xlabel("mm", color="#bbbbbb"); ax.set_ylabel("mm", color="#bbbbbb")
    sx = ax.secondary_xaxis("top", functions=(lambda v: v / 25.4, lambda v: v * 25.4)); sx.set_xlabel("inches", color="#bbbbbb")
    sy = ax.secondary_yaxis("right", functions=(lambda v: v / 25.4, lambda v: v * 25.4)); sy.set_ylabel("inches", color="#bbbbbb")
    for a in (ax, sx, sy):
        a.tick_params(colors="#aaaaaa")
    for sp in ax.spines.values():
        sp.set_color("#555555")


def draw_preview(path, pieces, detailed):
    """The flat-pattern preview for the app, as a dark-background SVG (vector, so it stays sharp when zoomed). Lines keep a
    constant thickness on screen when zoomed. Detailed = every line and label; laser view = cut lines only."""
    import re
    matplotlib.rcParams["svg.fonttype"] = "none"
    beds = []                                               # (left, top, width, height, label) of each laser bed drawn
    if detailed:
        items, w, h = export_items(pieces, True)
    else:
        items, w, top = [], 0.0, 0.0
        count = len(nest_sheets(pieces))
        for k in range(count):
            part, pw, ph = export_items(pieces, False, k)
            bw_, bh_ = (LASER_BED_LONG, LASER_BED_SHORT) if (pw - 20) >= (ph - 20) else (LASER_BED_SHORT, LASER_BED_LONG)
            items += [(kind, a + [0.0, top], t) for kind, a, t in part]
            label = f"laser bed {LASER_BED_SHORT:g} x {LASER_BED_LONG:g} mm"
            beds.append((5.0, 5.0 + top, bw_, bh_, f"sheet {k + 1} of {count}, {label}" if count > 1 else label))
            w = max(w, pw, 10 + bw_)
            top += max(ph, 10 + bh_) + 20.0
        h = top - 20.0
    fig = plt.figure(figsize=(14, max(4.0, 14 * h / w + 1.3)), facecolor=BG)
    ax = fig.add_subplot(111, facecolor=BG)
    col = {"cut": ("#ff6a5c", "-", 1.2), "sew": ("#6aa7e8", "--", 1.0), "mark": ("#999999", ":", 1.0)}
    for k, a, t in items:
        if k == "label":
            ax.text(a[0][0], a[0][1], t, fontsize=6, ha="center", va="center", color="#ff9a8f")
        elif k == "title":
            ax.text(a[0][0], a[0][1], t, fontsize=8, color="#d0d0d0")
        else:
            ax.plot(a[:, 0], a[:, 1], color=col[k][0], ls=col[k][1], lw=col[k][2])
    for x, y, bw_, bh_, label in beds:
        ax.plot([x, x + bw_, x + bw_, x, x], [y, y, y + bh_, y + bh_, y], color="#8fd18f", ls=(0, (6, 4)), lw=1.0)
        ax.text(x + 5, y + bh_ - 4, label, fontsize=8, color="#8fd18f", va="bottom")
    xmax, ymax = w, h
    ax.set_xlim(0, xmax); ax.set_ylim(ymax, 0)
    _axes(ax)
    fig.tight_layout()
    fig.savefig(path, format="svg", facecolor=BG)
    plt.close(fig)
    with open(path) as f:
        svg = f.read()
    svg = re.sub(r'(<path [^>]*?style=")', r'\1vector-effect: non-scaling-stroke; ', svg)
    with open(path, "w") as f:
        f.write(svg)


def make(out, name="six-finger"):
    os.makedirs(out, exist_ok=True)
    pieces, info = build()
    for old in os.listdir(out):                              # extra sheets left from other settings
        if re.fullmatch(re.escape(name) + r"-outline\d\.(svg|pdf|dxf)", old):
            os.remove(os.path.join(out, old))
    for ext, fn in (("svg", write_svg), ("pdf", write_pdf), ("dxf", write_dxf)):
        fn(os.path.join(out, f"{name}-detailed.{ext}"), pieces, True)
        for k in range(len(nest_sheets(pieces))):            # sheet 2 is ...-outline2, and so on
            fn(os.path.join(out, f"{name}-outline{k + 1 if k else ''}.{ext}"), pieces, False, k)
    draw_preview(os.path.join(out, "preview-detailed.svg"), pieces, True)
    draw_preview(os.path.join(out, "preview-outline.svg"), pieces, False)
    import six_inflate
    X, F, bits, size = six_inflate.inflate(info["geo"])
    info["inflated"] = size
    six_inflate.draw(os.path.join(out, "picture-3d.png"), X, F, bits, BG)
    with open(os.path.join(out, "mesh.json"), "w") as f:
        json.dump(dict(v=np.round(X, 1).tolist(), f=F.tolist(), s=bits.tolist()), f, separators=(",", ":"))
    text = report(info)
    with open(os.path.join(out, name + ".txt"), "w") as f:
        f.write(text + "\n")
    return info, text


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default="out")
    ap.add_argument("--name", default="six-finger")
    a = ap.parse_args()
    apply_overrides(os.environ.get("SIXFINGER"))
    info, text = make(a.out, a.name)
    print(text)


if __name__ == "__main__":
    main()
