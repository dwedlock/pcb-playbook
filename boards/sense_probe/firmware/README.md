# cs_probe rev A bring-up tests

Two firmware images that check every part of a newly assembled cs_probe and print a pass/fail report:

- `s3/` runs on the ESP32-S3 (PlatformIO). It runs the tests in order, drives the RP2350's tests over the link and prints the result for each test, then every part on the board with its status. The screen shows a PASS / CHECK / FAIL summary at the end.
- `rp2350/` runs on the RP2350 (Pico SDK 2.1.1). It answers the S3's commands and runs the tests on its side of the board: meter ADC, scope ADC, both ohms relays, probe channels, its own pins, crystal and flash.

`COVERAGE.md` lists every part and the tests that cover it: 660 parts, 249 directly, 381 through the nets those tests exercise, 17 through the rails they prove; 8 are not fitted and 5 cannot be tested (the mounting holes and a ground pad). 56 tests.

## The corrected board (review corrections, 2026-11-13)

What the tests now assume, and what the firmware does about it at every start:

- **I2C through the switch U59** (TCA9546A, 0x75). Channel 0 is the board's parts, channel 1 the Qwiic and Lepton sockets. Every transfer selects its channel first, the bus runs at 100 kHz, and on channel 1 only the switch may answer at 0x75.
- **Hardware off on a reset (C6).** Both expanders are TCA6408A with a reset line, EXP_RST_N (TP28). The S3's EN pulls it low through D48 (RESET and power-up), and so does the watchdog U60 (STWD100) when its kicks stop for 1.12 to 2.24 s. Every expander pin then becomes an input and the pull resistors turn every control off.
- **Start-up order.** Before anything else the S3 turns everything off in the off order: DAC A down to 0 at 1 V/ms, then U29 (converter EN, discharge) and U55 (input switches, target supply) to all inputs, then the DAC's other safe codes, and deselects the switch. Each write is read back and retried for 300 ms; the reset test fails if any did not take. Then it writes each expander's outputs (off) before its configuration, the kick line first, and starts a task that toggles 0x21 P4 every 250 ms while the main loop shows it is alive. If that task finds an expander reset (U60 fired: U29's configuration reads 0xff, or cannot be read twice in a row), it restores the off state and the next RESULT line is preceded by a `NOTE watchdog` line.
- **The DAC U23** (MCP4728, 0x60) sets the bench voltage (A), the bench current limit (B), the target supply (C: Vout = 5.201 V - 1.21875 mV x code, 1.2 to 5.2 V) and the INA240's reference (D). Its EEPROM must hold A 0, B 0, C 3283, D 240: `dac_codes` stores them once, after asking. Until it holds them, both supplies stay off and their tests skip.
- **Bench current limit.** B = the board's zero + I / 2.5 mA. The zero (about 240 codes) is found with the 10 ohm load in `bench_first` and kept in NVS.
- **Ohms (C14).** Two photorelays: the source relay (GPIO39) and the sense relay (GPIO46), both at 12 mA drive. Low ohms read four-wire with both on. `meter_short` stores the four-wire zero and the source relay's resistance (17 to 35 ohm), which is also the check that both relays switch.
- **USB-C IN (C2).** The J3 monitor is x 16. Above 23 V on it the cut-off at J3 is open ("source too high"). Above 23.6 V (24.6 V before calibration) PT_VIN must be empty 150 ms later (two good VBUSOK reads), or the test reports "cut-off failed"; nothing but that rule ends the watch above 23.6 V. At a plug-in PT_VIN must follow J3 by 8 to 46 ms: the RP2350 raises LINK_IRQ when J3 passes 4 V (command J3WAIT), and the S3 times that against the FUSB302B's VBUSOK. Under 2 ms, or PT_VIN first, is "cut-off failed"; 2 to 8 ms is a CHECK (a slowly rising source shortens it). USB-C IN must be empty when the timing starts: plug in only after OK.
- **RP2350 on its own.** The expanders' reset does not reach its outputs, so it keeps its own rule: with any of its outputs on and no command for 5 s, everything goes off (HELLO reports how often). The S3 pings it every second while it waits for you. An 8 s hardware watchdog restarts it if its loop ever stops. Image version `revA-3`.

## Files

| File | What |
|---|---|
| `bringup_spec.py` | The source: the tests, which parts each one covers, which nets are safe to drive |
| `gen_bringup.py` | Reads `boards/sense_probe/cs_probe.net` and writes the pin maps, test table, part table and `COVERAGE.md` |
| `s3/src/gen_*.h`, `rp2350/gen_*.h`, `COVERAGE.md` | Generated: never edit them. Change the spec or the netlist and run `python gen_bringup.py`; `--check` fails if any is stale |
| `s3/src/*.cpp` | S3 tests: pins, I2C parts and the watchdog, screen and buttons, radios, RP2350 link and SWD, supplies, bench, optional steps, the reset test |
| `rp2350/main.c` | RP2350 command loop and its tests |

## Build

- S3: `cd s3 && pio run` (`pio run -t upload` with the board on USB-C J1).
- RP2350: `cmake -S rp2350 -B build -G Ninja -DPICO_SDK_PATH=<pico-sdk 2.1.1> && cmake --build build`, giving `build/cs_probe_rp.uf2`.

Built images of this commit are in the project files, `pcb/probe/bringup/`: `cs_probe_s3_merged.bin` (flash at 0x0) and `cs_probe_rp.uf2`.

## Running it on a new board

0. **Rails (rev A as built, arrived 2026-12-11).** JLC's process rails are on the left and right edges, clear of every connector, so first power can be done with them on. Snap them off before the case goes on, bending each rail down away from the parts, then cut the mouse-bite stubs flush and file them.
1. First power-up from USB-C J1 (the S3's own port) with no battery. Measure TP26 (3V3), TP4 (1V1) and TP3 (AVDD) before anything else. TP28 (EXP_RST_N) reads 3.3 V while the S3 runs and about 0.2 to 0.3 V while RESET is held (D48). Then fit the battery: the charger, gauge and VSYS tests need it.
2. Flash the S3: `pio run -t upload`, or `cs_probe_s3_merged.bin` at 0x0 with esptool or the browser flasher (if it does not connect: hold BACK, which is the S3's IO0, and tap RESET SW1). Open the console on J1 (115200). The first run starts within 8 s; the RP2350 tests fail or skip until step 3.
3. Load the RP2350 image. Either:
   - USB: type `b` on the console and hold BOOTSEL (SW3) for the countdown. The S3 switches USB-C OUT (J4) to the RP2350 and restarts it. Connect a PC to J4, copy `cs_probe_rp.uf2` to the RP2350 drive.
   - SWD: a Raspberry Pi Debug Probe on TP9 (SWCLK), TP10 (SWDIO), TP11 (RUN) and GND. Leave the S3 running while the probe is on: SWCLK is the S3's IO45 strap pin (R19 keeps it low), so do not reset the S3 with the probe attached. Remove the probe before the tests: the `rp_swd` test uses the same pins.
4. Type `r` (or hold OK 2 s). The run asks for you at the screen, buttons, status LED, buzzer and the DAC's power-up codes (answer yes once per board): OK / BACK or `y` / `n`, `s` to skip.
5. Optional steps (asked at the end, skip any): eight jumpers on the probe header for the channel loop test, a USB-C source on J3 for the pass-through test, a lab supply on J3 for the cut-off, the battery for the charge LED, a short across V/OHM and COM for the meter's zero.
6. Type `w` after a run for the reset test: it turns both supplies on, then asks you to press RESET, and later forces a software restart. Each start reports what was still on and when it went off.
7. Read the report: every FAIL and CHECK line says what it saw and which parts to look at. The part list shows each part with its result.
8. When everything passes: **conformal-coat the board**, masking connectors, buttons, test pads, the antennas and RF parts.

Nothing transmits: the radios are only read (IDs, crystal, a Wi-Fi scan). Every output starts off on both chips.

## Bench and scope checks the firmware cannot make

From the design notes and the review; note each result in the board's bring-up log.

- **I2C rise time** on the board's bus (channel 0), 30 to 70 %: under 300 ns before any firmware uses 400 kHz (177 to 194 ns calculated with R25 / R26 at 1.5 kOhm).
- **VSYS_VT ripple at C165** (U43's input capacitor) with the target supply at 5 V and loaded: it decides the rev B ground tie in `REV_B_WISHLIST.md`.
- **R237's drop** with 5 V on USB-C IN: the FUSB302B's datasheet gives no input current for its VBUS pin.
- **D12's leakage** in the uA range (an M7; its maker gives no figure this low): bench on at a known voltage, range armed, nothing on the socket.
- **Hot plug:** a live 20 V cable into J3 with both switches off, scope on PT_VEF and BENCH_VIN (gate kick up to about 1 V); then a current-limited 48 V supply plugged in live, scope on PT_VIN (53 to 59 V modelled, under Q20's 60 V).
- **Opening under load:** one scope shot of J3 as the cut-off opens with current flowing (about 57 V at 5 A modelled).
- **The cut-off's references:** their answer to a step on J3 with the switch off (a few us; 20 us allowed).
- **Lockout trial (optional):** R250 20 kOhm and R251 10 kOhm at U58's enable pin release the switch between 3.5 and 4.1 V (arithmetic, not measured).
- **High-speed USB through the pass-through (required, the owner 2026-11-16):** plug a 480 Mbit/s device (a USB 2.0 flash drive or card reader) into USB-C OUT and a computer into USB-C IN, in both plug orientations at each socket (four combinations). It must enumerate as high speed and copy 1 GB there and back with no error or re-enumeration. Rev A's D- line is 5.5 to 12.3 mm longer than D+ end to end (35 to 80 ps), over the usual 3.8 mm guide.
- **Divider compensation:** a square wave into V/OHM, then tune C113 / C114 (5.1 pF) against C115 (91 pF).

## Check at first bring-up

These were not confirmed against a datasheet, or are design calculations. If a test fails on exactly this, check the fact first:

- AD8319 no-signal output 0.9-1.95 V (`rf_detector`): its datasheet (Rev. D) gives 1.25 V typical at -40 dBm and -22 mV/dB; the level with no signal is read off its curves, not a table.
- MAX17048 VERSION 0x001x and VCELL 78.125 uV/LSB (`gauge`): from the SparkFun driver source, not the datasheet.
- SX1262 sync word after reset 0x1424 (`lora`): from the RadioLib source.
- RP2350 DPIDR: the test checks only Arm's designer code (0x477) and the ACK.
- RP2350 die temperature uses the RP2040 sensor constants (0-70 C window only).
- TCA6408A power-up values (output 0xFF, configuration 0xFF, polarity 0x00): the TCA9534's, whose registers it shares (checked on the TCA9534's datasheet, not the TCA6408A's).
- Set points from the DAC: the target supply's 1.21875 mV per code and the bench's 5.2685 mV per code less 0.617 V are design calculations. `vio_supply` compares against the INA226, `vio_step` trims the target supply's floor to 1.20-1.22 V, and `bench_first` calibrates the bench's gain and offset.
- RP2350-E9 (A2 silicon): pins with a board pull-down are read without an internal pull, and every driven pin ends low, so a latched pad should not appear. If `rp_pins_idle` shows a DIR or enable pin high, read the chip's marking (A4 silicon has the fix).

Checked against datasheets: BQ25619 part number (REG0B PN 0101), FUSB302B device ID layout (version 1xxx, product 00 for the MPX grade), MCP4728 Multi-Write and Sequential Write commands and its read-back layout, STWD100xY timeout (1.12-2.24 s) and pulse (140-280 ms), TCA9534 power-up values, ADS1220 commands, MUX codes, monitor and temperature formats, ADS7042 frame and calibration, CC1101 PARTNUM / VERSION / GDO defaults, INA226 IDs and LSBs, RP2350 SWD connect sequence and UART pins.

## Bench mode (everyday use, v0.4)

Between test runs the S3 is in bench mode (`s3/src/app.cpp`): it joins the bench Wi-Fi and serves a page of live readings
at `http://cs-probe.local/` (or its address): the meter (volts socket and mA shunt), the bench supply, the target supply,
the USB pass-through, the battery, the probe header's levels and the FLIR Lepton's picture. It switches nothing except
the Qwiic / Lepton socket's 3V3 (on in bench mode) and the Lepton's chip select. Supply controls come later, as signed
and logged commands.

- **Wi-Fi settings** are typed into the test page's Wi-Fi card (`gui/cs_probe_gui.html`, over USB) and kept in the S3's
  settings store only. They are never in this repository, and no console line carries the password. Console lines:
  `!net <name><TAB><password>`, `!net?`, `!net-del`; the board answers with `WIFI ...` lines.
- With a network saved the board no longer runs the tests by itself at power-up: press `r` (or hold OK 2 s).
- The RP2350 image revA-4 adds `METER`, `BAUD` and `LEPF` (a whole Lepton picture, read by a PIO state machine,
  `rp2350/lepspi.pio`). With an older image the page says so and shows the S3's own readings.
- The page is `gui/bench_page.html`; `gui/gen_gui.py` writes it into `s3/src/app_page.h`. Opened as a file it shows
  made-up readings.
- Built images: `prebuilt/`.
- **Bench supply (v0.3)**: `bench on <V> <A>`, `bench set <V> <A>`, `bench off`, signed and logged like the meter
  commands. The page's controls unlock only after `bench_first` has passed on the board (its stored volts line is the
  one used). Source: USB-C IN when it holds 4.5 to 21 V, otherwise the battery feed (1 A and 2.5 W at most). 0.8 to
  20 V, limit 10 mA to 3 A. It turns itself off (logged as `probe`) when its input goes away, an input switch faults,
  the system rail falls under 3.0 V or the pack passes 2 A for a second, and whenever a test run starts.
- **USB-C IN as a PD sink (v0.4, `s3/src/pd.cpp`)**: `pd 5|9|12|15|20` (signed) puts Rd on J3's CC lines and asks the
  charger for the highest fixed voltage at or under that; `pd off` lets go. Off by default, with USB-C OUT empty only.
  Not yet tried on a board; the first time J3 sees more than 5 V should be a 9 V request with nothing else on.
- **Radios (v0.3)**: listening only. Signal level across 915 to 928 MHz (LoRa module, J13), 433.05 to 434.79 MHz
  (CC1101, J12) and the wideband detector's level (J14). No transmit command is ever sent.
- **Commands (v0.2)**: the page can switch the meter between volts and ohms (RP2350 image revA-5, `MOHM`). Every
  command is signed and logged: the test page's **Pair for controls** makes a random key, gives it to the board over
  USB (`!key`, kept in NVS, never printed) and hands it to the bench page once in the address's `#k=` part. The page
  signs `nonce|command` with HMAC-SHA256; the board checks it, changes the nonce, carries the command out on its main
  task and logs it (console `CMD ...`, the last 40 at `/api/log`). A browser that is not paired only reads. A test run
  or a reset puts the meter back to volts (ohms source off).
