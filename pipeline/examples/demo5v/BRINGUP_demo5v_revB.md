# demo5v rev B: bring-up log

The dated record of bringing up rev B, kept by hand beside the generated arrival pack
([arrival/ARRIVAL_demo5v.md](arrival/ARRIVAL_demo5v.md), playbook `docs/10-arrival-inspection.md`). Each bench test is
also a line in `HW_TESTS.json`, which writes this revision's page in `Hardware Test Reports/`.

This is a record of one bench, not a guarantee: the playbook does not replace a qualified engineer or your local
electrical rules (`DISCLAIMER.md`).

## 2026-12-11: arrival

Five boards arrived from the fab, all assembled (top side only, J2 hand-soldered by the fab, J3 left off as ordered).
The owner is bringing up **board 1** first; the other four wait.

The arrival pack was rebuilt from the board as ordered (gate R 0ac5fcd3). It is the same as the pack the fab stage made
at the order check: the last change before the order (one dead-end USB_DP stub) moves no probe point.

### Step 1: under the camera, board 1: PASS

Photos: one phone photo of the whole top side, two close-ups (the output end and the USB end) and one of the underside.
The whole-board photo was straightened onto the board drawing from its four mounting holes and compared window by window
(W1 to W9) with `arrival/windows/`.

| Check | Result |
|---|---|
| Parts present | all 131 top-side parts; underside empty, as designed |
| Pads that should be empty | J3 empty |
| J2 (output terminal) | fitted, both joints soldered through on the underside |
| J1 (USB-C) | fitted, four shell tabs soldered on the underside |
| Bridges, tombstones, lifted or shifted parts | none seen, B1 to B5 included |
| Orientation, readable marks | U5 (dot), U3 (tab), U9 (text), Q1 (tab), D2, D5 and D14 (bands) match the design |
| Orientation, not readable in a photo | the SOT-23s, U1 and U10 (SOT-23-6), U4 and the 0603 LEDs: left to the meter and first power |
| Finish | lead-free HASL on every bare pad and hole |
| Cleanliness | no flux residue seen |

One thing that looked wrong and was not: in the whole-board photo the annular ring of H4 and the fiducial beside it
looked like bare copper. In the close-up of the same corner the ring is silver. Flat HASL pads mirror whatever is above
the board, so a pad can take the colour of a hand or a lamp. Before calling a finish fault, look at the pad again from
another angle.

The probe points on the owner's own photo, with every test pad named (the silkscreen has no room for the names, a known
issue of this revision), were made for this session from the straightened photo.

### Step 2: power off, resistance to GND, board 1

Waiting for the readings.
