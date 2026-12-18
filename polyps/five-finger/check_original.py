"""Checks that the app's default pattern is the original polyp: compares it, point by point, with
../fabric-pattern/make_pattern.py (all three string-guide versions) and reads the exported DXF back.

Run:  python3 check_original.py
"""
import os
import subprocess
import sys
import tempfile
import numpy as np
from shapely.geometry import Polygon
import five_finger as F

HERE = os.path.dirname(os.path.abspath(__file__))
ORIG = os.path.join(HERE, "..", "fabric-pattern")


def original(tunnel):
    """The original script's lines (inches), from a fresh Python so its settings can't be carried over."""
    out = os.path.join(tempfile.mkdtemp(), "o.npz")
    code = ("import numpy as np, make_pattern as P;"
            "c = P.cut_line(P.piece_b, True);"
            f"np.savez({out!r}, sew=P.piece_b(), cut=c, slash=P.v_slash(c), string=P.tunnel_path(),"
            " **{f'stitch{i}': l for i, l in enumerate(P.stitch_lines())})")
    env = dict(os.environ, POLYP=f"TUNNEL={tunnel}", PYTHONDONTWRITEBYTECODE="1")
    subprocess.run([sys.executable, "-c", code], cwd=ORIG, env=env, check=True)
    return dict(np.load(out))


def gap(a, b):
    """Largest difference between two point lists, in mm (infinite if they don't have the same points)."""
    return float(np.abs(a - b).max() * 25.4) if a.shape == b.shape else float("inf")


def main():
    worst = 0.0
    for tunnel, name in ((0, "polyp-5-taper"), (1, "polyp-5-taper-tabs"), (2, "polyp-5-taper-string")):
        o = original(tunnel)
        F.configure({"GUIDE": tunnel, "TAB_SEAMS": 1})          # the original had tabs on the inner seam only
        cut = F.cut_line()
        mine = dict(sew=F.piece_b(), cut=cut, slash=F.v_slash(cut), string=F.tunnel_path(),
                    **{f"stitch{i}": l for i, l in enumerate(F.stitch_lines())})
        if set(mine) != set(o):
            raise SystemExit(f"{name}: different number of stitch lines")
        d = {k: gap(mine[k], o[k]) for k in o}
        worst = max(worst, max(d.values()))
        print(f"{name:<22} largest difference: sewing line {d['sew']:.6f} mm, cut line {d['cut']:.6f} mm, "
              f"slash {d['slash']:.6f} mm, all lines {max(d.values()):.6f} mm")
        c, s = o["cut"], o["sew"]
        print(f"{'':<22} original cut piece {np.ptp(c[:, 0]):.3f} x {np.ptp(c[:, 1]):.3f} in, "
              f"sewing line {np.hypot(*np.diff(s, axis=0).T).sum():.3f} in round")

    # the exported file, read back
    out = tempfile.mkdtemp()
    F.make(out, values={"NOTCH_DEPTH": 0, "GUIDE": 0})              # the original cuts no notches
    o = original(0)
    lines = open(os.path.join(out, "five-finger-outline.dxf")).read().split("\n")
    pairs = list(zip(lines[0::2], lines[1::2]))
    polys, pts, layer, inside = [], [], None, False
    for i, (c, v) in enumerate(pairs):
        if c == "0" and v == "POLYLINE":
            inside, pts, layer = True, [], pairs[i + 1][1]
        elif c == "0" and v == "VERTEX":
            pts.append((float(pairs[i + 2][1]), float(pairs[i + 3][1])))
        elif c == "0" and v == "SEQEND" and inside:
            polys.append((layer, np.array(pts)))
            inside = False
    cuts = [p for k, p in polys if k == "CUT"]
    areas = [Polygon(p).area / 25.4 ** 2 for p in cuts]
    want = Polygon(o["cut"]).area
    print(f"laser DXF: {len(cuts)} outlines and {sum(k == 'SLITS' for k, p in polys)} slashes; outline areas "
          f"{min(areas):.4f} to {max(areas):.4f} sq in (original piece {want:.4f})")
    if worst > 0.001 or len(cuts) != 10 or max(abs(a - want) for a in areas) > 0.01:
        raise SystemExit("DOES NOT MATCH the original")
    print("MATCHES the original")


if __name__ == "__main__":
    main()
