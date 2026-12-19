# polyps/five-finger/

The **original** five-finger polyp (design `polyp-5-taper`) as its own pattern app, made the same way as the newer polyp apps. Started 2026-12-17 on branch `polyp-2026-12-17-five-finger-app`, from `main`. Nothing cut or sewn from this tool yet. `../fabric-pattern/` is not changed.

## The design (unchanged from the original)
- One piece, cut 10: 5 as drawn (A) and 5 mirrored (B). Each is half a finger, its strip of cuff and its slice of the top. About 127 x 336 mm (5.0 x 13.2 in).
- Cuff 412 mm (16.21 in) round for a 127 mm (5 in) tube with 12.7 mm ease, 76 mm tall plus 25 mm hem. Finger 216 mm on the flat, 82 mm wide at the crotch, pointed, leans out 45 degrees then back up.
- 9.5 mm (3/8 in) seam allowance. Slash from the bottom of the V up to the crotch dot.
- Sewing order: see `../fabric-pattern/README.md`, "How to sew it". 10 pieces, 5 long finger seams, 5 seams between fingers, then the hem.
- **Relief notches (2026-12-17, Remy: about bunching during motion, more than alignment):** deep V cuts in the seam allowance, `NOTCH_DEPTH` 7.5 mm (leaves 2 mm to the stitching; never closer than 1.5 mm, or into the cord tunnel), about every `NOTCH_SPACING` 20 mm along the finger and top edges, plus crotch and hem-fold marks. About 28 per piece (26 with tabs; none cut into a tab). All single. 0 = none. This goes past the old "no deeper than 1/4 in" in `../fabric-pattern/README.md`. The sewing line is unchanged. Remy: the laser seals the cut edges, so fraying is not a concern. Not tried on fabric.
- Tab size (2026-12-18): `TAB_WIDTH` along the seam, `TAB_OUT` ("Tab length" on the page) how far it sticks out past the allowance. The cord pocket stitch line is still `TUNNEL_WIDTH` from the sewing line.
- String guides (`GUIDE`): 1 short tabs (default since 2026-12-18), 0 none (plain `polyp-5-taper`), 2 continuous tunnel. `TAB_SEAMS` 2 = tabs on both seams of each finger (default, Remy's request), 1 = inner seam only (the original). Outer seam tabs run from the tip to the crotch level, none on the cuff.

## Files
`five_finger.py` (shape maths copied from `make_pattern.py`, in inches inside; settings in mm; exports; override with `FIVEFINGER="NAME=value"`), `five_inflate.py` (3D view: the original `sim_polyp.py` writing a mesh for the page, about 10 s), `five_nest.py` (laser nesting, pieces only upright or end for end to keep the grain), `five_tool.py` (page, port 8850), `five_window.py` (Mac window, 8850-8859), `install-app.sh` (one-time: builds Five Finger.app), `check_original.py`.

## Checked (2026-12-17)
- `python3 check_original.py`: sewing line, cut line, slash and tab stitch lines identical to `make_pattern.py` for all three guide types (0.000000 mm), and the laser DXF (exported with notches off) read back has 10 outlines of the original area. Run it after changing the shape maths. Once Remy asks for a shape change it will, correctly, stop matching.
- Inflated 3D: 173 mm tall above the tube, 247 mm across the tips, same as `sim_polyp.py`.
- Laser layout, 24 x 36 in bed: all 10 pieces fit with no guides (875 x 595 mm), tabs, or the continuous tunnel (which only fits because of the notches). Layouts too big for one sheet (6 fingers with tabs, 8 with the tunnel, 350 mm fingers) are split over 2 to 4 sheets, added 2026-12-18 at Remy's request: each gets an even share of A and B, files are `-outline`, `-outline2`, ..., and saving asks once per sheet. Checks warns only if even four sheets won't do.
- 4, 5 and 6 fingers: pattern and 3D view checked (inflated 240, 247, 253 mm across).
- Page tried in a browser. Not tried: the Mac window, `install-app.sh`, and the Mac save window.

## Not here (still in `../fabric-pattern/`)
String-pull simulation and pull force, the letter-page paper prototype (`FIT_LETTER`; here only `SCALE`), printing tiled over letter pages, the club-tip variant.

## Known about the original
Remy's prototype did not work as hoped and took a lot of sewing. Ask before redesigning. Options to offer (not applied): the six-finger tool's hourglass body halves, and its rounded webbing curve between fingers.

## Remy's chosen config (2026-12-19)
Focusing on **4 fingers** (5 is too much sewing). `FIVEFINGER="FINGERS=4,TUBE_DIAMETER=100,EASE=10,SPLAY=60"`, everything else as shipped (tabs on both seams, 7.5 mm notches). Not yet made the app's starting values. Nothing sewn yet.

## Next
- Remy to choose whether tabs should be the default.
- Ask what did not work in the prototype before changing the shape.

## Settings are remembered (added 2026-12-18, Remy's request)
The page writes changed settings to `last-settings.json` (not in git) and loads them on opening, so Refresh tool and reopening keep them. Only values that differ from the starting values are stored, so new starting values still apply.
