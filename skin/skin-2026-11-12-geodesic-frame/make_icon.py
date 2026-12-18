#!/usr/bin/env python3
"""Draws the app icon (a small geodesic frame: a pentagon with spokes and a ring of nodes) as app-icon/icon.png, then makes AppIcon.icns.
Run:  .venv/bin/python make_icon.py     (needs matplotlib; the .icns step needs macOS's iconutil)"""
import math, os, subprocess, shutil
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Circle, Polygon

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "app-icon")
os.makedirs(OUT, exist_ok=True)

fig = plt.figure(figsize=(10.24, 10.24), dpi=100)
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(-1, 1); ax.set_ylim(-1, 1); ax.axis("off")
ax.add_patch(FancyBboxPatch((-0.88, -0.88), 1.76, 1.76, boxstyle="round,pad=0,rounding_size=0.4", fc="#17212b", ec="none"))
ax.add_patch(FancyBboxPatch((-0.88, -0.88), 1.76, 1.76, boxstyle="round,pad=0,rounding_size=0.4", fc="none", ec="#2c3e50", lw=6))
TEAL, CORAL, LIGHT = "#4fc3b0", "#ff8a65", "#e8f1f2"
def pt(r, k, off=90, n=5):
    a = math.radians(off + 360 * k / n); return (r * math.cos(a), r * math.sin(a))
R1, R2, R3 = 0.30, 0.56, 0.72
pent = [pt(R1, k) for k in range(5)]
mid = [pt(R2, k) for k in range(5)]                       # ends of the spokes
outer = [pt(R3, k, 90 + 36) for k in range(5)]            # windows' far corners
lw = 14
for k in range(5):                                        # window ring: spoke end - outer corner - next spoke end
    ax.plot([mid[k][0], outer[k][0], mid[(k + 1) % 5][0]], [mid[k][1], outer[k][1], mid[(k + 1) % 5][1]], color=TEAL, lw=lw, solid_capstyle="round", solid_joinstyle="round")
for k in range(5):                                        # spokes
    ax.plot([pent[k][0], mid[k][0]], [pent[k][1], mid[k][1]], color=LIGHT, lw=lw + 4, solid_capstyle="round")
ax.add_patch(Polygon(pent, closed=True, fc=CORAL, ec=CORAL, lw=14, joinstyle="round"))
ax.add_patch(Circle((0, 0), 0.155, fc="#17212b", ec="none"))
for p in mid + outer:                                      # rivet nodes
    ax.add_patch(Circle(p, 0.05, fc="#17212b", ec=LIGHT, lw=6))
png = os.path.join(OUT, "icon.png")
fig.savefig(png, dpi=100, transparent=True)

iconset = os.path.join(OUT, "AppIcon.iconset")
shutil.rmtree(iconset, ignore_errors=True); os.makedirs(iconset)
for s in (16, 32, 64, 128, 256, 512):
    for scale in (1, 2):
        px = s * scale
        name = f"icon_{s}x{s}{'@2x' if scale == 2 else ''}.png"
        subprocess.run(["sips", "-z", str(px), str(px), png, "--out", os.path.join(iconset, name)], check=True, capture_output=True)
subprocess.run(["iconutil", "-c", "icns", iconset, "-o", os.path.join(OUT, "AppIcon.icns")], check=True)
shutil.rmtree(iconset)
print("made", os.path.join(OUT, "AppIcon.icns"))
