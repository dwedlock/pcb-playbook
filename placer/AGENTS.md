# placer: instructions for AI agents

You are helping a person hand-place parts on a printed circuit board. This folder turns a webcam over the board into a guide:
the person holds a component packet's barcode up to the bag camera, and a window shows every spot that part goes, which way
round it goes (pin 1, cathode), and, while they move the part, how to turn it. Your job is to get their board data into the
tool, set up the camera with them, start it, and watch it work. The person does the placing.

Read this whole file before you start. `README.md` is the human-facing summary.

## Ground rules

- Everything runs locally. The only network use is installing the Python packages in `requirements.txt`; ask the person
  before you install anything.
- The tool only shows; it never drives hardware. Do not mark spots as placed for the person unless they ask you to.
- Only one program can hold the camera. Close the preview or an old placer window before starting another.
- Never commit personal details (names, addresses, serial numbers, account names) in `boards/<name>/config.json`.

## 1. Set up (once per computer)

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt      (Linux/macOS: .venv/bin/python)
```

Python 3.10 or newer. Packages: opencv-python (camera, image work), numpy, zxing-cpp (barcodes). Run every script below
from this folder with that interpreter.

## 2. Load a new board

The easy way: everything for one board in one folder, one command.

```
python load_board.py FOLDER --name B
```

It searches the folder (sub-folders and `.zip` files too), works out what each file is, runs `prepare.py`, checks the
model as `check_model.py` does, and prints a short report. When a folder holds more than one kind of board data it uses the
first of: a `model.json` you wrote, a KiCad board, an IPC-2581 file, fab outputs; `--from kicad|ipc2581|fab|model` picks
another. `--units mil|in` is for a pick-and-place file with no units that is not in mm.

### What to ask the person for

Ask which CAD tool made the board, then ask for the first of these they can give, all in one folder:

1. **KiCad**: the `.kicad_pcb` file. Nothing else is needed if the footprints carry part-number fields.
2. **Any other CAD tool**: an **IPC-2581** export (Altium, OrCAD/Allegro, PADS, Xpedition, Zuken and KiCad all have one).
3. **No IPC-2581**: the files they send a board house: the pick-and-place (centroid, CPL) file **with through-hole parts
   included** (KiCad's "SMD only" and similar options leave headers and connectors out), the Excellon drill files (plated
   and non-plated), and the Gerbers (at least the outline, top copper and top paste). A zip of the Gerbers is fine.
4. **Part numbers**, unless the board file has them: the BOM CSV (with a `Designator` / `Designators` / `Reference`
   column, and part-number columns such as `MPN`, `Manufacturer Part Number`, `LCSC Part #`, `DigiKey`, `Mouser`), or
   a shopping picks JSON. Ask what is printed on their packet labels (DigiKey, Mouser, LCSC numbers): those are what the
   bag camera reads.

Gerbers alone are not enough: without the pick-and-place file the tool does not know where parts go. ODB++ is not read.

### Reading the report

```
Board B (from kicad)
  size            65.0 x 84.0 mm
  parts           190 on top, 19 on the bottom; pin 1 known for 190 of 190 on top
  drilled holes   5 mounting holes, 51 holes for the camera lock
  BOM lines       64 to place, 64 findable by barcode
  no part number  none
  not fitted      C67, C68, J5, J6, J8, R10
  note: ...
  PROBLEM: ...
  top view        boards/B/model_check.png
```

- **size**: compare with the real board (ask the person, or measure). 25.4 times off is a units problem (`--units`).
- **parts on top / pin 1**: the placer guides top-side parts. Pin 1 is unknown for fab outputs; tell the person they will
  check pin 1 against the silkscreen.
- **drilled holes**: the camera lock needs copper-ringed holes spread over the board (see section 4).
- **BOM lines / findable by barcode**: every line not findable needs Find (type the ref) at the bench, or an order code.
  If many are missing, ask for the BOM CSV or picks file, or add the codes on the packet labels under `aliases` in
  `boards/B/config.json` (section 3, "Part numbers") and run `load_board.py` again.
- **not fitted**: check this with the person; add parts that are not fitted under `dnp` in `config.json`, with the reason.
- **note:** lines say what was used and what is missing. A note that plated holes belong to no part means the
  pick-and-place file left out through-hole parts: ask for it again with them included.
- **PROBLEM:** lines must be fixed before the bench: the causes are listed in section 4.

Then open `model_check.png` (if you can read images; otherwise ask the person to open it) and compare it with a top render
from the CAD tool or a photo of the bare board: the yellow outline must have the board's shape, the grey pads and magenta
part boxes must sit where the parts are, red dots (pin 1) must be at each part's pin 1 mark, and the blue/red holes on the
mounting holes and header pins. Mirrored, upside-down or shifted views mean a wrong model (section 4). Do not go on to
the camera until the person agrees the drawing matches the board.

### When to write a converter instead

Write a converter to `model.json` (see "Model format" below) and load the folder with it in, when:
- the board is only in a format this tool does not read (ODB++, a CAD tool's native file, a STEP/3D model, a PDF
  assembly drawing) and the person cannot export IPC-2581 or fab outputs;
- a reader gets the board wrong and the cause is in the source file (an odd pick-and-place layout, a rotation convention,
  Gerbers in a unit or format the reader misses), and fixing it once in a converter is quicker than asking for new files;
- the person wants to add something the files do not carry, such as pin 1 for fab outputs from a datasheet.

A `model.json` in the folder is used before any other board data. For a one-off fix to a part's position or rotation,
edit the source file rather than writing a converter.

## 3. Board formats in detail (prepare.py by hand)

`load_board.py` runs these for you; use them directly when you need a choice it does not make.

Find out what board data the person has, then pick the first row that fits:

| They have | Do this |
|---|---|
| KiCad board `.kicad_pcb` | `python prepare.py --name B --pcb board.kicad_pcb` |
| An IPC-2581 file (`.xml`, `.cvg`) | `python prepare.py --name B --pcb board.xml` |
| Another CAD tool's board (Altium, OrCAD/Allegro, PADS, Xpedition, Zuken, ...) | Ask them to export **IPC-2581** (most tools have it under the export or fabrication-output menus), then the row above. If their tool or licence can't, use the fab-output row below. |
| Fab outputs (what a board house gets): pick-and-place / centroid / CPL file, Excellon drill files, Gerbers. Eagle/Fusion CAM output, EasyEDA/JLC exports. | `python prepare.py --name B --pnp pos.csv --drill PTH.drl [--drill NPTH.drl] --outline edge.gbr --copper top_copper.gbr --paste top_paste.gbr` |
| Only Gerbers, no pick-and-place file | Ask for the pick-and-place (centroid) file: without it the tool doesn't know where parts go. |
| ODB++ or any other format | Write a converter that produces `model.json` (format below), then `python prepare.py --name B --model model.json`. |

`B` is a short board name; everything goes in `boards/B/`. Add `--units mil` or `--units in` when a pick-and-place file has
no unit and is not in mm. Gerber file names vary by tool: the outline is often `*.gm1`, `*.gko`, `*Edge_Cuts*`, `*Profile*`;
top copper `*.gtl`; top paste `*.gtp`. Look at the files' `%TF.FileFunction` lines when unsure.

What each source gives the tool:

| | Positions | Pads | Pin 1 | Drilled holes (for the camera lock) | Part numbers |
|---|---|---|---|---|---|
| KiCad, IPC-2581 | yes | yes | yes | yes | from footprint fields / BOM section |
| Fab outputs | yes | from paste Gerber, no pin numbers | **no**: the window tells the person to check pin 1 by eye | yes (ring size from top copper) | no: give `--bom` / `--picks` / config |

### Part numbers (so packet barcodes find the right part)

A barcode is matched to a BOM line by part number. They come from, in order:
1. footprint fields in the board file named like `MPN`, `LCSC`, `DigiKey`, `Mouser`, `Manufacturer_Part_Number`;
2. `--picks file.json`: a list of `{"result": {"lines": [{"designators": "C1,C40", "mpn": "...", "digikey_pn": "...",
   "mouser_pn": "...", "alternate_mpn": "..."}]}}` groups;
3. `--bom bom.csv`: a CSV with a `Designators` (or `Designator`, `Reference`) column, plus `Value`, `Footprint`, `DNP`,
   `Description` (notes as `C1: what it does | C40: ...`) and part-number columns (`MPN`, `Manufacturer Part Number`,
   `LCSC Part #`, `DigiKey`, `Mouser`, ...);
4. `boards/B/config.json`, which you write when needed:
   ```json
   {"aliases": {"U7": ["TPS62A01ADRLR", "296-TPS62A01ADRLRCT-ND"]},
    "dnp": {"R10": "Not fitted: the pack's NTC goes on J3 instead."}}
   ```
   `aliases` (keyed by any one ref on the line) adds order codes the board files don't carry, such as a substitute part or
   the distributor number printed on the bag. `dnp` lists parts that are not fitted, with the reason shown to the person.

Labels it reads: DigiKey Data Matrix (ISO 15434) and Code 128, Mouser Code 128, LCSC QR (`pc:` and `pm:` fields), and any
barcode that contains a known part number. Lines with no part number can still be reached with Find (type the ref).

## 4. Check the board model

```
python check_model.py B
```

Read every `PROBLEM:` line and fix the cause before going on. Then open `boards/B/model_check.png` (a top view: outline in
yellow, pads grey, part boxes magenta, pin 1 red dots, drilled holes red/blue with copper rings) and compare it with a top
render of the board from the CAD tool or the bare board itself. Common faults:

- everything mirrored or upside down: the y axis sign is wrong in a hand-made model (the model is top view, **y down**);
- the board is 25.4 times too big or small: units (`--units`);
- parts off the board: the pick-and-place origin differs from the Gerber origin (re-export both with the same origin).

The camera lock needs drilled holes with copper rings spread over the board: 3 or more plated mounting holes, or a pin header
plus 2 holes. A board without them can still be used by locking by hand (`m`, click the holes), but then it will not follow
the board when it moves.

## 5. Camera

- Webcam about 25-30 cm above the board, looking straight down, the whole board in the frame (about 10-14 pixels per mm
  at 1080p). A dark, matte, non-green surface under the board; even light without hard reflections.
- `python preview.py` shows the camera with a sharpness number; let the person aim it, then close it with `q`.
- Two cameras: the board camera (`--camera N`) and the bag camera (`--bag-camera N`), which points at a clear spot
  beside the board where the person holds the bag label 10-20 cm away. `python cameras.py` saves a still from each camera
  (`shots/camera_N.jpg`, `shots/cameras.jpg`): look at them, or ask the person, to tell which number is which.
- One camera only (most people): use it as the board camera and read the bags from phone photos with `--bag-folder F`,
  where F is the folder the phone's photos arrive in (ask the person: OneDrive / iCloud camera upload, Phone Link, or a
  folder they save into). Each new photo scans once; photos already there at start are ignored. Or use the one camera as
  the bag camera with `--camera none` (the board is then a drawing, with no lock and no turn hints).
- A fixed-focus webcam (Logitech C270) as the bag camera only reads labels about 20 cm away and square on; a phone photo
  decodes at once. If a label won't read, check `boards/B/shots/bag_latest.jpg`: the Data Matrix needs about 3 pixels
  per dot.

## 6. Run it

```
python placer.py --board B --camera N --bag-camera M      (none for either; or a still image to try the window)
python placer.py --board B --camera N --bag-folder F       (one webcam + phone photos of the bag labels)
```

Start it as a separate process so the window appears on the person's screen (on Windows, `Start-Process`). Tell the person:

- hold a packet's label up to the bag camera until its box in the top-right preview goes green and the part's spots fill;
- the magenta box is the spot to do now; a red ring is pin 1 (`K` = cathode); passives say "either way round";
- **Loaded** (Space) when a spot is done, **Skip** (Tab) when it cannot be loaded now, **Next part** (n), **Back** (p),
  **Undo** (u), **Find** (`/`, type C42 or a part number), **Drawing / Camera** (d), **Focus** (g), **Re-lock** (l); click a
  part on the board to see what goes there;
- while they move a part over the board an orange arrow and "Turn it ... clockwise" say how to turn it (the part must move:
  one that sits still for 5 s counts as part of the board);
- **Undo** acts on the highlighted spot when it is marked, else on the last one loaded, and the button names it: to clear
  one spot, Find it, then Undo.

Helping well (from the first real board, `docs/FIELD_TEST_2026-10-16.md`):

- Say the orientation in words for each part from the window's snapshot: which sides the legs are on, which corner is pin
  1 in the view, and when two spots of one part are turned differently (a 180-degree footprint is easy to miss).
- After each Loaded, crop the raw frame around the spot and check it: body centred on the pads, the right way round. At
  about 9 px/mm only ICs, modules and 0805 or larger can be checked; say so for smaller parts.
- Watch for parts on the board that are not marked, and for a bag that matches nothing: read its label and say whether it
  is a wrong variant before the person fits it.
- Check part moisture levels on the label (MSL 3+ means reflow within days once opened).

Progress (loaded and skipped spots) is saved in `boards/B/state.json`; delete it to start a new board.

### Watching it

Every 3 s the window saves `boards/B/shots/placer_latest.jpg` (what the person sees), `raw_latest.png` (the board camera) and `bag_latest.jpg` (the bag camera). If
you can read images, look at them to check the lock and to help the person. The bottom line is green when the board is locked:
`locked (holes: 42 holes measured, fit 0.05 mm)`; the cyan outline must sit on the board's edges. Below 8 holes measured or
above 0.2 mm the lock is refused and it keeps looking.

### Without a camera

- `python check_model.py B --still frame.png` locks onto a saved camera frame and writes `boards/B/model_lock.png`.
- `python test_render.py B frame.png out.png REF ...` draws the full window for those parts.
- `python test_orient.py B before.png after.png REF out` runs the turn hint on two frames (without and with the part).
- `python test_scan.py B out.png` runs scan -> highlight -> Loaded / Skip / Undo on a drawn board with a generated label,
  and the phone-photo folder (a new photo scans, an old one and a blank one don't).
- `python placer.py --board B --camera none --bag-camera label.png` opens the window with no camera at all.

## 6b. Check an assembled board before power (arrival check)

When a board comes back from an assembly house, check it before anything is soldered or powered (the playbook's
`docs/10-arrival-inspection.md` is the whole procedure; its `pipeline/engine/arrival.py` writes the board's probe sheet
and the list of parts to look at, `arrival.json`).

```
python inspect_photo.py --board B photo.jpg --arrival path/to/arrival/arrival.json
python inspect_photo.py --board B photo.jpg --refs U5,Q1,Q2           (only these parts)
python inspect_photo.py --board B bottom.jpg --side bottom             (a photo of the bottom side)
```

- The photo: the whole board, straight down, filling most of the frame, even light without glare. A phone photo is best
  (about 40 px/mm on a HAT-sized board); a webcam frame works for presence and ICs only. The image is scaled down to
  about 12 px/mm for the lock and the result scaled back, so the sheets keep the photo's full detail.
- It writes `boards/B/inspect/<photo>/`: `lock.jpg` (check the yellow outline sits on the board's edge),
  `straight.jpg` and `straight_marked.jpg` (the board in board millimetres), and `sheet_NN.jpg`: per part, the photo on
  the left and the same crop with the part's pads, outline and pin 1 (red ring) on the right, with the photo's pixels
  per mm at that part.
- Look down each sheet for: a part missing or on pads that should be empty, pin 1 not under the red ring (a turned
  part), a part shifted off its pads or standing on end, solder joining two pads, solder balls. Under about 25 px/mm,
  0402 polarity and bridges can't be judged: ask for a close-up of those parts.
- No lock: the photo must show the mounting holes and through-hole pins; ask for another photo rather than guessing.

## 7. When something goes wrong

| Symptom | Likely cause, fix |
|---|---|
| "board not found yet" | Board partly out of frame, out of focus, or no copper-ringed holes visible. Show the whole board; press Focus; or `m` and click the mounting holes in the order shown. |
| Lock flickers or is lost when hands are in view | Normal while holes are covered; it re-finds the board. If it never comes back, Re-lock. |
| Boxes are offset or mirrored | Wrong model: run `check_model.py` and compare `model_check.png` with the board. |
| A packet doesn't select its part | Label out of focus (hold it flatter or a little higher), or its part number is not in the index: add it under `aliases` in `config.json` and re-run `prepare.py`. The window's bottom line shows what it read and "(not in BOM)" when nothing matched. |
| "Can't see the pin 1 mark" | The part has no mark the camera can resolve, or the model has no pin numbers (fab outputs). The person checks by eye against the silkscreen. |
| Window very slow | Another heavy program on the CPU, or a 4K camera: the tool asks for 1920x1080. |

## Model format (for converters you write)

`model.json` describes the bare board as seen from the top. Units are millimetres; **x to the right, y down** (KiCad's
convention: if your source has y up, negate y); the origin can be anywhere. Angles are degrees, **counter-clockwise as seen
from the top**. The example is illustrative (`//` comments are not part of the file).

```jsonc
{
  "source": "where it came from",
  "outline": [[[x, y], [x, y], ...], ...],          // board edge as polylines (segments may be separate)
  "bbox": [xmin, ymin, xmax, ymax],                  // of the outline
  "holes": [{"ref": "H1", "x": 13.5, "y": 90.5, "d": 2.7, "pad_d": 4.3}],   // plated mounting holes: drill and copper ring diameter
  "parts": [{
    "ref": "U3", "value": "BQ25798RQMR", "footprint": "VQFN-29_4x4mm",
    "x": 37.8, "y": 62.2, "rot": 180, "side": "top",           // part centre, rotation, "top" or "bottom"
    "attrs": ["smd"],                                          // add "dnp" for parts not fitted
    "props": {"MPN": "BQ25798RQMR"},                           // part-number fields (MPN, LCSC, DigiKey, ...)
    "pads": [{"num": "1", "type": "smd", "shape": "rect",      // type: smd | thru_hole | np_thru_hole
              "x": 36.0, "y": 60.4, "w": 0.6, "h": 0.25, "rot": 90, "drill": null}],   // absolute centre, size before rot, absolute rot, drill mm for thru_hole
    "courtyard": [[[x, y], ...]],                              // absolute polylines around the part (the box drawn on screen)
    "fab": [[[x, y], ...]],                                    // absolute body outline (sets the body size for the turn hint)
    "silk": []
  }]
}
```

- Pin 1 is the pad numbered `"1"` (or `"A1"`). Leave `num` empty when unknown.
- Through-hole pads (`type: thru_hole` with `drill`) and `holes` are what the camera locks onto: get their positions exact.
- `courtyard` and `fab` may be empty if you have no outlines; the box then comes from the pads.
- Write a converter as a module with `build_model(path) -> dict` (see `import_ipc2581.py`, `import_fab.py`) and add it to
  `load_board()` in `prepare.py`.

## Files

| File | What |
|---|---|
| `load_board.py` | one folder of board files -> finds them, runs `prepare.py`, checks, reports |
| `prepare.py` | board data -> `boards/B/model.json` + `index.json` |
| `board_model.py`, `import_ipc2581.py`, `import_fab.py` | readers for KiCad, IPC-2581, fab outputs |
| `build_index.py`, `bom_index.py` | part numbers -> BOM lines; barcode text -> BOM line |
| `check_model.py` | problems list, top-view drawing, lock test on a still |
| `placer.py` | the window: camera, lock, barcode reader, turn hints, buttons |
| `rings.py` | camera lock on the drilled holes (method and what failed: see its docstring) |
| `features.py` | re-finds a board that moved far |
| `orient.py` | finds the part being placed, its pin 1 and how to turn it |
| `inspect_photo.py` | arrival check: a photo of an assembled board, straightened, every part cut out with its pin 1 (section 6b) |
| `preview.py` | camera aiming preview |
| `cameras.py` | lists the cameras, a still from each |
| `test_render.py`, `test_orient.py` | run the drawing and the turn hint on saved frames |
| `test_scan.py` | scan, Loaded, Skip and Undo with no camera |
| `test_fab_import.py` | fab-file import on a made-up order, no camera and no OpenCV |
| `deps.py` | OpenCV and the barcode reader, with one line on how to install a missing one; `open_camera` per operating system |
| `boards/<name>/config.json` | per-board extra part numbers and parts not fitted (committed); the rest of `boards/` is generated |
