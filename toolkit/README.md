# toolkit - small generic helpers

All are standard-library Python unless noted, and take their tool locations from environment variables instead of hard-coded paths.

| File | Purpose | Needs |
|---|---|---|
| `sexp.py` | parse/dump KiCad s-expressions (`parse`, `find`, `first`, `dump`, `Sym`) | - |
| `fpgen.py` | deterministic `.kicad_mod` writer (`FP` class: pads, custom polygon pads, lines, rects, circles, courtyard) | env `PCB_PRETTY` = output `.pretty` folder |
| `schrouter.py` | orthogonal A* wire router for generated schematics with pin-escape reservation | - |
| `dump_symbol_pins.py` | print pin number/name/type/hidden/x/y of `Lib:Symbol` from installed KiCad libraries; flags hidden and stacked pins | env `KICAD_SHARE` (folder holding `symbols/`) |
| `crop.py` | crop a render to its drawing and zoom a sub-window | Pillow |
| `render.ps1` | `kicad-cli pcb export pdf` + `pdftoppm` for top/bottom/any layer | KiCad 10, Poppler |
| `silk.py` | place reference designators in the first clear spot (needs KiCad's `pcbnew` Python) | pcbnew |
| `../placer/` | bench assembly helper: webcam over the board, packet barcode -> boxed spots, pin 1 and turn hints (now `placer/` at the top of this repo) | opencv-python, zxing-cpp, a webcam |

Environment variables used across `toolkit/`:

| Variable | Meaning | Example |
|---|---|---|
| `KICAD_SHARE` | KiCad `share/kicad` folder | `C:\Program Files\KiCad\10.0\share\kicad` |
| `KICAD_CLI` | `kicad-cli` executable | `C:\Program Files\KiCad\10.0\bin\kicad-cli.exe` |
| `KICAD_PY` | KiCad's bundled Python (has `pcbnew`) | `C:\Program Files\KiCad\10.0\bin\python.exe` |
| `FREEROUTING_JAR`, `JAVA_EXE` | autorouter (headless) | jar 2.x, Java 21+ |
| `PCB_PROJECT` | project folder containing `design.py` | - |
| `TMP` | scratch space on a drive with room | a folder on your largest drive |

Run KiCad-python scripts with `KICAD_PY`, everything else with any Python 3.10+ (numpy/opencv/pillow only for the footprint extraction and render helpers).
