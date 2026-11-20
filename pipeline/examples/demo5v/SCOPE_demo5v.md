# demo5v scope, rev B

Filled by: Claude from the owner's answers (cards and messages, 2026-11-20) · Date: 2026-11-20 · Ready for: schematic

**Why rev B.** Rev A (USB-C in, a fixed 3.3 V regulator, 13 parts) passed its gates and had a fab package. Before
ordering, the owner had a think and re-opened the scope (2026-11-20): "can we make it slightly more complex, I love the
idea of a simple board to verify, but lets make it a PCB that connects via USB, can give out voltages from 0-5V but can
also limit the current supplied and stop safely on over current." Nothing of rev A was ordered. Every later gate is
built again from this scope; rev A's approvals do not carry over.

## Must-haves
1. What it does, and what it connects to (attach a block-diagram sketch): a small USB bench supply, the playbook's
   worked example. A PC sets an output voltage (0 to 5.0 V) and a current limit (5 to 500 mA) by typed commands over
   USB, and reads back volts, amps and the state. The output holds the current limit, and switches off and stays off
   (latched, by hardware) when the load stays over the limit longer than a set time, or the board gets too hot.
   ```
   USB-C (5 V, data) --+-- fuse, clamp ---- boost to about 6 V ---- linear output stage ---- output switch --- J2 OUT
                       |                                             (voltage loop, current loop,
                       +-- 3.3 V regulator -- microcontroller --------  set points, read-back, trip latch)
                            (USB serial, self-test)                    LEDs: power, output on, limiting / tripped
   ```
2. Power in: source USB-C (5.1 k CC pull-downs, no USB PD), lowest 4.4 V, highest 5.5 V, spikes a hot-plug ring to
   about 9 V on a long cable (clamped); powers the host? no (it powers the bench load on J2)
3. Fixed parts (exact orderable part numbers, with package suffix): none fixed by the owner. Claude picks every part at
   gate P from JLCPCB stock, datasheet first. Bounds: a microcontroller with built-in USB and a USB bootloader in ROM
   (no programmer needed), in a leaded or QFN package; no BGA, WLCSP or 0201.
4. Outline 60 x 40 mm, or standard none; mounting holes 4 x M3 at the corners (bench feet); may grow to 80 x 50 mm
   if the heat copper needs it, fixed edges USB-C on the left, output on the right
5. Cables:
   | Connector | What plugs in | Edge | Family | Keyed? |
   | --- | --- | --- | --- | --- |
   | J1 | USB-C cable from a PC, hub or charger | left | USB-C receptacle, USB 2.0 data | yes |
   | J2 | the load, two wires (OUT+, GND) | right | 2-way 5.08 mm screw terminal | no (polarity on silk, both sides) |
   | J3 | debug: SWD and a UART, not needed in normal use | top | 1x6 2.54 mm header, not fitted | no (pin 1 marked) |
6. Where it lives: location a bench indoors, enclosure none (bare board on four feet), IP rating none
7. Fab JLCPCB, most layers 4, budget per board USD 15 assembled at 5 off, quantity 5
8. Datasheets and vendor files in datasheetsfromhuman/: none (Claude fetches each datasheet at gate P and lists any
   behind a login for the owner)
9. Connector voltages, worst case with hot-plug (USB-C chargers, laptop bricks, motor or relay kicks):
   | Connector | Normal V | Worst case V | From what | Clamp (TVS) and clamping V |
   | --- | --- | --- | --- | --- |
   | J1 VBUS | 5.0 | 9 (ring), 20 if a faulty PD charger | cable hot-plug | TVS on VBUS, clamp under the boost's abs max; a 20 V fault opens the fuse |
   | J1 D+, D-, CC | 3.3 | 8 kV contact ESD | a hand on the plug | low-capacitance ESD array, about 6 V |
   | J2 OUT | 0 to 5.0 | 12 back-fed | a charged load or a battery wired to the output | reverse-current block and a clamp diode; the output stage survives it |
   Nets that can exceed 15 V (board.py NET_VOLTAGE): none in normal use (VBUS is fused and clamped below 15 V)
10. House rules (pcb-design skill, house defaults): confirmed, with these changes: 4 layers (not 6), 0603 smallest part,
    top-side parts only, no conformal coat (a demo board that people probe)
    Must never do: switch the output on by itself. The output is off at power-up, at reset and after a trip (a
    hardware pull holds it off); it turns on only by a typed command or the button. Never order boards.
    Ask me before: any part that is not in JLCPCB stock; growing past 80 x 50 mm; going over USD 15 a board
    Links the tools leave: the tools close every link

## Market review (Claude researches, you pick)
| Product | Price (where, date) | Functions | Power | Size | Lacks for our use |
| --- | --- | --- | --- | --- | --- |
| Nordic Power Profiler Kit II (nRF-PPK2) | USD 89 at launch (Nordic, 2020; today's price not re-checked) | sources 0.8 to 5.0 V up to 1 A, measures current, PC software | USB (two cables for 1 A) | about 90 x 40 mm, cased | starts at 0.8 V, no settable current limit, closed hardware, not a design to learn from |
| Knob-set USB buck-boost modules (many sellers) | not checked | about 0.5 to 30 V, current limit, display | USB or DC jack | about 80 x 40 mm | switching output (noisy), no PC control or read-back, no design files |
| Open bench supply projects (for example the DPS201 lab supply, 0 to 20 V, 1 A, PC controlled) | not sold | PC-set voltage and current | mains or a DC brick | larger | not USB powered, not a 13-step worked example |
- Build or buy: does one of these do the job for less than our board? As a tool, yes: buy one if you only need a
  supply. This board exists to show the process on something small, cheap and useful enough to keep on the bench.
- Target BOM + assembly cost per board at 5 off: USD 15; target sale price (if sold): not sold
- Only ours does: open design files with every gate's review sheet, and a self-test that checks each part and net
- Every comparable has, so ours must too: a real current limit, read-back of volts and amps, an obvious "output on" light
- Leave out: a display, knobs, USB PD, voltages above 5 V, a case

## Priorities
Rank: reliability (safe for a beginner) / cost / speed to first board / size

## Electrical
| Rail | Volts | Steady A | Peak A | Max drop V | Feeds |
| --- | --- | --- | --- | --- | --- |
| VBUS | 4.4 to 5.5 | 0.75 | 0.9 | 0.15 | the boost stage, the 3.3 V regulator |
| +6V | 6.0 | 0.52 | 0.6 | 0.1 | the linear output stage |
| +3V3 | 3.3 | 0.05 | 0.1 | 0.1 | microcontroller, references, LEDs |
| OUT | 0 to 5.0 | 0.5 | 0.55 | 0.05 at J2 | the load |
- **USB port power (a limit the owner should know).** 5.0 V at 500 mA out needs about 0.7 A from the port after the
  boost and regulator losses. An old USB 2.0 port gives 0.5 A, a USB 3 port 0.9 A, a USB-C port 1.5 A or more. The
  board reads the USB-C CC pins: on a port that offers 1.5 A or 3 A the full 500 mA is allowed; on any other port the
  firmware caps output power at 1.5 W (5.0 V at 300 mA, or 500 mA up to 3.0 V) so the PC's port never browns out.
- **Heat (the owner's pick, 2026-11-20: "Plain linear, with a heat limit").** A linear output burns the voltage it
  drops: 1.0 V at 500 mA would leave 2.5 W in the output transistor. So the firmware keeps that transistor at or under
  1.5 W in steady use: the full 500 mA from about 3 V up, falling to about 300 mA near 0 V. A short circuit (3 W) is
  held only for the trip time. A hardware over-temperature cut-off backs the firmware up.
- Faults to survive: shorted output for ever (limit, then trip) / reverse or back-fed voltage on the output up to 12 V /
  hot-plug ring on VBUS / a firmware crash (the hardware trip and the over-temperature cut-off need no firmware)
- Planes: L2 solid GND, L3 power (VBUS, +6V, OUT areas), heat copper for the output transistor on all four layers
- Battery: none
- Host interface, pin map and pin states at reset: USB 2.0 full speed, serial port (CDC) with plain-text commands
  (`set v 3.30`, `set i 0.100`, `on`, `off`, `read`, `selftest`). At reset: both set points 0, output switch off.
- ESD on which connectors: J1 (data, CC, VBUS) and J2
- Radios: none
- Antennas: none
- Noise-sensitive parts and keep-outs: the current-sense amplifier and the voltage reference, kept away from the
  boost inductor and its switch node
- Grounding: shared; the sense resistor has Kelvin connections

## Parts
- Left to Claude: everything, within must-have 3
- Modules and breakouts, or chip-down: chip-down (no modules)
- Supplier and stock rule: JLCPCB assembly stock, over 1000 in stock on the day, Basic parts where one exists
- Who assembles; who supplies parts the assembler lacks: JLCPCB, top side; nothing consigned
- Avoid: BGA, WLCSP, 0201, 0402 (0603 so a beginner can rework it), parts with one source
- Alternates, dual footprints, DNP options: J3 debug header not fitted
- Hand-soldered or through-hole: J2 screw terminal (through-hole, JLC hand-solders it)
- Smallest part size OK: 0603; finest pitch 0.5 mm
- Parts and tools already owned: a multimeter is all a user needs

## Mechanical
- Outline file: none (a plain rectangle, 1 mm corner radius)
- Everything in the stack: the board alone, on four stick-on feet or M3 stand-offs
- Height limit: top 12 mm (the screw terminal), bottom 2 mm (no parts)
- Connector options (for example a screw terminal as well): two test loops (OUT+, GND) beside J2 for meter clips
- Keying policy for look-alike connectors: none alike
- Cable harness: none
- Antenna cable exits: none
- Seen or touched: three LEDs (power green, output on amber, limiting or tripped red); one button (output off, and
  clear a trip); one button BOOT (firmware update); silk labels on every connector pin and test point
- Heat path: the output transistor's tab into copper on four layers through a via array; a temperature sensor beside
  it; no heat sink
- Attached: none

## Environment
- Location (where it is installed, indoors or outdoors): a bench indoors
- Temperature range: 0 to 40 C ambient; no touchable part above 70 C in normal use
- Conformal coat: no
- Vibration and shock: none
- When it fails, it should: switch the output off and show red
- Service access: everything on top
- Approvals needed: none (not sold; under 6 V and 3 W). `DISCLAIMER.md` applies: it is a learning example, not a
  certified power supply, and must not feed anything where a fault could hurt someone.

## Fab and assembly
- Stack-up JLC 4-layer standard (L1 signal and parts / L2 GND / L3 power / L4 signal), thickness 1.6 mm +/- 10 %,
  impedance control no (USB full speed over 20 mm needs none)
- Finish: HASL lead-free (ENIG if the microcontroller is a QFN)
- IPC class: 2
- Via-in-pad allowed: no
- Signal via tier: 0.3 / 0.45 mm (no extra cost)
- Assembly: machine top side, Economic PCBA; Basic parts only? no (Basic where one exists)
- Silkscreen extras: "OUT 0-5 V 0.5 A", polarity at J2 on both sides, the command list's web address left blank
- Panel and fiducials: no panel; fiducials as JLC needs

## Firmware and test
- Chips running our firmware: the one microcontroller
- Existing firmware and its pin plan: none; pins chosen at gate P
- First flash: over USB with the chip's ROM bootloader (hold BOOT, plug in); SWD on J3 as the fallback
- Field updates over: USB, the same way
- Debug aids: UART and SWD on J3, a status LED, test points on every rail and both set points
- Current-measure points: the sense resistor's Kelvin pads; the board's own read-back
- Bench tests and pass/fail limits: self-test command checks each rail, both set points, the read-back and the trip,
  pass or fail per part; output within 1 % + 10 mV of the set voltage; limit within 2 % + 5 mA; trip into a short in
  under 50 ms; output 0 V at power-up and reset
- Bench equipment: a multimeter, a few power resistors
- Host access for tests: the USB serial port

## Deliverables
- Outputs beyond the defaults: the firmware and a one-page "first use" sheet; the self-test
- BOM and pick-and-place format: JLCPCB
- Revision ID used on all files: rev B

## Reference material
- Reference designs and eval-board files: the datasheet circuits of the chosen boost and amplifier parts (gate P)
- Pictures of layouts you like: none

## Open questions
- The board keeps the name `demo5v`; a friendlier public name can be chosen before launch.
