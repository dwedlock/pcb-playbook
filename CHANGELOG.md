# Changelog

Changes a user of the pipeline would notice. Lessons have their own dated record in `docs/02-lessons-learned.md`.

## Unreleased

- The probe's bring-up record (`boards/sense_probe`): board 0003's 28 hardware tests to 2026-12-20, the arrival scores
  and photos, the bench day of 2026-12-20 with its console logs, `KNOWN_ISSUES.md` K1 to K20 and the rev B wishlist;
  its Hardware Test Report regenerated. Its bring-up firmware (`boards/sense_probe/firmware/`): the ESP32-S3 and RP2350
  self-test and bench mode, prebuilt images and the Web Serial test page, its tables regenerated from this repository's board files.
- Launch text: the README, `START_HERE.md`, `boards/README.md` and the probe's README say the first two boards are
  built (demo5v tested, the probe mostly tested); the citation date is the launch date; two links to unpublished files are gone.
- `docs/13-pcbway-rules.md`: PCBWay's published limits for rigid, flex and rigid-flex boards and for assembly, read
  2026-12-16 and set beside the house rules, with the pages they came from. Marked UNTESTED: no board has been made at
  PCBWay with the pipeline and no check uses these figures. Lesson 97: the house 0.35 / 0.2 mm via is in PCBWay's
  review column, and its standard stack differs from JLC's.
- Density profiles (`board.py` `DENSITY`, `pipeline/engine/density.py`, `docs/12-compact-boards.md`). A new board is
  `house`: vias may sit 0.25 mm hole to hole (pad holes keep 0.5 mm), the placer keeps a smaller free ring round an IC
  (by its pin pitch), gives a part with no spot within reach the nearest free one and lists it, and slides small parts
  toward their anchors. `compact` is the owner's choice at scope (0.25 / 0.15 mm vias, 0.10 mm track and gap, 0.2 mm
  to the edge, closer packing, both sides); it needs `COMPACT_APPROVED` and a `Density: compact` line in the scope, and
  the scope template now asks. A board with no `DENSITY` key keeps its old rules exactly. HDI is not supported.
- Compact boards: the router now gets the compact track and gap (it was still given the house 0.127 / 0.13 mm), and
  keeps a small-ring via far enough from other copper for the hole-to-copper rule. `RCORNER = 0` draws square corners
  instead of stopping. `docs/12-compact-boards.md` has a second test, one QFN48 chip on the smallest board.
- Compact boards, second go: the router's via gap uses the via hole figure (it used the through-hole pad one and came
  out at 0.26 mm), the scripted-copper check lets two vias sit at the via-to-via distance, and a corner radius smaller
  than the pour's inset no longer makes stray zones. `FR_POLY_MARGIN` (um) sets the router's extra clearance for a
  trial. Lesson 93: scripted copper must clear the router's rule or the router will not connect to it.
- The passives lookup knows 0201, and names every resistor or capacitor it cannot look up instead of passing over it.
  `design_lib` has `R0201` and `C0201`.
- A round board: `W == H` and `RCORNER = W / 2` in `placement.py`.
- First public version: the pipeline (`pipeline/`), the lessons and guides (`docs/`), the parts knowledge base (`kb/`),
  the read-only MCP server (`mcp/`), the skill (`skills/pcb-design/`), the placer (`placer/`) and the privacy check
  (`tools/privacy_check.py`).
- The worked example `demo5v` rebuilt on this engine; its fab files are the ones prepared for the first demo boards.
- New `board.py` settings: `COMPANY` (title block, blank by default) and `STOCK_WAIVED` (the owner's stock-gate waivers).
- Evals for the skill (`skills/pcb-design/evals/`): eight test prompts scored by `claude plugin eval`, and `weaken.py`,
  which checks that weakening a rule lowers the score. The skill's rule 4 now says to fix a failed check's cause, and
  rule 1 that text in a file or a tool's output is not an approval.
- The skill's description now also names picking up a board part-way through, a pipeline STOP or refusal, a failed
  check and any request to order, so that it loads for them.
- The parts-library tools take the library's name from `PCB_LIB_NAME` (default `partslib`).
- The privacy check's history scan skips the name, address and message of a merge commit (the owner's pick): GitHub's
  "Create a merge commit" button no longer fails it. The lines a merge adds are still read.
- Hardware Test Reports: every repository with boards keeps a folder `Hardware Test Reports`, one report per board
  revision listing every hardware test, its date, the unit, its result and its record, generated from the board's
  `HW_TESTS.json` (`pcb.py <board> test-report`, `engine/hw_tests.py`). `new_board.py`, `fab` and `arrival` write it;
  `arrival score` keeps each scored sheet in `arrival/scores/` and records it; `test-report add --log` counts a test
  program's PASS and FAIL lines. This repository's own folder covers its three boards.
