# demo5v gate S (scope) review sheet

Approval hash `15d28461de54bd89ae847029ebc5fdd915af72656658b605d3e576cbf7eeb595`.

Answer each item OK, change or question (by number), then approve in typed words:

    demo5v gate S approved 15d28461, items 1 to 14 OK

| # | Item | Answer |
| --- | --- | --- |
| 1 | Must-have 1: What it does, and what it connects to (attach a block-diagram sketch): a small USB bench supply, the playbook's worked example. A PC sets an output voltage (0 to 5.0 V) and a current limit (5 to 500 mA) by typed commands over USB, and reads back volts, amps and the state. The output holds the current limit, and switches off and stays off (latched, by hardware) when the load stays over | |
| 2 | Must-have 2: Power in: source USB-C (5.1 k CC pull-downs, no USB PD), lowest 4.4 V, highest 5.5 V, spikes a hot-plug ring to about 9 V on a long cable (clamped); powers the host? no (it powers the bench load on J2) | |
| 3 | Must-have 3: Fixed parts (exact orderable part numbers, with package suffix): none fixed by the owner. Claude picks every part at gate P from JLCPCB stock, datasheet first. Bounds: a microcontroller with built-in USB and a USB bootloader in ROM (no programmer needed), in a leaded or QFN package; no BGA, WLCSP or 0201. | |
| 4 | Must-have 4: Outline 60 x 40 mm, or standard none; mounting holes 4 x M3 at the corners (bench feet); may grow to 80 x 50 mm if the heat copper needs it, fixed edges USB-C on the left, output on the right | |
| 5 | Must-have 5: Cables: \| Connector \| What plugs in \| Edge \| Family \| Keyed? \| \| --- \| --- \| --- \| --- \| --- \| \| J1 \| USB-C cable from a PC, hub or charger \| left \| USB-C receptacle, USB 2.0 data \| yes \| \| J2 \| the load, two wires (OUT+, GND) \| right \| 2-way 5.08 mm screw terminal \| no (polarity on silk, both sides) \| \| J3 \| debug: SWD and a UART, not needed in normal use \| top \| 1x6 2.54 mm header, | |
| 6 | Must-have 6: Where it lives: location a bench indoors, enclosure none (bare board on four feet), IP rating none | |
| 7 | Must-have 7: Fab JLCPCB, most layers 4, budget per board USD 15 assembled at 5 off, quantity 5 | |
| 8 | Must-have 8: Datasheets and vendor files in datasheetsfromhuman/: none (Claude fetches each datasheet at gate P and lists any behind a login for the owner) | |
| 9 | Must-have 9: Connector voltages, worst case with hot-plug (USB-C chargers, laptop bricks, motor or relay kicks): \| Connector \| Normal V \| Worst case V \| From what \| Clamp (TVS) and clamping V \| \| --- \| --- \| --- \| --- \| --- \| \| J1 VBUS \| 5.0 \| 9 (ring), 20 if a faulty PD charger \| cable hot-plug \| TVS on VBUS, clamp under the boost's abs max; a 20 V fault opens the fuse \| \| J1 D+, D-, CC \| 3.3 \| 8 | |
| 10 | Must-have 10: House rules (pcb-design skill, house defaults): confirmed, with these changes: 4 layers (not 6), 0603 smallest part, top-side parts only, no conformal coat (a demo board that people probe) Must never do: switch the output on by itself. The output is off at power-up, at reset and after a trip (a hardware pull holds it off); it turns on only by a typed command or the button. Never orde | |
| 11 | Market review: 3 comparable product(s) listed | |
| 12 | Open questions: 1: The board keeps the name `demo5v`; a friendlier public name can be chosen before launch. | |
| 13 | IPC R1, laminate temperature: 70.0 degC ambient + 20 degC copper rise + 25 degC margin needs a Tg of 115 degC or more; laminate not recorded (LAMINATE_TG): confirm on the order page (gateS/IPC_REVIEW_S.md) | |
| 14 | IPC R2, coating plan: what stays bare (connectors, test pads, buttons, sensors that breathe or see) and cleaning before coating (gateS/IPC_REVIEW_S.md) | |
