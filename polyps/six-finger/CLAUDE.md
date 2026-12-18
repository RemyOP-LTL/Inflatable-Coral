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

## Rounded webbing (2026-12-17, Remy)
Remy wanted the webbing between fingers to neck down with a rounded shape, to separate the fingers. New setting `WEB_ROUND` (default 14 mm, 0 = old sharp V): each finger's side leaves its base corner along the base line and turns up in a round fillet, so the finger pinches in by that much above its base. Same shape on outer fingers and star arms, so seams still match. At 14 the fingers read as separate; at 24 they separate a lot but the fabric bunches more at the base between fingers (simulation).

## What the inflation showed (2026-12-16, defaults)
About 286 mm tall and 168 mm across; fingers splay only a little, the hexagon domes up between them, and the neck creases all round (the hourglass overlap).
