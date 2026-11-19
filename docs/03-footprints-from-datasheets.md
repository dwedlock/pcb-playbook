# Making a footprint the vendor did not give you

> Paths under `legacy/` name the first board's one-off scripts. They are not published; each rule stands without them.

Order of preference: (1) KiCad stock footprint whose land pattern matches the datasheet drawing (check pad count, pitch, pad size, exposed pad);
(2) vendor-supplied KiCad/Altium/DXF footprint; (3) generate from the datasheet drawing, as below. Whatever you generate, mark it in the
footprint description and the design README as "reconstructed - verify against the vendor file before ordering".

`toolkit/fpgen.py` writes deterministic `.kicad_mod` files (rect/round/roundrect/through-hole pads, custom polygon pads, lines, rects, circles,
courtyard). Generate them from a script (`build_footprints.py`), never by hand, so a fix regenerates every board.

## A. Simple modules: pad rows from a dimension table (ME25LS03, MA5532-AE, SK6812, pin socket)

Read the "recommended land pattern" figure and write the coordinates as arithmetic (`y = -5.25 + i*1.0`). Rules that saved us:
- Pin 1 marker on silkscreen away from pads; courtyard 0.25 mm outside the body.
- Put "keep-out" information on `Dwgs.User` (antenna zone) so the placer can see it.
- Check the number of pads and their numbering by loading the footprint in `pcbnew` in a script and printing `[p.GetNumber() for p in fp.Pads()]`.
- Pinout tables in datasheets are often printed from a low-resolution render: re-render at 200+ dpi before trusting a pin name.

## B. Vector land-pattern drawings (TI "example board layout" pages): extract the polygons

TI datasheets end with a vector drawing of the recommended land pattern at a fixed scale (e.g. `20X`). Method (`legacy/mother_hat_revA/scripts/extract_lm61495_fp.py`):
1. `pdftocairo -svg -f N -l N datasheet.pdf page.svg`.
2. Collect the stroked paths of the pad colour (TI uses `rgb(0%, 50%, 100%)`). **Each pad outline is many separate 2-point paths, each with its
   own `transform="matrix(1,0,0,-1,tx,ty)"`.** Apply each path's transform, then join segments whose end points are within ~0.4 svg units into closed loops
   (a small union-find / chaining pass). Discard loops outside the pad area (legend and dimension marks).
3. Scale: svg units are points; `mm = pt / (72/25.4 * SCALE)` (SCALE = 20 for "20X").
4. Centre on the extents of all pad loops (drawings are symmetric), classify pads by position (left column top to bottom, bottom row, right column
   bottom to top, top centre) - the numbering convention is in the datasheet pin diagram - and emit each as a custom polygon pad.
5. Sanity: pad count, pitch, and that the pad sizes match the table on the same page.

## C. Raster-only drawings (BL5340PA): OpenCV

When the figure is an embedded bitmap (`pdfimages -png`), measure it: find the module outline in pixels to get px/mm (21 mm x 10 mm outline gave 34.4 px/mm),
detect the square pads with thresholding + contour bounding boxes, snap to the pitch lattice, and compare the detected count with the datasheet count.
Pads hidden under dimension arrows will be missing: infer them from the lattice (we inferred 4 of 97) and say so in the footprint description.
Save the detection overlay as a PNG and LOOK at it before trusting it.

## D. What to verify against the vendor file (and cannot without a login)

Pad size (we measured 0.55 mm squares), the position of unnumbered mechanical features, the courtyard, and the recommended paste layer.
The vendor's DXF/Altium footprint is normally behind a login: list this as an open item for the human.
