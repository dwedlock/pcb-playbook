# demo5v rev B: known issues

What we already know is imperfect on this revision. Something not on this list is a new finding
(`boards/FINDINGS.md`).

- No board has been ordered or built: every value is a design value, and the firmware's self-test has not run on
  copper.
- The current-sense amplifier's two inputs meet the sense resistor R23 at its pad centres, not the inner edges (gate B
  item 9, the owner's OK). The pad copper adds up to about 0.5 % gain error; the firmware's calibration takes it out.
- Q1, the output transistor, is limited by heat: the copper under its tab (gate B item 10) and the firmware's TH1 limit
  set the continuous power, which has to be measured at bring-up.
- Q1's tab paste is KiCad's stock four-window pattern (90 %), accepted by the owner at gate A (`board.py` IPC_ACCEPT).
- L3 carries a 3.3 V line across a layer whose signals run up and down (gate B item 14).
- The router's results move between runs (two to three connections left open, never the same ones): a rerun of the
  route stage may need its last links finished again.
