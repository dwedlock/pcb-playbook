# PCBWay manufacturing rules (UNTESTED)

> **UNTESTED.** No board made with this playbook has been built at PCBWay against these rules. The figures below are
> PCBWay's own published limits, read from its public pages on 2026-12-16 and set beside the playbook's house rules.
> The pipeline does not use them: every board it makes still gets JLCPCB's rules file, stack-up and BOM format. Treat
> each line as *read*, not *proven*, and read the pages again on order day. When a board has been made at PCBWay, write
> what its engineering review and the bare boards showed into `docs/02` and change this banner.

This page does not replace an engineer, an electrician or your local rules (`DISCLAIMER.md`). Follow the licensing,
electrical and compliance requirements where you live, and get professional advice for anything where a failure could
hurt someone. A flex circuit that moves in use, or one that carries a battery's current, needs that review like any
other board.

## Why this page exists

The pipeline targets rigid FR-4 boards from JLCPCB. PCBWay is a second fab people use, and its public order forms take
flex and rigid-flex boards as well as rigid ones. This page puts PCBWay's rigid, flex and rigid-flex limits in one place
so a design can be judged against them before any tooling is built for it. Nothing in `pipeline/` reads this page.

## Sources

All read on 2026-12-16. PCBWay's advanced rigid table sorts each limit into *normal process*, *medium difficulty* and
*high difficulty* (split into *non-standard review* and *unable to make*). Design to the normal column. The other
columns mean an engineering query, and can mean a longer build and a higher price (the flex order form says so of its
"unusual" options). Where two PCBWay pages give different figures, this page names both and uses the stricter one;
the list is under "Where PCBWay's pages disagree".

| What | Page |
|---|---|
| Rigid capabilities, standard and advanced tables | https://www.pcbway.com/capabilities.html |
| Rigid order form (the options it offers) | https://www.pcbway.com/orderonline.aspx |
| In-house tolerances (an older copy of the rigid table, plus "normal" and "max" spacings) | https://www.pcbway.com/pcb_prototype/PCB_Manufacturing_tolerances.html |
| Rigid stack-ups (298 builds, through vias only) | https://www.pcbway.com/multi-layer-laminated-structure.html |
| HDI capabilities | https://www.pcbway.com/hdi-pcb.html |
| Assembly capabilities | https://www.pcbway.com/assembly-capabilities.html |
| Panels for assembly | https://www.pcbway.com/pcb_prototype/Panel_Requirements_for_Assembly.html |
| Assembly file requirements (BOM and centroid) | https://www.pcbway.com/assembly-file-requirements.html |
| Flex capabilities | https://www.pcbway.com/fpc-rigid-flex-pcb/flex-pcb.html |
| Flex help page (an older copy of the flex table) | https://www.pcbway.com/pcb_prototype/What_is_Flexible_PCB.html |
| Flex order form | https://www.pcbway.com/flexible.aspx |
| Flex stack-ups | https://www.pcbway.com/pcb_prototype/Stack_up_for_FPC.html |
| Flex coverlay | https://www.pcbway.com/helpcenter/ordering_parameter_instruction/What_is_Flex_PCB_Coverlay_.html |
| Flex and rigid-flex design rules (DFM) | https://www.pcbway.com/pcb-products/FPC_R_FPC.html |
| Rigid-flex capabilities | https://www.pcbway.com/fpc-rigid-flex-pcb/rigid-flex-pcb.html |
| Rigid-flex order form | https://www.pcbway.com/rigidflex.html |
| Rigid-flex stack-ups (72 builds, through vias only) | https://www.pcbway.com/Rigid-Flex-PCB-standard-stackup.html |
| Article: flex design guidelines for reliable bending (2026-10-15) | https://www.pcbway.com/blog/PCB_Design_Layout/Flex_PCB_Design_Guidelines_for_Reliable_Bending_760a7536.html |
| Article: flex bending area guidelines (2025-12-20) | https://www.pcbway.com/blog/PCB_Design_Layout/Flex_PCB_Bending_Area_Design_Guidelines_How_to_Prevent_Trace_Cracking_and_Failu_c5658260.html |
| Article: rigid-flex stack-up (2025-12-05) | https://www.pcbway.com/blog/Rigid-Flex_PCB/Rigid_Flex_PCB_Stack_Up_97001a43.html |

1 mil = 0.0254 mm. The house and compact columns are the playbook's density profiles (`docs/12-compact-boards.md`,
`pipeline/engine/density.py`, `house_rules.py`, `vias.py`).

## Rigid boards against the house rules

| Limit | PCBWay normal | PCBWay tighter (medium, or review) | House | Compact | Verdict |
|---|---|---|---|---|---|
| Track / gap, outer layer | 0.12 mm at 1 oz (tolerance page). Advanced table: 5 / 6 mil (0.127 / 0.152 mm) at 35 um copper, 4 / 5 mil at 18 um | 0.10 mm floor (capability table); the order form lists 3 / 3 mil | 0.15 / 0.13 mm | 0.10 / 0.10 mm | House track passes. Its 0.13 mm gap is under 6 mil if the 35 um row is the one for 1 oz finished copper (PCBWay plates a 0.5 oz base up to 1 oz; the page does not say which row applies). Compact sits on the floor |
| Track / gap, inner layer, 1 oz | 4 / 5 mil (0.10 / 0.127 mm) | 4 / 4 mil | 0.15 / 0.13 mm | 0.10 / 0.10 mm | House passes; compact at the edge of medium |
| Via drill | 0.2 mm on boards up to 1.6 mm (aspect ratio 8) | 0.15 mm (holes under 0.2 mm cost extra) | 0.2 mm | 0.15 mm | House passes at 1.6 mm; compact costs extra |
| Via annular ring | 5 mil (0.127 mm). Capability table: 0.15 mm "for pads with vias in the middle" | 4 mil (0.10 mm); under 3 mil is non-standard review | 0.075 mm (0.35 / 0.2 mm via) | 0.05 mm (0.25 / 0.15 mm) | **Fails.** The house via is in the review column. 0.5 / 0.2 mm meets every PCBWay figure; 0.40 / 0.2 mm is medium |
| Through-hole pad ring | 8 mil (0.20 mm) at 18 um, 10 mil (0.25 mm) at 35 um; tolerance page 0.2 mm | 6 / 8 mil | 0.15 mm floor in the rules file | same | The floor is under PCBWay's normal: check each through-hole pad |
| Pad hole to pad hole | 16 mil (0.41 mm) | 13 to 16 mil; under 13 mil (0.33 mm) unable | 0.5 mm | 0.5 mm | Passes |
| Via hole to via hole (vias 0.45 mm or less) | 11 mil (0.28 mm) | not given | 0.25 mm | 0.25 mm | **Under** by 0.03 mm (legacy boards keep 0.5 mm and pass) |
| Hole to inner copper | 4 layers 7 mil (0.18 mm), 6 layers 8 mil (0.20 mm), 8 layers 9 mil (0.23 mm), 10 and more 10 mil (0.25 mm) | 6, 6.5, 7 and 8 mil | 0.2 mm (vias), 0.3 mm (through-hole pads) | same | Passes on 4 and 6 layers; on 8 layers the 0.2 mm via figure is medium |
| Via to other copper | 0.2 mm (tolerance page) | 0.18 mm | 0.2 mm hole clearance | same | Passes |
| Copper to routed edge | 0.25 mm (advanced table); 0.3 mm (tolerance page) | 0.20 mm (advanced); 0.25 mm minimum (tolerance page) | 0.3 mm | 0.2 mm | House passes; compact is medium on one page and under the other's minimum |
| Copper to V-score line | 0.35 mm minimum (tolerance page) | | not set | not set | Panels only |
| Solder mask | Opening 2 mil (0.05 mm). Bridge 4 mil (0.10 mm) green, 4.5 mil (0.114 mm) other colours, copper under 2 oz | Opening 1.5 mil; bridge 3 to 4 mil | not set | not set | The pipeline sets no mask rule of its own |
| Silkscreen | Stroke 0.15 mm, height 0.8 mm, width to height 1:5 | | 0.153 / 1.0 mm | same | Passes |
| Board thickness | 0.2 to 3.2 mm from a list; tolerance +/-10 % at 1.0 mm and over, +/-0.1 mm under. Thinnest normal build: 4 layers 0.6 mm, 6 layers 0.9 mm, 8 layers 1.2 mm | 4 layers 0.4, 6 layers 0.7, 8 layers 1.0 mm | 1.6 mm stacks | same | Passes |
| Board size | Each side 20 mm or more (advanced); 3 x 3 mm smallest (standard table) | 10 to 20 mm medium; under 10 mm review | | | A compact board under 20 mm is medium; assembly needs 10 x 10 mm (panel anything smaller) |
| Outline tolerance | +/-0.2 mm routed, +/-0.5 mm V-scored | +/-0.10 to 0.15 mm | | | |
| Copper weight | Outer 1 to 8 oz; inner 1 oz and more on the order form | The stack-up list also holds 0.5 oz inner builds | JLC stacks, 0.5 oz inner | same | The stack differs: see "Stack-up" |
| Castellated holes | 0.5 mm across, 0.3 mm apart | 0.4 mm, 0.2 mm apart | | | |
| Slots | Plated 0.5 mm, unplated 0.8 mm wide; length at least twice the width | Length under twice the width | | | |
| Hole copper | 18 to 25 um (order form default 20 um) | 30 to 50 um | | | |
| Impedance tolerance | +/-10 %, +/-5 ohm at 50 ohm and under | Tighter needs review | | | |
| Acceptance | IPC class 2 | IPC class 3 is medium | Class 2 (scope default) | same | Passes |
| Tests | Flying probe and AOI, free (standard table) | 4-wire Kelvin testing (the process page names automotive and aerospace boards) | | | |

Surface finishes on the rigid order form: HASL with lead, HASL lead-free, ENIG, OSP, hard gold, immersion silver,
immersion tin, ENEPIG, and mixes with selective gold. A tick box lets PCBWay swap HASL for ENIG at its choice. Mask
colours are green, red, yellow, blue, white, black, purple, matte black, matte green, transparent and translucent.

### What a house board needs before it goes to PCBWay

1. **Signal vias.** The house 0.35 / 0.2 mm via has a 0.075 mm ring, which is in PCBWay's review column. A board meant
   for PCBWay sets `SIGNAL_VIA = (0.5, 0.2)` in `board.py` (a 0.15 mm ring, every PCBWay figure met) or `(0.4, 0.2)`
   (medium), and checks the power and ground via sizes the same way. A bigger via takes routing room: decide it at
   scope, not after routing.
2. **Via to via.** PCBWay's 0.28 mm is wider than the house 0.25 mm. `DENSITY_SET = {"via_gap": 0.28}` in `board.py`
   sets it for one board (`density.py`); write the reason beside it.
3. **Stack-up and impedance.** The next section.
4. **Filled vias in pads.** Resin-filled and capped vias, and vias in pads, are advanced options on the order form,
   priced after review. The HDI page gives resin-filled via diameters of 0.254 to 6.5 mm, so a 0.2 mm via in a pad may
   not be fillable: ask before the layout depends on it. Solder mask plugging covers 0.2 to 0.4 mm holes at 70 %
   fullness.
5. **BOM and placement files.** For a turnkey order PCBWay's BOM lists the quantity, reference designators, part
   number, manufacturer name, manufacturer part number and distributor part number, in .xls, .xlsx or .csv; its
   centroid file gives each surface-mount part's designator, X, Y, rotation and side. JLC's LCSC codes mean nothing
   there. The pipeline writes JLC's format only.

## Stack-up

PCBWay lists 298 rigid builds (112 at 4 layers, 74 at 6, 49 at 8), all for through vias only. Its first 6-layer
1.6 mm "regular" build has 1 oz inner copper and, between L1 and L2, 2116 prepreg of 0.1195 mm after lamination
(Dk 4.45), then a 0.43 mm core (Dk 4.6) and a 0.175 mm 7628 prepreg (Dk 4.74) in the middle. The playbook's
`pipeline/engine/stackup.py` is JLC's JLC06161H-3313: 0.0994 mm of 3313 prepreg (Dk 4.1) under L1 and 0.5 oz inner
copper. A line sized for 50 ohm on JLC's stack does not stay 50 ohm on PCBWay's regular one.

Two ways to deal with it, both untested here: draw PCBWay's build in the board and size the lines with PCBWay's stack-up
impedance calculator, or ask PCBWay to build JLC's stack with the order form's *Custom stackup* option. In both cases
tick *Impedance control*, so the build the widths assume is the one that is made. The playbook's layer use (signal,
ground, signal, signal, power, signal on 6 layers) is separate from the dielectric and stays as it is.

## Assembly at PCBWay

From the assembly capability page and the panel page:

- Parts from 01005 up; fine pitch down to 0.25 mm; BGA down to 0.3 mm pitch on rigid boards and 0.4 mm on flex, with
  X-ray. The playbook's own rule against BGA and wafer-level parts still applies.
- Boards from 10 x 10 mm to 250 x 500 mm. Smaller boards go in a panel. A board that is not a rectangle goes in a panel
  with break-away rails on its two long edges.
- Panels for assembly from 50 x 50 mm to 330 x 530 mm. Tab routing needs 1.6 mm between boards; stamp holes 0.45 mm or
  more across (0.55 to 0.6 mm usual), 0.35 mm or more apart, five or six to a tab; a solid tab is at least 2 mm wide.
  V-scored boards sit 0 or 3 mm apart, and a V-score runs the whole panel. Three fiducials of 1.0 mm with a 1.7 mm mask
  opening on the rails, and four tooling holes, per panel.
- Five pieces minimum. Turnkey, kitted or a mix; PCBWay asks for approval before it substitutes a part, and the order
  form asks whether alternatives made in China are acceptable.
- PCBWay assembles mostly rigid boards. Flex and rigid-flex assembly is by request to PCBWay.

## Flex boards (FPC)

### What the flex order form offers

| Option | Choices |
|---|---|
| Layers | 1, 2, 4, 6, 8, 10, 12, 14, 16 |
| Base material | Polyimide; PET (transparent, up to 110 C, or translucent, up to 160 C: not for soldering); high frequency (Dk 3.6 or less) |
| Thickness | 0.025 to 0.4 mm and over, from a list, not counting stiffeners and adhesive tape |
| Track / gap | 0.06 mm and more |
| Hole / pad | 0.15 / 0.35 mm and more |
| Coverlay | Yellow, white, black, transparent, none |
| Silkscreen | White, black, none |
| Stiffeners (top, bottom or both) | Polyimide 0.05 to 0.25 mm; FR-4 0.2 to 1.5 mm; black FR-4 0.2 to 1.5 mm; stainless steel 0.1 to 0.5 mm; aluminium 0.2 to 1.5 mm. "Unusual" thicknesses cost more and take longer |
| Finish | ENIG, OSP, hard gold, immersion silver, immersion tin, ENIG with selective hard gold, ENEPIG (no HASL on the form) |
| Finished copper | 0.25 oz (9 um) to 2.5 oz (88 um); inner 1/3 to 1 oz |
| Adhesive tape | 3M and Tesa tapes, one or both sides; 3M467 and 3M9495LE are not for reflow or wave soldering |
| Other | Conductive tape, EMI shielding film, castellated holes, edge plating, impedance control, copper-filled vias, air-gap flex, stiffener between top and bottom edge connectors |

The form says: mark the areas that need a stiffener in your files, and an edge connector normally needs a polyimide
stiffener.

### Flex capability table (stretch figures)

From the flex capability page. These are what PCBWay can do on review, not what the order form prices; design to the
order form's figures.

| Item | Capability |
|---|---|
| Layers | 1 to 12 |
| Thickness without stiffener | 4 to 40 mil (0.1 to 1.0 mm) |
| Thickness tolerance | +/-1.0 mil single layer; +/-1.2 mil two layers or more up to 12 mil; +/-8 % from 12 to 32 mil; +/-10 % with a polyimide stiffener |
| Board size | 2 x 4 mm smallest without a bridge, 8 x 8 mm with one; 220 x 698 mm largest |
| Trace / space | 2 / 2 mil, inner and outer |
| Smallest drill | 4 mil (0.1 mm) mechanical |
| Coverlay bridge | 8 mil (0.2 mm) |
| Impedance tolerance | +/-5 ohm under 50 ohm, +/-10 % at 50 ohm and over |
| Outline accuracy | Laser +/-2 mil; punched +/-2 to 6 mil |
| Mask colour | Green, black |
| Smallest bend radius | One layer 3 to 6 times the thickness; two layers 7 to 10 times; more layers 10 to 15 times |

### Flex stack-ups

Polyimide film runs from 12.5 to 125 um, with adhesive (Dk 3.5) or without (Dk 3.3); PCBWay gives Dk 3.3 to 3.5 for
its builds. Standard builds: one layer 0.08 to 0.2 mm, two layers 0.1 to 0.38 mm, four layers from 0.2 mm, six layers
from 0.3 mm, 8 to 16 layers from 0.45 mm. Thin builds of 0.025, 0.05 and 0.08 mm use 9 um copper. A coverlay is a
polyimide film on an adhesive, usually 1 : 1 (1 mil film on 1 mil adhesive); PCBWay asks for at least 1 mil of adhesive
for each ounce of finished copper so the copper is fully covered.

### Coverlay, not solder mask

- The web of coverlay between two openings is at least 10 mil (0.25 mm); solder mask needs 4 mil.
- Coverlay openings are drawn larger than the pads, because the adhesive flows; PCBWay's engineers set the size.
- Coverlay is not for fine-pitch parts. Use solder mask on the stiffened areas that carry them, and coverlay on the parts
  that bend. On a rigid-flex board, coverlay on the rigid parts needs tented or windowed openings.

### Layout rules for flex

From the DFM page and the three articles:

- **No vias in a bend:** through, blind or buried. One article suggests at least 1 mm from the bend as a starting
  point.
- **No parts or pads in a bend.** About 2 mm beyond the bend's edge is the article's starting point; ceramic
  capacitors need particular care.
- **Stiffeners stop short of the bend,** and the coverlay edge stays away from the high-stress area.
- **Traces cross a bend at right angles to the fold line** (the DFM page and two articles; the newest article says
  to check the direction against the real bend), spread evenly, as wide as the circuit allows, with no sudden change of
  width and no sharp corner. Pads join their tracks with a smooth taper (a teardrop).
- **Solid copper in the waste area** of the panel, where it keeps the film stable (DFM page).
- **Air-gap flex:** no through holes in the bent part, a guard track on the outermost edge of the circuit, and arcs,
  not corners, where tracks join.
- **Copper for moving flex:** rolled-annealed (RA) copper lasts longer under repeated bending than electrodeposited
  (ED) copper.
- **Bend radius:** PCBWay's pages give three different rules (below). Use the largest that fits, say in the order note
  whether the bend is made once (static) or in use (dynamic), and test a sample before trusting a dynamic bend.

| Source | Static bend (bent once at assembly) | Dynamic bend (bends in use) |
|---|---|---|
| Flex capability table | 3 to 6 times the thickness (one layer), 7 to 10 (two), 10 to 15 (more) | not split |
| Article, 2026-10-15 | about 6 times the total thickness, as a starting point | about 10 times or more |
| Article, 2025-12-20 | 6 to 20 times | 100 to 150 times |

## Rigid-flex boards

### What the rigid-flex order form offers

| Option | Choices |
|---|---|
| Layers | 2 to 32 in all; the flex part 1, 2, 4, 6, 8 or 10 |
| Material | Polyimide flex with FR-4 |
| Thickness | 0.4 to 3.2 mm overall; the flex part 0.08 to 0.4 mm and over |
| Track / gap | 4 / 4 mil (0.10 mm), 5 / 5 mil, 6 / 6 mil and more |
| Smallest hole | 0.15, 0.2, 0.25, 0.3 mm and more |
| Finish | ENIG, OSP, hard gold, immersion silver, ENEPIG (no HASL on the form) |
| Copper | Flex part 0.5 to 2 oz; rigid part 1 to 4 oz |
| Options | Castellated holes, impedance control, vias filled with resin and capped, via in pad, HDI (blind and buried vias, 4 layers and more) |

### Rigid-flex capability

From the rigid-flex capability page: up to 26 layers; track and space 0.065 mm; smallest hole and pad 0.10 / 0.35 mm;
0.25 to 6.0 mm thick; drilling +/-0.05 mm; aspect ratio up to 13 : 1; build 7 to 20 days, quote 1 to 2 days. Its
process table, standard against special: track and space 3 mil (2 mil special); drilled hole 6 mil (2 mil by laser);
smallest via ring 6 mil (5 mil); aspect ratio 8 : 1 for through holes (10 : 1 at 0.30 mm and over); layer registration
+/-3 mil (+/-2 mil with laser direct imaging). Tolerances: hole +/-0.05 mm, conductor width +/-0.03 mm, outline
+/-0.10 mm, conductor to outline +/-0.10 mm, impedance +/-10 %.

### Rigid-flex stack-ups

PCBWay lists 72 standard rigid-flex builds, all with through vias only (no blind or buried vias): flex parts of 1, 2 or
4 layers, 0.8 to 3.2 mm overall, flex copper 0.5 or 1 oz. In its 0.8 mm two-layer build with one flex layer, the rigid
part is held to +/-0.1 mm and the flex part to +/-50 um.

### Layout rules for the rigid-flex transition

- Avoid plated holes at the joint between rigid and flex.
- Tracks enter the transition at right angles to the dividing line, spread evenly.
- Coverlay and no-flow prepreg at the joint; keep the change of stack-up gradual.
- Hatched or segmented copper in the transition, not a solid plane.
- Impedance in the flex part is calculated again for its own dielectric.

## Where PCBWay's pages disagree

| Item | One page | Another |
|---|---|---|
| Rigid layers | 1 to 14 (capability page, order form) | 1 to 10 (tolerance page) |
| Smallest drill | 0.15 mm (capability page) | 0.2 mm (tolerance page, advanced table) |
| Copper to routed edge | 0.25 mm normal (advanced table) | 0.3 mm normal, 0.25 mm minimum (tolerance page) |
| Castellated holes | 0.4 mm (standard table) | 0.5 mm normal (advanced table); 0.6 mm (tolerance page) |
| Flex coverlay bridge | 8 mil (flex page) | 6 mil (flex help page) |
| Flex impedance over 50 ohm | +/-10 % (flex page) | +/-7 % (flex help page) |
| Flex thickness tolerance, 12 to 32 mil | +/-8 % (flex page) | +/-5 % (flex help page) |
| Flex finishes | HASL listed (capability tables) | no HASL (flex and rigid-flex order forms) |
| Flex track and space | 2 / 2 mil (capability table) | 0.06 mm (order form) |
| Bend radius | see the table under "Layout rules for flex" | |

The order form is what gets priced and built without a query, so it wins over a capability table; between two help
pages, use the stricter figure.

## What the pipeline does with this today

- **Rigid boards:** nothing changes in any check. A board meant for PCBWay names PCBWay at scope (must-have 7 in
  `docs/06-scope-intake.md`), and the five items under "What a house board needs before it goes to PCBWay" are done by
  hand. The fab package, the review sheets and the BOM stay in JLC's format.
- **Flex and rigid-flex boards:** not supported. The stack files, the rules writer, the placer, the router and every
  gate assume a rigid FR-4 board with through vias. No script knows a bend area, a stiffener or a coverlay. A flex board
  today is drawn in KiCad outside the pipeline's checks, with the stiffener areas and the bend area marked in the files
  (a User layer and a note on the fab drawing), as the order form asks, and it needs the owner's review and a
  professional one.

## Before an order at PCBWay

1. Read the pages above again and note the date. Prices, options and limits change without notice.
2. Check the design against the normal column, and list every item in a tighter column for the owner.
3. Tick *Custom stackup* and *Impedance control* when line widths depend on the stack.
4. For flex: mark the stiffeners, the bend area and its radius, say whether the bend is static or dynamic, and ask for
   RA copper on a dynamic bend.
5. Keep PCBWay's engineering queries and the answers with the fab package, and write what they changed into `docs/02`,
   so this page can lose its UNTESTED banner.
6. Only the owner orders.
