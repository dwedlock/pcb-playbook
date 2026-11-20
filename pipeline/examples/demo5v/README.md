# demo5v: the pipeline's worked example

A tiny 2-layer board (30 x 22 mm): USB-C 5 V in (two 5.1k CC pull-downs), an AMS1117-3.3 LDO, a green power LED and a 4-pin
2.54 mm header (5V, 3V3, GND, GND); JLC Basic parts except the USB-C receptacle and the header (no Basic USB-C exists).
Built 2026-10-15 from `python pipeline/new_board.py` through every stage of `python pipeline/pcb.py` to the fab package in
`fab/`, and rebuilt 2026-11-13 on that day's engine (KiCad 10.0.8, Freerouting 2.5.0): gate A, gate B with its trial
route, route, finish, fab (DRC 0 errors, 0 unconnected; every finish gate passes; 0 connections left to hand-finish).
It is not a product. Its first five boards are being ordered in November 2026 to prove the pipeline on real copper;
their bring-up log will be added here (`fab/arrival/` holds the arrival checks).

On 2026-11-20 gate A was re-opened to blank the title block's company field, the only change. Because the order package for the
first boards was already with the owner, the owner released the approved copper onto the new placement instead of routing again
(`pipeline/README.md`, "Carrying approved copper"): every footprint, track, via and zone is the one from the 2026-11-19
build, every gate was run again, and the 13 Gerber and drill files, the BOM and the CPL in `fab/jlc/` equal the ones in that
package. The router's own files for that build (`route/*.dsn`, `*.ses`, logs) are not kept.

The approvals in `APPROVALS.json` say **DEMO ONLY**: no owner approved anything. They name the commits of this repo that
hold the frozen gate A and gate B copies. After an engine change that moves the placement, the rules file or the project
settings, `gate-a --rerun` refuses on the stale hash. On a real board that refusal means stop and ask the owner
(`pipeline/README.md`, "Re-opening a gate"). This demo has no owner, so its maintainer rebuilds with `REOPEN_GATE_A=1`,
commits the frozen copy, and records new demo approvals with `approve` / `approve-b` and the same DEMO ONLY words. If you
are trying the pipeline out, do that on a copy of this folder, never here. It holds gates A and B only (`GATES` "AB");
a board begun today holds S, P, F, A, B and R (`pipeline/README.md`).

`DISCLAIMER.md` at the top of the repository applies to this board as to everything here: it is not certified, and
building it is your own responsibility under your local rules.

`KNOWN_ISSUES.md` lists what is already known to be imperfect on this revision.

| Source (edit) | What |
| --- | --- |
| `SCOPE_demo5v.md` | the must-haves (answered for the demo) and a placeholder market review row |
| `board.py` | settings; `COPPER_STYLE` allows a 1.5 mm neck for the USB-C VBUS pads |
| `scripts/design.py` | parts by pin name, LCSC numbers |
| `scripts/placement.py` | outline, J1 and J2 fixed at the edges, the rest auto-placed from anchors |
| `scripts/symbols_demo5v.py` | three symbols kept by hand |
| `scripts/power_paths.py` | four 0.5 A paths for the power gate |

Everything else is generated: never edit it, rerun the stage.
