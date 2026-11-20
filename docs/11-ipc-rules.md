# 11. IPC rules in the pipeline

The owner asked on 2026-11-03 which IPC rules the playbook should adopt. He picked six gate checks and seven review-sheet
items, and chose to apply them in full to the boards already past gate B, which re-opens their gate B (thread "Choose
IPC rules to adopt"; survey doc "IPC rules for the playbook"). Everything else IPC publishes for a small 2 to 8 layer
board was already covered or does not apply. The section "Already covered and skipped" below says which.

The checks work from public summaries of paywalled standards, JLC's pages and the playbook's own lessons. The last
section lists what needs the real standard.

## 1. The six gate checks

Each check is a script in `pipeline/engine/`. `pcb.py` runs it at the gate shown, and the finish gates run it again on
the routed board, where it gets a line in `route/gates.json`. It fails its gate unless `board.py IPC_CHECKS` is
`"report"` (print only) or `"off"`. An item the owner has accepted goes in `IPC_ACCEPT`, with his reason, and passes
(section 3).

| # | Check | IPC source | Script | Gate | Fails when | Fix |
|---|---|---|---|---|---|---|
| 1 | Vias in pads | IPC-4761 (via protection), IPC-7093 | `via_in_pad.py` (its second line) | B, finish | A via sits in an SMD pad and the order is not for filled and capped vias. On 6 layers or more the fix is free: JLC fills and caps every via (POFV). Under 6 layers it is a paid option, so each pad fails, except a thermal via of 0.3 mm or less in an exposed pad at a part's centre (IPC-7093 allows these open) | 6+ layers: add `"vias epoxy filled and capped (JLC: free on 6 layers and up)"` to `FAB_SETTINGS`. Under 6 layers `gnd_roles.py` already keeps GND vias out of big pads (only an exposed pad under the part's centre keeps one; the rest get a via beside the pad or join the pour). For any other via: move it off the pad, pay for filling (and say so in `FAB_SETTINGS`), or accept the pad |
| 2 | Small-chip thermal balance (tombstoning) | IPC-7351 / IPC-7352 land guidance | `tombstone.py`; the fix is `chip_spokes.py` | B, finish | A chip of 0402 size or smaller has one pad heavy (joined solid to a pour, or a via in it) and the other light (a track, or the pour through spokes) | `chip_spokes.py` runs after every gate B pour and at the end of routing: every 0402 / 0201 pad meets the pour through thermal spokes. A pad whose spokes DRC finds starved, whose relief leaves a pour neck under the minimum connection width (`necks.py` finds it), or (at gate B on a pour-first board) whose spokes the ground-reach prediction cuts off from the pour, stays solid and goes on the review sheet as "spokes blocked" |
| 3 | Paste | IPC-7525 (stencils), IPC-7093 (bottom-terminated parts) | `paste_check.py` | A, finish, fab | An exposed pad's paste coverage is outside 50 to 80 % (`EP_PASTE`), or, when the owner prints paste himself (`STENCIL = dict(by="home", mm=...)`), an opening's area ratio is under 0.66 at that stencil. With JLC's stencil (`by="jlc"`, the default) low ratios are only listed | Paste windows from the part's drawing; a 0.10 mm stencil when the check says every opening passes there |
| 4 | Hand-solder lands | IPC-7351 density level A ("most") | `hand_lands.py` | A | A part in `FAB_HAND_FIT` (or `hand=True` in design.py) is a 0201 to 1206 chip on a land that is not KiCad's `HandSolder` variant, or a through-hole pad with a ring under 0.25 mm (a house margin for rework, not an IPC number) | The `_HandSolder` footprint the check names |
| 5 | Trace heating | IPC-2152; IPC-2221's public formula until we have IPC-2152's charts | `power_gate.py` | B, route end, finish | A power track run (one layer, one width) heats more than `HEAT_FAIL_C` (20 °C) at the current the solve puts through it, over a run of 3 mm or more. Over `HEAT_WARN_C` (10 °C) it is listed | Widen the run or add a parallel layer. The formula is I = k ΔT^0.44 A^0.725 (A in square mils; k 0.048 outer, 0.024 inner), which is conservative next to planes |
| 6 | Impedance lines | IPC-2141A | `ref_plane.py` | finish | A net in an impedance class (a class named RF, USB, MIPI, LVDS, HDMI, ETH, DIFF, CSI or DSI, or listed in `IMPEDANCE_CLASSES`): has an off-width run (more than 10 % off the class width; an off-width run of 1 mm or less anywhere, or 2 mm from a pad, passes as a neck-down; a run is measured outside the net's own on-width tracks and pads, each spot once); or 0.5 mm or more of its centre lies off the one plane net under it on an adjacent layer (RF needs GND), which covers a split, a slot, a via hole across it, or no plane at all; or it has more vias than its budget (RF 2, others 4) | Route at the class width, over the plane: on a 6-layer board, L1 over L2 GND, or L3. Keep fast lines off L4 over the L5 island splits. Keep a pair's via counts equal (listed for review). The route tail joins a line over its via budget again with dear vias (`zline_vias.py`) |

Defaults and keys (all optional, in the board's `board.py`):

```python
IPC_CHECKS = "enforce"              # "report": print, never fail; "off": skip
IPC_ACCEPT = {"via_in_pad": [("J1.MP", "mounting tab, solder strength is fine")],   # a pad
              "tombstone": [("C12", "decap at lowest inductance")],                  # a part
              "paste": [("Q15.9", "maker's drawing asks for full paste")],           # a pad or opening
              "hand_lands": [("J1", "...")], "heating": [("VSYS", "...")],          # a part, a net
              "ref_plane": [("LORA_ANT", "...")]}                                   # a net
SMALL_CHIP_SPOKES = True            # chip_spokes.py on (False keeps solid joins; tombstone.py then fails them)
STENCIL = dict(by="jlc", mm=0.12)   # by="home" when the owner prints paste through a stencil he orders
EP_PASTE = (0.5, 0.8)
HEAT_WARN_C, HEAT_FAIL_C = 10.0, 20.0
IMPEDANCE_CLASSES = ()              # more classes held to their width over a plane
IMPEDANCE_MAX_VIAS = {"RF": 2, "other": 4}
LAMINATE_TG = 135                   # the order's laminate Tg (review item R1)
```

`SCRIPTED_RF_EXTRA` nets (RF lines kept in another class) get the plane and via checks, not the width check.
`MAX_AMBIENT_C` (already in every board.py) feeds R1.

## 2. The seven review items

`ipc_review.py <gate>` writes `IPC_REVIEW_<gate>.md` in the gate's folder, with the board's own figures filled in. It
also writes a JSON file of one-line items, which `gates_spfr.py` appends to gate S, P and R's `REVIEW_SHEET.md`. At
gates A and B the file sits in the package. Boards without gates S and P (the older "AB" boards) get R1 to R3 at
gate A.

| # | Item | IPC source | Gate | Filled in |
|---|---|---|---|---|
| R1 | Laminate temperature | IPC-4101, IPC-6012 | S | `MAX_AMBIENT_C` + `HEAT_FAIL_C` + 25 °C (house margin) against `LAMINATE_TG`. JLC offers TG135, TG155 and TG170 FR-4: confirm on the order page |
| R2 | Coating plan | IPC-CC-830, IPC-HDBK-830, J-STD-001 | S, fab | The parts that stay bare: connectors, test pads, buttons, and sensors that breathe or see |
| R3 | Moisture-sensitive parts | J-STD-020, J-STD-033 | P | Each hand-fitted or consigned IC or module, with its MSL from `kb/parts` when known. Bake when the bag has been open longer than the floor life |
| R4 | Polarity and pin-1 marks | IPC-7351, IPC-A-610 | A | Polarised parts with no silkscreen of their own |
| R5 | Copper balance | IPC-6012 bow and twist (0.75 %) | B, R | Copper area of each layer and each mirrored pair. A pair is flagged when the two differ by 25 points and the lighter carries under half the heavier's copper (a rule of thumb). The fix for a light inner signal layer: board.py `INNER_GND_FILL = ("In2.Cu",)` pours GND over it once routing is complete (gnd_repair.py, with the stitching; NAV54L's L3, 2026-11-03) |
| R6 | Bare-board arrival check | IPC-A-600 class 2 | fab (arrival review, docs/10) | Mask, annular rings, plating, edges, bow and twist |
| R7 | Solder-joint check | IPC-A-610 class 2 | fab (arrival review, after hand fitting) | Chip overhang at most 50 %, end joint at least 50 %, no toe fillet needed on QFN / LGA, no bridges |

## 3. Accepting an item

A check names each failing item: a pad (`U2.1`), a part (`C12`), an opening (`U10.89`) or a net (`VSYS`). If the
owner decides an item is fine, the board thread adds it to `IPC_ACCEPT` with his words and the date, and the check
lists it as accepted. A check never accepts anything on its own. `IPC_CHECKS = "report"` is for trying the checks on an
old board, never for a gate the owner approves.

## 4. Boards already past gate B (the owner, 2026-11-03: "Apply fully, re-open gates")

Each in-flight board merges this change and re-runs gate B with the new checks. It fixes or accepts every finding, then
re-freezes for the owner's typed re-approval, followed by its route and finish. mother_hat rev B was already ordered: it
gets R6 and R7 at arrival only.

What the checks found on 2026-11-03, on copies of each board's latest routed file (nothing was changed on the boards
themselves):

| Board | 1 Vias in pads | 2 Tombstoning (before the spokes fix) | 3 Paste | 4 Hand lands | 6 Impedance lines |
|---|---|---|---|---|---|
| NAV54L (4L) | 12 pads: J1.MP, U1.35, U1.41, 9 SAM-M10Q pads | 9 of 17 chips | pass | pass | no impedance nets |
| cs_rad (4L) | 16 pads (U4.15 thermal vias allowed) | 56 of 104 | pass | pass | no impedance nets |
| cs_ptz (4L) | D1.2, U6.49 (exposed-pad thermal vias allowed) | 30 of 71 | pass | pass | USB_DN at 0.225 mm for 2.9 mm |
| cs_cam (6L) | add the filled-and-capped line | 77 of 152 | U10.89 (SG2002) 43 % | pass | CSI_D1_N crosses an L5 island split; USB_DP at 0.12 mm for 5.8 mm |
| cs_obd (6L) | add the filled-and-capped line | 74 of 162 | pass | P1 and C15 not declared in `FAB_HAND_FIT` | USB_DP and USB_DN width runs; USB_DN_C 5 vias |
| cs_probe (8L) | add the line; R7.1 via in a small pad | 176 of 324 | Q15.9 100 % | pass | width runs on 4 USB nets; PTI_DN and RP_USB_DM on L8 with no plane under them |

The spokes fix on cs_cam's routed board put 271 pads of 152 chips on spokes. 33 pads stayed solid where the spokes were
blocked. DRC showed 0 errors after the refill, and the tombstone check then passed. Area ratios under 0.66 at a 0.12 mm
stencil (fine-pitch QFN pins at 0.65) are listed only, and all of them pass at 0.10 mm.

## 5. Already covered and skipped

Already covered elsewhere:

- Spacing by voltage (IPC-2221B Table 6-1): the voltage-spacing check.
- Fab limits: the cited limits table that writes `.kicad_dru`.
- Thermal spokes on through-hole pads: the starved-thermal DRC check.
- Power copper: the power gate and island necks.
- Land patterns and courtyards (IPC-7351B): KiCad's stock lands and skill rule 5.
- Hardware clearance: `keepout_check`.
- Board class and finish (IPC-6012 class 2, ENIG): the scope defaults.
- Coating: the standing reminder to coat every board.

Skipped:

- Class 3.
- BGA and flip-chip standards: the house rule bans these packages.
- HDI and flex.
- Mains creepage: every board is under 60 V DC.
- IPC-2251 and IPC-2252: reference only.
- Rework, reflow-profile and solderability standards: the fab's or the part maker's job.
- IPC-2581, ODB++ and IPC-2615.
- IPC-D-356: add it if a board is ever ordered from a fab that wants it.
- Materials declarations and storage.
- Buying IPC-7351B or 7352.

## 6. What needs the real standard

- **IPC-2221C (2023)** replaces 2221B. Its spacing table may differ from the one the voltage-spacing check uses.
- **IPC-2152's charts** would replace check 5's IPC-2221 formula. They include corrections for nearby planes and board
  thickness; inner tracks next to planes run cooler than the formula says.
- **IPC-7525's 0.66 area ratio** is the figure stencil makers quote. It was not confirmed from a primary source.
- **IPC-7093's paste coverage**: sources give 50 to 70 %, or up to 80 % on ENIG.
- **IPC-A-610 class 2 joint limits** in R7 come from public training summaries.
- **JLC's class 2 default** comes from a secondary source. Free filled and capped vias on 6 layers and up is from JLC's
  own page.
