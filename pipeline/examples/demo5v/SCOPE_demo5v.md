# demo5v scope, rev A

Filled by: pipeline demo (Claude, not a real board) · Date: 2026-10-15 · Ready for: schematic

## Must-haves
1. What it does, and what it connects to (attach a block-diagram sketch): pipeline demo. USB-C 5 V in -> AMS1117-3.3 LDO -> 3.3 V on a 4-pin header (5V, 3V3, GND, GND) with a green power LED
2. Power in: source USB-C (default USB power, 5.1k CC pull-downs), lowest 4.5 V, highest 5.5 V, spikes none budgeted; powers the host? no
3. Fixed parts (exact orderable part numbers, with package suffix): AMS1117-3.3 (C6186), TYPE-C-31-M-12 (C165948)
4. Outline 30 x 22 mm, or standard none; mounting holes none
5. Cables:
   | Connector | What plugs in | Edge | Family | Keyed? |
   | --- | --- | --- | --- | --- |
   | J1 | USB-C 5 V | left | USB-C | yes |
   | J2 | 4-pin 2.54 mm header | right | pin header | no |
6. Where it lives: location bench, enclosure none, IP rating none
7. Fab JLCPCB, most layers 2, budget per board USD 2, quantity 5
8. Datasheets and vendor files in datasheetsfromhuman/: none (KiCad stock footprints; LCSC EasyEDA pads checked by jlc_cpl)
9. Tools: KiCad version 10; goes to Altium? no
10. Must never do: order boards (only the owner orders)
    Ask me before: nothing (demo)

## Market review (Claude researches, you pick)
| Product | Price (where, date) | Functions | Power | Size | Lacks for our use |
| --- | --- | --- | --- | --- | --- |
| (demo row, not researched) USB-C 3.3 V LDO breakout | not checked | 5 V to 3.3 V | USB-C | small | nothing: a demo of the process |
- Build or buy: does one of these do the job for less than our board? ___
- Target BOM + assembly cost per board at ___ off: ___; target sale price (if sold): ___
- Only ours does: ___
- Every comparable has, so ours must too: ___
- Leave out: ___

## Priorities
Rank: reliability / size / cost / speed to first board

## Electrical
| Rail | Volts | Steady A | Peak A | Max drop V | Feeds |
| --- | --- | --- | --- | --- | --- |
- Faults to survive: reverse polarity / spikes / alternator faults / shorted output / other:
- Planes: which rails, and the style (attach a picture you like):
- Battery: chemistry ___, cells ___, capacity ___, charge current ___, runtime ___, low-battery signal to host ___
- Host interface, pin map and pin states at reset:
- ESD on which connectors:
- Radios: band ___, module or chip-down ___, antenna chip / SMA / u.FL, position ___
- Antennas: from the module's certified list? ground plane ___, keep-out ___, matching: pi with DNP spares / as datasheet
- Noise-sensitive parts and keep-outs:
- Grounding: shared / isolated sections / tied to hull

## Parts
- Left to Claude:
- Modules and breakouts, or chip-down:
- Supplier and stock rule:
- Who assembles; who supplies parts the assembler lacks:
- Avoid:
- Alternates, dual footprints, DNP options:
- Hand-soldered or through-hole:
- Smallest part size OK:
- Parts and tools already owned:

## Mechanical
- Outline file: DXF / STEP / standard ___
- Everything in the stack ___, gaps ___ mm
- Height limit: top ___ mm, bottom ___ mm
- Connector options (for example a screw terminal as well):
- Keying policy for look-alike connectors:
- Cable harness: wire gauge ___, fuse in the loom ___, locking or sealed plugs ___
- Antenna cable exits:
- Seen or touched: LEDs / buttons / labels
- Heat path:
- Attached: sketch / photo with ruler / enclosure STEP

## Environment
- Location on the boat:
- Temperature range:
- Conformal coat: yes / no; keep uncoated:
- Vibration and shock:
- When it fails, it should:
- Service access:
- Approvals needed: none / RCM / CE / FCC / marine

## Fab and assembly
- Stack-up ___ (6 layers default: L1 sig + parts / L2 GND / L3 sig H / L4 sig V / L5 power planes / L6 sig + parts),
  thickness ___ mm +/- ___, impedance control yes / no
- Finish: ENIG / HASL
- IPC class: 2 / 3
- Via-in-pad allowed: yes / no
- Assembly: machine top side / both sides (6-layer default allows bottom parts) / by hand; Basic parts only? yes / no
- Silkscreen extras:
- Panel and fiducials: yes / no

## Firmware and test
- Chips running our firmware:
- Existing firmware and its pin plan:
- First flash: SWD through ___, programmer ___
- Field updates over:
- Debug aids: UART pads / status LED / 0 ohm options / spare pins
- Current-measure points:
- Bench tests and pass/fail limits:
- Bench equipment:
- Host access for tests:

## Deliverables
- Outputs beyond the defaults:
- BOM and pick-and-place format:
- Revision ID used on all files:

## Reference material
- Reference designs and eval-board files:
- Pictures of layouts you like:

## Open questions
-
