# mother_hat rev B bring-up log

Procedure: playbook `docs/10-arrival-inspection.md`; probe sheet `arrival/ARRIVAL_mother_hat.md`; self-test `test/hat_selftest.py`.
Readings, photos and score sheets are kept privately.

## Board 1

| Date | Step | Result |
|---|---|---|
| 2026-11-06 | Arrival: pads ENIG, camera check of both assembled boards | PASS (board 2 has flux residue: IPA clean before work) |
| 2026-11-06 | Step 0, bare board (P1b to X8b) | PASS, all OL |
| 2026-11-13 | Fit R3 and R18 (left off the JLC BOM) | R18 8.8k, R3 7.96k in circuit: PASS |
| 2026-11-13 | Step 2, resistance (P1 to P12, X1 to X8) | 20 of 20 PASS (P2 170k vs 158k expected: compare with board 2) |
| 2026-11-13 | Step 3.1, 12 V in (fixed 12.19 V 1 A brick, no limit) | PASS: idle 1.8 mA, +5V 5.12 V, REGN 5.94 V. BAT = SYS (12.17 V) with no pack is the BQ24133 holding Q4 on: normal |
| 2026-11-13 | 2S pack | 7.14 V alone, 7.24 V with 12 V on (Q4 off). Charging hums and SYS sags to 7.29 V: the 1 A brick is too small for 2.1 A charge. Charge test waits for a supply of 2 A or more |
| 2026-11-13 | Step 3.2, 3.3 V wake through 1k into J4 pin 1 | V12 3.30, V13 3.29, V14 3.29, V15 5.10; no heat: PASS |
| 2026-11-13 | Hand-fit U10 to U13, L4, J1, J2, J4, J7; Pi runs from the pack and from its own USB-C | done |
| 2026-11-13 | Pi self-test, first run | +3V3_H shorted (TP7 0.6 Ohm, was 122k): GNSS silent, pull-ups low |
| 2026-11-14 | Short split: FB1 and FB2 lifted, short stayed on +3V3_H | Solder bridge under U12 (SAM-M10Q, off centre). New SAM fitted; short gone |
| 2026-11-14 | Self-test | I2C SCL held low (`pinctrl get 2,3`: GPIO3 lo): U12 pin 12 bridged to pin 11 (GND); reflowed |
| 2026-11-14 | Self-test | INA226 at full scale (81.9 mV): one R14 Kelvin sense pad not soldered (JLC joint); fixed. Now 7.45 V, 0.45 A charging |
| 2026-11-14 | Self-test | AS3935 NACK, C75 (VREG) 0.15 V: U13 not powered; reflowed |
| 2026-11-14 | Self-test, final | 0 FAIL: INA226, AS3935 (reg0 0x24), SAM-M10Q (I2C + UART, standby and wake), rails, IRQ and reset lines, LED data. WARN: PPS (no fix indoors), ID EEPROM blank |

Pi setup the self-test needs: `test/hat_config.txt` appended to `/boot/firmware/config.txt`, and
`sudo raspi-config nonint do_i2c 0` (loads i2c-dev at boot; without it `/dev/i2c-1` is missing).

### Open on board 1

- GNSS PPS with a sky view.
- BL5340PA and ME25LS03: read each chip ID over SWD (TC2030), read-only, when the probe arrives.
- Charge test on a 12 V supply of 2 A or more.
- ID EEPROM flash (optional, `test/mother_hat_eeprom.txt`).
- SK6812 LEDs D3 to D10 not fitted yet.
- Conformal coat after testing.

### For board 2

- Check R14's two small Kelvin sense pads before power.
- Measure each rail to GND after each hot-air module, before the next (playbook lesson 61).
- Compare P2 with board 1 (170k).
