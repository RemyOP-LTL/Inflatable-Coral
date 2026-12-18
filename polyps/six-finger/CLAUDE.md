# polyps/six-finger/

A simpler polyp with six fingers, started 2026-12-16 on branch `polyp-2026-12-16-six-finger` (branched from the sea anemone hourglass work). The anemone and cone worm are not changed. First version: nothing cut or sewn.

## The design
- Remy (2026-12-16): six fingers, built with the anemone's two-hourglass-halves approach; fingers as part of the pattern.
- **3 pieces.** Two body halves (hourglass shape), each with 3 finger faces continuing off the top (outer faces). One 6-point STAR: a hexagon with a finger face on each side (inner faces), which also closes the top of the body. (Claude's addition: two pieces alone would only give 3 fingers. Remy has not yet confirmed the star.)
- Star arms and outer fingers are the same shape, so finger seams match exactly. Finger base width = one third of a half's top edge, so inflated the finger is about a third of the body's top diameter.
- Body halves are not an exact flat pattern (neck bunching), same as the anemone.
- A numbered tab on each finger tip (1-6), P/Q tabs on the side seams, V match notches on the finger seams, a cut down to the corner between neighbouring fingers. No allowance on the open bottom.

## Files
`six_finger.py` (pattern and exports; settings at the top; override with `SIXFINGER="NAME=value"`), `six_tool.py` (page, port 8840), `six_window.py` (Mac window, 8840-8849), `six_inflate.py` (the 3D view: meshes the three pieces, sews and inflates them, about 8 s per rebuild; the first hand-drawn sketch was wrong and Remy rejected it, 2026-12-16), `six_nest.py` (laser nesting), `install-app.sh` (one-time: builds Six Finger.app). Copied from `../sea-anemone/` and trimmed.

## Assumed (confirm with Remy)
Body 200 mm tall, 150 / 130 / 150 mm across, neck at 100; finger 100 long, 40 mm flat width near the tip; 12 mm seam allowance.

## Not done
- String: no tunnels, holes or guide loops yet. Tell Claude how the string should run.
- No air holes, frill, motion simulation or Fusion surface.
- Mac app and save window not tried on this tool. Tested as a page on a spare port; exports read back.
- Very wide finger tips (75 mm at the default size) make neighbouring allowances overlap; the Checks list warns.

## Finger shape (2026-12-17, Remy)
Remy wanted a curved web like a real hand (the first pinch still read as sharp, and did nothing above about 16 mm), and tips allowed to be wider than the finger base.
- Each corner between two fingers is one smooth curve (`web_curve`), `WEB_ROUND` radius, default 18 mm. The neck is base width minus 2 x radius. Star arms meet at 60 degrees, so their curve differs from the halves' but is solved to the same seam length.
- Above the neck an S curve runs out to the round tip, so `FINGER_TIP_WIDTH` may exceed the neck. The limit is the neighbours' seam allowances touching: the numbers file gives the widest tip (62 mm at defaults) and Checks warns past it.
- The 3D view's fabric folding resistance (`BEND`) was raised to 4.0 so folds are not jagged. Real thin nylon will crinkle more than the picture.

## String hole (2026-12-18, Remy)
`STRING_HOLE` (default 4 mm, 0 = none): a round cut in the middle of the star, where Remy will fix the string with a 3D-printed part. Not shown in the 3D view. The part itself is not designed here.

## Finger notches (2026-12-18, Remy)
Remy wanted more notches in the finger region: `FINGER_NOTCHES` per finger side (default 4, was 1), evenly spaced by seam length from the web corner to the tip, plus the two round the tip.

## Laser path (2026-12-18, Remy)
The laser crawled at the snips between fingers: each was a 0.8 mm wide wedge, so two nearly touching lines. Each snip is now one open line on layer CUT, and the outline is simplified by 0.05 mm to drop tiny steps. Not yet cut.

## What the inflation showed (2026-12-16, defaults)
About 286 mm tall and 168 mm across; fingers splay only a little, the hexagon domes up between them, and the neck creases all round (the hourglass overlap).

## Settings are remembered (added 2026-12-18, Remy's request)
The page writes changed settings to `last-settings.json` (not in git) and loads them on opening, so Refresh tool and reopening keep them. Only values that differ from the starting values are stored, so new starting values still apply.

## More than one laser sheet (added 2026-12-18, Remy's request, as in the five-finger app)
Everything on one sheet when it fits (output unchanged). Otherwise whole pieces are spread over more sheets: files `-outline`, `-outline2`, ..., and saving asks once per sheet. A single piece bigger than the bed cannot be split; Checks says so.
