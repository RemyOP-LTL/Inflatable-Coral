# polyps/five-pouch/

A five-finger polyp with pouched outer faces, started 2026-12-19 on branch `polyp-2026-12-19-five-pouch` (branched from `polyp-2026-12-16-six-finger`; the six-finger tool is not changed). First version: nothing cut or sewn.

## The design
- **6 pieces.** Five identical OUTER pieces (one fifth of the hourglass body, with one finger's outer face on top) and one TOP (pentagon with five narrower fingers, the inner faces).
- **Pouching (Remy):** the outer finger is wider than the top piece's finger and its seam edge is longer. Pleats fold the extra length away, so the pleated seam equals the top piece's seam and the fabric bulges.
- **Settings:** `TOP_WIDTH` (80%: top piece finger width, of a full finger of `FINGER_TIP_WIDTH`), `POUCH` (35%: outer finger is this much wider than the top one and its seam this much longer), `PLEATS` (8 per finger side: the notch count).
- **Marks:** outer piece has a pair of single-line slits per pleat (fold one onto the other); top piece has one V notch with the same number where the closed pleat lands. Between pleats both edges are the same length. Detailed view also shows fold lines and numbers. Laser cut view has cut lines only, so numbers are not on the fabric: count from the web upward.
- A numbered tab on each finger tip (1-5), tabs A-E on the body side seams, a snip at each corner where the side seam turns into the finger seam and between the top piece's arms. String hole 4 mm in the middle of the top piece.

## Files
`five_pouch.py` (pattern and exports; settings at the top; override with `FIVEPOUCH="NAME=value"`), `pouch_tool.py` (page, port 8860), `pouch_window.py` (Mac window, 8860-8869), `pouch_inflate.py` (3D view), `pouch_nest.py` (laser nesting), `install-app.sh` (one-time: builds Five Pouch.app).

## Starting values
Taken from Remy's saved six-finger settings: body 150 tall, 100 / 100 / 150 across, neck at 100; finger 180 long, 80 tip, 15 web. 12 mm seam allowance.

## Checked (2026-12-19)
- Pleated outer seam vs top seam, measured off the finished pieces over seven setting mixes: within 0.11 mm.
- Laser path: no outline segment under 0.8 mm, snips at least 4.5 mm apart.
- At starting values: seam 202.5 mm, outer edge 273 mm flat, 8.9 mm per pleat, finger 243 mm long flat; 2 laser sheets; simulated 328 tall, 223 across.
- Page tested in a browser on port 8860. Mac app, save window and Refresh button not tried.

## Limits
- The 3D view gathers the extra length evenly along the seam, not as folded pleats, and ignores the thickness of folds.
- Body pieces are not an exact flat pattern (slight neck bunching).
- No string tunnels, air holes or Fusion surface.

## Next
Cut and sew one finger to see if 35% pouch and 8 pleats look right.
