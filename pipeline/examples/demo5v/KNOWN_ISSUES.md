# demo5v rev B: known issues

What we already know is imperfect on this revision. Something not on this list is a new finding
(`boards/FINDINGS.md`).

- Rev B arrived on 2026-12-11, five boards assembled by the fab; bring-up of board 1 is under way
  (`BRINGUP_demo5v_revB.md`). It passed the arrival check (camera, power-off readings, first power) the same day.
  The firmware (`firmware/`, 0.1.0) has not run on copper yet.
- The OFF button (SW2) cannot clear a steady red "tripped" light, as gate P item 59 says it would: the firmware cannot
  read CLRn (U8's own test note), so a press while the output is already off is invisible to it. `off` or `on` clears
  the light. With the output on, the firmware tells a press from a hardware trip by the current and TH1 just before,
  and lights the red light only for a trip. A next revision could give CLRn a path to a spare pin.
- The watchdog is started by the firmware at reset; gate P item 60 asks for it to be forced on in the option bytes,
  so no firmware bug can leave it off. That one-time write is still to do (`firmware/README.md`, "Later").
- Cost: the order came to about A$36 a board assembled at 5 off, before shipping. The scope asked for US$15. The fee
  for 17 Extended part types (A$69.56 an order) and the microcontroller (A$5.15 each) are most of it; fewer Extended
  types is a job for the next revision.
- The current-sense amplifier's two inputs meet the sense resistor R23 at its pad centres, not the inner edges (gate B
  item 9, the owner's OK). The pad copper adds up to about 0.5 % gain error; the firmware's calibration takes it out.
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
