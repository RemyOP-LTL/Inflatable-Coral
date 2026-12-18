"""Flat pattern for the cone worm: TWO IDENTICAL HALVES with the fringe built in, joined by lap seams.

The shape (all lengths in millimetres): a cone cut off flat at the tip, split down two sides (straight, or twisted round the cone).
Each half has:
  * edge B (fringe edge): the stitch line, a few mm of overlap beyond it, then the wavy round-ended fringe, held together by a
    thin sacrificial strip that is cut off after sewing.
  * edge A (under edge): the stitch line, an underlap that hides inside, and tiny air holes just inside the outside face, under the
    other half's fringe, so the air blows that fringe out.
  * pin holes on both stitch lines at matching places (groups of 1, 2, 3) to line the lap seam up, with wash-away tape.
  * a normal seam allowance across the flat tip (sewn last, straight across like a pillowcase, allowance turned in).
  * the cuff: part of the half (default), or a separate band (normal seam).
The two halves are the same piece: half A's fringe lies over half B's holed edge and the other way round.

Outputs, in the folder given with --out:
  <name>-detailed.pdf/.svg/.dxf   every line (cut, stitch lines, labels), true size in mm
  <name>-outline.pdf/.svg/.dxf    only the cut lines for the laser (outlines, fringe gaps, air and pin holes), true size in mm
  <name>.png, <name>-outline.png  the two previews, <name>-3d.png the inflated picture, <name>.txt the numbers and checks

Run:  python3 spiral_cone.py --out some-folder
Change a setting without editing the file:   CONE="LENGTH=300,TWIST_ON=1" python3 spiral_cone.py ...
"""
import argparse
import math
import os
import re
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from shapely.geometry import LineString, MultiPoint, Point, Polygon
from shapely.ops import substring

# ----------------------------------------------------------------------------- settings (millimetres)
LENGTH = 250.0              # height from the cuff line to the flat tip
BASE_DIAMETER = 130.0       # at the cuff line (the tube fit)
TIP_DIAMETER = 30.0         # ASSUMED. At the flat tip (sewn straight across, so the flat end is pi/2 times this wide)
CUFF_HEIGHT = 50.0          # height of the cuff below the cuff line
CUFF_IN_STRIP = 1           # 1 = the cuff is part of each half (it continues the cone and flares). 0 = separate band
CUFF_DIAMETER = 130.0       # separate cuff only: diameter at its open end
TWIST_ON = 0                # 1 = the two seams twist round the cone
TWIST_DEG = 90.0            # ASSUMED. How far the seams turn between the cuff line and the tip, in degrees
SEAM = 12.0                 # normal seam allowance (tip, and cuff band)
UNDERLAP = 12.0             # the holed edge reaches this far past its stitch line, inside
LAP_OVER = 5.0              # ASSUMED. The fringe half reaches this far past the stitch line before the slits start
FRILL_START = 30.0          # ASSUMED. Fringe starts this far up from the cuff line
FRILL_END_FROM_TIP = 20.0   # ASSUMED. Fringe stops this far below the tip
FRILL_LENGTH = 60.0         # how far the fringe strands reach
FRINGE_WIDTH = 6.0          # width of one strand
FRILL_WAVE = 3.0            # wave height of the slits (0 = straight). Strand tips are round
FRILL_WAVE_LENGTH = 40.0
SACRIFICE_STRIP_WIDTH = 2.0       # strip across the strand tips, cut off after sewing (0 = none)
SACRIFICE_CONNECTOR_WIDTH = 1.5
SACRIFICE_CONNECTOR_LENGTH = 1.5
AIR_HOLE_DIAMETER = 0.5     # 0 = no air holes
AIR_HOLE_SPACING = 6.0      # ASSUMED
AIR_HOLE_OFFSET = 9.0       # ASSUMED. From the under edge's stitch line, onto the outside face
PIN_HOLE_DIAMETER = 1.5     # alignment holes on the stitch lines (0 = none)
PIN_SPACING = 40.0          # ASSUMED. One station about every this many mm
TAB_COUNT = 4               # tabs sticking out of the under (non-fringe) edge of each half, evenly spaced (0 = none)
TAB_SIZE = 12.0             # tab width along the edge (same as the sea anemone)
TAB_LENGTH = 12.0           # how far a tab reaches past the cut edge
FABRIC_WIDTH = 1473.2       # ASSUMED usable fabric width, 58 in (bought in inches)
LASER_BED_SHORT = 609.6     # laser bed, short side (24 in)
LASER_BED_LONG = 914.4      # laser bed, long side (36 in)

NAMES = ["LENGTH", "BASE_DIAMETER", "TIP_DIAMETER", "CUFF_HEIGHT", "CUFF_IN_STRIP", "CUFF_DIAMETER", "TWIST_ON", "TWIST_DEG", "SEAM",
         "UNDERLAP", "LAP_OVER", "FRILL_START", "FRILL_END_FROM_TIP", "FRILL_LENGTH", "FRINGE_WIDTH", "FRILL_WAVE", "FRILL_WAVE_LENGTH",
         "SACRIFICE_STRIP_WIDTH", "SACRIFICE_CONNECTOR_WIDTH", "SACRIFICE_CONNECTOR_LENGTH", "AIR_HOLE_DIAMETER", "AIR_HOLE_SPACING",
         "AIR_HOLE_OFFSET", "PIN_HOLE_DIAMETER", "PIN_SPACING", "TAB_COUNT", "TAB_SIZE", "TAB_LENGTH", "FABRIC_WIDTH", "LASER_BED_SHORT", "LASER_BED_LONG"]


def settings():
    return {k: globals()[k] for k in NAMES}


def apply_overrides(text):
    for part in (text or "").split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            if k.strip() in NAMES:
                globals()[k.strip()] = float(v)


# ----------------------------------------------------------------------------- the cone and its two seams
class Cone:
    def __init__(self):
        self.L = LENGTH
        self.r0, self.r1 = BASE_DIAMETER / 2, TIP_DIAMETER / 2
        if not (5 <= self.r1 < self.r0 - 2):
            raise SystemExit("The tip must be at least 10 mm across and narrower than the cuff line.")
        if LENGTH < 60:
            raise SystemExit("The cone must be at least 60 mm long.")
        self.built_in = bool(CUFF_IN_STRIP)
        self.zmin = -CUFF_HEIGHT if self.built_in else 0.0
        slant = math.hypot(self.L, self.r0 - self.r1)
        self.k = slant / self.L                              # mm along the surface per mm of height
        self.sing = (self.r0 - self.r1) / slant
        if self.rho(self.L) < SEAM + 5:
            raise SystemExit("The tip is too small for this seam allowance on a cone this slender: make the tip wider or the allowance smaller.")
        self.twist = math.radians(TWIST_DEG) if TWIST_ON else 0.0
        self.mid = self.twist / 2 + math.pi / 2               # angle that is drawn pointing straight down the page
        ext = 2.5 * (SEAM + 30.0) / self.k                    # extra height past both ends (generous: twisted edges cross the end arcs at a slant), trimmed off later
        self.zg = np.linspace(self.zmin - ext, min(self.L + ext, self.L + (self.rho(self.L) - 4) / self.k), 1600)
        P = self.flat(self.theta_a(self.zg), self.zg)
        s = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(P, axis=0).T))])
        self.sg = s - float(np.interp(self.zmin, self.zg, s))   # arclength along a stitch line, 0 at the bottom of the piece
        T = np.gradient(P, axis=0)
        self.T = T / np.linalg.norm(T, axis=1, keepdims=True)
        N = np.column_stack([-self.T[:, 1], self.T[:, 0]])
        ahead = self.flat(self.theta_a(self.zg) + 0.01, self.zg) - P
        N *= np.where((N * ahead).sum(axis=1, keepdims=True) >= 0, 1.0, -1.0)   # normal toward increasing angle
        self.N = N
        self.P = {0: P, 1: self.flat(self.theta_a(self.zg) + math.pi, self.zg)}
        Tb = np.gradient(self.P[1], axis=0)
        Tb /= np.linalg.norm(Tb, axis=1, keepdims=True)
        Nb = np.column_stack([-Tb[:, 1], Tb[:, 0]])
        ahead = self.flat(self.theta_a(self.zg) + math.pi + 0.01, self.zg) - self.P[1]
        Nb *= np.where((Nb * ahead).sum(axis=1, keepdims=True) >= 0, 1.0, -1.0)
        self.Nn = {0: N, 1: Nb}
        kap = np.abs(np.gradient(np.unwrap(np.arctan2(self.T[:, 1], self.T[:, 0]))) / np.maximum(np.gradient(s), 1e-9))
        self.kappa = float(kap.max())                         # tightest curve of a stitch line (0 for straight seams)
        self.s_total = float(np.interp(self.L, self.zg, self.sg))

    def radius(self, z):
        return self.r0 + (self.r1 - self.r0) * np.asarray(z) / self.L

    def rho(self, z):
        return (self.r0 - np.asarray(z) * (self.r0 - self.r1) / self.L) / self.sing

    def theta_a(self, z):
        """Angle round the cone of the under-edge seam (A) at height z. The fringe seam (B) is half a turn further."""
        return self.twist * np.asarray(z, dtype=float) / self.L

    def phi(self, theta):
        return math.pi / 2 - (np.asarray(theta) - self.mid) * self.sing

    def flat(self, theta, z):
        rho, phi = self.rho(z), self.phi(theta)
        return np.column_stack([np.atleast_1d(rho * np.cos(phi)), np.atleast_1d(rho * np.sin(phi))])

    def s_of_z(self, z):
        return float(np.interp(z, self.zg, self.sg))

    def z_of_s(self, s):
        return float(np.interp(s, self.sg, self.zg))

    def at(self, edge, s, y):
        """Flat position(s) `y` mm from stitch line `edge` (0 = A, 1 = B) at arclength s, toward increasing angle."""
        s = np.atleast_1d(np.asarray(s, dtype=float))
        y = np.broadcast_to(np.asarray(y, dtype=float), s.shape)
        P, N = self.P[edge], self.Nn[edge]
        p = np.column_stack([np.interp(s, self.sg, P[:, 0]), np.interp(s, self.sg, P[:, 1])])
        n = np.column_stack([np.interp(s, self.sg, N[:, 0]), np.interp(s, self.sg, N[:, 1])])
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        return p + n * y[:, None]


def circle(c, d):
    n = int(min(64, max(12, 8 * d)))
    a = np.linspace(0, 2 * math.pi, n + 1)
    return np.column_stack([c[0] + d / 2 * np.cos(a), c[1] + d / 2 * np.sin(a)])


def densify(pts, step=1.5):
    out = [np.asarray(pts[0], float)]
    for q in pts[1:]:
        a, q = out[-1], np.asarray(q, float)
        d = float(np.hypot(*(q - a)))
        if d < 1e-9:
            continue
        n = max(1, int(math.ceil(d / step)))
        out += [a + (q - a) * i / n for i in range(1, n + 1)]
    return np.array(out)


class Piece:
    def __init__(self, name):
        self.name, self.items = name, []

    def add(self, kind, pts, text=None):
        self.items.append((kind, np.asarray(pts, float), text))


# ----------------------------------------------------------------------------- the fringe, drawn flat as a strip
def fringe(length, n, F):
    """The fringe in strip coordinates: x along the seam (0..length), y out from where the slits start (0..F, strip beyond).
    Returns (outer path from (0, 0) to (length, 0), list of closed gap loops). Same construction as the sea anemone frill."""
    strand = length / n
    r_end = strand / 2
    y_e = F - r_end
    if y_e < 2:
        raise SystemExit("The fringe is too short for its round ends: make it longer or the strands narrower.")
    ramp = min(10.0, 0.35 * y_e)
    ys = np.linspace(0, y_e, max(24, math.ceil(y_e / 1.5)))

    def smooth(u):
        u = np.clip(u, 0, 1)
        return u * u * (3 - 2 * u)
    wave = FRILL_WAVE * smooth(ys / ramp) * smooth((y_e - ys) / ramp) * np.sin(2 * math.pi * ys / max(FRILL_WAVE_LENGTH, 5.0))

    def curve(k):
        return np.column_stack([k * strand + wave, ys]).tolist()
    cxs = [(j + 0.5) * strand for j in range(n)]

    def arc(j, a0, a1, m=10):
        return [[cxs[j] + r_end * math.cos(a), y_e + r_end * math.sin(a)] for a in np.linspace(a0, a1, m)]
    holes = []
    if SACRIFICE_STRIP_WIDTH <= 0:
        path = curve(0)
        for j in range(n):
            path += arc(j, math.pi, 0.0, 28)
            c = curve(j + 1)
            path += (c[::-1] + c) if j < n - 1 else c[::-1]          # each slit down and back up (doubled)
        return path, holes
    cw, gap, sw = SACRIFICE_CONNECTOR_WIDTH, SACRIFICE_CONNECTOR_LENGTH, SACRIFICE_STRIP_WIDTH
    if cw <= 0 or gap <= 0:
        raise SystemExit("The sacrificial strip's bridges need a width and a length above zero (or set the strip width to 0).")
    if cw > 0.9 * strand:
        raise SystemExit("The bridges must be narrower than a fringe strand (about 90% of its width at most).")
    d = cw / 2
    y_c = y_e + math.sqrt(r_end ** 2 - d ** 2)
    y_s, y_b = F + gap, F + gap + sw
    a_r = math.acos(d / r_end)
    path = curve(0) + arc(0, math.pi, math.pi - a_r) + [[cxs[0] - d, y_c], [cxs[0] - d, y_s]]
    path += [[-FRILL_WAVE, y_s], [-FRILL_WAVE, y_b], [length + FRILL_WAVE, y_b], [length + FRILL_WAVE, y_s]]
    path += [[cxs[n - 1] + d, y_s], [cxs[n - 1] + d, y_c]] + arc(n - 1, a_r, 0.0) + curve(n)[::-1]
    for j in range(n - 1):
        h = [[cxs[j] + d, y_s], [cxs[j] + d, y_c]] + arc(j, a_r, 0.0)
        h += curve(j + 1)[::-1] + curve(j + 1)
        h += arc(j + 1, math.pi, math.pi - a_r) + [[cxs[j + 1] - d, y_c], [cxs[j + 1] - d, y_s], [cxs[j] + d, y_s]]
        holes.append(h)
    return path, holes


# ----------------------------------------------------------------------------- build
def annulus(r_in, r_out):
    return Point(0, 0).buffer(r_out, 720).difference(Point(0, 0).buffer(r_in, 720))


def cuff_band(warn):
    """The separate cuff: one band (a cylinder or a short cone), one side seam, allowance on the sides and top, none on the open end."""
    rb, rt, H = CUFF_DIAMETER / 2, BASE_DIAMETER / 2, CUFF_HEIGHT
    if rb < 10 or H < 5:
        raise SystemExit("The separate cuff needs a height of at least 5 mm and a diameter of at least 20 mm.")
    l = math.hypot(H, rt - rb)
    if abs(rt - rb) < 0.05:
        w = 2 * math.pi * rt
        stitch = np.array([[0, H], [0, 0], [w, 0], [w, H]])                 # y = 0 is the top (sewn to the halves)
        cut = np.array([[-SEAM, -SEAM], [w + SEAM, -SEAM], [w + SEAM, H], [-SEAM, H], [-SEAM, -SEAM]])
    else:
        ang = 2 * math.pi * abs(rt - rb) / l
        R_t = rt * l / abs(rt - rb)
        R_b = rb * l / abs(rt - rb)
        a = np.linspace(-ang / 2, ang / 2, 240) + math.pi / 2
        top = np.column_stack([R_t * np.cos(a), R_t * np.sin(a)])
        bot = np.column_stack([R_b * np.cos(a), R_b * np.sin(a)])
        sew_poly = Polygon(np.vstack([top, bot[::-1]]))
        lim = Point(0, 0).buffer(R_b, 720)
        body = sew_poly.buffer(SEAM, join_style=2)
        body = body.difference(lim) if R_b < R_t else body.intersection(lim)     # nothing past the open end
        if body.geom_type != "Polygon":
            body = max(body.geoms, key=lambda g: g.area)
        stitch = np.vstack([bot[0], top, bot[-1]])
        cut = np.array(body.exterior.coords)
        if R_b < R_t:                                                      # keep the top (sewn) edge at the top of the page
            stitch, cut = stitch * np.array([1, -1]), cut * np.array([1, -1])
    pc = Piece("cuff")
    pc.add("cut", cut)
    pc.add("sew", stitch)                                                  # sides and top only: the open end is not sewn
    return pc


def build():
    c = Cone()
    warn = []
    if not (0 <= FRILL_START < LENGTH - 30):
        raise SystemExit("The fringe must start between the cuff line and 30 mm below the tip.")
    if FRILL_END_FROM_TIP < 0 or LENGTH - FRILL_END_FROM_TIP - FRILL_START < 20:
        raise SystemExit("The fringe needs at least 20 mm between where it starts and ends.")
    if LAP_OVER < 1 or UNDERLAP < 3:
        raise SystemExit("The lap needs at least 1 mm past the stitch line on the fringe half and 3 mm on the under half.")
    s0, s1 = c.s_of_z(FRILL_START), c.s_of_z(LENGTH - FRILL_END_FROM_TIP)
    flen = s1 - s0
    n = max(1, round(flen / max(FRINGE_WIDTH, 1.0)))
    strand = flen / n
    reach = LAP_OVER + FRILL_LENGTH + (SACRIFICE_CONNECTOR_LENGTH + SACRIFICE_STRIP_WIDTH if SACRIFICE_STRIP_WIDTH > 0 else 0)
    if c.kappa * reach > 0.6:
        raise SystemExit("The seams twist too hard for a fringe this long: the strands would run into each other. Use less twist or a shorter fringe.")
    # --- the body: between the under edge (A, pushed out by the underlap) and the fringe edge (B, pushed out by the lap),
    #     cut off by the tip arc (plus seam allowance) and the bottom arc
    s_all = c.sg
    a_line = c.at(0, s_all, -UNDERLAP)
    b_line = c.at(1, s_all, LAP_OVER)
    r_in = float(c.rho(LENGTH)) - SEAM
    r_out = float(c.rho(c.zmin)) + (0.0 if c.built_in else SEAM)
    body = Polygon(np.vstack([a_line, b_line[::-1]])).buffer(0).intersection(annulus(r_in, r_out))
    if body.geom_type != "Polygon":
        body = max(body.geoms, key=lambda g: g.area)
    # --- tabs on the under edge, evenly spaced from the bottom edge to the tip stitch line
    n_tab = int(round(TAB_COUNT))
    if n_tab > 0:
        if TAB_SIZE <= 0 or TAB_LENGTH <= 0:
            raise SystemExit("Tabs need a width and a length above zero (or set the number of tabs to 0).")
        if c.s_total / n_tab < 1.2 * TAB_SIZE:
            raise SystemExit("The tabs do not fit along the edge: use fewer or narrower tabs.")
        for i in range(n_tab):
            s = c.s_total * (i + 0.5) / n_tab
            ss_ = np.linspace(s - TAB_SIZE / 2, s + TAB_SIZE / 2, 9)
            tab = Polygon(np.vstack([c.at(0, ss_, 1.0 - UNDERLAP), c.at(0, ss_, -UNDERLAP - TAB_LENGTH)[::-1]]))   # overlaps the edge by 1 mm
            body = body.union(tab)
        if body.geom_type != "Polygon":
            body = max(body.geoms, key=lambda g: g.area)
    if body.interiors:
        warn.append("The half's outline touches itself. Use less twist, a smaller underlap or a wider tip.")
    # --- the fringe, mapped onto edge B and spliced into the outline
    path, holes = fringe(flen, n, FRILL_LENGTH)

    def to_flat(strip):
        q = densify(strip)
        return c.at(1, s0 + q[:, 0], LAP_OVER + q[:, 1])
    fp = to_flat(path)
    ring = LineString(body.exterior.coords)
    d0, d1 = ring.project(Point(*c.at(1, s0, LAP_OVER)[0])), ring.project(Point(*c.at(1, s1, LAP_OVER)[0]))
    lo, hi = sorted((d0, d1))
    inner = list(substring(ring, lo, hi).coords)
    outer = list(substring(ring, hi, ring.length).coords) + list(substring(ring, 0, lo).coords)
    keep = outer if abs(LineString(inner).length - flen) < abs(LineString(outer).length - flen) else inner
    end = np.array(keep[-1])
    if np.hypot(*(end - fp[0])) > np.hypot(*(end - fp[-1])):
        fp = fp[::-1]
    k_ = np.array(keep)
    near = (np.hypot(*(k_ - fp[0]).T) < 0.8) | (np.hypot(*(k_ - fp[-1]).T) < 0.8)   # the joins: the fringe path brings its own end points
    k_ = k_[~near]
    loop = np.vstack([k_, fp])
    loop = loop[np.r_[True, np.hypot(*np.diff(loop, axis=0).T) > 1e-6]]           # no doubled-up points
    loop = np.vstack([loop, loop[0]])
    half = Piece("half")
    half.add("cut", loop)
    for hp in holes:
        half.add("cut", to_flat(hp))
    # --- air holes on the under edge, under the other half's fringe
    n_air = 0
    if AIR_HOLE_DIAMETER > 0:
        if AIR_HOLE_OFFSET < LAP_OVER + 1:
            raise SystemExit(f"The air holes must sit more than {LAP_OVER + 1:g} mm from the stitch line, or the other half covers them.")
        if AIR_HOLE_SPACING < AIR_HOLE_DIAMETER + 1:
            raise SystemExit("The air holes are too close together.")
        for s in np.arange(s0 + AIR_HOLE_SPACING / 2, s1, AIR_HOLE_SPACING):
            half.add("cut", circle(c.at(0, s, AIR_HOLE_OFFSET)[0], AIR_HOLE_DIAMETER))
            n_air += 1
    # --- pin holes on both stitch lines, at the same places: groups of 1, 2, 3, 1, 2, 3 ...
    n_pin_st = 0
    if PIN_HOLE_DIAMETER > 0:
        if PIN_SPACING < 15:
            raise SystemExit("Pin hole stations need to be at least 15 mm apart.")
        k = max(1, int((c.s_total - 30) // PIN_SPACING) + 1)
        for i, s in enumerate(np.linspace(15, c.s_total - 15, k + 1 if k > 1 else 2)):
            cnt = i % 3 + 1
            for j in range(cnt):
                sj = s + (j - (cnt - 1) / 2) * 4.0
                for edge in (0, 1):
                    half.add("cut", circle(c.at(edge, sj, 0.0)[0], PIN_HOLE_DIAMETER))
            n_pin_st += 1
    # --- stitch lines, cuff line, labels
    ss = np.linspace(0, c.s_total, 400)
    half.add("sew", c.at(0, ss, 0.0))
    half.add("sew", c.at(1, ss, 0.0))

    def arc(z):
        th = np.linspace(float(c.theta_a(z)), float(c.theta_a(z)) + math.pi, 200)
        return c.flat(th, np.full_like(th, z))
    half.add("sew", arc(LENGTH))
    if c.built_in:
        half.add("mark", arc(0.0))
    else:
        half.add("sew", arc(0.0))
    sm = c.s_total * 0.45
    half.add("label", c.at(0, sm, 26.0), "A: under edge")
    half.add("label", c.at(1, sm, -26.0), "B: fringe edge")
    second = Piece("half2")
    second.items = list(half.items)
    pieces = [half, second]
    if not c.built_in:
        pieces.append(cuff_band(warn))
    # --- numbers and checks
    pts = np.vstack([a for k_, a, t in half.items if k_ == "cut"])
    size = np.ptp(pts, axis=0)
    hull = np.array(MultiPoint(loop).convex_hull.exterior.coords)           # tightest rectangle round the half: try every half degree
    boxes = [np.ptp(hull @ np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]), axis=0) for a in np.radians(np.arange(0, 90, 0.5))]
    best = min(boxes, key=lambda b: b[0] * b[1])
    sides = sorted([float(best[0]), float(best[1])])
    if sides[0] > FABRIC_WIDTH:
        warn.append(f"A half is {sides[0]:.0f} mm across and does not fit the {FABRIC_WIDTH / 25.4:.0f} in fabric.")
    if FRILL_LENGTH > math.pi * float(c.radius(LENGTH - FRILL_END_FROM_TIP)):
        warn.append("The fringe is longer than half way round the cone near its top, so it reaches past the other seam there (soft fringe, may be fine).")
    info = dict(warnings=warn, F=FRILL_LENGTH, strand=strand, n_slits=n, s0=s0, s1=s1, frill_len=flen, seam_total=c.s_total,
                turns=abs(c.twist) / (2 * math.pi), half_angle=math.degrees(math.asin(c.sing)), bbox=(float(size[0]), float(size[1])),
                tight=(sides[0], sides[1]), n_air=n_air, n_pin=n_pin_st, tip_flat=math.pi * TIP_DIAMETER / 2,
                d_open=2 * float(c.radius(c.zmin)) if c.built_in else CUFF_DIAMETER, pieces=len(pieces))
    cut = Polygon(loop)
    sheets = nest_sheets(cut, pieces)
    info["sheets"] = [_size(group) for group in sheets]
    info["fits_bed"] = all(_fits(*z) for z in info["sheets"])
    if not info["fits_bed"]:
        info["warnings"].append("A piece is too big for the laser bed, so it can't be cut in one go.")
    return c, cut, pieces, info


def report(info):
    L = ["CONE WORM, TWO HALVES: flat pattern numbers (millimetres)", "", "Settings:"]
    L += [f"  {k:<28} {v:g}" for k, v in settings().items()]
    L += ["", "Results:",
          f"  Pieces to cut                 2 identical halves" + ("" if CUFF_IN_STRIP else " + 1 cuff band"),
          f"  Each half, cut size           box {info['bbox'][0]:.0f} x {info['bbox'][1]:.0f} mm, tightest rectangle {info['tight'][0]:.0f} x {info['tight'][1]:.0f} mm",
          f"  Seam length (each side)       {info['seam_total']:.0f} mm from the bottom edge to the tip stitch line",
          f"  Cone half-angle               {info['half_angle']:.1f} deg",
          "  Seams                         " + (f"twisted {TWIST_DEG:g} deg from the cuff line to the tip" if TWIST_ON else "straight"),
          f"  Flat tip                      sewn straight across, {info['tip_flat']:.0f} mm wide, {SEAM:g} mm allowance turned in",
          f"  Fringe (each half)            {info['frill_len']:.0f} mm of seam, {info['n_slits']} strands {info['strand']:.1f} mm wide, {info['F']:.0f} mm long",
          f"  Lap seam                      {UNDERLAP:g} mm underlap, {LAP_OVER:g} mm past the stitch line on the fringe half",
          f"  Tabs (each half)              " + (f"{int(round(TAB_COUNT))} on the under edge, {TAB_SIZE:g} x {TAB_LENGTH:g} mm" if TAB_COUNT >= 0.5 else "none"),
          f"  Air holes (each half)         " + (f"{info['n_air']} of {AIR_HOLE_DIAMETER:g} mm, {AIR_HOLE_OFFSET:g} mm from the stitch line" if info["n_air"] else "none"),
          f"  Pin holes                     " + (f"{info['n_pin']} stations on each stitch line (groups of 1, 2, 3), {PIN_HOLE_DIAMETER:g} mm" if info["n_pin"] else "none"),
          "  Cuff                          " + (f"part of each half, {CUFF_HEIGHT:g} mm tall, {info['d_open']:.0f} mm across at the open end"
                                              if CUFF_IN_STRIP else f"separate band {CUFF_HEIGHT:g} mm tall, {CUFF_DIAMETER:g} mm at the open end, {BASE_DIAMETER:g} mm at the top"),
          ""]
    L[-1:-1] = [f"  Laser sheets                    {len(info['sheets'])} ({', '.join(f'{w:.0f} x {h:.0f} mm' for w, h in info['sheets'])}): " + ("fits" if info["fits_bed"] else "DOES NOT FIT")]
    L += ["Checks:"] + (["  " + w for w in info["warnings"]] or ["  none"])
    return "\n".join(L)


# ----------------------------------------------------------------------------- layout and drawing
def bounds(p):
    a = np.vstack([a for k, a, t in p.items])
    return a[:, 0].min(), a[:, 1].min(), a[:, 0].max(), a[:, 1].max()


def layout(pieces):
    """Offsets (dx, dy) of each piece on the sheet: the two halves side by side, the cuff band underneath."""
    place, x, ymax = {}, 0.0, 0.0
    for p in pieces:
        x0, y0, x1, y1 = bounds(p)
        if p.name == "cuff":
            place[p.name] = (-x0, ymax + 25.0 - y0)
        else:
            place[p.name] = (x - x0, -y0)
            x += x1 - x0 + 12.0
            ymax = max(ymax, y1 - y0)
    return place


TITLES = {"half": "HALF 1 (cut 2, identical)", "half2": "HALF 2", "cuff": "CUFF BAND (cut 1)"}


def _size(group):
    """Width and height of these pieces' cut lines, laid out together."""
    place = layout(group)
    a = np.vstack([a + np.array(place[p.name]) for p in group for k, a, t in p.items if k == "cut"])
    return float(np.ptp(a[:, 0])), float(np.ptp(a[:, 1]))


def _fits(w, h):
    a, b = LASER_BED_LONG - 10.0, LASER_BED_SHORT - 10.0
    return (w <= a and h <= b) or (w <= b and h <= a)


def nest_sheets(cut, pieces):
    """Which pieces go on which laser sheet: all on one if they fit, otherwise each onto the first sheet with room. A piece
    too big for the bed by itself can't be split, so then everything stays on one sheet."""
    if _fits(*_size(pieces)):
        return [pieces]
    sheets = []
    for p in pieces:
        if not _fits(*_size([p])):
            return [pieces]
        for group in sheets:
            if _fits(*_size(group + [p])):
                group.append(p)
                break
        else:
            sheets.append([p])
    return sheets


def export_items(cut, pieces, detailed, sheet=0):
    """Everything an export file draws, at true size in mm, y pointing down, shifted so the drawing starts 10 mm in from the corner.
    detailed=False keeps only the cut lines. Returns (items, width, height); kinds are cut / sew / mark / label / title."""
    if not detailed:
        pieces = nest_sheets(cut, pieces)[sheet]            # only what is on this laser sheet
    place = layout(pieces)
    items = []
    for p in pieces:
        dx, dy = place[p.name]
        for k, a, t in p.items:
            if k != "cut" and not detailed:
                continue
            items.append((k, a + np.array([dx, dy]), t))
        if detailed:
            x0, y0, x1, y1 = bounds(p)
            items.append(("title", np.array([[x0 + dx, y0 + dy - 6]]), TITLES[p.name]))
    allp = np.vstack([a for k, a, t in items])
    lo = allp.min(axis=0) - 10.0
    hi = allp.max(axis=0) + 10.0
    items = [(k, a - lo, t) for k, a, t in items]
    return items, float(hi[0] - lo[0]), float(hi[1] - lo[1])


def write_svg(path, cut, pieces, detailed, sheet=0):
    items, w, h = export_items(cut, pieces, detailed, sheet)
    style = {"cut": 'stroke="#d00000" stroke-width="0.5" fill="none"',
             "sew": 'stroke="#1d4ed8" stroke-width="0.4" stroke-dasharray="3 2" fill="none"',
             "mark": 'stroke="#777" stroke-width="0.4" stroke-dasharray="1.2 3" fill="none"'}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.2f}mm" height="{h:.2f}mm" viewBox="0 0 {w:.3f} {h:.3f}">',
           "<!-- Units are millimetres, true size. " + ("Red = cut, blue dashed = sew line, grey dotted = cuff line. Squares are alignment tabs. -->"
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


def write_pdf(path, cut, pieces, detailed, sheet=0):
    """True-size PDF: the page is exactly as big as the drawing (1 PDF point = 1/72 inch = 0.3528 mm), no margins
    added by the program, no grid, no scales. Laser version: black 0.001 in lines, nothing else."""
    items, w, h = export_items(cut, pieces, detailed, sheet)
    fig = plt.figure(figsize=(w / 25.4, h / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w); ax.set_ylim(h, 0); ax.axis("off")
    fig.patch.set_visible(False)                      # no white background rectangle for the laser software to pick up
    # laser PDF: pure black, 0.001 in wide (= 0.072 pt), which is the line the cutter software expects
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


def write_dxf(path, cut, pieces, detailed, sheet=0):
    """Laser/CAD file, true size, units = millimetres. Plain ASCII DXF (R12 style), no extra libraries.
    Layer CUT (one closed outline per piece); detailed adds SEW, MARK, LABELS, TITLES.
    The y axis points up (the SVG/PDF one points down), so it looks the same as on the page."""
    items, w, h = export_items(cut, pieces, detailed, sheet)
    code = []

    def put(c, v):
        code.append(f"{c}\n{v}")

    ents = []
    for k, a, t in items:
        if k == "label" or k == "title":
            ents.append(("LABELS" if k == "label" else "TITLES", "text", a[0], t))
            continue
        closed = len(a) > 3 and np.allclose(a[0], a[-1])
        layer = {"cut": "CUT" if closed else "SLITS", "sew": "SEW", "mark": "MARK"}[k]
        ents.append((layer, "poly", a[:-1] if closed else a, closed))
    put(0, "SECTION"); put(2, "HEADER")
    put(9, "$ACADVER"); put(1, "AC1009")
    put(9, "$INSUNITS"); put(70, 4)                                     # 4 = millimetres
    put(9, "$MEASUREMENT"); put(70, 1)                                  # 1 = metric
    put(9, "$EXTMIN"); put(10, "0.0"); put(20, f"{-h:.4f}"); put(30, 0)
    put(9, "$EXTMAX"); put(10, f"{w:.4f}"); put(20, "0.0"); put(30, 0)
    put(0, "ENDSEC")
    layers = {"CUT": 1, "SLITS": 1, "SEW": 5, "MARK": 8, "LABELS": 1, "TITLES": 8}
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


def draw_png_outline(path, cut, pieces):
    """Preview of the laser view: the flat pieces and only their cut lines (axes in mm and inches to read sizes)."""
    _draw(path, cut, pieces, False)


def _draw(path, cut, pieces, detailed):
    beds = []                                               # (left, top, width, height, label) of each laser bed drawn
    if detailed:
        items, w, h = export_items(cut, pieces, True)
    else:
        items, w, top = [], 0.0, 0.0
        count = len(nest_sheets(cut, pieces))
        for k in range(count):
            part, pw, ph = export_items(cut, pieces, False, k)
            bw_, bh_ = (LASER_BED_LONG, LASER_BED_SHORT) if (pw - 20) >= (ph - 20) else (LASER_BED_SHORT, LASER_BED_LONG)
            items += [(kind, a + [0.0, top], t) for kind, a, t in part]
            label = f"laser bed {LASER_BED_SHORT:g} x {LASER_BED_LONG:g} mm"
            beds.append((5.0, 5.0 + top, bw_, bh_, f"sheet {k + 1} of {count}, {label}" if count > 1 else label))
            w = max(w, pw, 10 + bw_)
            top += max(ph, 10 + bh_) + 20.0
        h = top - 20.0
    fig = plt.figure(figsize=(12, max(5.0, 12 * h / w + 1.4)))
    ax = fig.add_subplot(111)
    col = {"cut": ("#d00000", "-", 0.8), "sew": ("#1d4ed8", "--", 0.8), "mark": ("#777", ":", 1.0)}
    for k, a, t in items:
        if k == "label":
            ax.text(a[0][0], a[0][1], t, fontsize=7, ha="center", va="center", color="#444")
        elif k == "title":
            ax.text(a[0][0], a[0][1], t, fontsize=8, color="#444")
        else:
            ax.plot(a[:, 0], a[:, 1], color=col[k][0], ls=col[k][1], lw=col[k][2])
    for x, y, bw_, bh_, label in beds:
        ax.plot([x, x + bw_, x + bw_, x, x], [y, y, y + bh_, y + bh_, y], color="#2a8a3a", ls=(0, (6, 4)), lw=1.0)
        ax.text(x + 5, y + bh_ - 4, label, fontsize=8, color="#2a8a3a", va="bottom")
    ax.set_xlim(0, w); ax.set_ylim(h, 0); ax.set_aspect("equal"); ax.grid(alpha=.2)
    ax.set_xlabel("mm"); ax.set_ylabel("mm")
    sx = ax.secondary_xaxis("top", functions=(lambda v: v / 25.4, lambda v: v * 25.4)); sx.set_xlabel("inches")
    sy = ax.secondary_yaxis("right", functions=(lambda v: v / 25.4, lambda v: v * 25.4)); sy.set_ylabel("inches")
    ax.set_title("Red = cut, blue dashed = stitch lines. Pin holes on the stitch lines line the lap seam up." if detailed
                 else "Laser cut view: only the lines the laser follows", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def draw_picture(path, c, info):
    """The inflated 3D picture: white fabric on the dark background."""
    import cone_3d
    BG = "#1c1b1a"
    fig = plt.figure(figsize=(8, 9.5), facecolor=BG)
    ax = fig.add_axes([0, 0, 1, 1], facecolor=BG)
    Q, greys, n_body = cone_3d.mesh(c, info["F"], info["strand"], info["n_slits"], FRILL_WAVE, FRILL_WAVE_LENGTH, info["s0"], info["s1"],
                                    CUFF_HEIGHT, CUFF_DIAMETER)
    cone_3d.write_mesh(os.path.splitext(path)[0] + ".bin", Q, greys)     # the same patches, for spinning in the page
    cone_3d.draw(ax, Q, greys, n_body)
    fig.savefig(path, dpi=130, facecolor=BG)
    plt.close(fig)


def make(out, name="spiral-cone"):
    os.makedirs(out, exist_ok=True)
    c, cut, pieces, info = build()
    for old in os.listdir(out):                              # extra sheets left from other settings
        if re.fullmatch(re.escape(name) + r"-outline\d\.(svg|pdf|dxf)", old):
            os.remove(os.path.join(out, old))
    for ext, fn in (("svg", write_svg), ("pdf", write_pdf), ("dxf", write_dxf)):
        fn(os.path.join(out, f"{name}-detailed.{ext}"), cut, pieces, True)
        for k in range(len(nest_sheets(cut, pieces))):       # sheet 2 is ...-outline2, and so on
            fn(os.path.join(out, f"{name}-outline{k + 1 if k else ''}.{ext}"), cut, pieces, False, k)
    draw_png_outline(os.path.join(out, name + "-outline.png"), cut, pieces)
    _draw(os.path.join(out, name + ".png"), cut, pieces, True)
    draw_picture(os.path.join(out, name + "-3d.png"), c, info)
    text = report(info)
    with open(os.path.join(out, name + ".txt"), "w") as f:
        f.write(text + "\n")
    return info, text


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default="out")
    ap.add_argument("--name", default="spiral-cone")
    a = ap.parse_args()
    apply_overrides(os.environ.get("CONE"))
    info, text = make(a.out, a.name)
    print(text)


if __name__ == "__main__":
    main()
