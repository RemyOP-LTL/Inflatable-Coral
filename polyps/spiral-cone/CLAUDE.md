# polyps/spiral-cone/ : the cone worm

The "cone worm" polyp: flat pattern tool and Mac app (`~/Applications/Cone Worm.app`, ports 8820-8829). Kept separate from the 5-finger polyp tool; not to be merged into it or `main` without Remy saying so.

**2026-12-16: Remy replaced the design.** The spiral-strip cone (one wound strip, sewn-on frill) was "a nightmare to sew". The old code, notes and outputs are at git tag `polyp-2026-11-15-spiral-cone-v1`. The folder and file names still say "spiral" so the app's Refresh button and saved commands keep working.

## The design now (Remy, 2026-12-16)
- A cone cut off flat at the tip, made of **two identical halves** with the fringe cut as part of each half, joined by **lap seams**.
- Each half: fringe edge (stitch line, a few mm of lap, then wavy round-ended strands with a cut-off sacrificial strip) and under edge (underlap inside, tiny air holes that blow the other half's fringe).
- **Tip:** sewn last, straight across like a pillowcase, seam allowance turned in.
- **Seams:** straight or twisted (switch + twist in degrees, greyed out when off).
- **Cuff (Remy, 2026-12-18):** straight sides at the cuff line diameter. Built into each half (default): the sides run straight down, so every ring is the cuff line size, though one flat piece cannot be an exact cylinder under a cone (a slight ripple at the cuff line is possible; untested). Separate cuff: a true cylinder band.
- **Tabs (Remy, 2026-12-18):** 4 square tabs (12 x 12 mm) sticking out of the under edge of each half, evenly spaced; count and size are settings.
- **Alignment:** pin holes on both stitch lines at matching places, in groups of 1, 2, 3. Suggested with wash-away basting tape.

## Files
- `spiral_cone.py`: all the pattern maths and the PDF/DXF/SVG writers. `python3 spiral_cone.py --out folder`; `CONE="TWIST_ON=1,..."` changes settings.
- `cone_3d.py`: the picture of the inflated worm (not a simulation): a still image plus the same patches as `spiral-cone-3d.bin`, which the page spins (drag, scroll, double-click; plain WebGL, no downloads).
- `spiral_tool.py`: the page (input tiles, draggable cross-section, Detailed / Laser cut views, snapshots, save to a chosen place).
- `cone_window.py`, `install-app.sh`, `icon/`: the Mac window app.
- `snapshots/old-design/` (local only): snapshots of the old design. They do not load into the new one.

## Defaults that are guesses (ask Remy)
Tip diameter 30 mm, lap past stitch line 5 mm, underlap 12 mm, frill from 30 mm up to 20 mm below the tip, strand length 60 mm, air holes 0.5 mm every 6 mm at 9 mm from the stitch line, pin stations every 40 mm, twist 90 degrees. Fabric width 58 in.

## Checked (2026-12-16)
- Outline is a clean closed loop for straight, twisted (90, 150, 180 degrees), both cuff types and several sizes.
- **Fringe slits are single lines (Remy, 2026-12-18):** each slit is cut once, in all the tools with a fringe. It was traced twice before, which took too long on the laser.
- Laser PDF: black, 0.001 in lines, no fill or text. DXF in mm, all cut lines closed.
- Page tried in a browser: dragging a point, twist switch, rebuild. The Save window and the Mac app window were not re-tried.

## Not checked
- Nothing has been cut or sewn. Whether 0.5 mm air holes cut cleanly and move the fringe is untested.

## Next
Cut and sew a test pair; adjust air holes, lap and fringe length from what it does.

## Settings are remembered (added 2026-12-18, Remy's request)
The page writes changed settings to `last-settings.json` (not in git) and loads them on opening, so Refresh tool and reopening keep them. Only values that differ from the starting values are stored, so new starting values still apply.

## More than one laser sheet (added 2026-12-18, Remy's request, as in the five-finger app)
Everything on one sheet when it fits (output unchanged). Otherwise whole pieces are spread over more sheets: files `-outline`, `-outline2`, ..., and saving asks once per sheet. A single piece bigger than the bed cannot be split; Checks says so.
