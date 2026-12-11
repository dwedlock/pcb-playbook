# demo5v rev B: hardware test report

| | |
|---|---|
| Report date | 2026-12-11 |
| Board state | built (2026-12-11): 5 boards arrived assembled by the fab (top side, J2 hand-soldered, J3 not fitted); board 1 under bring-up |
| Board folder | `pipeline/examples/demo5v` |
| Hardware tests | 13 recorded, the latest on 2026-12-12 |

## Latest result per unit

| Unit | Tests | Last test | Last result | Faults found (FAIL) |
|---|---|---|---|---|
| board 1 | 13 | 2026-12-12 | PASS | 2 (1 fixed) |

## Every test

| # | Date | Unit | Test | Result | What it showed | Record |
|---|---|---|---|---|---|---|
| T1 | 2026-12-11 | board 1 | Arrival step 1: camera check (top, close-ups, underside) | PASS | all 131 top-side parts present, underside empty, no bridges or tombstones; readable pin 1 marks and diode bands match; small SOT-23s and LEDs left to the meter and first power | [BRINGUP_demo5v_revB.md](../pipeline/examples/demo5v/BRINGUP_demo5v_revB.md) |
| T2 | 2026-12-11 | board 1 | Arrival readings scored (2026-12-11_readings_step2_board1.md) | CHECK | 6 readings: 4 PASS, 2 CHECK, 0 FAIL; P3 +3V3 220 ohm and P4 +3V3A 240 ohm, under the 1k the resistors-only model expects **Resolved:** not a fault: board 2 reads 270 ohm on TP5 (within 20 %) and the diode test TP5 reads 0.261 V (no short); the 3.3 V rails' chips load them to about 250 ohm, which the resistors-only model leaves out | [arrival/scores/2026-12-11_readings_step2_board1.md](../pipeline/examples/demo5v/arrival/scores/2026-12-11_readings_step2_board1.md) |
| T3 | 2026-12-11 | board 1 | Arrival readings scored (2026-12-11_readings_step3_board1.md) | PASS | 6 readings: 6 PASS, 0 CHECK, 0 FAIL | [arrival/scores/2026-12-11_readings_step3_board1.md](../pipeline/examples/demo5v/arrival/scores/2026-12-11_readings_step3_board1.md) |
| T4 | 2026-12-11 | board 1 | First power: touch test after a few minutes at idle (U2, L1, U3, Q1) | PASS | nothing warm at 20 mA idle; says little until the output is loaded | [BRINGUP_demo5v_revB.md](../pipeline/examples/demo5v/BRINGUP_demo5v_revB.md) |
| T5 | 2026-12-11 | board 1 | Firmware 0.1.0 self-test (selftest) | **FAIL** | no part fault found; both FAILs come from the test: D10 step: with the latch off and a 2.5 V set point the output crept to 0.153 V through U7A's anti-wind-up (Q4, D7, R32) while D10 held DRIVE low as designed (known issue, lesson 95, simulated); R34: read that step's leftover charge (test order, fixed for the next firmware); WARN: both CC pins 0.42 V (a 56k pull-up on each, likely the USB meter, to recheck); load steps skipped (no resistor yet); 22 PASS, 2 FAIL, 1 WARN; first FAIL: [FAIL] D10: output with the latch off while the set point asks 2.5 V 0.153 V (0. / [FAIL] R34: output with the latch on and both set points 0 0.130 V (0.000 to 0.0 | [test_logs/2026-12-11_selftest_board1_fw0.1.0.txt](../pipeline/examples/demo5v/test_logs/2026-12-11_selftest_board1_fw0.1.0.txt) |
| T6 | 2026-12-12 | board 1 | Firmware 0.1.2 self-test with a 2 ohm resistor on J2 (load steps) | CHECK | the owner reported a FAIL line; the output window was closed before it was copied, so which line is not known. Likely the current read-back: at 2 ohm, 0.1 to 0.3 ohm of leads and J2 screws (and a cheap meter's own lead resistance when measuring the resistor) shift V / R by 5 to 15 %. Rerun with a 33 ohm resistor on firmware 0.1.3 **Resolved:** most likely the same over-current trip as the 0.1.3 run (0.2 A flowing when the test lowered the limit to 0.100 A); fixed in firmware 0.1.4 | [BRINGUP_demo5v_revB.md](../pipeline/examples/demo5v/BRINGUP_demo5v_revB.md) |
| T7 | 2026-12-12 | board 1 | Firmware 0.1.3 self-test (selftest) with a 33 ohm resistor on J2, short USB cable | **FAIL** | 31 PASS, 2 FAIL, 1 WARN; no part fault found. Both FAILs are the 0.100 A limit step: the test lowers the limit from 0.300 to 0.100 A while 0.135 A flows, and the firmware's over-current check (1.05 x limit + 30 mA = 0.135 A, 5 ms) tripped before the limit loop took over; the same limit from a fresh switch-on held and tripped on time (42 ms). WARN: current read-back 0.1352 A against 4.031 V / 33 ohm = 0.1222 A (the resistor would be 29.8 ohm; cal i settles it). CC now PASS (0.42 V on CC1, 0 on CC2): last night's CC WARN was the long cable. Short cable: flash in seconds. **Resolved:** firmware 0.1.4: the over-current check follows a lowered limit down over about 10 ms (a raised limit counts at once); the self-test prints why the output went off | [test_logs/2026-12-12_selftest_board1_fw0.1.3.txt](../pipeline/examples/demo5v/test_logs/2026-12-12_selftest_board1_fw0.1.3.txt) |
| T8 | 2026-12-12 | board 1 | Firmware 0.1.4 self-test (selftest), load steps skipped | PASS | 27 PASS, 0 FAIL, 0 WARN: every step before the resistor passed (same readings as the 0.1.3 run). The resistor question got 'y' instead of a value, so the load steps did not run; rerun with 33 typed | [test_logs/2026-12-12_selftest_board1_fw0.1.4_noload.txt](../pipeline/examples/demo5v/test_logs/2026-12-12_selftest_board1_fw0.1.4_noload.txt) |
| T9 | 2026-12-12 | board 1 | cal v: voltage calibration against the owner's multimeter | PASS | 1.000 V asked: meter 0.99 V; 4.500 V asked: meter 4.46 V. Saved: made = 0.99143 x asked - 0.0014 V, read = 0.99999 x read - 0.0050 V (inside the 0.9 to 1.1 sanity range) | [test_logs/2026-12-12_cal_board1_fw0.1.4.txt](../pipeline/examples/demo5v/test_logs/2026-12-12_cal_board1_fw0.1.4.txt) |
| T10 | 2026-12-12 | board 1 | cal i: current calibration, 33 ohm with the meter in series (first try) | CHECK | the two voltage-loop points read 48.6 mA (about 50 asked) and 120 mA (about 123); at the first limit point only 2.8 mA flowed, so it stopped and kept nothing. The owner's meter was not conducting reliably at the time; a simulation of that step (limit lowered from 0.3 to 0.05 A under 33 ohm) settles at 51 mA in about 8 ms. Manual on/off afterwards measured close. The board's current reads about 8 % high before calibration (meter 120 mA where the self-test read 0.135 A): partly the U6 IN- tap at Q1's source, about 3.6 mm of 0.5 mm track past R23 (KNOWN_ISSUES) | [test_logs/2026-12-12_cal_board1_fw0.1.4.txt](../pipeline/examples/demo5v/test_logs/2026-12-12_cal_board1_fw0.1.4.txt) |
| T11 | 2026-12-12 | board 1 | cal i: current calibration, 33 ohm with the meter in series (second try) | PASS | meter 49 and 121 mA at the voltage-loop points; 45 and 104 mA at limits asked 0.050 and 0.114 A (predicted 45 and 105 from the read-back gain). Saved: current read = 0.95181 x read - 4.6 mA, limit = 0.92714 x asked - 1.4 mA, inside the 0.9 to 1.1 sanity range. The confirmation shows '(not calibrated)' beside the current line because the flag is set after the display (cosmetic) | [test_logs/2026-12-12_cal_board1_fw0.1.4.txt](../pipeline/examples/demo5v/test_logs/2026-12-12_cal_board1_fw0.1.4.txt) |
| T12 | 2026-12-12 | board 1 | Firmware 0.1.4 self-test (selftest), calibrated, 33 ohm on J2 | PASS | 34 PASS, 0 FAIL, 0 WARN: the whole self-test, load steps included. Current read-back 0.1254 A against 4.062 V / 33 ohm = 0.1231 A; holds 4.062 V asked 4.062 V; limit 0.100 A held at 0.0998 A (3.244 V); timed trip off after 43 ms of 50; voltages after cal v within 3 mV at 0.5, 2.5 and 5 V. Left: the bench-only tests the self-test lists as INFO | [test_logs/2026-12-12_selftest_board1_fw0.1.4_33ohm.txt](../pipeline/examples/demo5v/test_logs/2026-12-12_selftest_board1_fw0.1.4_33ohm.txt) |
| T13 | 2026-12-12 | board 1 | D11: a reset with the output on switches it off | PASS | 'on' then 'reset' on firmware 0.1.4: the yellow ON light went out at the reset (the owner saw it) and the control page reconnected by itself | [BRINGUP_demo5v_revB.md](../pipeline/examples/demo5v/BRINGUP_demo5v_revB.md) |

## Faults without a recorded fix

- T5 (2026-12-11, board 1): Firmware 0.1.0 self-test (selftest): no part fault found; both FAILs come from the test: D10 step: with the latch off and a 2.5 V set point the output crept to 0.153 V through U7A's anti-wind-up (Q4, D7, R32) while D10 held DRIVE low as designed (known issue, lesson 95, simulated); R34: read that step's leftover charge (test order, fixed for the next firmware); WARN: both CC pins 0.42 V (a 56k pull-up on each, likely the USB meter, to recheck); load steps skipped (no resistor yet); 22 PASS, 2 FAIL, 1 WARN; first FAIL: [FAIL] D10: output with the latch off while the set point asks 2.5 V 0.153 V (0. / [FAIL] R34: output with the latch on and both set points 0 0.130 V (0.000 to 0.0

## Still to test

- Bench tests the self-test cannot do: U9 over-current and over-temperature trips, Q6 reverse voltage, D5 back-feed, Q4/Q5 overshoot after a short
- Boards 2 to 5 (one board at a time, by the owner's choice)

## Test procedures and code

- Arrival pack (docs/10: camera, power-off resistance, first power): [arrival/ARRIVAL_demo5v.md](../pipeline/examples/demo5v/arrival/ARRIVAL_demo5v.md)
- Bring-up checklist or log: [BRINGUP_demo5v_revB.md](../pipeline/examples/demo5v/BRINGUP_demo5v_revB.md)
- Test code or procedure: [firmware/README.md](../pipeline/examples/demo5v/firmware/README.md)
- Per-part tests the test code runs (board.py PART_TESTS): 28 entries: [board.py](../pipeline/examples/demo5v/board.py)

---

Generated by the PCB playbook's `pipeline/engine/hw_tests.py` from `HW_TESTS.json` and the files in the board folder. Do not edit this file: record a test with `python pipeline/pcb.py <board dir> test-report add ...` (or in `HW_TESTS.json`) and run `test-report` again.

These are bench records for the boards that were built and tested. They are not a certification of the design or of any other build, and they do not replace a qualified engineer's review or the rules where the board is used ([DISCLAIMER.md](../DISCLAIMER.md)).
