# pi_ups_comms rev B: hardware test report

| | |
|---|---|
| Report date | 2026-12-03 |
| Board state | built (2026-11-06): 5 PCBs, 2 assembled by the fab; board 1 brought up, board 2 not started |
| Board folder | `boards/pi_ups_comms` |
| Hardware tests | 14 recorded, the latest on 2026-11-14 |

## Latest result per unit

| Unit | Tests | Last test | Last result | Faults found (FAIL) |
|---|---|---|---|---|
| both assembled boards | 1 | 2026-11-06 | PASS | 0 |
| bare board | 1 | 2026-11-06 | PASS | 0 |
| board 1 | 12 | 2026-11-14 | PASS | 4 (4 fixed) |

## Every test

| # | Date | Unit | Test | Result | What it showed | Record |
|---|---|---|---|---|---|---|
| T1 | 2026-11-06 | both assembled boards | Arrival: pad finish (ENIG) and camera check of both sides | PASS | Board 2 has flux residue: IPA clean before work | [BRINGUP_mother_hat_revB.md](../boards/pi_ups_comms/BRINGUP_mother_hat_revB.md) |
| T2 | 2026-11-06 | bare board | Step 0, bare board: every supply to GND and every supply pair (P1b to X8b) | PASS | All OL | [BRINGUP_mother_hat_revB.md](../boards/pi_ups_comms/BRINGUP_mother_hat_revB.md) |
| T3 | 2026-11-13 | board 1 | Fit R3 and R18 (left off the JLC BOM) | PASS | R18 8.8k, R3 7.96k in circuit | [BRINGUP_mother_hat_revB.md](../boards/pi_ups_comms/BRINGUP_mother_hat_revB.md) |
| T4 | 2026-11-13 | board 1 | Step 2, power-off resistance (P1 to P12, X1 to X8) | PASS | 20 of 20 PASS; P2 170k against 158k expected: compare with board 2 | [BRINGUP_mother_hat_revB.md](../boards/pi_ups_comms/BRINGUP_mother_hat_revB.md) |
| T5 | 2026-11-13 | board 1 | Step 3.1, first power: 12 V in (fixed 12.19 V 1 A brick) | PASS | Idle 1.8 mA, +5V 5.12 V, REGN 5.94 V. BAT = SYS (12.17 V) with no pack is the BQ24133 holding Q4 on: normal | [BRINGUP_mother_hat_revB.md](../boards/pi_ups_comms/BRINGUP_mother_hat_revB.md) |
| T6 | 2026-11-13 | board 1 | 2S pack on BAT, alone and with 12 V in | CHECK | 7.14 V alone, 7.24 V with 12 V on (Q4 off). Charging hums and SYS sags to 7.29 V: the 1 A brick is too small for the 2.1 A charge, so the charge test waits for a supply of 2 A or more | [BRINGUP_mother_hat_revB.md](../boards/pi_ups_comms/BRINGUP_mother_hat_revB.md) |
| T7 | 2026-11-13 | board 1 | Step 3.2, 3.3 V wake through 1k into J4 pin 1 | PASS | V12 3.30, V13 3.29, V14 3.29, V15 5.10; no heat | [BRINGUP_mother_hat_revB.md](../boards/pi_ups_comms/BRINGUP_mother_hat_revB.md) |
| T8 | 2026-11-13 | board 1 | Hand-fit U10 to U13, L4, J1, J2, J4, J7; the Pi runs from the pack and from its own USB-C | PASS | Done | [BRINGUP_mother_hat_revB.md](../boards/pi_ups_comms/BRINGUP_mother_hat_revB.md) |
| T9 | 2026-11-13 | board 1 | Pi self-test, first run | **FAIL** | +3V3_H shorted (TP7 0.6 Ohm, was 122k): GNSS silent, pull-ups low **Resolved:** 2026-11-14: FB1 and FB2 lifted to split the rail; the short was a solder bridge under U12 (SAM-M10Q, off centre); a new SAM-M10Q fitted, short gone | [BRINGUP_mother_hat_revB.md](../boards/pi_ups_comms/BRINGUP_mother_hat_revB.md) |
| T10 | 2026-11-14 | board 1 | Short split: FB1 and FB2 lifted, then U12 replaced | PASS | Short stayed on +3V3_H with FB1 and FB2 lifted: solder bridge under U12 (SAM-M10Q, off centre). New SAM fitted; short gone | [BRINGUP_mother_hat_revB.md](../boards/pi_ups_comms/BRINGUP_mother_hat_revB.md) |
| T11 | 2026-11-14 | board 1 | Self-test: I2C bus | **FAIL** | I2C SCL held low (pinctrl get 2,3: GPIO3 lo): U12 pin 12 bridged to pin 11 (GND) **Resolved:** U12 reflowed (2026-11-14) | [BRINGUP_mother_hat_revB.md](../boards/pi_ups_comms/BRINGUP_mother_hat_revB.md) |
| T12 | 2026-11-14 | board 1 | Self-test: INA226 pack monitor | **FAIL** | INA226 at full scale (81.9 mV): one R14 Kelvin sense pad not soldered (JLC joint) **Resolved:** Pad soldered (2026-11-14); now 7.45 V, 0.45 A charging | [BRINGUP_mother_hat_revB.md](../boards/pi_ups_comms/BRINGUP_mother_hat_revB.md) |
| T13 | 2026-11-14 | board 1 | Self-test: AS3935 lightning sensor | **FAIL** | AS3935 NACK, C75 (VREG) 0.15 V: U13 not powered **Resolved:** U13 reflowed (2026-11-14) | [BRINGUP_mother_hat_revB.md](../boards/pi_ups_comms/BRINGUP_mother_hat_revB.md) |
| T14 | 2026-11-14 | board 1 | Self-test, final run | PASS | 0 FAIL: INA226, AS3935 (reg0 0x24), SAM-M10Q (I2C + UART, standby and wake), rails, IRQ and reset lines, LED data. WARN: PPS (no fix indoors), ID EEPROM blank | [BRINGUP_mother_hat_revB.md](../boards/pi_ups_comms/BRINGUP_mother_hat_revB.md) |

## Still to test

- Board 1: GNSS PPS with a sky view
- Board 1: BL5340PA and ME25LS03 chip IDs over SWD (TC2030), read-only
- Board 1: charge test on a 12 V supply of 2 A or more
- Board 1: SK6812 LEDs D3 to D10 (not fitted yet)
- Board 2: the whole sheet (check R14's two Kelvin sense pads before power; measure each rail to GND after each hot-air module, before the next; compare P2 with board 1's 170k)
- Conformal coat after testing

## Test procedures and code

- Arrival pack (docs/10: camera, power-off resistance, first power): [arrival/ARRIVAL_mother_hat.md](../boards/pi_ups_comms/arrival/ARRIVAL_mother_hat.md)
- Bring-up checklist or log: [BRINGUP_mother_hat_revB.md](../boards/pi_ups_comms/BRINGUP_mother_hat_revB.md)
- Bring-up test code: [test/](../boards/pi_ups_comms/test)

---

Generated by the PCB playbook's `pipeline/engine/hw_tests.py` from `HW_TESTS.json` and the files in the board folder. Do not edit this file: record a test with `python pipeline/pcb.py <board dir> test-report add ...` (or in `HW_TESTS.json`) and run `test-report` again.

These are bench records for the boards that were built and tested. They are not a certification of the design or of any other build, and they do not replace a qualified engineer's review or the rules where the board is used ([DISCLAIMER.md](../DISCLAIMER.md)).
