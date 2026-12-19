# Scope intake: what to get from the human before a board

On the first two boards (a 4-layer GNSS/IMU node and a 6-layer Pi 5 HAT), nearly every rework round traced back to an input the
human had, or could have decided, but that arrived late. Ask for all of it at the start, in one message, with a recommended default
for each item. The human-facing version of this list lives in the project's shared scope doc. This file is the AI-side checklist and
template.

## How to run it

1. Send the human the template at the end of this file before any schematic work. Point out the must-haves.
   Fill the market review section yourself first (comparable products, prices, build or buy, cost targets;
   `docs/09-multi-board-process.md` section 4) and send it with the template, so the human picks rather than researches.
2. The must-haves block the first schematic. Everything else must arrive before routing starts.
3. "Unknown" is a valid answer. Record it as an open question, apply the default from the table below, and raise it again at the next
   review. The hazards line of must-have 10 is the exception: it needs a real answer.
4. Log every answer and decision in the project's scope decisions log, so nothing is asked twice.
5. Hold the gates of `docs/08-staged-layout.md` (boards begun from 2026-11-03; older boards hold gates A and B only):
   1. **gate S** (the human approves): this scope, with every must-have answered (`pcb.py <board> gate-s`);
   2. **gate P** (the human approves): parts and schematic, after one independent schematic review;
   3. **check F** (one tap): outline size, connector edges and fan-out room on one picture;
   4. **gate A** (the human approves): placement;
   5. **gate B** (the human approves): power copper and planes, with a trial route's open-link count;
   6. **gate R** (the human approves): the final copper, before any fab file. Ordering is the human's decision.
6. After gate P, a part, value or net change re-opens gate P (order codes stay free). After gate A, a placement change
   re-opens gate A and redraws the power copper. After gate B, a change means a full re-route.
7. Ask the human for a screenshot with the spot circled, and for numbered points that name parts by designator.
8. Only the human orders boards.

## Must-haves (block the schematic)

1. What the board does and what it connects to, with a block-diagram sketch.
2. Power in: source, lowest and highest voltage, spikes, and whether the board powers the host (hot-plug goes in must-have 9).
3. Fixed parts, as exact orderable part numbers including the package suffix.
4. Outline and mounting holes, or the standard the board follows (for example Pi HAT+), and how much the outline may grow
   and which edges are fixed (four boards outgrew their outline after placement started, 2026-10).
5. Every cable: what plugs in, which edge it comes from, the connector family, keying.
6. Where the board lives: location, enclosure, IP rating.
7. Fab house, most layers the human will pay for, budget per board at the quantity expected to be made (Basic or
   Extended parts and the assembly level change with quantity), quantity. The pipeline writes JLCPCB's rules; for
   PCBWay read `docs/13-pcbway-rules.md` (untested) before the via size and the stack are chosen.
8. Datasheets and vendor footprint/3D files, including any behind a vendor login.
9. Each connector's worst-case voltage, including hot-plug (USB-C PD, chargers, laptop bricks, car 12 V: the owner,
   2026-11-03) and inductive kicks from motors and relays. For each hot-plugged input name the clamp (TVS) and its
   clamping voltage, check it sits below the absolute maximum of every part on that rail and that CC / SBU parts are
   rated for VBUS, and list every net that can exceed 15 V for board.py NET_VOLTAGE. Below about 300 V the damage at
   plug-in is overvoltage on parts, not an arc across a gap. It sets the net-class clearances at gate P and gate B's
   voltage-spacing check (docs/02 section 44). (Until 2026-11-03 this was the downstream CAD tool: everything is
   KiCad now.)
10. Hard rules: the house rules list (the pcb-design skill's house defaults) confirmed or changed, what the board must never
    do, what needs the human's approval, and whether the tools may leave links for the human to finish by hand. The human
    approves gates S, P, A, B and R and taps the floorplan check (`docs/08-staged-layout.md`).
    Hazards and professional review (`AGENTS.md` rule 10, `DISCLAIMER.md`): does the board touch mains or building wiring,
    lithium cells, more than about 50 V, a vehicle or boat, a safety or medical use, or is it meant for sale? If any of
    these, say in the first scope message that it needs a qualified engineer's or electrician's review and the approvals
    the human's country requires, and name the reviewer and the approvals in the scope. `scope-check` keeps the schematic
    blocked until the hazards line is answered, and while a named hazard has "not needed" for its review.

## Inputs that cost a rework round when they arrived late

| Input | What happened without it |
|---|---|
| Current and allowed voltage drop per power path | A DRC-clean board carried 4-6 A on 0.2 mm router tracks and single vias. Power was re-placed and re-routed, and a resistance gate was added |
| Which rails get planes, and a picture of the style wanted | The plane was grown from pads, then redrawn as rectangular islands after "they normally look more square" |
| Downstream tool and version | KiCad 10 hand-offs imported into Altium 22.4.2 with layers and designators scrambled. A KiCad 6 down-converter was built (KiCad only since 2026-10-09) |
| Each connector's worst-case voltage, hot-plug included | Asked for on 2026-11-03 after review boards had passed gate B: a voltage-spacing check was added to gate B |
| How much the outline may grow | cs_cam 40 x 40 to 70 x 60 mm, cs_ptz 60 x 40 to 80 x 58, cs_rad 110 to 120 x 40, cs_probe to 184 x 86 and 8 layers, each after placement began |
| Who finishes the links the tools leave | cs_ptz waited on 3 hand-routed links from 2026-10-26 |
| The house rules, confirmed as one list | Fourteen rules arrived between 2026-10-15 and 11-03, most after a board had passed the gate they touch, and boards went back |
| The downstream tool's import rules, or a sample import | Label-only nets, hidden stacked GND pins and blank power-net names each surfaced separately |
| Datasheets for every fixed part | A cross-check after rev A made 35 fixes, including a 6 V PTC fuse on a 12 V input |
| Vendor footprint files | A 97-pad module land rebuilt from a raster figure was replaced by the vendor's DXF |
| Exact orderable part number | A 4-pad LED pinout was used where the part to buy has 6 pads |
| Worst-case input envelope | The charger input could reach 29.2 V against a 30 V limit during the eFuse turn-off. A second TVS was added |
| Host pin states at reset | Pi 5 pull-downs would have held the radios in reset and the GNSS in safe boot. Resistors were added over two rounds |
| Exact fab stack-up and thickness tolerance | The real stack-up arrived mid-rework (round 3). Its 0.5 oz inner copper kept heavy current on L1 and changed the RF line width |
| Chip-down or breakout preference | A breakout IMU was swapped for chip-down in the next revision |
| Every connector option and the edge each cable comes from | A screw terminal was added in review, and two connectors were re-oriented to face the edge |
| How the board mounts, and the vibration it sees | An overhang support hole was squeezed into a crowded corner in round 4 |
| Reference designators in change requests | "The battery terminal" could have meant two connectors |
| Which nets are RF and which are high-speed | They set the routing order and the layer use (`docs/08-staged-layout.md`). Here the LoRa line was rebuilt on L1 after the autorouter had hopped it through two inner layers |

## Defaults when the human doesn't say

| Topic | Default |
|---|---|
| Location | Inside the cabin, in a closed case, away from spray |
| Temperature | Parts rated -20 to +70 C or wider |
| Moisture | Condensation expected. Conformal coat, leaving connectors, test points, programming pads and RF uncoated (about 3 mm margin) |
| Vibration | Screwed down at each corner, latched connectors, no heavy parts on an unsupported edge |
| Failure behaviour | A failed board shows as a missing reading, never as "all clear" |
| Approvals | None formally |
| Finish and class | ENIG, IPC class 2 |
| Via-in-pad | Not used |
| Signal vias | 0.2 mm hole, 0.35 mm pad (owner's rule, 2026-10-17): JLC's paid via tier, about A$55 an order more than 0.3 mm on 6 layers, A$26 on 8 (`docs/02` section 22). 0.15 / 0.25 mm only with the owner's approval; power vias sized for current |
| Layer count | 6, with the default stack below, unless the scope asks for fewer (owner's decision, 2026-10-09: a better stack for the RF and power boards to come) |
| 6-layer stack | L1 signal + parts / L2 solid GND / L3 signal (H) / L4 signal (V) / L5 power planes / L6 signal + parts. Power that L5 cannot carry goes on L1 or L6, never L3/L4 (`docs/08-staged-layout.md`, "Default 6-layer stack") |
| Assembly | Machine-placed top side, through-hole by hand. On 6-layer boards the bottom side may carry parts too (L6 carries parts; two reflow passes) |
| Silkscreen | Board name, revision, pin 1 and polarity marks, connector labels |
| Quantity | Single boards, 5 off, fiducials on the board |
| Outline growth | Up to 1.5 times the fit area; the connector edges fixed (compact boards: about 1.15 times) |
| Density | House. Compact is the owner's choice at scope, after the warning in `docs/12-compact-boards.md`; the tool never picks it |
| Leftover links | None: the tools close every link, and hand finishing is only by the human's choice |
| Connector worst case | IPC-2221B spacing plus a hobbyist margin for the highest voltage a cable can bring, hot-plug included |
| Debug aids | UART console pads, a status LED, 0 ohm options on boot-mode pins, a 0 ohm link at each rail input |
| Outputs | Gerbers, drill, STEP, schematic PDF, renders, hash-bound gate record. BOM and CPL in the assembler's upload format (LCSC numbers for JLC). One revision ID on every file |

## Template (copy to `pcb/<board>/SCOPE_<board>.md`)

```markdown
# <Board name> scope, rev <A>

Filled by: <name> · Date: <YYYY-MM-DD> · Ready for: schematic / placement / routing

## Must-haves
1. What it does, and what it connects to (attach a block-diagram sketch):
2. Power in: source ___, lowest ___ V, highest ___ V, spikes ___; powers the host? yes / no
3. Fixed parts (exact orderable part numbers, with package suffix):
4. Outline ___ x ___ mm, or standard ___; mounting holes ___; may grow to ___ (default 1.5 x the fit area), fixed edges ___
5. Cables:
   | Connector | What plugs in | Edge | Family | Keyed? |
   | --- | --- | --- | --- | --- |
6. Where it lives: location ___, enclosure ___, IP rating ___
7. Fab ___, most layers ___ (default 6), budget per board ___ at ___ off, quantity ___
8. Datasheets and vendor files in datasheetsfromhuman/: all / some / none
9. Connector voltages, worst case with hot-plug (USB-C chargers, laptop bricks, motor or relay kicks):
   | Connector | Normal V | Worst case V | From what | Clamp (TVS) and clamping V |
   | --- | --- | --- | --- | --- |
   Nets that can exceed 15 V (board.py NET_VOLTAGE):
10. House rules (pcb-design skill, house defaults): confirmed / changes ___
    Must never do:
    Ask me before:
    Links the tools leave: the tools close every link / I finish up to ___ by hand
    Hazards (DISCLAIMER.md): mains or building wiring / lithium cells / over 50 V / vehicle or boat / safety or medical / for sale / none of these: ___
    Professional review: not needed (none of these) / needed: reviewer ___, approvals for my country ___

## Market review (Claude researches, you pick)
| Product | Price (where, date) | Functions | Power | Size | Lacks for our use |
| --- | --- | --- | --- | --- | --- |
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
- Location (where it is installed, indoors or outdoors):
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
- Signal via tier (cost per order, `docs/02` section 22; JLC 100 x 100 mm, 5 off, 2026-10-17):
  0.3 / 0.45 mm (no extra, if it routes) / **0.2 / 0.35 mm (default: about A$55 more on 6 layers, A$26 on 8)** /
  0.15 / 0.25 mm (about A$81 more on 6 layers, A$51 on 8; needs your approval)
- Assembly: machine top side / both sides (6-layer default allows bottom parts) / by hand; Basic parts only? yes / no
- Density: **house** (default) / compact
  (house: low cost, one side, room to probe and rework by hand. Compact: a smaller board that costs more to make,
  cannot be hand-assembled and is hard to rework. Read "Choosing compact" in `docs/12-compact-boards.md` first: it
  lists every rule that changes. Compact needs your words here, with the date.)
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
```
