# demo5v rev B: known issues

What we already know is imperfect on this revision. Something not on this list is a new finding
(`boards/FINDINGS.md`).

- Rev B arrived on 2026-12-11, five boards assembled by the fab; bring-up of board 1 is under way
  (`BRINGUP_demo5v_revB.md`). It passed the arrival check (camera, power-off readings, first power) the same day.
  Firmware 0.1.0 ran its self-test on board 1 that evening: 22 PASS, 2 FAIL, 1 WARN (below). On 2026-12-12, after
  calibration, firmware 0.1.4 passed the whole self-test with a 33 ohm load (34 PASS, 0 FAIL); the bench tests the
  self-test cannot do are still to come.
- With the latch off and a voltage set point above 0, the output is not 0 V: it creeps up to about 0.15 to 0.2 V
  (board 1: 0.153 V after 300 ms at a 2.5 V set point). D10 holds DRIVE low as it should, so Q1 stays off, but the
  voltage amplifier U7A then lifts FB to the set point through its anti-wind-up path (Q4, D7), and FB reaches J2
  through R32 (15k); the standing load (Q3, D6) stops it there. It can push at most about 0.13 mA. In use the
  firmware writes both set points 0 whenever the output is off (a command, a trip, the button or a reset), so only
  the self-test's latch-off step and a hung firmware (until the watchdog resets it) show it. Simulated in
  `research/sim/latch_off.cir`; lesson 95. The owner's call on 2026-12-11: accept it on rev B; the self-test (from
  0.1.1) checks D10 by the DRIVE line it clamps and passes the output up to 0.40 V. A next revision could have the
  latch hold the set point at 0 as well: U8's spare Qn output driving a small N-channel FET across C21.
- The OFF button (SW2) cannot clear a steady red "tripped" light, as gate P item 59 says it would: the firmware cannot
  read CLRn (U8's own test note), so a press while the output is already off is invisible to it. `off` or `on` clears
  the light. With the output on, the firmware tells a press from a hardware trip by the current and TH1 just before,
  and lights the red light only for a trip. A next revision could give CLRn a path to a spare pin.
- The watchdog is started by the firmware at reset; gate P item 60 asks for it to be forced on in the option bytes,
  so no firmware bug can leave it off. That one-time write is still to do (`firmware/README.md`, "Later").
- Cost: the order came to about A$36 a board assembled at 5 off, before shipping. The scope asked for US$15. The fee
  for 17 Extended part types (A$69.56 an order) and the microcontroller (A$5.15 each) are most of it; fewer Extended
  types is a job for the next revision.
- The current reads high before calibration (board 1, 2026-12-12: about 8 %; the self-test read 0.135 A where the
  owner's meter, in `cal i`, read 0.120 A). Part of it is the layout: U6's IN+ meets R23 at its pad centre (gate B item
  9, the owner's OK), but IN- (`PASS_S`) meets the power path at Q1's source pad, not at R23.2, so about 3.6 mm of
  0.5 mm track (7 squares, about 3.5 mOhm, 3.5 % of R23) sits inside the measurement. The rest is the standing-load
  model (about 1.7 mA low at 5 V) and part tolerances. Found by the bring-up, not by gate B or gate R: the old note
  here said both inputs met R23 and put the error at 0.5 %. `cal i` takes it out (its gain about 0.92, inside the 0.9
  to 1.1 it accepts). A next revision runs the `PASS_S` tap from R23.2 itself, and a finish check should prove each
  Kelvin tap ends on the shunt's own pad.
- Q1, the output transistor, is limited by heat: the copper under its tab (gate B item 10) and the firmware's TH1 limit
  set the continuous power, which has to be measured at bring-up.
- Q1's tab paste is KiCad's stock four-window pattern (90 %), accepted by the owner at gate A (`board.py` IPC_ACCEPT).
- L3 carries a 3.3 V line across a layer whose signals run up and down (gate B item 14).
- The microcontroller's analogue supply pin (U5 VDDA) has 100 nF and 1 uF to ground (C16, C17); the datasheet's supply
  figure shows 10 nF and 1 uF. Found by the datasheet comparison on 2026-11-26, after gate P was approved; nobody had
  recorded a reason (`trace/TRACE_SHEETS.html`, item A3). The owner's call on 2026-11-27: leave rev B as it is and fit
  10 nF at the next revision.
- The 13 test pads (TP3 to TP15) have no names on the silkscreen. The scope asked for a label on every test point; the
  top side has no room beside 6 of them, even for a number. Found by the pre-order review on 2026-11-27. The owner's
  pick that day: keep 70 x 45 mm, name them on the printed map in the arrival pack, and give them room at the next
  revision. The output polarity, the rating, BOOT, OFF and the debug pin names are on the silk.
- The router's results move between runs (two to three connections left open, never the same ones): a rerun of the
  route stage may need its last links finished again.
