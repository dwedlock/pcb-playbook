# demo5v rev B: bring-up log

The dated record of bringing up rev B, kept by hand beside the generated arrival pack
([arrival/ARRIVAL_demo5v.md](arrival/ARRIVAL_demo5v.md), playbook `docs/10-arrival-inspection.md`). Each bench test is
also a line in `HW_TESTS.json`, which writes this revision's page in `Hardware Test Reports/`.

This is a record of one bench, not a guarantee: the playbook does not replace a qualified engineer or your local
electrical rules (`DISCLAIMER.md`).

## 2026-12-11: arrival

Five boards arrived from the fab, all assembled (top side only, J2 hand-soldered by the fab, J3 left off as ordered).
The owner is bringing up **board 1** first; the other four wait.

The arrival pack was rebuilt from the board as ordered (gate R 0ac5fcd3). It is the same as the pack the fab stage made
at the order check: the last change before the order (one dead-end USB_DP stub) moves no probe point.

### Step 1: under the camera, board 1: PASS

![Board 1 as it arrived, top side](photos/board1_top_as_received.jpg)

Photos (phone data stripped): [top](photos/board1_top_as_received.jpg), [top squared onto the drawing](photos/board1_top_straightened.jpg), [output end](photos/board1_closeup_output_end.jpg), [USB end](photos/board1_closeup_usb_end.jpg), [underside](photos/board1_underside.jpg), [probe points and test pad names on the photo](photos/board1_probe_map_on_photo.jpg).

Photos: one phone photo of the whole top side, two close-ups (the output end and the USB end) and one of the underside.
The whole-board photo was straightened onto the board drawing from its four mounting holes and compared window by window
(W1 to W9) with `arrival/windows/`.

| Check | Result |
|---|---|
| Parts present | all 131 top-side parts; underside empty, as designed |
| Pads that should be empty | J3 empty |
| J2 (output terminal) | fitted, both joints soldered through on the underside |
| J1 (USB-C) | fitted, four shell tabs soldered on the underside |
| Bridges, tombstones, lifted or shifted parts | none seen, B1 to B5 included |
| Orientation, readable marks | U5 (dot), U3 (tab), U9 (text), Q1 (tab), D2, D5 and D14 (bands) match the design |
| Orientation, not readable in a photo | the SOT-23s, U1 and U10 (SOT-23-6), U4 and the 0603 LEDs: left to the meter and first power |
| Finish | lead-free HASL on every bare pad and hole |
| Cleanliness | no flux residue seen |

One thing that looked wrong and was not: in the whole-board photo the annular ring of H4 and the fiducial beside it
looked like bare copper. In the close-up of the same corner the ring is silver. Flat HASL pads mirror whatever is above
the board, so a pad can take the colour of a hand or a lamp. Before calling a finish fault, look at the pad again from
another angle.

The probe points on the owner's own photo, with every test pad named (the silkscreen has no room for the names, a known
issue of this revision), were made for this session from the straightened photo.

### Step 2: power off, resistance to GND, board 1: PASS after one CHECK

Black lead on TP2 (GND) for every reading; scored sheet `arrival/scores/2026-12-11_readings_step2_board1.md`.

| Check | Net | Reading | Pack's range then | Result |
|---|---|---|---|---|
| P1 | VBUS | 15k | 1k to 22k | PASS |
| P2 | +6V | 24k | 1k to 30.8k | PASS |
| P3 | +3V3 | 220 | 1k to 2.81k | CHECK, then cleared |
| P4 | +3V3A | 240 | 1k to 2.81k | CHECK, then cleared |
| P5 | OUT | 6.7k | 1k to 7.49k | PASS |
| P6 | PASS_D | OL | over 1k | PASS |

The two 3.3 V rails read about a tenth of what their resistors alone give (2.56k). Two checks cleared it before any
power:

- Diode test on TP5, red on GND, black on TP5: 0.261 V. A short reads under 0.15 V. At the meter's ~1 mA, 0.26 V is
  a plain ~250 Ω path, not a chip's diode turned round (that needs about 0.5 V).
- The same point on board 2: 270 Ω, within 20 % of board 1. Two boards with the same reading point at the design,
  not at one board's fault.

So the rails' chips load them to about 250 Ω with the board off, which the pack's resistor-only model cannot know
(the AMS1117 regulator's own feedback resistors are the likely main part; not confirmed). Even as a real load it
would draw only about 15 mA at 3.3 V. The pack now takes these two points' pass range from the measured boards
(`inspect.json` `measured_ohm`, new in `arrival.py` the same day), so the next board is judged against a good one.

### Step 3: first power, board 1: PASS

USB 5 V into J1 through a USB power meter, nothing on the output terminal, microcontroller blank. Scored sheet
`arrival/scores/2026-12-11_readings_step3_board1.md`.

| Check | Net | Reading | Pass range | Result |
|---|---|---|---|---|
| I1 | supply current | 20 mA | 3 to 80 mA (estimate) | PASS |
| V1 | VBUS | 5.02 V | 4.75 to 5.25 V | PASS |
| V2 | +6V | 6.02 V | 5.8 to 6.2 V (design 6.05 V) | PASS |
| V3 | +3V3 | 3.29 V | 3.23 to 3.37 V | PASS |
| V4 | +3V3A | 3.29 V | 3.20 to 3.37 V | PASS |
| V5 | OUT | 0 V | off, under 0.3 V | PASS |

The green PWR LED (D3) lights. 20 mA is the first measured idle current of a blank board; the pack's idle range is
now built around it (10 to 40 mA, `inspect.json`).

Touch test after a few minutes powered (U2, L1, U3, Q1): nothing warm. At 20 mA the board dissipates about 0.1 W, so
this says little until the output is loaded; Q1's heat is measured with the firmware (KNOWN_ISSUES.md).

**Board 1 passes the arrival check (steps 1 to 3).** Next: the firmware's self-test, then the output under load.

## Firmware 0.1.0 (2026-12-11)

Written the same day, in `firmware/` (`firmware/README.md`: what it does, how to flash it from Windows, the self-test,
the calibration). First run on board 1 the same evening (below). Before copper it was checked two ways: the board arithmetic (set points,
read-back, limits, the timed trip) by 108 checks on a PC (`make test`), and the image boots in an emulator (Renode
1.15.3, STM32F072 model with a stand-in clock controller) to its main loop with the 1 ms tick running. USB, the ADC, the
DACs and the latch are first tried on the board.

Image `firmware/release/demo5v_fw_0.1.0.bin`, sha256 `d3a76db8...a45e99` (`firmware/release/SHA256SUMS`).

Two choices made in it that differ from the papers, for the owner to overrule:

- On a USB port that offers only default power, the output current is capped at 300 mA at any voltage. The scope's
  "1.5 W (5.0 V at 300 mA, or 500 mA up to 3.0 V)" would let the board draw about 0.7 A from such a port at 3 V: the
  linear stage takes its current from +6V whatever the output voltage.
- The watchdog is started by the firmware at reset, not yet by the option byte gate P item 60 names (a separate
  one-time step).

### Board 1: flash and first self-test (2026-12-11, evening)

The owner flashed `demo5v_fw_0.1.0.bin` over USB DFU (the ROM bootloader, `dfu-util`), through a USB power meter.
It worked but took about ten minutes; a straight cable to the PC should be much quicker. The console came up on the
first try and `selftest` ran to the end: **22 PASS, 2 FAIL, 1 WARN**, the load steps skipped (no resistor yet).
Full output: `test_logs/2026-12-11_selftest_board1_fw0.1.0.txt` (the terminal's line wraps joined).

- Everything with the output off passed: the image check-sum, +3V3A 3.296 V, VBUS 5.04 V, +6V 6.01 V, TH1 29.7 C, U6
  0.0 mV, the latch (sets on a clock edge, clears through D14, stays clear), both DAC pins 0.991 and 0.992 V asked 1.000.
- The three lights, the output at 0.5, 2.5 and 5.0 V (0.502, 2.482, 4.959 V before calibration), the standing load
  13.3 mA, the fall to 0.5 V in 46 ms (50 allowed: close, watch it on boards 2 to 5) and the OFF button all passed.
- **FAIL, D10 step (not a part fault):** with the latch off and the set point at 2.5 V the output read 0.153 V. D10
  held DRIVE low, so Q1 stayed off; the creep comes from U7A's anti-wind-up path (Q4, D7) lifting FB, which reaches
  J2 through R32. The simulation (`research/sim/latch_off.cir`) gives 0.127 V the same way, and 0.017 V with D7 taken
  out. In use the firmware writes the set points 0 whenever the output is off. `KNOWN_ISSUES.md`, lesson 95.
- **FAIL, R34 (the test's order):** the next check read 0.130 V, the D10 step's charge still on C24 to C27 (it was
  0.009 V before that step). The self-test now waits for R28 to bleed the output under 0.020 V first, and checks D10
  by DRIVE as well.
- **WARN, CC:** both CC pins read 0.42 V, which is a 56k pull-up on each, the default-USB-power value. A normal cable
  carries one CC line, so this is most likely the USB meter; a CC1-CC2 short on the board would read about 0.22 V
  with an ordinary cable. To recheck plugged straight into a charger or the PC (`raw`: one of cc1 or cc2 near 0).

### Firmware 0.1.1 (2026-12-11, same evening)

The owner's pick on the D10 finding: accept the creep on rev B and test D10 by DRIVE. 0.1.1 changes only the
self-test: D10 is checked by DRIVE (0.45 V at most; Q2 needs about 0.8 V), the output in that state passes up to
0.40 V (the known creep; more would mean Q1 or Q2 conducting, or Q3 and D6 not loading the output), R28 must bleed the
output under 0.020 V within 5 s, and only then does R34's check run. Image `firmware/release/demo5v_fw_0.1.1.bin`,
sha256 `e84cf1fd...a3fa496`; it boots in the emulator as 0.1.0 did. Not yet run on board 1.

### Firmware 0.1.2 (2026-12-12)

The owner had a 2 ohm resistor to hand, not a 10 ohm. 0.1.2 lets the self-test's load steps and `cal i` take 2 to
20 ohm (5 to 20 before). At 2 ohm the leads and J2's screws add a few per cent to V / R, inside the tolerance before
calibration, and Q1 carries about 1 W: under a second in the self-test, for as long as a meter reading takes in
`cal i`. If Q1 passes 60 C during that, the heat limit comes down, the output trips and the step says so; nothing is
harmed. `cal i`'s two limit points now ask 0.25 V more than twice the limit's voltage, so a low resistor plus the
meter's own resistance still reaches the limit. Image `firmware/release/demo5v_fw_0.1.2.bin`, sha256 `ef3ab7af...52ce9f15`;
boots in the emulator. Not yet run on board 1.

### 2 ohm run and firmware 0.1.3 (2026-12-12)

0.1.2's self-test with the 2 ohm resistor gave a FAIL line; the window was closed before the output was copied, so
which line is not known (recorded as a CHECK). At 2 ohm the leads and J2's screws (0.1 to 0.3 ohm) and a cheap meter's
own lead resistance, when the resistor is measured, move V / R by 5 to 15 %: most likely the current read-back.

The owner then found a 33 ohm resistor. 0.1.3 takes 2 to 40 ohm (2 to 20 before). The steps' voltage now comes from
one function (`load_volts`, model.c): about 0.2 A, but never more than 0.5 W in the resistor or 4.5 V, so 33 ohm runs
at 4.06 V and 0.123 A. The self-test's 0.100 A limit step still works up to 40 ohm (5 V / 40 ohm = 0.125 A). In
`cal i` the second limit point is 0.75 x 5 V / R above 25 ohm (33 ohm: 0.114 A), the step checks that the output is
really at the limit, the prompt prints the current that really flows, and from 30 ohm up it suggests the meter's
200 mA range. The self-test asks for 0.25 W or more (on for about 2 s); `cal i` asks for 0.5 W (on while the meter is
read). Image `firmware/release/demo5v_fw_0.1.3.bin`, sha256 `16552b9b...0f424f84`; `make test` 342 checks; boots in the
emulator. Not yet run on board 1.

### Self-test on 0.1.3 with 33 ohm, and firmware 0.1.4 (2026-12-12)

A short USB cable flashed 0.1.3 at once (the long cable took up to 30 minutes), and with it CC reads right: CC1
0.42 V, CC2 0 (default USB power), so last night's CC WARN was the long cable. The self-test
(`test_logs/2026-12-12_selftest_board1_fw0.1.3.txt`) gave 31 PASS, 2 FAIL, 1 WARN. Every no-load step passed, D10 and
R34 included. At 33 ohm the output held 4.031 V at 0.135 A and +6V stayed at 6.00 V.

- WARN, current read-back: 0.1352 A against 4.031 V / 33 ohm = 0.1222 A. The resistor would be 29.8 ohm, or the sense
  path reads about 10 % high before calibration; `cal i`, with the meter in series, settles which.
- FAIL x2, the 0.100 A limit step: the output was off (0 A, 0 V). The step lowers the limit from 0.300 to 0.100 A
  while 0.135 A flows. The firmware's over-current check (a failed limit loop: over 1.05 x limit + 30 mA for 5 ms)
  used the new limit at once, so 0.135 A was already at its threshold, and ISET's 1 ms filter plus U7B coming out of
  saturation took longer than 5 ms to pull the current down. The next step, the same 0.100 A limit from a fresh
  switch-on, held and tripped on time (42 ms of 50), so U7B and D8 work. The 2 ohm run on 0.1.2 (0.2 A flowing) most
  likely failed the same way. A user lowering the limit under load would have hit it too.

0.1.4 fixes the cause: the over-current check follows a lowered limit down with a 10 ms time constant (what flowed under
the old limit was allowed a moment ago); a raised limit counts at once. A dead loop still trips, in about 17 ms from
0.2 A under a limit lowered to 0.1 A (PC test). The self-test now prints why the output went off when a load step finds
it off. Image `firmware/release/demo5v_fw_0.1.4.bin`, sha256 `7906c518...9c244c549`; `make test` 346 checks; boots in
the emulator. Not yet run on board 1.

### Calibration, first pass (2026-12-12)

`cal v` saved (`test_logs/2026-12-12_cal_board1_fw0.1.4.txt`): asked 1.000 V, meter 0.99 V; asked 4.500 V, meter
4.46 V; the voltage made is 0.99143 x asked - 1.4 mV. `cal i` with 33 ohm and the meter in series read 48.6 mA and
120 mA at its two voltage-loop points, then found 2.8 mA at its first limit point and stopped; the owner's meter was
not conducting reliably then. A simulation of that step (the limit lowered from 0.3 A to 0.05 A under 33 ohm, ISET's
1 ms filter added to `output_stage.cir`) settles at 51 mA in about 8 ms, so the step is sound; rerun with the meter
left alone. The 120 mA against the self-test's 0.135 A shows the board reading about 8 % high: partly U6's IN- tap at
Q1's source instead of R23.2 (KNOWN_ISSUES). The self-test on 0.1.4 passed 27 of 27 with the load steps skipped (the
resistor question got "y", not the value).

### Calibrated, and the whole self-test passes (2026-12-12)

`cal i` again with the meter left in series: 49 and 121 mA at the voltage-loop points, 45 and 104 mA at limits of
0.050 and 0.114 A (the read-back gain predicted 45 and 105). Saved: current read 0.95181 x read - 4.6 mA, limit
0.92714 x asked - 1.4 mA. Then the self-test on 0.1.4 with 33 ohm (`test_logs/2026-12-12_selftest_board1_fw0.1.4_33ohm.txt`):
34 PASS, 0 FAIL, 0 WARN. Read-back 0.1254 A against 0.1231 A; 4.062 V held at 4.062 V asked; the 0.100 A limit held at
0.0998 A (lowered under load, as 0.1.4 now allows); the timed trip in 43 ms of 50; the voltages within 3 mV of 0.5,
2.5 and 5 V. What is left is the bench work the self-test lists as INFO (U9's trips, Q6, D5, D11, the overshoot, the
full-load drops).

D11, the reset test (2026-12-12): `on`, then `reset`: the yellow ON light went out at the reset and the control page
reconnected by itself. PASS.
