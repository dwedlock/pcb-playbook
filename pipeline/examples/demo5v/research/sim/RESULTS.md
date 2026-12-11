# demo5v rev B: output stage simulation (gate P evidence)

What was simulated: the linear output stage as `scripts/design.py` builds it (`output_stage.cir`), in ngspice, with
simple behavioural models (`models.inc`): a level-1 MOSFET fitted to the AOD409's threshold and gain, a 1 MHz
rail-to-rail amplifier for the MCP6002 and a gain-20, 350 kHz block for the INA180A1. These are not the makers' models.
The results show that the loop design is sound; the first board's bench test decides the final values.

Run: `python grid.py output_stage.cir - cload=1000u ...` (time domain) and `python ac.py cv|cc <case>` (loop gain).
`-` is the nominal case: 5.0 V set, 500 mA limit, 60 uF of output capacitance left at 5 V, a 0.4 A load.

## Loop gain (`final_ac.txt`)

| Case | Crossover | Phase margin |
| --- | --- | --- |
| Voltage loop, 0.4 A load | 9.5 kHz | 69 degrees |
| Voltage loop, no load | 1.3 kHz | 86 degrees |
| Voltage loop, worst stacked corner (highest FET gain and capacitances, 40 uF) | 15.9 kHz | 32 degrees |
| Voltage loop, 1000 uF on the output, no load | 79 Hz | 59 degrees |
| Voltage loop, 4700 uF on the output, no load | 30 Hz | 32 degrees |
| Voltage loop, 0.5 V set, no load | 0.9 kHz | 89 degrees |
| Current loop, 0.5 A into 2 ohm | 14 kHz | over 90 degrees |
| Current loop, a dead short, worst corner | 20 kHz | over 90 degrees |
| Current loop, 0.1 A and 0.02 A limits | 3.6 kHz, 1.4 kHz | over 90 degrees |

## Time domain (`final_tran.txt`)

Columns: `start_os` overshoot at switch-on (V); `dip` the drop when a 0.4 A load steps on; `rel_os` the overshoot when
it steps off; `ipk` the peak current into a dead short (A); `icc` the held current; `sc_os` the overshoot when the short
is removed.

- Switch-on: no overshoot in any case.
- A 0.4 A load step: the output dips about 0.2 V and is back within about 1 ms.
- A dead short: limited within about 12 microseconds. The spike before that is about 2 A nominal and about 7 A in
  the worst corner, fed by the +6V capacitors; then the set current exactly.
- Short removed at a 500 mA limit: about 0.2 V of overshoot (0.08 V at a 100 mA limit).
- `iset=0.2` (a 100 mA limit into a load that wants 0.4 A): the output folds back, as it should.
- `cload=1000u`: the output is still recharging the capacitor at the limit when the window ends (the negative figure).

## What the simulation changed in the design

1. Two amplifiers joined by diodes wound up and overshot to the rail: each amplifier now has an anti-wind-up clamp
   (Q4 with D7, Q5 with D9).
2. The clamp and the sink transistor each conducted backwards until a series diode was added (D7, D9, D6).
3. A pass transistor with a 4 V threshold could not give 0.5 A from a 6 V rail: the AOD409 (2.4 V at most) can.

## Not simulated

The boost stage (the MT3608 datasheet circuit), the USB side, the latch and trips (logic), the reverse-voltage detector
(Q6), heat. Part tolerances beyond the corners listed.

## After bring-up: the latch held off with a set point up (`latch_off.cir`, 2026-12-11)

Board 1's self-test (firmware 0.1.0) raised the voltage set point to 1.0 V for 300 ms with the latch off and read
0.153 V on the output, where it expected 0 V. This state was never simulated before the order. `ngspice -b
latch_off.cir` gives 0.127 V at 300 ms, with FB held at the set point (1.000 V) and DRIVE at 0.16 V: U7A turns on its
anti-wind-up path (Q4, D7), which lifts FB, and FB reaches the output through R32. With D7 taken out of the netlist
the output stays at 0.017 V. The standing load (Q3, D6) holds the creep near 0.15 to 0.2 V at any set point (0.154 V
at 2.0 V). Lesson 95; `KNOWN_ISSUES.md`.

## After bring-up: the limit lowered under load (`limit_lowered.cir`, 2026-12-12)

`cal i` on board 1 lowers the limit from 0.3 A to 0.05 A while 33 ohm draws 0.12 A, and found only 2.8 mA (the
owner's meter was not conducting reliably then). The netlist is `output_stage.cir` with a 33 ohm load from the start,
ISET's 1 ms filter (10k, 100 nF) added and the DACs stepped at 60 ms. `ngspice -b limit_lowered.cir`: the current
starts falling within 1 ms, passes 68 mA at 3 ms and holds 51 mA at 1.69 V from about 8 ms; nothing winds up.
