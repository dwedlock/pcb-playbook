# cs_probe rev A, board 0003: bench day 2026-12-20

What was measured on board 0003 on 2026-12-20, with the console log of every run. These are the details behind tests
T16 to T28 in [the test report](../../../../Hardware%20Test%20Reports/cs_probe_revA.md). Issue numbers (K17, K19, K20)
are rows in [KNOWN_ISSUES.md](../../KNOWN_ISSUES.md).

## Result

| What | Result |
|---|---|
| Logic header J16, outputs IO0-7 (pins 3-10) | **PASS** at all four test speeds, up to 6.25 MHz on IO0 |
| Logic header J16, inputs LA8-15 (pins 11-18) | **PASS**, proven up to 1.25 MHz on LA8 |
| Current limits of the three LM74900 switches (K20) | **Fixed on 0003** with new resistors; tripping at the new limits not tested |
| Bench supply, 1 to 5 V out from 9 V or 12 V on J3 | **PASS**: 9 V confirmed with the logic analyser, 12 V with the board's own meter only |
| Bench supply, 3.75 to 4.15 V out from a 5 V supply | **Still open (K19)**: swings up to 0.40 V (0.87 V as built). Needs a rev B loop design |
| First power after the wiring tidy-up (R12, K17) | **PASS** once R12 was a true 2 ohm part; starting from the battery alone was not repeated |

## Parts changed on board 0003

| Part | As built | Now | Why |
|---|---|---|---|
| R12 | 0 ohm | 2 ohm (reads 1.8) | K17. A mislabelled part of about 3.5 ohm was fitted first and put the ESP32-S3 in a brown-out loop |
| R69 | 24k | 2.1k (axial) | K20, battery feed U18 |
| R59 | 18.7k | 2.2k | K20, J3 bench input U17 |
| R42 | 18.7k | 2.2k | K20, J3 to J4 pass-through U10 |
| R77 | 49.9k | 91k | K19, continuous mode |
| R79 | 2.2k | 4.99k | K19, about half the swing |

**Board 0010 still has the as-built parts and needs R69, R59, R42, R77 and R79 changed.** Its R12 needs the K17 change
too if it is to start from a battery alone.

## Current limits (K20)

Voltage across each switch's ILIM resistor, read with a handheld meter, 22 ohm load. The switch trips at 1.22 V.

| Switch | Resistor | Load current | Before | After | Limit worked out from that |
|---|---|---|---|---|---|
| U18 battery feed | R69 | about 0.13 A | 1.11 V | 0.11 V | about 0.12 A, now 1.4 A |
| U17 J3 bench input | R59 | 0.23 A | over 0.40 V | 0.05 V | about 0.65 A, now 5.4 A |
| U10 J3 to J4 | R42 | 0.224 A | 0.30 V | 0.035 V | about 0.7 A, now 5.5 A |

Before the R69 change the battery-fed supply cut out near 3 V set. After it, 1 to 5 V ran without cutting out, at up to 230 mA.

## Bench supply swing (K19)

Peak to peak at J5 in mV, Saleae Logic Pro 8 at 12.5 MS/s or less, 22 ohm on J5. The supply on J3 is about 5.4 V
except in the last column.

| Set | R79 2.2k | 10k | 10k + 100 uF | 4.99k | 4.99k + 100 uF | **4.99k, 9 V on J3** |
|---|---|---|---|---|---|---|
| 3.30 V | - | 31 | 21 | 26 | 21 | **31** |
| 3.75 V | - | 412 | 232 | 237 | 175 | **36** |
| 4.00 V | 871 | 392 | 237 | 397 | 335 | **36** |
| 4.25 V | 46 | 52 | 46 | 51 | 41 | **36** |
| 5.00 V | - | 123 | 72 | 98 | 67 | **36** |

- With 2.2k the supply hops between two switching patterns about 500 times a second. 10k stops most of the hopping but
  rings all the time at about 36 kHz. 4.99k was kept; no R79 value removes the hop.
- The band follows the input voltage: 3.85 to 4.20 V set from 5.4 V, 6.85 to 6.95 V from 9 V, 9.40 V from 12 V and
  2.65 to 2.85 V from the battery.
- **For a clean 3.3 to 5 V output on rev A, feed J3 from 9 V.**
- The board's own meter shows fast ripple at about half its true size. Ripple figures in the console logs read low.

![R79 2.2k against 10k](pictures/r79_ringing.png)
![10k and 4.99k, with and without 100 uF](pictures/r79_compare.png)
![5 V supply against 9 V supply, R79 4.99k](pictures/r79_9v.png)

## Logic header J16

RP2350 revA-7, ESP32-S3 0.4.17, VIO 3.3 V, console command `!la-pat`: a binary counter on IO0-7, 3 s at each speed.

**Outputs.** Recorded with the Saleae on pins 3-10 ([wiring](pictures/j16.png)). Every line had the right frequency at
every speed, none stuck, swapped or joined. The counter stepped through all 256 values without a miss at the first three
speeds. At 12.5 M counts/s the recording (25 MS/s on 8 channels) is too coarse to follow the whole byte, so each line was
judged by itself there.

**Inputs.** Eight wires from J16 to J16, pin 3 to 11 up to pin 10 to 18 ([wiring](pictures/j16_jumpers.png)). The RP2350
counts the edges it sees in 3 s. Seen / made:

| Input | Pin | 2,500 counts/s | 250 k | 2.5 M | 12.5 M |
|---|---|---|---|---|---|
| LA8 | 11 | 7,499 / 7,500 | 750,005 / 750,000 | 7,436,197 / 7,500,000 | 5,431,117 / 37,500,000 * |
| LA9 | 12 | 3,749 / 3,750 | 375,003 / 375,000 | 3,750,038 / 3,750,000 | 4,357,277 / 18,750,000 * |
| LA10 | 13 | 1,875 / 1,875 | 187,501 / 187,500 | 1,875,020 / 1,875,000 | 7,550,831 / 9,375,000 * |
| LA11 | 14 | 938 / 938 | 93,750 / 93,750 | 937,510 / 937,500 | 4,687,537 / 4,687,500 |
| LA12 | 15 | 469 / 469 | 46,875 / 46,875 | 468,755 / 468,750 | 2,343,769 / 2,343,750 |
| LA13 | 16 | 235 / 234 | 23,437 / 23,438 | 234,378 / 234,375 | 1,171,885 / 1,171,875 |
| LA14 | 17 | 118 / 117 | 11,718 / 11,719 | 117,189 / 117,188 | 585,943 / 585,938 |
| LA15 | 18 | 59 / 59 | 5,859 / 5,859 | 58,594 / 58,594 | 292,972 / 292,969 |

\* Faster than the test can count: its loop looks 3 to 12 million times a second. With only the 3 to 11 wire on, LA8 counted
7,499,997 of 7,500,000 at 2.5 M, so the shortfall with all eight wires is the loop too. The other inputs read 0 in that run, so
nothing leaks onto an open input.

## Not shown yet

- That the three LM74900 switches trip at their new limits.
- 12 V on J3 with the logic analyser.
- The logic inputs above 1.25 MHz.
- J16 at any VIO other than 3.3 V.
- Why the ESP32-S3 restarted once at about 14:05, while the 100 uF was being fitted. J1 may have been unplugged.
- Anything on board 0010.

## Console logs

Every test run of the day is in [console/](console/), failed and repeated ones included. The time (UTC+11) is in the file name.
Wi-Fi lines, addresses and PC folder names were taken out; nothing else was changed. Firmware flashing logs are not here.

| Logs | Test | What was on the board |
|---|---|---|
| `bnmap_100614`, `bnmap_101803` | T17 | R12 wrong (brown-out, no test ran), then right; no load |
| `band_102247`, `band22r_102536` | K19 | R79 2.2k, no load, then 22 ohm |
| `bandbat_102910`, `trip_103609`, `batnoload_104105` | T16 | battery feed cutting out with 22 ohm; fine with no load |
| `r65mv_*`, `r69v_*`, `r69nl_*`, `r69fix_*`, `u57_*`, `csmv_*`, `r66mv_*` | T16 | finding the cause, handheld on R65, R69 and R66 |
| `r69new_*`, `r69v42_121547` | T16 | R69 2.1k |
| `r59mv_114946`, `r59new_122252` | T18 | R59 before and after |
| `pthold_123202`, `pthold_r42new_123749` | T19 | R42 before and after, 22 ohm on J4 |
| `map9v_124107` | T20 | 9 V on J3 |
| `fine65_9v_125448` | T21 | 9 V on J3, 6.5 to 7.3 V out |
| `map12v_131142`, `fine89_12v_131229` | T22 | 12 V on J3 |
| `r79new_*`, `r79leads_*`, `r79boost_*`, `r79bat_*` | T23 | R79 4.99k |
| `r79_10k_*` | T24 | R79 10k, two of them named for the 100 uF and the battery |
| `k10*`, `k499_100uF_map_*`, `k499_map_*` | T25 | logic analyser on J5 |
| `k499_9v_map_141833` | T26 | logic analyser on J5, 9 V on J3 |
| `rpload_*`, `rpboot_*` | T27 | RP2350 revA-7 loaded; the first try found no drive |
| `lapat_143016` | T27 | logic analyser on pins 3-10 |
| `lapat_3to11_145406`, `lapat_all8_150424` | T28 | one wire, then all eight |
| `lapat_jumpers_143829`, `lapat_jumpers_144322`, `lapat_144507` | void | no wires were fitted, so the inputs read 0: not a fault |

The logic analyser recordings (2.9 GB with earlier days) and the capture scripts stay on the bench PC.
