# demo5v: the pipeline's worked example (rev B)

A small USB bench supply, 70 x 45 mm on 4 layers, about 130 parts. A PC sets an output voltage (0 to 5.0 V) and a
current limit (5 to 500 mA) by typed commands over USB-C and reads back volts, amps and the state. A boost stage makes
about 6 V, a linear stage holds the voltage and the current limit, and a hardware latch switches the output off and
keeps it off when the load stays over the limit too long or the board gets too hot. `SCOPE_demo5v.md` has the
must-haves and the block sketch.

**Have one of these boards and want to use it?** Go to [Got a built board?](#got-a-built-board) below. You need no KiCad.

It went through every gate a board begun today holds: scope (S), parts and schematic (P), floorplan (F), placement
(A), power copper (B, with a trial route) and final copper (R), then the route, finish and fab stages. **The approvals
in `APPROVALS.json` are the owner's own typed words** (2026-11-20 to 11-22), so this is a real record, not a demo one.
It also shows the parts of the process that are easy to skip:

- **Re-opening the scope.** Rev A (USB-C in, a fixed 3.3 V regulator, 13 parts) had passed its gates and had a fab
  package when the owner asked for more. Nothing of it was ordered; rev B was built from a new scope in its own folder
  and took rev A's place here when its fab package was made (rev A stays in this repository's history).
- **Re-opening gate P** for one footprint at gate A, and **gate B twice**: once after the owner's five screenshots of
  untidy power copper (`docs/02` section 83), once to straighten four ground via stubs the finish check failed in
  approved copper (section 84). Each re-open was the owner's call and got a new hash and a new typed approval.
- **Finishing the last links.** The route left two connections open; the owner asked for them to be routed by the
  thread rather than by hand in KiCad, and they are kept in `hand_routes.json` like any hand routes (section 84).

The recorded paths in `APPROVALS.json` name the folder the gates were built in (`demo5v_revB`); each record's commit
holds the frozen copy there. **Status: built; board 1 passes its arrival check and its full self-test, and the bench tests are still to come (not yet verified).** The owner ordered rev B from JLCPCB on 2026-11-28 (UTC): 5 boards, all 5 assembled
(Economic PCBA, top side), LeadFree HASL, FR4 TG135, via option 0.3mm/(0.4/0.45mm), from the files in `fab/jlc/` (zip
sha256 `1b7561c5`, BOM `26119cf1`, CPL `8fd12e8b`; board `988d1459`, gate R `0ac5fcd3`). The quote: boards A$19.66,
assembly A$160.96 (55 part types A$63.84, the fee for 17 Extended part types A$69.56, hand-soldering J2 A$5.42), A$180.62
before shipping. Before paying, the settings page, all 55 matched parts and every pin-1 and cathode mark in the fab's
placement preview were read against this folder; the fab's form had picked FR4 TG155 (A$5.09) and was set back to
TG135. The boards arrived on 2026-12-11 and board 1 passed the arrival check that day (`BRINGUP_demo5v_revB.md`); its
firmware is in `firmware/` (0.1.4 now; "Board 1 so far" below), and `gui/` is a page that drives it from Chrome or Edge.
`DISCLAIMER.md` at the top of the repository applies to this board as to everything here: it is not certified, and
building it is your own responsibility under your local rules. If you are trying the pipeline out, do that on a copy of
this folder (`pipeline/new_board.py` for a board of your own), never here.

## Got a built board?

You need no KiCad and no design tools to use one, only:

- a **USB-C cable, short, plugged straight into the computer** (on board 1, a long cable made flashing take up to 30
  minutes and upset the reading of what the USB port offers);
- **Chrome or Edge** for the control page (it uses Web Serial), or any serial terminal that raises DTR (any baud rate);
- for the self-test's load steps and the calibration, a **resistor of 2 to 40 ohm, 0.5 W or more** (10 ohm is best),
  and for calibration a **multimeter**.

1. **Read `KNOWN_ISSUES.md`, and "Still to test" in [the test report](../../../Hardware%20Test%20Reports/demo5v_revB.md).**
   The hardware over-current and over-temperature trips (U9), the reverse-voltage protection (Q6), the back-feed
   diode (D5) and the overshoot after a short have not been tested on a board yet. Do not rely on them, and do not
   connect anything that can push power back into the output, such as a battery or another supply.
2. **Plug it in with nothing on J2.** The green light comes on and the computer lists a serial port, "demo5v USB bench
   supply (rev B)" (Windows may call it "USB Serial Device"). Windows 10 and 11, macOS and Linux need no driver for it;
   on Linux your user may need to be in the `dialout` group. No port means the chip has no firmware yet: flash it
   (`firmware/README.md`, "Flash it").
3. **Open the control page:** `gui/demo5v_gui.html` in Chrome or Edge (double-click the file; nothing to install, it
   fetches nothing), press **Connect** and pick the board (`gui/README.md`). In a terminal, type `help`, then `read`.
   The first line the board prints names its firmware version.
4. **Check its calibration:** **Show calibration** on the page, or `cal show`. "from flash" means the board was
   calibrated; "none stored" means it uses the design's values, and its current then reads up to about 8 % high
   (`KNOWN_ISSUES.md`): calibrate it with the multimeter (`firmware/README.md`, "Calibration").
5. **Run the self-test** with the resistor to hand (**Self-test** on the page, or `selftest`). It prints PASS or FAIL
   for each part and asks a few questions on the way. Keep its output (**Save last test output** on the page).
6. **Use it:** set the voltage (0 to 5.00 V) and the current limit (5 to 500 mA), then ON. The output is off at
   power-up, after a reset and after a trip, and only ON (`on`) switches it on. The board's own OFF button (SW2)
   switches the output off in hardware, even if the firmware has stopped. On a USB port that offers only default USB
   power the current is capped at 300 mA.

**Which board is it?** Nothing on a board says its number. Board 1 (below) runs firmware 0.1.4 and is the only one
calibrated so far; its `cal show` gives "current read: true = 0.95181 x read + -0.0046 A" and "voltage made: true =
0.99143 x asked + -0.0014 V" (`test_logs/2026-12-12_cal_board1_fw0.1.4.txt`). Boards 2 to 5 have not been powered
here.

This board is a worked example, not a certified instrument (`DISCLAIMER.md`): you use it at your own risk. Findings and
corrections are welcome ("Taking part" in the top `README.md`).

## Board 1 so far

![Board 1 from above, as it arrived (the photo straightened)](photos/board1_top_straightened.jpg)

| Test | Date | Result |
| --- | --- | --- |
| Arrival check: camera, resistance to ground on each rail, first power from USB (20 mA, every rail right) | 2026-12-11 | PASS |
| Self-test, firmware 0.1.0 | 2026-12-11 | 22 PASS, 2 FAIL, 1 WARN: a design quirk (accepted, `KNOWN_ISSUES.md`) and a test-order mistake (fixed in 0.1.1) |
| Self-test, firmware 0.1.3, 33 ohm load | 2026-12-12 | 31 PASS, 2 FAIL: the over-current check tripped when a test lowered the limit under load (fixed in 0.1.4) |
| Calibration, `cal v` and `cal i`, firmware 0.1.4 | 2026-12-12 | saved; before it the current read about 8 % high (the sense tap, `KNOWN_ISSUES.md`) |
| Self-test, firmware 0.1.4, calibrated, 33 ohm load | 2026-12-12 | 34 PASS, 0 FAIL, 0 WARN |
| Reset test: the output on, then `reset` (the yellow ON light goes out) | 2026-12-12 | PASS |
| Bench tests: U9's over-current and over-temperature trips, Q6 reverse voltage, D5 back-feed, overshoot after a short | | still to do |

Every test, with its record, is in [the hardware test report](../../../Hardware%20Test%20Reports/demo5v_revB.md); the
day-by-day notes are in `BRINGUP_demo5v_revB.md` and the self-test and calibration output in `test_logs/`. More photos
of board 1 are in `photos/`.

## The control page

`gui/demo5v_gui.html` drives the board from Chrome or Edge over the same USB cable: one file, nothing to install. It
shows the output's volts, amps and watts live with a chart, has big ON and OFF buttons (Esc switches the output off
too), sets the voltage, the current limit and the trip time, and runs the self-test and both calibrations from buttons;
it can log every reading to a .csv file. Board 1's calibration, self-test and reset test on 2026-12-12 ran through it.
How to use it: `gui/README.md`.

![The control page with the output on at 5 V and 240 mA, its chart and its controls](gui/screenshot_output_on.png)

![The control page's console running the self-test](gui/screenshot_selftest.png)

Both pictures are from the page's demo mode ("Try without a board"), which simulates a board: their numbers are made up
from the design's values and are not measurements.

## The folder

Board folder for the playbook's pipeline (`pipeline/README.md` in pcb-ai-playbook). Everything here is either a
source file (edit it) or generated by `python pipeline/pcb.py <this folder> <stage>` (never edit it by hand: fix the
source or the engine and rerun).

| Source (edit) | What |
| --- | --- |
| `SCOPE_demo5v.md` | the ten must-haves and the market review; no schematic until `scope-check` passes |
| `board.py` | name, outline, gate recipes, the board's own tables, fab notes |
| `scripts/design.py` | every part and its nets (by pin name), LCSC numbers |
| `scripts/placement.py` | outline, fixed parts, groups, anchors, net classes |
| `scripts/symbols_demo5v.py` | the board's own symbols from the datasheets' pin tables |
| `firmware/` | the microcontroller's firmware: USB console, limits, trips, self-test, calibration (its own README) |
| `gui/` | a one-file control page for the board (Web Serial in Chrome or Edge; a simulated board to try it) |

| Stage | Writes | Then |
| --- | --- | --- |
| `scope-check` | nothing | fill the open must-haves |
| `gate-a` | `demo5v.kicad_sch/.kicad_pcb/.kicad_pro/.kicad_dru`, `gateA/` (renders, BOM, frozen copy + hash) | owner approves gate A |
| `gate-b` | power copper, `gateB/` (report, renders, frozen copy + hash) | owner approves gate B |
| `route` | the routed board, `route/` | `capture` the owner's hand routes if any |
| `finish` | `route/gates.json`, `HAND_FINISH.md` | every gate passes |
| `fab` | `fab/` (JLC zip, BOM, CPL, STEP, PDFs, renders, README, hashes) | the owner orders |
