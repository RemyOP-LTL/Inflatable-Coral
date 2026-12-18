"""Flat sewing pattern for the ORIGINAL five-finger polyp (design polyp-5-taper), for the Five Finger app.

The shape maths is taken unchanged from ../fabric-pattern/make_pattern.py (which works in inches); this file adds the
app's millimetre settings and the Detailed / Laser cut exports. check_original.py compares the two.

What it makes: one piece, half a finger with its bit of cuff and its slice of the top. Cut 5 as drawn and 5 mirrored.

Run:  python3 five_finger.py --out some-folder
Change a setting:  FIVEFINGER="FINGER_LENGTH=200,GUIDE=1" python3 five_finger.py ...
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
from shapely.geometry import LineString, Polygon
from shapely.ops import substring, unary_union

IN = 25.4

# ----------------------------------------------------------------------------- settings (millimetres, degrees)
# The defaults are the original polyp-5-taper, which was designed in inches.
SET = dict(
    TUBE_DIAMETER=5.0 * IN,     # the tube the cuff slides over
    EASE=0.5 * IN,              # extra room round the tube, added to the circumference
    CUFF_HEIGHT=3.0 * IN,
    HEM=1.0 * IN,               # extra at the bottom of the cuff, folded up
    FINGERS=5,
    FINGER_LENGTH=8.5 * IN,     # crotch to tip, on the flat piece
    TAPER_FULLNESS=0.6,         # 0 = straight cone sides, higher = fuller before the point
    SPLAY=45.0,                 # degrees the fingers lean out
    TURN_LENGTH=1.5 * IN,       # distance above the crotch over which they turn out
    SEAM=0.375 * IN,
    GUIDE=1,                    # string guides: 0 = none (polyp-5-taper), 1 = tabs, 2 = continuous tunnel
    TAB_SEAMS=2,                # tabs on: 1 = inner seam only, 2 = both seams of each finger
    TUNNEL_WIDTH=0.25 * IN,
    TAB_WIDTH=0.375 * IN,
    TAB_OUT=0.25 * IN,          # "tab length": how far a tab sticks out past the seam allowance
    TAB_COUNT=0,                # 0 = automatic: about one every TAB_SPACING, never fewer than 3
    TAB_SPACING=3.0 * IN,
    TAB_MARGIN=1.0 * IN,
    NOTCH_DEPTH=7.5,            # relief notches cut into the seam allowance, so it doesn't bunch in motion (0 = none)
    NOTCH_SPACING=20.0,         # about this far apart along the finger and top edges
    SCALE=1.0,                  # scale model: every length is multiplied by this
    LASER_BED_SHORT=609.6,
    LASER_BED_LONG=914.4,
    NEST_GAP=3.0,
)
NAMES = list(SET)
LENGTHS = ["TUBE_DIAMETER", "EASE", "CUFF_HEIGHT", "FINGER_LENGTH", "TURN_LENGTH", "SEAM", "HEM", "TUNNEL_WIDTH",
           "TAB_WIDTH", "TAB_OUT", "TAB_SPACING", "TAB_MARGIN"]

# these geometry values (inches) are filled in by configure(); the inflation view reads them too
TUBE_DIAMETER = EASE = CUFF_HEIGHT = FINGER_LENGTH = TURN_LENGTH = SEAM = HEM = 0.0
TUNNEL_WIDTH = TAB_WIDTH = TAB_OUT = TAB_SPACING = TAB_MARGIN = 0.0
SCALE, SPLAY, TAPER_FULLNESS, TUNNEL, TAB_COUNT, TAB_SEAMS = 1.0, 45.0, 0.6, 0, 0, 2
FINGERS = THUMBS = 5
CIRC = W0 = TRI_DEPTH = TUNNEL_SEAM = THUMB_LENGTH = 0.0


def configure(values=None):
    """Turn the millimetre settings (SET, plus any given here) into the inch values the shape maths uses."""
    v = dict(SET)
    for k, x in (values or {}).items():
        if k not in SET:
            raise SystemExit(f"Unknown setting {k}. Known: {', '.join(NAMES)}")
        v[k] = float(x)
    if not 3 <= v["FINGERS"] <= 8:
        raise SystemExit("Fingers must be between 3 and 8.")
    if v["SCALE"] <= 0:
        raise SystemExit("Scale must be more than 0.")
    if min(v["NOTCH_SPACING"], v["CUFF_HEIGHT"], v["SEAM"], v["TUNNEL_WIDTH"], v["TAB_WIDTH"], v["TAB_OUT"], v["TAB_SPACING"], v["TURN_LENGTH"]) <= 0:
        raise SystemExit("Cuff height, turn length, seam allowance and the tab sizes must be more than 0.")
    if v["TUBE_DIAMETER"] < 20 or v["FINGER_LENGTH"] <= v["TURN_LENGTH"]:
        raise SystemExit("The tube must be at least 20 mm, and the finger longer than the turn length.")
    g = globals()
    for n in LENGTHS:
        g[n] = v[n] / IN * v["SCALE"]
    g.update(SCALE=v["SCALE"], SPLAY=v["SPLAY"], TAPER_FULLNESS=v["TAPER_FULLNESS"], TUNNEL=int(v["GUIDE"]),
             TAB_COUNT=int(v["TAB_COUNT"]), TAB_SEAMS=int(v["TAB_SEAMS"]), FINGERS=int(v["FINGERS"]), THUMBS=int(v["FINGERS"]))
    circ = math.pi * TUBE_DIAMETER + EASE
    w0 = circ / FINGERS
    if w0 <= 0.2:
        raise SystemExit("The cuff is too small for that much negative ease.")
    g.update(CIRC=circ, W0=w0, TRI_DEPTH=(w0 / 2) / math.tan(math.pi / FINGERS), TUNNEL_SEAM=TUNNEL_WIDTH + SEAM,
             THUMB_LENGTH=FINGER_LENGTH)
    return v


def apply_overrides(text):
    out = {}
    for part in filter(None, (text or "").split(",")):
        k, x = part.split("=")
        out[k.strip().upper()] = float(x)
    return out


# ----------------------------------------------------------------------------- shape maths (inches), as in make_pattern.py
def finger_half_width(s):
    """Half the flat width of the finger at distance s above the crotch."""
    u = np.clip(np.asarray(s, float) / FINGER_LENGTH, 0, 1)
    return W0 / 2 * (1 - u) * (1 + TAPER_FULLNESS * u)


def thumb_outline(n=240):
    """Sewing line of the finger: left base corner, up, over the tip, down to the right base corner."""
    u = np.linspace(0, 1, n)
    s = FINGER_LENGTH * (1 - (1 - u) ** 1.6)          # closer points near the tip
    h = finger_half_width(s)
    left = np.column_stack([-h, s])
    right = np.column_stack([h[::-1], s[::-1]])
    return np.vstack([left, right[1:]])


def _bend_angle(s):
    """3D lean of the finger centre line away from vertical (radians), at distance s."""
    s = np.asarray(s, float)
    th = math.radians(SPLAY)
    up = th * np.sin(np.pi / 2 * np.clip(s / TURN_LENGTH, 0, 1)) ** 2
    back = th * np.cos(np.pi / 2 * np.clip((s - TURN_LENGTH) / (FINGER_LENGTH - TURN_LENGTH), 0, 1)) ** 2
    return np.where(s < TURN_LENGTH, up, back)


def bend(pts):
    """Curve the finger part of the piece (y > 0). A half-tube bent by angle a needs the flat piece bent by 2a/pi."""
    if SPLAY == 0:
        return pts
    grid = np.linspace(0, FINGER_LENGTH, 2001)
    phi = 2 / math.pi * _bend_angle(grid)
    ds = np.diff(grid)
    tx, ty = -np.sin(phi), np.cos(phi)
    cx = np.concatenate([[0], np.cumsum((tx[1:] + tx[:-1]) / 2 * ds)])
    cy = np.concatenate([[0], np.cumsum((ty[1:] + ty[:-1]) / 2 * ds)])
    x, y = pts[:, 0], pts[:, 1]
    yy = np.clip(y, 0, FINGER_LENGTH)
    p = np.interp(yy, grid, phi)
    bx = np.interp(yy, grid, cx) + x * np.cos(p)
    by = np.interp(yy, grid, cy) + x * np.sin(p)
    return np.where((y > 0)[:, None], np.column_stack([bx, by]), pts)


def close(*parts):
    p = np.vstack(parts)
    return np.vstack([p, p[:1]])


def piece_b(extra=0.0):
    """The sewing line. Left of the middle: a strip of cuff. Right: half a triangle reaching the centre of the top."""
    return close(bend(thumb_outline()),
                 [(W0 / 2, -TRI_DEPTH), (0, 0), (0, -CUFF_HEIGHT - extra), (-W0 / 2, -CUFF_HEIGHT - extra)])


def v_slash(cut):
    """The seam allowances fill the narrow V, so the cut line stops short of the crotch. The slash line from the bottom
    of the cut V up to the crotch dot."""
    inside = cut[(cut[:, 0] > 0.05 * SCALE) & (cut[:, 0] < W0 / 2 - 0.05 * SCALE) &
                 (cut[:, 1] < -0.2 * SCALE) & (cut[:, 1] > -CUFF_HEIGHT)]
    if not len(inside):
        raise SystemExit("These sizes leave no room for the slash at the crotch. Use a smaller seam allowance or a longer cuff.")
    tip = inside[np.argmax(inside[:, 1])]
    return np.array([tip, (0, 0)])


def tip_index(outline):
    return (len(outline) + 1) // 2 - 1              # the outline goes left edge, tip, right edge


def tunnel_path():
    """The string seam: from the fingertip down the inner edge, then down the triangle's straight edge to the centre."""
    o = bend(thumb_outline())
    return np.vstack([o[tip_index(o):], [(W0 / 2, -TRI_DEPTH)]])


def _tunnel_allowance_path(lead=0.4):
    o = bend(thumb_outline())
    tip = tip_index(o)
    back = np.cumsum(np.hypot(*np.diff(o[:tip + 1], axis=0).T)[::-1])
    i = tip - int(np.searchsorted(back, lead)) - 1
    return np.vstack([o[i:tip], tunnel_path()])


def length_of(line):
    return float(np.hypot(*np.diff(line, axis=0).T).sum())


def outer_path():
    """The finger's outer edge, from the crotch level up to the fingertip (this way round, "outward" is on the left)."""
    o = bend(thumb_outline())
    return o[:tip_index(o) + 1]


def _spaced(length):
    """Tab centres, as distances from the fingertip, along a finger edge of this length."""
    m = min(TAB_MARGIN, length / 4)
    n = TAB_COUNT if TAB_COUNT else max(3, int(round((length - 2 * m) / TAB_SPACING)) + 1)
    return np.linspace(m, length - m, n) if n > 1 else np.array([length / 2])


def tab_centres():
    """Distances along the inner (string) seam from the fingertip."""
    o = bend(thumb_outline())
    return _spaced(length_of(o[tip_index(o):]))


def outer_tab_centres():
    return _spaced(length_of(outer_path())) if TAB_SEAMS == 2 else np.array([])


def tab_pieces():
    """The bit of sewing line under each tab: inner seam first, then the outer seam."""
    inner = LineString(tunnel_path())
    out = [substring(inner, c - TAB_WIDTH / 2, c + TAB_WIDTH / 2) for c in tab_centres()]
    outer = LineString(outer_path())
    out += [substring(outer, outer.length - c - TAB_WIDTH / 2, outer.length - c + TAB_WIDTH / 2) for c in outer_tab_centres()]
    return out


def stitch_lines():
    """Second stitch lines: one per tab, or one long one, or none."""
    if TUNNEL == 1:
        return [np.array(t.offset_curve(TUNNEL_WIDTH, join_style=2, mitre_limit=3.0).coords) for t in tab_pieces()]
    if TUNNEL == 2:
        return [np.array(LineString(tunnel_path()).offset_curve(TUNNEL_WIDTH, join_style=2, mitre_limit=3.0).coords)]
    return []


def cut_line():
    base = piece_b(HEM - SEAM)
    cut = Polygon(base).buffer(SEAM, join_style=2, mitre_limit=3.0)
    if TUNNEL == 2:
        wide = LineString(_tunnel_allowance_path()).buffer(TUNNEL_SEAM, cap_style=2, join_style=3, single_sided=True)
        cut = cut.union(wide.buffer(0))
    elif TUNNEL == 1:
        for t in tab_pieces():
            cut = cut.union(t.buffer(SEAM + TAB_OUT, cap_style=2, join_style=2, mitre_limit=3.0, single_sided=True).buffer(0))
    if cut.geom_type != "Polygon":
        raise SystemExit("The cut outline falls apart with these sizes.")
    return np.array(cut.exterior.coords)


# ----------------------------------------------------------------------------- pieces (millimetres, y pointing down)
class Piece:
    def __init__(self, name, mirrored=False):
        self.name, self.mirrored, self.items = name, mirrored, []

    def add(self, kind, pts, text=None):
        a = np.atleast_2d(np.asarray(pts, float)) * [-IN if self.mirrored else IN, -IN]
        self.items.append((kind, a, text))


def _point_along(line, d):
    """Point and unit direction at distance d along a polyline."""
    seg = np.diff(line, axis=0)
    L = np.hypot(*seg.T)
    keep = L > 1e-9
    a, seg, L = line[:-1][keep], seg[keep], L[keep]
    end = np.cumsum(L)
    i = min(int(np.searchsorted(end, d)), len(L) - 1)
    t = seg[i] / L[i]
    return a[i] + t * (d - (end[i] - L[i])), t


NOTCH_KEEP = 1.5 / IN            # uncut fabric always left between a notch and the stitching


def notch_points():
    """Where the notches go: (edge, point on the sewing line, outward direction). Evenly spaced along the edges that move
    (finger and top edges); the cuff sits on the tube, so it only gets the crotch and hem-fold marks. Every seam joins a
    piece to its mirror image, so they also pair up."""
    o = bend(thumb_outline())
    tip = tip_index(o)
    spacing = SET_NOW["NOTCH_SPACING"] / IN * SCALE
    out = []

    def add(edge, line, d):
        p, t = _point_along(line, d)
        out.append((edge, p, t, np.array([-t[1], t[0]])))          # outward: left of the direction of travel

    def spread(edge, line):
        L = length_of(line)
        k = max(2, int(round(L / spacing)))
        for i in range(1, k):
            add(edge, line, L * i / k)

    left = np.array([(-W0 / 2, -CUFF_HEIGHT - HEM), (-W0 / 2, 0.0)])
    right = np.array([(W0 / 2, 0.0), (W0 / 2, -TRI_DEPTH)])
    mid = np.array([(0.0, 0.0), (0.0, -CUFF_HEIGHT - HEM)])
    hyp = np.array([(W0 / 2, -TRI_DEPTH), (0.0, 0.0)])
    spread("outer", o[:tip + 1])
    spread("inner", o[tip:])
    spread("triangle outer", right)
    spread("triangle V", hyp)
    add("crotch", left, HEM + CUFF_HEIGHT - 1e-6)
    add("crotch", right, 1e-6)
    add("hem fold", left, HEM)                                     # marks where the hem folds up
    add("hem fold", mid, CUFF_HEIGHT)
    return out


def cut_notches(cut):
    """Cut the V notches into the cut outline. Returns (outline, how many were cut, the usual depth in inches)."""
    want = min(SET_NOW["NOTCH_DEPTH"] / IN * SCALE, SEAM - NOTCH_KEEP)
    if want < 0.02:
        return cut, 0, 0.0
    shape = Polygon(cut)
    tabs = tab_pieces() if TUNNEL == 1 else []
    vs = []
    for edge, p, t, n in notch_points():
        ray = LineString([p, p + n * (SEAM + TUNNEL_SEAM + 0.5)]).intersection(shape.exterior)
        if ray.is_empty:
            continue
        pts = np.array([g.coords[0] for g in getattr(ray, "geoms", [ray])])
        out_to_cut = float(min((pts - p) @ n))
        keep = NOTCH_KEEP + (TUNNEL_WIDTH if TUNNEL == 2 and edge in ("inner", "triangle outer") else 0.0)
        depth = min(want, out_to_cut - keep)                         # never into the stitching or the cord tunnel
        if depth < 0.04:
            continue
        half = depth * math.tan(math.radians(20))
        if any(tab.distance(LineString([p, p + n * SEAM])) < half * 1.3 for tab in tabs):
            continue                                                  # no notch in a string tab
        e = p + n * out_to_cut
        apex, base = e - n * depth, e + n * 0.3 * depth
        vs.append(Polygon([apex, base + t * half * 1.3, base - t * half * 1.3]))
    cutout = shape.difference(unary_union(vs))
    if cutout.geom_type != "Polygon":
        raise SystemExit("The notches cut the piece apart. Use a smaller notch depth.")
    return np.array(cutout.exterior.coords), len(vs), want


def make_piece(name, mirrored, cut, slash, label):
    pc = Piece(name, mirrored)
    outline, n_cut, _ = cut_notches(cut)
    pc.add("cut", outline)
    pc.add("cut", slash)
    pc.add("sew", piece_b())
    for line in stitch_lines():
        pc.add("stitch", line)
    pc.add("label", [(-W0 / 4, -CUFF_HEIGHT / 2)], label)
    if TUNNEL:
        ends = tunnel_path()[[0, -1]]
        for p in ends:
            a = np.linspace(0, 2 * math.pi, 25)
            pc.add("mark", p + 0.06 * SCALE * np.column_stack([np.cos(a), np.sin(a)]))
    a = np.linspace(0, 2 * math.pi, 25)                                          # the crotch dot
    pc.add("mark", 0.05 * SCALE * np.column_stack([np.cos(a), np.sin(a)]))
    if not n_cut:                                                                # match triangles on the cut line
        for x, d in ((-W0 / 2 - SEAM, 1.0), (W0 / 2 + SEAM, -1.0)):
            h_ = 0.14 * SCALE
            pc.add("mark", [(x, -h_), (x + d * h_ * 1.5, 0.0), (x, h_), (x, -h_)])
    gx, y0, y1, h = -0.7 * W0 / 3.24, -0.85 * CUFF_HEIGHT, -0.1 * CUFF_HEIGHT, 0.12 * SCALE     # grain arrow up the cuff
    for pts in ([(gx, y0), (gx, y1)], [(gx - h / 2, y0 + h), (gx, y0), (gx + h / 2, y0 + h)],
                [(gx - h / 2, y1 - h), (gx, y1), (gx + h / 2, y1 - h)]):
        pc.add("mark", pts)
    pc.add("label", [(gx, y1 + 0.2 * SCALE)], "grain")
    return pc


SET_NOW = dict(SET)


def build(values=None):
    global SET_NOW
    SET_NOW = configure(values)
    cut = cut_line()
    slash = v_slash(cut)
    sew = piece_b()
    warn = []
    if not LineString(bend(thumb_outline())).is_simple:
        warn.append("The turn is too sharp for this finger width: the flat outline folds over itself. Use less lean or a longer turn.")
    a = make_piece("A", False, cut, slash, "A")
    b = make_piece("B", True, cut, slash, "B")
    pieces = [a, b]
    _, n_notch, notch_depth = cut_notches(cut)

    o = bend(thumb_outline())
    tip = tip_index(o)
    outer = length_of(o[:tip + 1])
    inner = length_of(o[tip:])
    tri_edge = float(np.hypot(*(np.array([W0 / 2, -TRI_DEPTH]) - o[-1])))
    top_v = math.hypot(W0 / 2, TRI_DEPTH)
    seams = dict(outer=CUFF_HEIGHT + float(np.hypot(*(o[0] - [-W0 / 2, 0.0]))) + outer, inner=inner + tri_edge,
                 finger_outer=outer, finger_inner=inner, tri_edge=tri_edge, v_top=top_v, v_cuff=CUFF_HEIGHT)
    info = dict(warnings=warn, circ=CIRC, w0=W0, seams=seams, cut_w=float(np.ptp(cut[:, 0])), cut_h=float(np.ptp(cut[:, 1])),
                cut_area=Polygon(cut).area, tabs=[float(c) for c in tab_centres()] if TUNNEL == 1 else [],
                outer_tabs=[float(c) for c in outer_tab_centres()] if TUNNEL == 1 else [],
                string=length_of(tunnel_path()), pieces=2 * FINGERS, notches=n_notch, notch_depth=notch_depth)
    sheets = nest_sheets(pieces)
    info["sheets"] = [(w, h) for _, w, h, _ in sheets]
    info["fits_bed"] = all(s[3] for s in sheets)
    if not info["fits_bed"]:
        ew, eh = info["sheets"][0]
        warn.append(f"The pieces will not fit the laser bed, even spread over several sheets ({ew:.0f} x {eh:.0f} mm all together).")
    return pieces, info


def report(info):
    s = info["seams"]
    mm = lambda inch: f"{inch * IN:.0f} mm ({inch:.2f} in)"
    guide = {0: "none", 1: "tabs", 2: "continuous tunnel"}[TUNNEL]
    L = ["FIVE-FINGER POLYP: flat pattern numbers", "", "Settings:"]
    L += [f"  {k:<20} {SET_NOW[k]:g}" for k in NAMES]
    L += ["", "Results:",
          f"  Pieces                          one shape, cut {info['pieces']}: {FINGERS} as drawn (A) and {FINGERS} mirrored (B)",
          f"  Cut piece size                  {info['cut_w'] * IN:.0f} x {info['cut_h'] * IN:.0f} mm ({info['cut_w']:.2f} x {info['cut_h']:.2f} in)",
          f"  Cuff                            {mm(info['circ'])} round, {info['circ'] / math.pi * IN:.0f} mm across, {mm(CUFF_HEIGHT)} tall + {mm(HEM)} hem",
          f"  Finger                          {mm(FINGER_LENGTH)} long, {mm(info['w0'])} wide at the crotch (flat)",
          f"  Outside seam (A to B)           {mm(s['outer'])}: cuff edge and outer finger edge up to the tip",
          f"  Inside seam (A to B)            {mm(s['inner'])}: tip down the inner edge to the centre of the top",
          f"  Finger edges                    outer {mm(s['finger_outer'])}, inner {mm(s['finger_inner'])}",
          f"  Between fingers                 top edge {mm(s['v_top'])}, cuff edge {mm(s['v_cuff'])}",
          f"  String guides                   {guide}",
          "  Notches                         " + (f"{info['notches']} relief cuts per piece, {info['notch_depth'] * IN:.1f} mm deep, leaving "
              f"{(SEAM - info['notch_depth']) * IN:.1f} mm to the stitching" if info["notches"] else "none cut")]
    if TUNNEL:
        L.append(f"  String path                     {mm(info['string'])} tip to centre of the top")
    if TUNNEL == 1:
        L.append("  Inner seam tabs, from the tip   " + ", ".join(f"{c * IN:.0f}" for c in info["tabs"]) + " mm")
        if info["outer_tabs"]:
            L.append("  Outer seam tabs, from the tip   " + ", ".join(f"{c * IN:.0f}" for c in info["outer_tabs"]) + " mm")
    if "inflated" in info:
        z = info["inflated"]
        L.append(f"  Simulated inflated size         {z['height']:.0f} mm tall above the tube end, {z['width']:.0f} mm across the tips")
    sizes = ", ".join(f"{w:.0f} x {h:.0f} mm" for w, h in info["sheets"])
    n = len(info["sheets"])
    L += [f"  Laser sheets                    {n} sheet{'s' if n > 1 else ''} ({sizes}): " + ("fits" if info["fits_bed"] else "DOES NOT FIT"), ""]
    L += ["Checks:"] + (["  " + w for w in info["warnings"]] or ["  none"])
    return "\n".join(L)


# ----------------------------------------------------------------------------- layout and drawing
TITLES = {"A": "PIECE A (cut {n}), as drawn", "B": "PIECE B (cut {n}), mirror image of A"}


def _fits(w, h):
    long_, short = SET_NOW["LASER_BED_LONG"] - 10.0, SET_NOW["LASER_BED_SHORT"] - 10.0
    return (w <= long_ and h <= short) or (w <= short and h <= long_)


def _nest_one(shapes):
    """Pack these shapes close (see five_nest.py). Returns (transforms, width, height, fits one bed)."""
    import five_nest
    bed = (SET_NOW["LASER_BED_LONG"] - 10.0, SET_NOW["LASER_BED_SHORT"] - 10.0)
    for res in (1.5, 1.0, 2.0, 3.0):                 # the packing is trial and error: try a few grids until one fits the bed
        five_nest.RES = res
        tr = five_nest.nest(shapes, SET_NOW["NEST_GAP"], bed)
        pts = np.vstack([five_nest.apply(shapes[n], tr[n]) for n in shapes])
        w, h = float(np.ptp(pts[:, 0])), float(np.ptp(pts[:, 1]))
        if _fits(w, h):
            break
    polys = [Polygon(five_nest.apply(shapes[n], tr[n])).buffer(0) for n in shapes]
    for i in range(len(polys)):
        for j in range(i + 1, len(polys)):
            if polys[i].intersection(polys[j]).area > 0.5:
                raise SystemExit("The laser layout came out with overlapping pieces. Try a larger space between pieces.")
    return tr, w, h, _fits(w, h)


def nest_sheets(pieces):
    """One polyp's worth of pieces (each shape FINGERS times) on as few laser sheets as they fit on. Each sheet gets an
    even share of both shapes. Returns a list of (transforms, width, height, fits)."""
    cached = getattr(pieces[0], "_nest", None)
    if cached:
        return cached
    for count in range(1, min(4, FINGERS) + 1):
        sheets = []
        for k in range(count):
            shapes = {f"{p.name}{i}": p.items[0][1] for p in pieces for i in range(k, FINGERS, count)}
            sheets.append(_nest_one(shapes))
            if not sheets[-1][3]:
                break
        if all(s[3] for s in sheets):
            break
    else:                                            # not even four sheets will do: show it all on one
        sheets = [_nest_one({f"{p.name}{i}": p.items[0][1] for p in pieces for i in range(FINGERS)})]
    pieces[0]._nest = sheets
    return sheets


def export_items(pieces, detailed, sheet=0):
    """Everything an export file draws, true size in mm, y down, 10 mm margin. detailed=False keeps only the cut lines
    (outline and crotch slash) of the pieces on one laser sheet, nested. Returns (items, width, height)."""
    items = []
    if detailed:
        x = 0.0
        for p in pieces:
            allp = np.vstack([a for k, a, t in p.items])
            lo, hi = allp.min(axis=0), allp.max(axis=0)
            shift = np.array([x - lo[0], -lo[1]])
            items += [(k, a + shift, t) for k, a, t in p.items]
            items.append(("title", np.array([[x, -12.0]]), TITLES[p.name].format(n=FINGERS)))
            x += max(hi[0] - lo[0], 120.0) + 30.0
    else:
        import five_nest
        tr = nest_sheets(pieces)[sheet][0]
        for p in pieces:
            for i in (i for i in range(FINGERS) if f"{p.name}{i}" in tr):
                items += [(k, five_nest.apply(a, tr[f"{p.name}{i}"]), t) for k, a, t in p.items if k == "cut"]
    allp = np.vstack([a for k, a, t in items])
    lo = allp.min(axis=0) - 10.0
    hi = allp.max(axis=0) + 10.0
    items = [(k, a - lo, t) for k, a, t in items]
    return items, float(hi[0] - lo[0]), float(hi[1] - lo[1])


def write_svg(path, pieces, detailed, sheet=0):
    items, w, h = export_items(pieces, detailed, sheet)
    style = {"cut": 'stroke="#d00000" stroke-width="0.5" fill="none"',
             "sew": 'stroke="#1d4ed8" stroke-width="0.4" stroke-dasharray="3 2" fill="none"',
             "stitch": 'stroke="#0a8a4a" stroke-width="0.4" stroke-dasharray="3 2" fill="none"',
             "mark": 'stroke="#555" stroke-width="0.35" fill="none"'}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.2f}mm" height="{h:.2f}mm" viewBox="0 0 {w:.3f} {h:.3f}">',
           "<!-- Units are millimetres, true size. " + ("Red = cut, blue dashed = sew, green dashed = string tab stitching. -->"
                                                       if detailed else "Only the cut lines. -->")]
    for k, a, t in items:
        if k == "label":
            out.append(f'<text x="{a[0][0]:.2f}" y="{a[0][1] + 1.8:.2f}" font-size="5" text-anchor="middle" font-family="sans-serif" fill="#555">{t}</text>')
        elif k == "title":
            out.append(f'<text x="{a[0][0]:.2f}" y="{a[0][1]:.2f}" font-size="6" font-family="sans-serif" fill="#555">{t}</text>')
        else:
            out.append(f'<polyline points="{" ".join(f"{x:.3f},{y:.3f}" for x, y in a)}" {style[k]}/>')
    out.append("</svg>")
    with open(path, "w") as f:
        f.write("\n".join(out))


def write_pdf(path, pieces, detailed, sheet=0):
    """True-size PDF: the page is exactly as big as the drawing. Laser version: black 0.001 in lines, nothing else."""
    items, w, h = export_items(pieces, detailed, sheet)
    fig = plt.figure(figsize=(w / 25.4, h / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w); ax.set_ylim(h, 0); ax.axis("off")
    fig.patch.set_visible(False)
    sty = {"cut": ("#d00000", "-", 0.5) if detailed else ("#000000", "-", 0.001 * 72), "sew": ("#1d4ed8", (0, (4, 3)), 0.4),
           "stitch": ("#0a8a4a", (0, (4, 3)), 0.5), "mark": ("#555555", "-", 0.35)}
    for k, a, t in items:
        if k == "label":
            ax.text(a[0][0], a[0][1], t, fontsize=5, ha="center", va="center", color="#555555")
        elif k == "title":
            ax.text(a[0][0], a[0][1], t, fontsize=6, ha="left", va="baseline", color="#555555")
        else:
            c_, ls, lw = sty[k]
            ax.plot(a[:, 0], a[:, 1], color=c_, ls=ls, lw=lw, solid_capstyle="butt")
    fig.savefig(path, format="pdf")
    plt.close(fig)


def write_dxf(path, pieces, detailed, sheet=0):
    """Plain ASCII DXF (R12), millimetres, y up. Layer CUT (closed outlines) and SLITS (the crotch slashes); detailed adds
    SEW, STITCH, MARK, LABELS, TITLES."""
    items, w, h = export_items(pieces, detailed, sheet)
    code = []

    def put(c, v):
        code.append(f"{c}\n{v}")

    put(0, "SECTION"); put(2, "HEADER")
    put(9, "$ACADVER"); put(1, "AC1009")
    put(9, "$INSUNITS"); put(70, 4)
    put(9, "$MEASUREMENT"); put(70, 1)
    put(9, "$EXTMIN"); put(10, "0.0"); put(20, f"{-h:.4f}"); put(30, 0)
    put(9, "$EXTMAX"); put(10, f"{w:.4f}"); put(20, "0.0"); put(30, 0)
    put(0, "ENDSEC")
    layers = {"CUT": 1, "SLITS": 1, "SEW": 5, "STITCH": 3, "MARK": 8, "LABELS": 8, "TITLES": 8}
    put(0, "SECTION"); put(2, "TABLES"); put(0, "TABLE"); put(2, "LAYER"); put(70, len(layers))
    for nm, col in layers.items():
        put(0, "LAYER"); put(2, nm); put(70, 0); put(62, col); put(6, "CONTINUOUS")
    put(0, "ENDTAB"); put(0, "ENDSEC")
    put(0, "SECTION"); put(2, "ENTITIES")
    for k, a, t in items:
        if k in ("label", "title"):
            layer = "LABELS" if k == "label" else "TITLES"
            put(0, "TEXT"); put(8, layer); put(10, f"{a[0][0]:.4f}"); put(20, f"{-a[0][1]:.4f}"); put(30, 0)
            put(40, 5 if k == "label" else 6); put(1, t)
            continue
        closed = len(a) > 3 and bool(np.allclose(a[0], a[-1]))
        layer = ("CUT" if closed else "SLITS") if k == "cut" else k.upper()
        put(0, "POLYLINE"); put(8, layer); put(66, 1); put(70, 1 if closed else 0)
        for x, y in (a[:-1] if closed else a):
            put(0, "VERTEX"); put(8, layer); put(10, f"{x:.4f}"); put(20, f"{-y:.4f}"); put(30, 0)
        put(0, "SEQEND"); put(8, layer)
    put(0, "ENDSEC"); put(0, "EOF")
    with open(path, "w") as f:
        f.write("\n".join(code) + "\n")


BG = "#1c1b1a"


def draw_preview(path, pieces, detailed):
    """The preview for the app, a dark-background SVG with constant line width when zoomed. Several laser sheets are
    drawn one under the other."""
    matplotlib.rcParams["svg.fonttype"] = "none"
    beds = []                                               # (left, top, width, height, label) of each laser bed drawn
    if detailed:
        items, w, h = export_items(pieces, True)
    else:
        items, w, top = [], 0.0, 0.0
        count = len(nest_sheets(pieces))
        for k in range(count):
            part, pw, ph = export_items(pieces, False, k)
            bw_, bh_ = SET_NOW["LASER_BED_LONG"], SET_NOW["LASER_BED_SHORT"]
            if (pw - 20) < (ph - 20):                       # the bed, turned the way the layout is longer
                bw_, bh_ = bh_, bw_
            items += [(kind, a + [0.0, top], t) for kind, a, t in part]
            label = f"laser bed {SET_NOW['LASER_BED_SHORT']:g} x {SET_NOW['LASER_BED_LONG']:g} mm"
            beds.append((5.0, 5.0 + top, bw_, bh_, f"sheet {k + 1} of {count}, {label}" if count > 1 else label))
            w = max(w, pw, 10 + bw_)
            top += max(ph, 10 + bh_) + 20.0
        h = top - 20.0
    wide = 10 if detailed else 14
    fig = plt.figure(figsize=(wide, max(4.0, wide * h / w + 1.0)), facecolor=BG)
    ax = fig.add_subplot(111, facecolor=BG)
    col = {"cut": ("#ff6a5c", "-", 1.2), "sew": ("#6aa7e8", "--", 1.0), "stitch": ("#8fd18f", "--", 1.2), "mark": ("#bbbbbb", "-", 0.8)}
    for k, a, t in items:
        if k == "label":
            ax.text(a[0][0], a[0][1], t, fontsize=8, ha="center", va="center", color="#d0d0d0")
        elif k == "title":
            ax.text(a[0][0], a[0][1], t, fontsize=8, color="#d0d0d0")
        else:
            ax.plot(a[:, 0], a[:, 1], color=col[k][0], ls=col[k][1], lw=col[k][2])
    for x, y, bw_, bh_, label in beds:
        ax.plot([x, x + bw_, x + bw_, x, x], [y, y, y + bh_, y + bh_, y], color="#8fd18f", ls=(0, (6, 4)), lw=1.0)
        ax.text(x + 5, y + bh_ - 4, label, fontsize=8, color="#8fd18f", va="bottom")
    xmax, ymax = w, h
    ax.set_xlim(0, xmax); ax.set_ylim(ymax, 0)
    ax.set_aspect("equal")
    ax.grid(alpha=.12, color="#ffffff")
    ax.set_xlabel("mm", color="#bbbbbb"); ax.set_ylabel("mm", color="#bbbbbb")
    sx = ax.secondary_xaxis("top", functions=(lambda v: v / 25.4, lambda v: v * 25.4)); sx.set_xlabel("inches", color="#bbbbbb")
    sy = ax.secondary_yaxis("right", functions=(lambda v: v / 25.4, lambda v: v * 25.4)); sy.set_ylabel("inches", color="#bbbbbb")
    for a in (ax, sx, sy):
        a.tick_params(colors="#aaaaaa")
    for sp in ax.spines.values():
        sp.set_color("#555555")
    fig.tight_layout()
    fig.savefig(path, format="svg", facecolor=BG)
    plt.close(fig)
    with open(path) as f:
        svg = f.read()
    svg = re.sub(r'(<path [^>]*?style=")', r'\1vector-effect: non-scaling-stroke; ', svg)
    with open(path, "w") as f:
        f.write(svg)


def make(out, name="five-finger", values=None):
    """Flat pattern, previews and exports (not the 3D view: that is five_inflate.py, which takes longer)."""
    os.makedirs(out, exist_ok=True)
    pieces, info = build(values)
    for old in os.listdir(out):                              # extra sheets left from other settings
        if re.fullmatch(re.escape(name) + r"-outline\d\.(svg|pdf|dxf)", old):
            os.remove(os.path.join(out, old))
    for ext, fn in (("svg", write_svg), ("pdf", write_pdf), ("dxf", write_dxf)):
        fn(os.path.join(out, f"{name}-detailed.{ext}"), pieces, True)
        for k in range(len(info["sheets"])):                 # sheet 2 is ...-outline2, and so on
            fn(os.path.join(out, f"{name}-outline{k + 1 if k else ''}.{ext}"), pieces, False, k)
    draw_preview(os.path.join(out, "preview-detailed.svg"), pieces, True)
    draw_preview(os.path.join(out, "preview-outline.svg"), pieces, False)
    text = report(info)
    with open(os.path.join(out, name + ".txt"), "w") as f:
        f.write(text + "\n")
    return info, text


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default="out")
    ap.add_argument("--name", default="five-finger")
    a = ap.parse_args()
    info, text = make(a.out, a.name, apply_overrides(os.environ.get("FIVEFINGER")))
    print(text)


if __name__ == "__main__":
    main()
