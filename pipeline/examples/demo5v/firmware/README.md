# demo5v firmware

The firmware for the demo5v USB bench supply (rev B): a USB serial console that sets the output, reads it back, keeps
it inside its limits, and a self-test that prints a pass or fail for each part. Version 0.1.4, 2026-12-12, for the
bring-up of board 1 (`../BRINGUP_demo5v_revB.md`). On board 1, 0.1.4 is calibrated (`cal v`, `cal i`) and passes its
whole self-test with a 33 ohm load (34 PASS, 0 FAIL, 2026-12-12); the bench trips the self-test cannot do are not yet
tried on copper. 0.1.1 changed only the self-test's latch-off checks (below); 0.1.2 lets the self-test and `cal i`
take a resistor from 2 ohm up (it was 5); 0.1.3 takes up to 40 ohm (it was 20) and keeps the resistor under 0.5 W; 0.1.4 stops a lowered current limit
tripping the over-current check while the loop takes over (found by the self-test on board 1). The arithmetic is tested on a PC
(`make test`) and the image boots in an emulator.

This board is a worked example, not a certified instrument. It does not replace a qualified engineer or your local
electrical rules (`DISCLAIMER.md` at the top of the repository); you build and use it at your own risk.

## What it does

- **Commands** (USB serial, plain text, any baud rate): `set v 3.30`, `set i 0.100`, `on`, `off`, `read`, `selftest`,
  as the scope asks; also `set t <ms>` (the trip time), `cal v` / `cal i` / `cal show` / `cal clear`, `raw`, `reset`,
  `help`. `read` answers on one line of `key=value` pairs, for a script or a web page to parse. `../gui/` is such a
  page: every command on buttons, with live readings and a chart.
- **At reset** both set points are 0 and the output is off. Only `on` switches it on. Every way off (`off`, the OFF
  button, a trip, a reset) clears the hardware latch U8, which then holds the output off.
- **Limits, worked out every 10 ms:**
  - your limit (`set i`, 5 to 500 mA);
  - **the USB port:** 300 mA unless the CC pins show a 1.5 A or 3 A USB-C source. The scope's figure ("1.5 W: 5.0 V at
    300 mA, or 500 mA up to 3.0 V") would still let the board draw about 0.7 A from an old port at 3 V, because a linear
    output draws its current from +6V whatever the output voltage. So the firmware caps the current, not the power. Say
    if you want the scope's figure instead;
  - **heat in Q1:** at most 1.5 W at the set voltage, falling to 0.5 W between 60 and 80 C on TH1.
- **Trips** (the output goes off and stays off, the red light steady):
  - held at the limit for longer than the trip time (30 ms; `set t` changes it);
  - over the limit by more than 5 % + 30 mA for 5 ms (the limit loop failed). A limit lowered while the output is on
    counts as it comes down over about 10 ms, so the loop has time to take over; a raised one counts at once;
  - TH1 at 82 C or reading open or shorted (the hardware trip U9B is at about 88 C);
  - the output more than 10 % + 0.3 V above its set point for 0.5 s (something feeding J2).

  The red light blinks while the output is at the limit.
- **Watchdog:** the chip's independent watchdog is started first thing at reset (about 0.5 s). A firmware hang resets
  the chip, and the reset clears the latch through D11. Gate P item 60 says the watchdog is switched on in the option
  bytes, so a bug cannot leave it off. That is a separate, one-time step, not done yet ("Later" below).

## Flash it

The chip's own ROM bootloader takes the firmware over USB. Nothing on the board can be damaged by a failed flash:
hold BOOT and plug in again, and flash again.

1. Get the image: `demo5v_fw_0.1.4.bin` in `release/` (`release/SHA256SUMS` holds its checksum).
2. Get **dfu-util**: `dfu-util-0.11-binaries.tar.xz` from <https://dfu-util.sourceforge.net/releases/>. In a terminal,
   `tar -xf dfu-util-0.11-binaries.tar.xz` gives `dfu-util-0.11-binaries\win64\dfu-util.exe`.
3. Unplug the board from everything, J2 included. **Hold BOOT (SW1), plug the USB-C cable in, let go.** The green light
   comes on and the board appears to Windows as "STM32 BOOTLOADER". The output stays off in the bootloader.
4. Once per PC: Windows has no driver for it. Run **Zadig** (<https://zadig.akeo.ie/>), pick "STM32 BOOTLOADER"
   (Options, List All Devices, if it is not shown), choose **WinUSB**, press Install Driver.
5. In the folder with `dfu-util.exe`:

   ```
   dfu-util -a 0 -d 0483:df11 -s 0x08000000:leave -D demo5v_fw_0.1.4.bin
   ```

   It erases and writes about 37 KB, then the chip starts the firmware.
6. Unplug and plug in again, without BOOT. Windows lists a new serial port, "USB Serial Device (COMn)" in Device
   Manager under Ports. Windows 10 and 11 need no driver for it.

If you already have STM32CubeProgrammer, it does the same over USB (port "USB", then download the `.bin` at
0x08000000).

On macOS or Linux the same `dfu-util` command works without Zadig (on Linux run it as root or add a udev rule for
0483:df11).

**Flashing a new version keeps the calibration.** The calibration sits in the chip's last 2 KB flash page (0x0801F800),
and the image (under 40 KB) never reaches it, so `dfu-util` leaves it alone. A **full chip erase** (STM32CubeProgrammer's
"Full chip erase" button, or `dfu-util` with `:mass-erase`) wipes it: run `cal v` and `cal i` again after one
("Calibration" below).

## First run

Open the serial port with a terminal that raises DTR (PuTTY: Connection type Serial, the COM port, any speed; the
Arduino IDE's serial monitor works too). The board says hello and prints `> ` after each command. Then:

```
read
selftest
```

Have a 10 ohm resistor of 1 W or more to hand for the self-test's last part (anything from 2 to 40 ohm will do; it is
on for about 2 s, so 0.25 W is enough there), and a multimeter for the calibration.
Save the whole self-test text to a file (the control page's **Save last test output** does it): it goes into the board's
test report.

## The self-test

One line per part, as `board.py` PART_TESTS lists them. `[PASS]`, `[FAIL]`, `[WARN]` (look at it), `[INFO]` (a bench
test this command cannot do), `[SKIP]`. The playbook's `test-report add --log` counts the PASS, FAIL and WARN lines.
Type `stop` at any time: the output goes off and the test ends.

1. **Output off, no questions:** the image check-sum (U5), +3V3A against the chip's reference (U3), VBUS and the CC
   pins (J1, U10), +6V (U2, L1, D2), TH1, the sense amplifier at zero (U6), the latch off and the output at 0 V (U8,
   Q1, D10), both set points read back at their own pins (U5's DACs), D10 holding DRIVE low while the set point asks
   2.5 V with the latch off, and the output in that state: up to 0.40 V is a known creep through Q4, D7 and R32
   (`../KNOWN_ISSUES.md`; the owner accepted it for rev B on 2026-12-11). Then R28 bleeds the output under 0.020 V,
   R34 keeps it at 0 V with the latch on and both set points 0, and a latch cycle: set by a clock edge (U8, R57),
   cleared through D14, stays cleared.
2. **The three lights**, one at a time, by your eye (D3, D4, D12). J2 stays at 0 V throughout.
3. **The output with nothing on J2** (it asks first): 0.5, 2.5 and 5.0 V read back (Q1, Q2, U7A), the standing load
   (Q3), the fall from 5 V to under 0.5 V after `off` (Q3, D6, 50 ms at most), and the OFF button (SW2).
4. **The output into the resistor** (it asks for its value): the current read-back against V / R (U6, R23), the
   current limit at 0.100 A (U7B, D8), and the timed trip, which must switch the output off within 50 ms and keep it
   off (U8, D14).

The voltages and currents it checks are its own read-back, which shares the chip's 3.3 V reference with the set
points. A meter is the independent check: that is the calibration. Before calibration a voltage within 2 % + 15 mV
passes (the gate P estimate), and a miss of up to three times that is a WARN that `cal v` fixes; after it, the scope's
1 % + 10 mV applies. The same for current: 2 % + 10 mA before, 2 % + 5 mA after `cal i`.

## Calibration (`cal v`, `cal i`)

Gate P's accuracy item: the scope's figures are met after a one-time calibration against a multimeter.

- `cal v`: nothing on J2, the meter (DC volts) across J2. The board makes 1.0 V and 4.5 V; you type each reading.
- `cal i`: the 10 ohm (2 to 40 ohm, 0.5 W or more: it stays on while you read) resistor in series with the meter (DC
  amps, its 10 A socket) across J2. Two currents held by the voltage loop (about 50 and 200 mA; above 12.5 ohm the
  second is less, to keep the resistor at 0.5 W), then two held by the limit (50 and 150 mA; above 25 ohm the second is
  0.75 x 5 V / R, so that 5 V can still push past it); you type each reading. From 30 ohm up the current never passes
  0.17 A, and the board suggests the meter's 200 mA range, which reads ten times finer than the 10 A socket.

Each gives a gain and an offset, shown before it asks to save them. They are kept in the last 2 KB page of flash with
a CRC, survive a firmware update, and are refused if any gain is outside 0.9 to 1.1. `cal clear` goes back to the
design's values.

## Build it

Needs the Arm GNU Toolchain (`arm-none-eabi-gcc`), make, Python 3 and git.

```
python fetch_deps.py     # TinyUSB 0.21.0 (MIT), ST's STM32F0 header and Arm's CMSIS core headers (Apache-2.0)
make                     # build/demo5v_fw.bin, .hex, .elf, with the image CRC written in
make test                # the board arithmetic (src/model.c), on the PC
```

`fetch_deps.py` pins each library to a commit and refuses one that moved. Nothing of theirs is copied into this
repository.

| File | What |
| --- | --- |
| `src/model.c` | every conversion, set point, limit and the timed trip, with no register access (tested by `pc_tests/`) |
| `src/supply.c` | the output: the 1 ms tick reads the ADC, works out the limit, writes the set points, runs the trips |
| `src/hw.c` | the STM32F072's registers: clock (HSI48 + CRS, no crystal), watchdog, pins, DACs, ADC + DMA, flash |
| `src/selftest.c`, `src/cal.c` | the self-test and the calibration |
| `src/main.c`, `src/console.c` | the commands and the USB serial console |
| `src/usb_descriptors.c` | the USB device (one serial port) |

## Later (not in 0.1.4)

- The watchdog option byte (gate P item 60): one write of the option bytes over the same bootloader. It needs the
  owner's go, as it changes the chip's configuration for good (it can be written back).
- A USB product ID of its own: 0xCAFE is TinyUSB's test vendor number. Before boards go to anyone else, an open-source
  ID from <https://pid.codes>.
- The bench tests the self-test lists as `[INFO]`: the hardware over-current and over-temperature trips (U9), the
  reverse-voltage trip (Q6), back-feed into J2 (D5), overshoot after a short (Q4, Q5).
- The OFF button cannot clear a steady red light: the firmware cannot read CLRn (U8's own note), so it cannot see a
  press while the output is already off. `off` or `on` clears it. When the output is on, a press is told from a
  hardware trip by what the current and TH1 read just before, and only a trip lights the red light.
