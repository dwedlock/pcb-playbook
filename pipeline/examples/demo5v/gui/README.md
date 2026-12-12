# demo5v control page

![The page with a simulated board: the output on at 5 V](screenshot_output_on.png)

![The console running the self-test (simulated board)](screenshot_selftest.png)

Both pictures are from the page's demo mode; their numbers are simulated, not measurements.

`demo5v_gui.html` drives the demo5v bench supply from a PC: every command the firmware's console has (`../firmware/`,
0.1.0 or later), on buttons, with the readings live. It is one file with nothing to install, and it fetches nothing
from the internet.

## Use it

1. Open `demo5v_gui.html` in **Chrome or Edge** (double-click it, or drag it into the browser). They have Web Serial;
   Firefox and Safari do not.
2. Plug the board in. Close PuTTY or any other program that has its COM port open: only one program can hold it.
3. Press **Connect** and pick "demo5v USB bench supply (rev B)" (Windows may call it "USB Serial Device"); only this
   board is listed. The browser asks once per board.

No board? **Try without a board** runs a simulated one in the page, with a load you choose. Its numbers are made up
from the design's values, and nothing it shows says anything about a real board.

## What it shows and does

- **Output:** on, off, tripped or test; volts, milliamps and watts; whether the output is holding its voltage or sitting
  at its current limit; the limit in force and why (your limit, the USB port, or the output transistor's heat); Q1's
  temperature; why the output last went off.
- **Controls:** ON, OFF (the Esc key too), the voltage (0 to 5.00 V), the current limit (5 to 500 mA) and the trip time
  (5 to 5000 ms). After a reset the board starts with the output off and both set points at 0, so ON first sends the
  values in the boxes. OFF is sent at once, ahead of anything waiting, and during a test it stops the test.
- **Board:** USB input, the +6V rail, +3V3A, what the USB port offers, the set points.
- **Chart:** volts and amps over the last 30 s, 60 s or 5 minutes.
- **Tools:** the self-test (with its questions answered on buttons or typed), the quick self-test, voltage and current
  calibration, the stored calibration, the ADC codes (`raw`), help and a restart. **Save last test output** keeps the
  text of a self-test or calibration for the hardware test report (`test-report add --log`).
- **Logging:** every reading to a .csv file (time, state, volts, amps, watts, set points, limit, temperature, rails).
- **Console:** everything sent and received, and a line to type any command.

It reads the board with `read` every 0.5 s (0.2 to 2 s to choose) and sends one command at a time, waiting for the
board's `> ` prompt. While a test or a calibration is running it sends nothing but your answers.

## Safety

The board protects its output itself: its current limit, the trip time, the temperature limit and the hardware latch
and trips work whether this page is open or not. Closing the page or pressing Disconnect leaves the output as it was:
press OFF first if you want it off. This board and page are a worked example, not a certified instrument. They do not
replace a qualified engineer or your local electrical rules (`DISCLAIMER.md` at the top of the repository).

## How it was checked

In headless Chromium (Playwright): the simulated board (on, a load that trips the limit, the self-test with its
questions, the ADC codes), and a stand-in serial port that answers exactly as the firmware does (character echo, the
`> ` prompt, replies split into odd pieces, a temperature that reads `nan`, an `on` the board refuses, the board going
away and coming back). Then on board 1 itself (2026-12-12): its calibration, its full self-test and the reset test
ran through the page, and the page reconnected by itself after the board's `reset`.
