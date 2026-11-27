# placer: camera help for hand-placing parts

Hand-loading a board from a pile of component bags? Point a webcam down at the board and photograph each bag's label with
your phone. The window lights up every spot that part goes, marks pin 1 (or the cathode), shows a magnified view of the
spot to do now, and counts what is left. Press **Loaded** when the part is down, **Skip** when a spot has to wait.

- Works from your board files: KiCad (`.kicad_pcb`), IPC-2581 (Altium, OrCAD/Allegro, Siemens, Zuken, ... exports) or
  plain fab outputs (pick-and-place, drill and Gerbers) from any CAD tool.
- Reads the barcodes distributors print on the bags: DigiKey (Data Matrix and Code 128), Mouser, LCSC. A bag whose part is
  not on the board says so, which stops a wrong variant going on.
- Locks onto the board by its drilled holes and keeps up when the board moves or hands get in the way.
- Runs locally (Python, OpenCV); nothing is uploaded.
- It helps you put parts in the right place; it does not check that the board is safe or correct to power
  (`../DISCLAIMER.md`). Soldering, lithium cells and supplies are your responsibility.

What you need: one webcam over the board (1080p works down to 0805 parts and larger ICs; see Limits for smaller), a
phone, and a board with a few plated mounting holes or a through-hole header. A second webcam can read the bags instead
of the phone. First real board: `docs/FIELD_TEST_2026-10-16.md`.

**AI agents: read `AGENTS.md`**, the step-by-step guide (formats, checks, camera, running, the model format for writing a
converter, how to help at the bench).

## Try it with no board and no camera

```
python examples/demo_board/make_model.py
python prepare.py --name demo --model examples/demo_board/model.json
python examples/demo_board/make_labels.py
python placer.py --board demo --camera none --bag-folder scans
```

That is a made-up 60 x 40 mm board, drawn in the window. Open `examples/demo_board/labels.png` on another screen or print
it, take a phone photo of a label and save it into `scans/`: that part's spots light up. Press Loaded, Skip, Undo.

## Checking an assembled board

A board back from an assembly house can be checked from one phone photo before anything is powered:
`python inspect_photo.py --board myboard photo.jpg` locks the board model onto the photo, straightens it, and writes
contact sheets with every part twice (as photographed, and with its pads and pin 1 drawn on), so a missing, turned or
bridged part stands out. `AGENTS.md` section 6b has the details.

## Setup (once)

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt     (Linux/macOS: .venv/bin/python)
```

Camera about 25-30 cm above the board, looking straight down, board filling most of the frame. Even light; a dark mat under
the board helps. The bag camera points at a clear spot beside the board where you hold the bag label, 10-20 cm away.
`python cameras.py` lists the cameras and saves a still from each (`shots/cameras.jpg`) so you can tell which number is
which. Run `python preview.py N` to aim and focus camera N (q closes it). Only one program can hold a camera.

## Each board

The easy way: put the board's files in one folder (a `.kicad_pcb`, an IPC-2581 export, or the pick-and-place, drill and
Gerber files, plus a BOM CSV or picks JSON if you have one) and run

```
python load_board.py myfolder --name myboard
python placer.py --board myboard --camera 0 --bag-camera 1
```

It finds the files, prepares and checks the board, and prints its size, the parts, how many BOM lines a barcode can find,
the problems, and the top view to compare with the board. By hand, the same steps are:

```
python prepare.py --name myboard --pcb board.kicad_pcb            (or an IPC-2581 board.xml)
python prepare.py --name myboard --pnp pos.csv --drill PTH.drl --outline edge.gbr --copper top.gtl --paste top.gtp
python check_model.py myboard                                     (problems + boards/myboard/model_check.png)
python placer.py --board myboard --camera 0 --bag-camera 1
```

**One webcam and a phone** (what most people have): `python placer.py --board myboard --camera 0 --bag-folder scans`.
Photograph each bag label with the phone and get the photo into that folder (OneDrive or iCloud camera upload, Phone Link,
a shared folder, or save it there by hand). Each new photo scans once, like a bag on a camera; photos already in the
folder at start are ignored. A phone photo reads far better than a webcam: a 12 MP close-up of a DigiKey label decodes in
a quarter of a second. iPhones: set Settings > Camera > Formats to Most Compatible (HEIC can't be read). A phone can also be
a live webcam (Windows Phone Link for Android, or an app such as Camo or DroidCam), then use it as `--bag-camera N`.

`--camera none` shows a drawing of the board instead of the board camera (to start before that camera is set up);
`--bag-camera none` (the default) reads barcodes on the board camera. Either can also be a still image, to try the window.

Add `--picks shopping/picks.json` and/or `--bom bom.csv` to `prepare.py` for distributor part numbers and notes. From fab
outputs the tool has no pin numbers, so it cannot mark pin 1.

`prepare.py` writes `boards/<name>/model.json` (pads, outlines, holes) and `index.json` (which barcode text means which
BOM line). Part numbers come from footprint fields (`MPN`, `LCSC`, `DigiKey`, `Mouser`, ...), from the picks file
(DigiKey/Mouser numbers and alternates) and from `boards/<name>/config.json`:

```json
{"aliases": {"U7": ["TPS62A01ADRLR"]}, "dnp": {"R10": "Not fitted: NTC on J3 instead."}}
```

Use `aliases` for order codes that are not in the board files (a substitute part, the code printed on the bag) and `dnp` for
parts that are not fitted. Re-run `prepare.py` after the board changes. Progress (placed and skipped spots) is kept in
`boards/<name>/state.json`; delete it to start a new board.

Labels it reads (zxing-cpp): DigiKey Data Matrix (ISO 15434) and Code 128, Mouser Code 128, LCSC QR. A label is matched on
manufacturer or distributor part number. Parts without a part number are found with Find (`/`, type the ref).

## In the window

| Button | Key | What |
|---|---|---|
| Loaded | Space | the magenta spot is done: mark it loaded (green) and move to the next one |
| Skip | Tab | this spot cannot be loaded now: mark it skipped (orange) and move on |
| Next part / Back | n / p | next part that still has spots to do / previous BOM line |
| Undo | u | un-mark the highlighted spot if it is marked, else the last loaded; the button names it ("Undo C6") |
| Find | / | type a ref (C42) or part number, Enter |
| Focus | g | sweep the lens and fix focus on the board; `f` = autofocus, `[` `]` by hand (steps of 5) |
| Re-lock | l | find the board from scratch |
| Drawing / Camera | d | board view: the board camera or a drawing of the board |

The bag preview at the top right boxes each label it reads: green when it matches a BOM line, red when not. After a scan the
part's spots are filled on the board (magenta = do now, yellow = still to do, orange = skipped) and a ring pulses on the first
one. The bottom line counts loaded and skipped spots for the whole board.

Focus: autofocus hunts on a PCB, so the board camera uses a fixed focus. With no saved focus it sweeps at start (keep hands
clear for a few seconds), and the setting found is kept in `state.json` and reapplied next time; press Focus (g) after
moving the camera. A C920 25-30 cm above the board focused at 20 (2026-10-16); its sharp zone is narrow (300 at 10,
780 at 20, 100 at 30).

Other keys: `r` turns the view 90 degrees, `z` whole camera or board only, `a` shows all loaded parts, `m` locks by clicking
the mounting holes in order, `q` quits. Click a part on the board to see what goes there.

The bottom line goes green when the board is locked ("42 holes measured, fit 0.05 mm"). It stays locked when hands or tweezers
cover part of the board and re-finds the board after it moves.

`--record` also saves the window (and the camera frames) at each scan, Loaded and Skip under
`boards/<name>/session/<date_time>/`, for how-to guides or checking a board later. These show your board: review them
before sharing.

Every 3 s the window saves `boards/<name>/shots/placer_latest.jpg` and `raw_latest.png`, so a remote helper can see the bench.

## How it works

- `rings.py`: the lock. Every drilled hole is a copper ring on solder mask; a ring template in an R - B ("copper") image is
  matched near each predicted hole and a homography fitted to all of them. First lock from the green board outline plus a
  RANSAC over the mounting holes. See the module docstring for what did not work.
- `features.py`: SIFT keyframe that re-finds a board that moved too far for the hole search.
- `orient.py`: the turn hints. A board-frame reference image (pixels that stay still for 5 s join it; the spot being worked on
  is frozen) shows what is new; a box of the part's body size is fitted to it, and a pin-1 cue on the part decides which
  corner is pin 1: the red logo on u-blox modules (SAM-M10Q data sheet, figure 4), a dot for ICs, the band for 2-pin diodes.
  The answer is "turn it N degrees clockwise or anticlockwise" plus an arrow. It ignores parts smaller than about 1 mm and a
  part that has sat still for 5 s.
- `bom_index.py`: barcode text to BOM line (splits ISO 15434 separators, strips data identifiers like `1P`).
- `board_model.py`, `import_ipc2581.py`, `import_fab.py`: the readers. All three give the same holes (51 of 51) and lock on
  the same bench photos of the mother_hat to 0.04-0.05 mm.
- `check_model.py`: lists problems, draws the model, and test-locks on a saved camera frame.
- `test_render.py`, `test_orient.py`: run the drawing and the turn hint on saved stills, without a camera.
- `test_scan.py`: scan -> highlight -> Loaded / Skip / Undo with no camera at all (drawn board, generated label).
- `test_fab_import.py`: fab-file import on a made-up order (BOM with a byte-order mark, pick-and-place with no package
  names); needs no camera and no OpenCV.
- `cameras.py`: lists the cameras and saves a still from each.
- `deps.py`: asks for OpenCV and the barcode reader in one place, so a missing package says what to install, and opens
  cameras the way the operating system wants.

## Assembly sheet (print it)

```
python assembly_sheet.py --board myboard [--rot 90] [--flag "U3=redo before power"]
```

An A3 PDF for finishing a board by hand, at a microscope say: page 1 draws the top side about 4x life size with every
designator and pin 1 (red dot) or the cathode (K); page 2 lists value, manufacturer part number and package with the
designators still to place (a box to tick) and those already loaded, from the placer's progress. `--rot` turns the drawing
to match how the board sits in front of you; `--flag` marks parts in red with a note.

## Limits

- **The board camera sets how small you can go.** A 1080p webcam (Logitech C920) 25-30 cm above the board gives about
  9 pixels per mm: fine for ICs, modules and 1206/0805 parts, too coarse to see pin-1 dots on SOT-23/SOT-563/MSOP/small
  QFN parts or to check 0402s. Aim for 20 px/mm or more (a 4K camera, a camera closer in, or a microscope camera). See
  `docs/FIELD_TEST_2026-10-16.md` for the first real board.
- A fixed-focus webcam such as the Logitech C270 as the bag camera reads labels only close up (about 20 cm) and square on:
  from 50 cm a DigiKey Data Matrix is about 1 pixel per dot. Phone photos (`--bag-folder`) are the reliable route.
- **Cameras have only been used on Windows.** There they open through DirectShow; on Linux and macOS the placer now asks
  for the system's own camera backend, which nobody has tried yet with a real camera.
- **Fab files give a rougher model than a KiCad board or an IPC-2581 export.** No pin 1, part centres as the fab's file
  gives them, and a part's pads by nearness. Give the BOM with them: a JLC pick-and-place file names no packages.
- A bag held up to the board camera also scans, so the bag camera must not see the board's own labels, and vice versa.
- Tall parts look shifted (the top is above the board plane), so the found box can sit a little off the pads.
- The pin-1 dot on small ICs is often too small for a 1080p webcam at this distance: the hint then says to check by eye.
