# Compact boards: the density profiles

The playbook's house rules make boards that are cheap to order, loaded on one side, and easy to probe and rework at
home. They do not make the smallest board. This page says where the room goes, what the `compact` profile changes, what
it costs, and what the pipeline still cannot do. The numbers live in `pipeline/engine/density.py`.

This is not engineering advice (`DISCLAIMER.md`). A small board with a lithium cell, worn on the body, needs
professional review like any other.

## The three profiles

`board.py` names one profile in `DENSITY`. Every script that sizes a via gap, a placement margin or a net class reads
it, so a board is one profile throughout.

| | legacy | house | compact |
|---|---|---|---|
| When | boards begun before 2026-12-09 (no `DENSITY` key) | every new board (`new_board.py` writes it) | the owner's choice at scope |
| Via hole to via hole | 0.5 mm (one rule for every hole) | 0.25 mm | 0.25 mm |
| Pad hole to any hole | 0.5 mm | 0.5 mm | 0.5 mm |
| Signal via, pad / hole | 0.35 / 0.2 mm | 0.35 / 0.2 mm | 0.25 / 0.15 mm allowed |
| Default track / gap | 0.15 / 0.13 mm | 0.15 / 0.13 mm | 0.10 / 0.10 mm |
| Copper to board edge | 0.3 mm | 0.3 mm | 0.2 mm |
| Courtyard to board edge | 0.4 mm | 0.4 mm | 0.25 mm |
| Room between courtyards | 0.2 mm | 0.2 mm | 0.1 mm |
| Free ring round an IC parts anchor to | 2.0 mm | 1.2 mm at 0.65 mm pitch or finer, else 0.6 mm | 0.8 mm / 0.3 mm |
| Second chance and slide passes in the placer | no | yes | yes |
| Sides | top | top | both expected (`SINGLE_SIDED = False`) |
| Outline against the fit area | 1.5 times | 1.5 times | about 1.15 times |

A legacy board keeps the numbers its gates were approved with: its rules file is byte for byte what it was, so no
approved gate re-opens. `DENSITY_SET = {"moat": 1.0}` in `board.py` changes one number for one board; write the reason
beside it. `python pipeline/pcb.py <board> run density` prints the board's profile.

Limits read from JLCPCB's capability pages on 2026-12-08 (check them again on order day): via hole to via hole 0.2 mm,
pad hole to pad hole 0.45 mm, track and space 0.09 mm on multilayer boards, via 0.25 / 0.15 mm, copper to a routed edge
0.2 mm, SMD pad to pad 0.15 mm, filled and capped vias standard on 6 layers and more.

## Choosing compact

Compact is a scope decision and only the owner makes it. Put this list in front of them before they choose (the
`density` script prints the same list):

1. **Fab cost.** Holes under 0.3 mm put the order on the fab's dearer via option with its 4-wire test, and a compact
   board usually needs 6 layers with filled and capped vias.
2. **Assembly cost.** 0201 parts and parts on both sides need JLC Standard assembly, which charges a fee on every part
   line. A board under 70 x 70 mm has to be ordered as a panel with rails and fiducials.
3. **No hand assembly.** 0201 parts, close packing and two-sided loading are for a pick-and-place line, not hot air.
4. **Hard to rework and probe.** Parts sit 0.3 mm apart, test pads shrink, and a fault under a part needs X-ray.
5. **Rules that change:** the columns of the table above.
6. **Rules that do not change:** datasheet land patterns, voltage spacing, the power gate, the IPC checks and every
   approval gate. A check that fails at the tighter numbers is fixed, never switched off.
7. **Not supported yet:** blind and buried vias (HDI), stack-ups thinner than 1.6 mm, vias inside small pads. A board
   that needs them is beyond this pipeline today.

When the owner chooses compact:

- the scope sheet's line reads `Density: compact`, in their words, with the date;
- `board.py` gets `DENSITY = "compact"` and `COMPACT_APPROVED = "<their words, date>"`;
- the scope's via tier line names 0.15 / 0.25 mm if the board is to use the smaller via, and `SIGNAL_VIA = (0.25, 0.15)`;
- `placement.py` sets `SINGLE_SIDED = False` and names the bottom-side groups in `DEFAULT_SIDE`;
- `FAB_SETTINGS` names Standard assembly, the panel, and filled and capped vias where vias sit in pads.

Every stage checks that the scope line and `board.py` agree. `DENSITY = "compact"` without the owner's words stops the
run. Changing the profile of a board with an approved gate changes its rules file, so it re-opens that gate like any
other change to approved work.

## Where the room goes

Measured on a throwaway smartwatch board (2026-12-08 and 09: an nRF54 in QFN-52 at 0.4 mm pitch, 52 chip parts of
0201 size, two 0.5 mm FPC connectors, 89 parts, 4 layers). It was a density test only and was never a design.

| Setup | Smallest square board the placer filled with no part left over |
|---|---|
| legacy, one side | 34 mm |
| house, one side | 32 mm |
| compact, one side | 28 mm placed, with decoupling parts too far from their pins: needs hand placement |
| compact, two sides | 24 mm placed, but 14 to 17 chip pins have no fan-out via spot |

What the test showed:

- **The 0201 parts are a small share.** Their courtyards were 5 % of the 34 mm board; the two FPC connectors were
  15 %. KiCad's 0201 courtyard is already only about 0.2 mm outside the pads, so the land pattern sets the size.
  Swapping 0201 for 0402 changes the board by about 40 mm2.
- **The placer was the largest loss.** It takes the first free spot on a coarse spiral and gives up on a part with no
  spot within its reach, with most of the board still empty. The second chance pass (the nearest free spot anywhere,
  listed for the owner) and the slide pass (each small part moved toward its anchor) recover about 2 mm of board edge.
  A dense block still needs hand-typed positions in `PLACE`.
- **One rule was tighter than the fab.** A single 0.5 mm hole-to-hole rule covered vias, where JLC asks 0.2 mm.
- **Through vias stop a two-sided board.** A via blocks both sides, so parts under a chip take its fan-out spots. This
  is where HDI, or vias in pads on a 6-layer filled-via order, would be needed.
- **Routing ran out before the fab's limits.** At 34 mm the trial route left 21 links open, most of them 1 to 3 mm hops
  between 0201 parts that sit closer than a 0.35 mm via and a track can pass. Scripted pre-routes for the RF and
  decoupling links are the fix, as on any board.

## The second test: how small one chip can go (2026-12-10)

A second fixture asked the opposite question: one nRF54L15 in QFN48 (6 x 6 mm, 0.4 mm pitch) with Nordic's reference
parts, both crystals, a 6-bump regulator, a U.FL socket, every spare pin on a 1 x 1 mm pad round the edge (29 GPIO and
3 power pads), and SWD on a break-off tab. 65 parts, compact profile, both sides, 4 layers, through vias.

| Step | Result |
|---|---|
| Auto-placer | stops near 10.4 mm: the regulator group finds no spot |
| Hand-typed `PLACE` for the bottom face | every part fits at 10 x 10 mm with all placement checks passing |
| Route at 10 mm | cannot close: 0.4 mm between the chip's pin ends and the pad ring holds one track and no via |
| Route at 11 mm, Freerouting alone | 43 of about 80 links open: the power pass takes the ring round the chip first |
| Route at 11 mm, pin escapes scripted as `PRE_LINKS` | rule check clean, 23 links left for hand finishing |

What it showed:

- **The pad ring and the chip's own escape set the size, not the parts.** Going outward from a 0.4 mm pitch QFN the
  board needs the pin ends, 0.45 mm for one row of 0.25 mm vias, 0.2 mm for each lane of 0.1 mm track that runs
  sideways to a pad, then the pads. Two lanes and 1.2 mm pad pitch make about 11 mm. Plan the escape as a table before
  placing anything: which pin goes straight out, which needs a lane, which drops to the other side.
- **A through via under a pin lands on the bottom parts.** The decoupling parts want the same spot beside the pin that
  the pin's via comes out at. On a two-sided through-via board the via spots and the bottom parts have to be planned
  together, by hand. Vias in pads (6 layers, filled) or HDI remove the conflict; the pipeline draws neither.
- **Script the fan-out.** Freerouting does not fan a ring of pads out of a fine-pitch chip by itself, and the power
  pass will take the channel if it runs first. `placement.py` can compute the escapes and hand them over as
  `PRE_LINKS`, which are laid before any router.
- **A small-ring via needs more room than its tracks.** The 0.25 / 0.15 mm via has a 0.05 mm ring, so a 0.2 mm
  hole-to-copper rule means 0.15 mm from via pad to other copper while tracks keep 0.10 mm. The router's rule file now
  says so (`route_fr.via_copper_gap`).
- **Stock courtyards are for hand assembly.** KiCad's 1 x 1 mm test pad has a 2.1 mm courtyard, its U.FL socket 4.4 x
  5.1 mm, its 6-bump package 3.1 x 3.6 mm. A compact board needs its own footprint copies with the courtyard about
  0.1 mm outside the pads and body, checked against the assembler's rules.
- **Break-off tabs are outside what the tools know.** Mouse-bite holes drawn on `Edge.Cuts` in `annotate()` are checked
  by KiCad, but the fan-out and pour steps place copper beside them. A rule area along the break line (from
  `keepouts()`) keeps every step off it.
- **Board thickness is not modelled.** The stack files are 1.6 mm. A 0.8 mm order changes the impedance widths, and
  the owner checks them with the fab's calculator.

## The second go: vias first, 6 layers (2026-12-10)

The owner's question after the second test: why not fan the pins out through vias first and use the inner layers? The
same fixture on 6 layers (parts, ground, signal, signal, ground, parts), with a ring of through vias scripted 0.21 mm
outside the pin ends before any routing:

| Step | Result at 11.1 x 11.1 mm |
|---|---|
| Scripted vias, lanes to the top pads, links to the bottom pads, supply ring on layer 4 | rule check clean, 13 links open |
| Freerouting after that | 0 open, 0 rule errors |

- **The first attempts left about 20 links open for one reason.** The scripted lanes sat at the board's 0.10 mm gap
  and the vias at 0.15 mm. Freerouting's own rule is 0.02 mm wider, so it treated the scripted copper as faulty and
  would not connect to it. Scripted copper has to clear the rule in `route/*.dsn` (lesson 93). `FR_POLY_MARGIN=0` in
  the environment drops the 0.02 mm margin for a trial; KiCad's check still judges the result.
- **The inner layers stayed nearly empty.** Top pads finish on layer 1 and bottom pads on layer 6 through the ring;
  layer 4 carries the supply ring and layer 3 one track. The gain came from the via ring. The same plan on 4 layers
  was not tried.
- **The size is the ring plus the lanes.** No signal via fits under the chip's centre pad, so the ring costs about
  0.45 mm a side outside the pins and the two lanes about 0.44 mm a side. Under 11 mm needs blind vias or vias in the
  small pads. No smaller size was tried.
- **Left as it is:** the regulator's ground bump reaches ground through a 0.1 mm track, which the ground-reach check
  flags; the antenna match is placed, not tuned.

## What compact does not fix

- Packages. The house rule against BGA and wafer-level parts stands on a compact board unless the owner names a part
  at gate P. A QFN-52 takes several times the area of the same chip as a wafer-level part.
- Connectors, test pads, fiducials and mounting holes. They are fixed by what plugs in and how the board is tested.
  Fewer or smaller test pads are the owner's call at scope.
- Round and shaped outlines: a round board is `W == H` and `RCORNER = W / 2` in `placement.py`. Other shapes are still
  a rectangle with corner radius and rectangular cut-outs.
