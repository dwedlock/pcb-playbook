# demo5v rev B: hardware test report

| | |
|---|---|
| Report date | 2026-12-11 |
| Board state | built (2026-12-11): 5 boards arrived assembled by the fab (top side, J2 hand-soldered, J3 not fitted); board 1 under bring-up |
| Board folder | `pipeline/examples/demo5v` |
| Hardware tests | 6 recorded, the latest on 2026-12-12 |

## Latest result per unit

| Unit | Tests | Last test | Last result | Faults found (FAIL) |
|---|---|---|---|---|
| board 1 | 6 | 2026-12-12 | CHECK | 1 (0 fixed) |

## Every test

| # | Date | Unit | Test | Result | What it showed | Record |
|---|---|---|---|---|---|---|
| T1 | 2026-12-11 | board 1 | Arrival step 1: camera check (top, close-ups, underside) | PASS | all 131 top-side parts present, underside empty, no bridges or tombstones; readable pin 1 marks and diode bands match; small SOT-23s and LEDs left to the meter and first power | [BRINGUP_demo5v_revB.md](../pipeline/examples/demo5v/BRINGUP_demo5v_revB.md) |
| T2 | 2026-12-11 | board 1 | Arrival readings scored (2026-12-11_readings_step2_board1.md) | CHECK | 6 readings: 4 PASS, 2 CHECK, 0 FAIL; P3 +3V3 220 ohm and P4 +3V3A 240 ohm, under the 1k the resistors-only model expects **Resolved:** not a fault: board 2 reads 270 ohm on TP5 (within 20 %) and the diode test TP5 reads 0.261 V (no short); the 3.3 V rails' chips load them to about 250 ohm, which the resistors-only model leaves out | [arrival/scores/2026-12-11_readings_step2_board1.md](../pipeline/examples/demo5v/arrival/scores/2026-12-11_readings_step2_board1.md) |
| T3 | 2026-12-11 | board 1 | Arrival readings scored (2026-12-11_readings_step3_board1.md) | PASS | 6 readings: 6 PASS, 0 CHECK, 0 FAIL | [arrival/scores/2026-12-11_readings_step3_board1.md](../pipeline/examples/demo5v/arrival/scores/2026-12-11_readings_step3_board1.md) |
| T4 | 2026-12-11 | board 1 | First power: touch test after a few minutes at idle (U2, L1, U3, Q1) | PASS | nothing warm at 20 mA idle; says little until the output is loaded | [BRINGUP_demo5v_revB.md](../pipeline/examples/demo5v/BRINGUP_demo5v_revB.md) |
| T5 | 2026-12-11 | board 1 | Firmware 0.1.0 self-test (selftest) | **FAIL** | no part fault found; both FAILs come from the test: D10 step: with the latch off and a 2.5 V set point the output crept to 0.153 V through U7A's anti-wind-up (Q4, D7, R32) while D10 held DRIVE low as designed (known issue, lesson 95, simulated); R34: read that step's leftover charge (test order, fixed for the next firmware); WARN: both CC pins 0.42 V (a 56k pull-up on each, likely the USB meter, to recheck); load steps skipped (no resistor yet); 22 PASS, 2 FAIL, 1 WARN; first FAIL: [FAIL] D10: output with the latch off while the set point asks 2.5 V 0.153 V (0. / [FAIL] R34: output with the latch on and both set points 0 0.130 V (0.000 to 0.0 | [test_logs/2026-12-11_selftest_board1_fw0.1.0.txt](../pipeline/examples/demo5v/test_logs/2026-12-11_selftest_board1_fw0.1.0.txt) |
| T6 | 2026-12-12 | board 1 | Firmware 0.1.2 self-test with a 2 ohm resistor on J2 (load steps) | CHECK | the owner reported a FAIL line; the output window was closed before it was copied, so which line is not known. Likely the current read-back: at 2 ohm, 0.1 to 0.3 ohm of leads and J2 screws (and a cheap meter's own lead resistance when measuring the resistor) shift V / R by 5 to 15 %. Rerun with a 33 ohm resistor on firmware 0.1.3 | [BRINGUP_demo5v_revB.md](../pipeline/examples/demo5v/BRINGUP_demo5v_revB.md) |

## Faults without a recorded fix

- T5 (2026-12-11, board 1): Firmware 0.1.0 self-test (selftest): no part fault found; both FAILs come from the test: D10 step: with the latch off and a 2.5 V set point the output crept to 0.153 V through U7A's anti-wind-up (Q4, D7, R32) while D10 held DRIVE low as designed (known issue, lesson 95, simulated); R34: read that step's leftover charge (test order, fixed for the next firmware); WARN: both CC pins 0.42 V (a 56k pull-up on each, likely the USB meter, to recheck); load steps skipped (no resistor yet); 22 PASS, 2 FAIL, 1 WARN; first FAIL: [FAIL] D10: output with the latch off while the set point asks 2.5 V 0.153 V (0. / [FAIL] R34: output with the latch on and both set points 0 0.130 V (0.000 to 0.0

## Still to test

- Self-test load steps on board 1 (a 2 to 40 ohm resistor on J2); rerun the whole self-test on the next firmware (R34 after the bleed-down, D10 read by DRIVE)
- Calibration against a multimeter ('cal v', 'cal i')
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
