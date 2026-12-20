# cs_probe bring-up GUI

`cs_probe_gui.html` is one page that runs the bring-up firmware from a browser. Open it in Chrome or Edge (they have Web
Serial), press **Connect** and pick the board's port: the S3's native USB on the own USB-C (J1). Nothing is installed
and nothing is fetched from the internet. **Try without a board** runs a pretend board in the page.

- **Run tests** sends `r`. Results fill the test list as they arrive, and the counters show pass, fail, check and skip.
- When the board asks a question (screen, buttons, LED, buzzer, bench steps), a yellow card shows it, with Yes, No and
  Skip buttons. The y, n and s keys work too.
- **Board map**: every part on the top side, coloured by the tests that cover it (the firmware's own rule from
  `main.cpp`). Click a part to see its tests. The parts list filters to fail and check, or parts to look at by eye.
- **RP2350 USB boot** sends `b` (hold BOOTSEL SW3 through the countdown). **Reset test** sends `w` after a run.
- **Save results** writes a CSV of every test and part; **Save log** writes the raw console.

The page only sends the console's own keys, so the firmware's limits and off states protect the board whatever the page
does.

`cs_probe_gui.html` is generated: edit `gui_template.html`, then run `python gen_gui.py` (after `gen_bringup.py`
whenever the test list changes). The test list, part list and part positions come from `s3/src/gen_tests.h`,
`s3/src/gen_parts.h` and `boards/sense_probe/fab/jlc/positions.csv`.
