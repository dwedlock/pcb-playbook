# Staged layout: approval gates, routing order, layer directions

> Paths under `legacy/` name the first board's one-off scripts. They are not published; each rule stands without them.

How a board goes from parts to copper, the way an experienced human lays one out: placement in groups first, power next, then
RF, then fast signals, then everything else, with the owner checking and approving before each step that is costly to
redo. Boards begun from 2026-11-03 hold six review points (the owner's pick after the process review: gates S, P, A, B and R
in typed words, and a one-tap floorplan check F); boards begun before keep gates A and B (`board.py` `GATES`). This is a **standing rule** for every new board and every new revision (ask before applying it to rework of an
existing revision). Until the pipeline support in section 6 is built, the AI enforces the gates by stopping and waiting.

## 1. The stages and the owner's gates

| Stage | Who | What happens | Ends with |
|---|---|---|---|
| **0. Scope** | AI and owner | The scope file with every must-have answered (`docs/06-scope-intake.md`): connector voltages including hot-plug, outline growth, cost at quantity, who finishes leftover links, the house rules confirmed as one list. `pcb.py <board> gate-s`. | **Gate S: the owner approves the scope** |
| **1. Parts and library** | AI | Choose every part (exact orderable code, stock at the owner's distributors), take symbols and footprints from the parts library or draw them from the datasheet, add them to the library, schematic, ERC, net classes with their voltage clearances, the power tree with worst-case volts and amps per rail, a test per part. One independent schematic review. `pcb.py <board> gate-p`. | **Gate P: the owner approves parts and schematic** (boards without gate P: part of gate A) |
| **1b. Floorplan** | AI | The outline, each connector's edge, the block areas and the fan-out room on one picture, before the detailed placement (`pcb.py <board> floorplan`). | **Check F: one tap from the owner** |
| **2. Placement** | AI | Place every part on the real outline in functional groups (section 2), check fit and size, keep-outs, connector access, heights. Reserve the RF corridors and power channels. Decide the layer plan (section 5). No copper except what a footprint brings. | **Gate A: the owner approves parts, library and placement** |
| **3. Power** | AI | Planes and islands, the big rails as tracks or pours on the outer layers, decoupling and ground connections, everything else that shapes power copper (zone connections, unused-pad removal, keep-outs). Fab-rule DRC of the power copper, the power gate and the layer-rules check (section 4, `check_layer_rules.py`). Lock it. | **Gate B: the owner approves the power routing** |
| **4. RF and sensitive** | AI | Antenna feeds, matching networks, RF connector launches; then sensitive analog (Kelvin sense pairs, regulator feedback, crystals, sensor coils). Lock it. | (no gate) |
| **5. High-speed** | AI | Clocks, strobes and fast buses, routed together as groups (section 3). Lock it. | (no gate) |
| **6. Low-speed** | AI | Everything else, autorouted with the layer directions (section 4). | (no gate) |
| **7. Finish and check** | AI | Hand finishing of what the routers left; then, only once DRC shows 0 unconnected signal links, GND stitching and the final pour (owner, 2026-10-15: stitching "should always be after the routing is successful"); DRC repair, all gates including the power gate and the layer-rules check again (re-open gate B if any path got worse or a rail landed on a layer it may not use). `pcb.py <board> gate-r`. | **Gate R: the owner approves the final copper** (boards without gate R: the fab package goes straight to review) |
| **8. Fab package** | AI | Fab outputs from the gate R board only, renders, shopping list, parts-library sync, the independent pre-order review, stock and CPL re-checked on order day. | Owner decides about ordering |

Rules for the gates:
- **The AI stops at each gate** and hands over the gate package (section 7). It does not start the next stage before the owner
  says, in so many words, that the stage is approved. Silence, a comment about something else, or an approval of a different
  stage is not approval.
- **An approval is tied to what it saw.** The AI records it (`APPROVALS.json`, section 6) with the date, the owner's words and a
  hash of what was approved. Only an explicit approval in the chat is recorded; the AI never writes one on its own initiative.
- **After a gate, approved work is locked.** If a later stage needs to move an approved part or change approved power copper,
  the AI stops, says what and why, and asks. A change re-opens that gate.
- **Small boards may merge stages 4-6**, but never skip a gate the board holds.
- **Each gate stands on the one before it** (`engine/gates_spfr.py`, `approvals.py`). Gate P records the scope it was
  built on, the floorplan the parts, gate A the parts and floorplan (the placed board must carry the approved parts,
  values and footprints, the approved outline, and each connector on its approved edge within `FLOORPLAN_TOL` mm), gate B
  the placement, gate R gate B. Re-approving a gate supersedes the gates built on it. Order codes (MPN, LCSC) stay free
  after gate P (the "At fab time" rule, 2026-10-19); a value, footprint, net or net-class change re-opens gate P.
- **Every gate package is a numbered review sheet** (`gate<X>/REVIEW_SHEET.md` for S, P, F and R; the numbered list in
  the gate reply for A and B, section 7). Each item carries its check result and a recommended answer, and the owner
  answers OK, change or question by number. The owner's typed line approves the sheet, for example "cs_hive gate P
  approved 1a2b3c4d, items 1 to 14 OK, change 7". A change re-runs the stage before the approval is recorded.
- **New rules and approved gates** (process review 2026-11-03, the owner's default): a new rule applies at each board's
  next gate build. It re-opens an approved gate only when it is about safety or function (a short, a spark gap, a part
  that cannot work), or when the owner says so. The rule's lesson names which it is.
- **The owner's hand edits are checked, and every breach is a question** (owner, 2026-10-15: "I did break a few rules,
  lets make it a rule to always ask me these questions incase I make a mistake"). After each capture of hand routing the
  finish gates run and the hand-finish sheet opens with one keep / revert / fix question per place the copper breaks a rule
  or changes approved work: a part moved (re-opens gate A), approved power copper changed (re-opens gate B), signals on a
  plane layer, vias in pads, keep-out or isolation crossings, a pair split across layers, dangling copper. Nothing is kept
  or reverted silently; this overrides "decide small calls yourself" for hand-edit breaches only.
- **Rip up before handing over** (owner, 2026-10-16): links the routers leave open because their pad escapes are
  blocked get a rip-up of nearby autorouted copper (never gate B, hand or scripted copper) and a re-route, with the
  keep-out boxes and power zones as obstacles, before any of them goes to a person. More layers do not fix a blocked
  escape. An impedance line over its via budget (IPC check 6) gets the same: its routing copper is taken up and the
  line joined again with dear vias, gate B's copper kept, before the GND pour (`engine/zline_vias.py`).
- **GND stitching is the last copper, after routing** (owner, 2026-10-15: "can you please open the core board and remove all
  the ground stitching vias, this step should always be after the routing is successful"). Through stitching vias block
  every inner layer, so the routing stage pours GND but lays no stitching grid; the order is route, hand-finish, GND
  stitching (refused while any signal link is open), final pour, finish gates, and a finish gate checks that the stitching
  ran on the very board the gates checked. Vias that a pad or track lands on are fan-out, not stitching, and stay (the
  pour-first tidy, below, then removes the ones the pour makes redundant).
- **Ground pads join the pours; gate B lays few GND vias** (owner, 2026-10-17: "ground pads should automatically connect
  to the polygon pours, at this stage there shouldnt be this many vias, all you do is create bottle necks for routing
  later"). At gate B the GND pads of one part that sit within 2 mm of each other share one fan-out via, and the pour
  joins the rest (`fanout2` `GND_FANOUT=cluster`, set by `pcb.py` for gate B). A lone GND pad (a capacitor's), the GND
  pads of a power-stage part (one with a pad on a HighCurrent or SwitchNode net) and the board's `POWER_GND_PINS` keep
  their own via. A board can go further with `GND_FANOUT=pins` (board.py `STEP_ENV`): only its `POWER_GND_PINS` get a
  via, `(role, pad, n)` asking for n of them where one via cannot carry a return pin's current (cs_ptz: about 15 vias
  where "all" laid 174). Either way, the power gate and a DRC show a GND pad or pour piece left without a way down.
  The routed gate B pours without a stitching grid (`GND_STITCH=0`); the routing stage's `gnd_repair`
  joins pour pieces still apart, and lays the grid only once no other link is open (`GND_STITCH=auto`).
- **Pour-first GND: the ground is planned at gate B and routing never wires it** (owner, 2026-10-18: "Think hard about
  how we can capture this earlier in the power routing so that we dont end up with the messy GND tracks and vias that
  also make routing tricky"). On a board with `GND_POUR_FIRST = True` (the template's default from 2026-10-19), gate B
  gives each GND pad one rule (`engine/gnd_roles.py`, the first that applies): a via in a pad over 1 x 1 mm; a stub
  inward to the exposed pad for a fine-pitch pin beside one; its own via for a power-stage part (a power gate path's
  source or GND end, a heavy sink with few GND pads, a pad on a switch node) or a `POWER_GND_PINS` pad; its own via near
  RF; one via per decoupling cap (shared when two caps' GND pads sit close); and the pour for everything else. Gate B
  also draws the L1 / L6 GND pours (no stitching) and runs the **GND reach** check (`engine/gnd_reach.py`): the pours
  are filled on a scratch copy with every IC pin's escape strip kept clear, any GND pad without copper of its own (a
  pour pad, or a role pad the fan-out left bare) whose predicted piece has no tie to ground gets a via (beside the pad,
  else inside its piece), the check runs again on the finished gate B board (`gnd_reach.py --verify`, the gate B
  record's `gnd_reach` check), and the **ground map** (`gateB/ground_map.png`) colours every GND pad by its rule for the
  owner to approve with gate B. Routing then leaves GND out of Freerouting's planes pass and the second fan-out; its tail's
  `gnd_repair` joins the pour pieces the signals cut apart and, once no other link is open, lays the stitching grid (gate
  B drew the pours, so the tail's `gnd_pour` only refills them: cs_probe 2026-11-06, docs/02 section 56). A join's via
  stays clear of the rail islands when it can and goes through one only for a piece over it (neck-checked, listed in
  `route/gnd_island_ties.json` for `island_vias`); a piece with no via spot gets one where the routing stage's own
  signal copper is taken up and joined again (`engine/gnd_ripup.py`). After hand
  finishing, stitching and the final pour, `pcb.py <board> tidy` (`engine/gnd_tidy.py`) removes the GND tracks the pour
  bridges and the GND vias no rule keeps, each removal proven by DRC (0 unconnected, no new error) and the power gate.
  After the route end's last fill and after the tidy, a pour neck under the minimum connection width that leads to
  copper joining nothing is trimmed by a fill-only rule area (`engine/pour_necks.py`).
  Boards with an approved gate B keep their copper; the rule applies at each board's next gate B build.
- **After each approval, write down what the gate taught** (owner, 2026-10-14): a dated section in `docs/02-lessons-learned.md`,
  in the same session that records the approval, before the next stage starts.

## 2. Placement (stage 2)

- **Groups first, then the board.** Each functional block (charger with its inductor and caps, buck and its loop, radio module
  with antenna and matching, sensors, connectors) is placed as a tight group: decoupling caps at their pins, hot loops smallest.
  Then the groups are arranged on the board: power entry next to its connector, power flowing one way across the board, RF at an
  edge, noisy switchers away from radios and analog front ends.
- **Fit and size are checked here**, not after routing: outline and mounting holes from the standard or the enclosure,
  connector positions and the side their cable comes from, component heights against the enclosure or host (3D render, and a
  list of parts with no 3D model, which the render cannot show), keep-outs (antennas, mounting hardware, test access),
  courtyards, assembly limits.
- **Reserve the routes that matter.** An RF corridor from module to antenna or connector (so the power stage cannot take it),
  channels for the power trunks and the buses, room for decoupling and fan-out vias.
- **Fan out every fine-pitch IC at placement** (`board.FANOUT_AT_PLACEMENT`, engine `fanout_ic.py`; docs/02 section 34).
  Each signal pin gets its via and stub as soon as its IC is placed, before the other parts and long before the power
  stage. The vias are part of the gate A package, and the owner approves them with the placement. Gate A also
  writes the routing budget (`gateA/route_budget.png`: wire demand against layer capacity) and the fan-out record
  (`gateA/fanout.json`: the pins that found no spot). A board whose demand map runs over 1, or whose ICs lose many
  pins, grows or moves parts here, not after a failed route.

## 3. Net classes: power, RF, sensitive, high-speed, low-speed

Decided per board in the design data (one list in `design.py`; the netclasses are built from it), shown at gate A:

| Class | Typical nets | How it is routed |
|---|---|---|
| **Power** | input, battery, rails above ~0.5 A, every plane | planes/islands; wide outer-layer tracks or pours for heavy current (outer copper is usually thicker); vias in arrays; checked by the power gate |
| **Switch nodes** | buck/boost SW pins | the smallest copper that carries the current, on one layer, no signals on the layer underneath |
| **RF** | antenna feeds, matching networks, RF connector launches | shortest, one layer, no vias, controlled impedance over a solid reference, module keep-outs, ground stitching along it, reference planes voided under wide connector pads. If a layer change cannot be avoided, a designed via transition with ground vias round it |
| **Sensitive** | Kelvin sense pairs, regulator feedback dividers, crystals, sensor coils (e.g. a lightning-sensor antenna) | short and direct, routed in stage 4, often scripted; excluded from the direction metric |
| **High-speed** | every clock and strobe (SCLK, BCLK, LRCK, MCLK, PPS) whatever its length; any interface whose spec sets impedance or length rules (USB, Ethernet, SDIO, QSPI, memory, differential pairs); any other net longer than about 1/6 of its edge's rise distance (rise time x ~15 cm/ns / 6: about 2.5 cm for a 1 ns edge, and CMOS edges are 1-3 ns at any toggle rate) | routed as groups (a bus together, same layer, same length class), on a layer next to a solid ground plane, no reference-plane splits underneath, a ground via within about 1 mm of every layer change, length matching where the interface asks for it |
| **Low-speed** | I2C, slow UART, GPIO, enables, resets, interrupts, LEDs | autorouted with the layer directions; widened where they carry current |

On a Pi HAT, the 6.4 MHz SPI line driving the LED chain is high-speed (a fast-edged clock-like stream), and the 100 kHz I2C
bus is not.

## 4. Layer directions (stages 5 and 6)

**Adjacent signal layers are orthogonal: one routes left to right (horizontal), the next top to bottom (vertical).** Planes have
no direction. High-speed signals go on a signal layer next to a solid ground plane.

- **Why it matters depends on the stack-up.** Where two signal layers sit next to each other with no plane between them,
  parallel traces couple broadside (crosstalk) and crossing at right angles keeps that small. Mother_hat's L3 and L4 are only
  0.11 mm apart, so there it is a crosstalk rule. Where planes separate the signal layers (a normal 4-layer board), it is about
  keeping routing channels open and routes predictable: across on one layer, via, along on the other.
- **Standard stack-ups:**

| Stack-up | Horizontal (left-right) | Vertical (top-bottom) | Notes |
|---|---|---|---|
| 2 layers | top: most of the routing | bottom: short orthogonal jumpers only | keep the bottom ground pour unbroken under fast and RF nets; a long vertical bottom route chops the return path |
| 4 layers (sig / GND / PWR / sig) | L1 | L4 | high-speed on L1 over the L2 ground |
| **6 layers, default for new boards** (sig+parts / GND / sig / sig / PWR / sig+parts) | L3 | L4 | L1 and L6 carry parts, fan-out, overflow power and short runs in any direction. L1 references the solid L2 ground and L6 the L5 power islands; L3 and L4 are striplines between L2 and L5. RF goes on L1 over L2; high-speed on L1, or on L3 where the L5 island under it is unbroken. See "Default 6-layer stack" below |
| 6 layers, mother_hat rev A, previous default (sig / GND / sig+PWR / sig+PWR / PWR / GND+heat pad) | L3 | L4 | L1 carries components, fan-out, power and RF in any direction (short runs). Power trunks on L3 and L4. L6 is a ground plane with a heat pad and no parts. Kept as the example of the old stack only |

- **Power trunks never go on the inner signal layers** of the default 6-layer stack: power that L5 cannot carry runs on L1 or
  L6, which have no direction. On other stacks, a trunk on a directional layer follows that layer's direction or is listed as an
  exception in the gate B package. The old-stack example: mother_hat rev A's SYS and +5V trunks run horizontally on L4, its
  vertical layer. That is how rev A was built, not guidance for a new board. The layer plan is fixed at gate A.
- **No tracks on plane layers** (L5 on the default stack; L2 takes GND copper only) unless approved at gate B and listed in the allow-list that
  `check_layer_rules.py --allow` reads. Old-stack example: mother_hat rev A's L6 ground plane carries 21 locked tracks (18
  bench test-pad stubs and 3 /SW2 tracks), listed with their reasons in `legacy/mother_hat_revA/gateB_allow_revA.txt`. On the default
  stack L6 is a signal layer, so tracks there are normal.
- **The direction metric (a gate in stage 7):** on each H/V layer, wrong-way copper (a segment within 22.5 degrees of the
  other axis) is at most **15 %** of the layer's free routed length. 45-degree segments are neutral. Excluded: segments shorter
  than 1 mm, fan-out escapes within ~1.5 mm of a pad, RF, sensitive nets and differential pairs. Locked copper from earlier stages
  is reported but not counted. Calibrated on mother_hat run 28: Freerouting's own alternating directions already give L3 60 %
  horizontal and L4 60 % vertical, with about 3 % wrong-way and 37 % at 45 degrees, so the board passes; a deliberately wrong-way
  layer must fail it (break test).
- **The overlap check:** parallel runs of different nets on adjacent signal layers within ~0.3 mm of each other, longer than a
  set length. That is the crosstalk the direction rule stands in for, measured directly.

### Default 6-layer stack (new boards)

The owner's rule (2026-10-09) for every new 6-layer board and every new revision. It is not retroactive: mother_hat rev A was
ordered with the old stack and stays the documented example of it.

| Layer | Use | Direction | Reference plane | Parts |
|---|---|---|---|---|
| L1 (F.Cu) | signal, fan-out, RF, overflow power | any (short runs) | L2 GND | yes |
| L2 (In1.Cu) | solid GND, nothing else | plane | - | - |
| L3 (In2.Cu) | signal, high-speed allowed | horizontal | L2 GND (and L5) | - |
| L4 (In3.Cu) | signal, low-speed | vertical | L5 power (and L2) | - |
| L5 (In4.Cu) | all power planes, one island per rail | plane | - | - |
| L6 (B.Cu) | signal, fan-out, overflow power | any (short runs) | L5 power | yes |

- **Power goes on L5.** Each rail gets its own island. Power that cannot be routed in L5 goes on L1 or L6 only, never on L3 or
  L4. Ground copper is not a power rail for this rule: GND stitching and small GND pours on L3/L4 are allowed, unless they close
  the orthogonal routing channels. The reviewer judges that at gate B; the check lists them as notes.
- **L3 and L4 are orthogonal**, L3 horizontal and L4 vertical (section 4). L1 and L6 carry parts, fan-out and short runs in any
  direction.
- **References.** L1 references the solid L2 ground 0.0994 mm below it, and L6 the L5 power plane 0.0994 mm above it.
  L3 and L4 are striplines between L2 and L5: L3 is 0.55 mm from L2 and about 0.67 mm from L5, L4 the mirror image. So close
  to half of an L3 trace's return current flows on L5, and more than half of an L4 trace's. Rules that follow:
  - RF and the fastest nets go on L1 over the solid L2 ground (first choice).
  - High-speed may also go on L3, but only where the L5 island under it is unbroken.
  - Nothing fast on L3, L4 or L6 crosses a split between L5 islands: that split is a break in their return path.
  - Put decoupling near every island, so the return current on L5 has a short path to ground.
- **Impedance per layer from the fab's stack-up.** JLC's 6-layer stack (JLC06161H-3313, `legacy/mother_hat_revA/scripts/stackup.py`) has
  35 um outer copper and 15.2 um inner copper. L1 and L6 sit 0.0994 mm from their planes. L3 sits 0.55 mm below L2 and only
  0.11 mm above L4, so L3 and L4 are a tightly coupled pair between two planes (the striplines above). Size every
  controlled-impedance line for its own layer with the fab's calculator. Heavy overflow currents suit L1 and L6: the outer copper is more than twice as thick.
- **Double-sided assembly is allowed** (L6 carries parts). It needs two reflow passes. Put the heavy, tall and BGA parts, and
  parts that may be reflowed only once (an MSL-4 module, for example), on the second pass, normally the top. The bottom side is
  part of the gate A package: its placement render, its BOM and pick-and-place rows, and part heights against whatever sits
  underneath (on a Pi HAT, the Pi and the stacking gap). It costs more at the assembler; check the quote.
- **The gate B check it implies:** no supply-rail copper (tracks, arcs, zones, graphic shapes) on L3 or L4; only GND copper on
  L2; nothing but zones on L5 except the approved allow-list. `legacy/mother_hat_revA/scripts/check_layer_rules.py <board> --stack new
  [--allow gateB_allow.txt]` fails on any of them and names the layer, net, kind, length or area and location of each. Supply
  rails come from the power net classes (KiCad 6 lists, KiCad 7-10 assignments and patterns) and a documented name pattern
  (`--power-nets-file` or `--power-regex` replace it). A name the pattern gets wrong (a net called VOUT that is an op-amp
  output) is declared with a `signal <net>  # reason` line in the allow-list; no allow-list line can approve a real rail on
  L3/L4. Run it at gate B and again in stage 7. Break test: mother_hat rev A fails it (SYS and +5V trunks on L4, +3V3_H on L3
  and L4, 87 items in all); with `--stack old --allow legacy/mother_hat_revA/gateB_allow_revA.txt` (its 21 L6 tracks, each with a reason) it
  passes.

## 5. Layer plan (decided at gate A)

For each copper layer: signal (H or V) or plane, its reference plane, which classes may use it, and the power trunks expected on
it. On a 6-layer board, start from the default stack in section 4. The gate A package shows it so the owner approves the plan
together with the placement.

## 6. How the scripted pipeline implements it

Part of this exists: power copper, the battery path and fixed routes are scripted before the autorouter, and the RF line is
rebuilt on L1 afterwards. The plan to make the whole workflow explicit:

1. **Stage flag on saved boards.** `full_run.ps1 -Stage place | power | route`. `place` runs gen_sch, library sync and gen_pcb
   (placement only), writes the gate A package and saves the board. `power` starts from the saved gate-A board (never re-runs
   gen_pcb), lays the power copper, runs the fab-rule DRC and the power gate, writes the gate B package and saves the board.
   `route` starts from the saved gate-B board and does stages 4-7.
2. **Move power work into the power stage.** Today some of it happens after routing (finish.py's corridor pours, solid zone
   connections, unused-pad removal and antenna keep-outs; route.py's ground fan-out of decoupling caps; the JLC rules and power gate
   in after_route). All of that runs in `power`, so gate B shows the real power copper.
3. **`APPROVALS.json`** in the board folder: one record per gate `{stage, date, approved_by, words, hash, artifacts}`. A stage
   refuses to start unless the previous gate's record exists and its hash still matches:
   - gate A hash: each footprint's reference, footprint ID and pad geometry, value/MPN, position, rotation and side; the outline,
     keep-outs, net groups and stack-up;
   - gate B hash: the power copper in normalised form (net, layer, width, endpoints rounded to 0.01 mm, sorted; zones by outline,
     net, priority and connection settings), because the router round trip moves coordinates by about 1 um.
4. **Stage ownership in a separate file** (`stages.json`: item -> stage), not KiCad groups (the KiCad 6 copy for Altium could not
   read group syntax). After the router's result is imported, the approved copper is re-applied (as `preroute.restore` already
   does, because the router occasionally ignores locks) and then verified against the gate B hash.
5. **One list of net groups in `design.py`** (power, switch nodes, RF, sensitive, each high-speed group); gen_pcb builds the
   netclasses from it (it keeps a second list today). Each high-speed group gets its own netclass.
6. **Routing the classes in order.** Power, RF and sensitive nets stay scripted (deterministic, reviewed geometry). High-speed:
   scripted where short, otherwise one Freerouting pass per group with the other groups' netclasses ignored (Freerouting's
   `ignoreNetClasses` setting, the `-inc` option), each pass locked before the next. Low-speed: the normal Freerouting pass.
   Track the router's unrouted and violation counts per pass; stronger direction costs may raise them.
7. **Layer directions in the router.** Freerouting 2.4.1 reads them from the DSN:
   `(structure (autoroute_settings (layer_rule <layer> (active on) (preferred_direction horizontal|vertical)
   (preferred_direction_trace_costs x) (against_preferred_direction_trace_costs y))))`. route.py's `patch_dsn` already edits the
   DSN: inject this per signal layer (L1 and L6 with equal costs, so they have no direction), then confirm on a test board
   that the board-specific defaults do not override it.
8. **Gates in stage 7:** the direction metric and the overlap check (section 4), a check that no high-speed trace crosses a split in
   its reference planes (L3 and L4 tested against both L2 and L5, L6 against L5), a check that every high-speed layer change
   has a ground via within about 1 mm, and the layer-rules check (`check_layer_rules.py`: no supply rails on L3/L4, only GND on L2, no unapproved tracks on plane layers; this one is built,
   with tests in `test_check_layer_rules.py`). Each is break-tested on a board built to fail it.
9. **Move the scripts to the default stack.** The reference scripts are mother_hat rev A on the old stack (L6 a GND plane,
   power trunks on L3/L4). Before the next 6-layer board: route.py takes B.Cu into the routable layers with no preferred
   direction and its antenna keep-outs cover B.Cu too; gen_pcb.py gets the new layer names, the new fab table, and no B.Cu GND
   plane; power_copper.py lays overflow trunks on F/B only (its L3/L4 entries go); and the board passes
   `check_layer_rules.py --stack new`. `legacy/mother_hat_revA/README.md` lists the same changes.
10. **Gate packages generated by the scripts** (section 7), so a gate is one command and one folder to look at.

None of this changes a finished board: it applies from the next board or the next mother_hat revision, and for a 6-layer board
step 9 comes first.

## 7. What the owner gets at each gate

**Gate S (scope; `gateS/`):** the frozen scope file and its review sheet: each must-have with its answer, the market
review, the open questions. The owner checks the house rules list and the connector voltages above all.

**Gate P (parts and schematic; `gateP/`):**
- the review sheet: each IC, connector and module with its package, MPN and LCSC number, JLC, consigned or hand-fit, why
  it was chosen and its bring-up test (`board.py` `PART_NOTES`, `PART_TESTS`); each rail with its source, worst-case volts
  and amps and protection (`RAILS`); each boot or strap pin (`STRAPS`); each net class with its clearance; the live stock
  gate;
- the schematic PDF, the BOM and the stock check;
- the independent schematic review (`SCHEMATIC_REVIEW.md`, from one reviewer given only the PDF, the BOM and the
  datasheets; it names the parts hash it read; `approve-p` refuses without it).

**Check F (floorplan; `gateF/`):** the outline, each connector's side and edge, holes and keep-outs, courtyard use per
side and the routing budget (wire demand and fan-out room per IC), on renders and one sheet. One tap card; the tap's label
is recorded as the owner's words.

**Gate A (parts, library, placement):**
- BOM with exact order codes, stock and price at the owner's distributors, and each footprint's library status (tested on a
  board / verified against the datasheet / new), plus the parts with no 3D model;
- schematic PDF with the ERC, netlist check and spec check results;
- placement renders top, bottom and 3D (with the bottom-side parts, their heights and the two-pass reflow plan when L6 carries
  parts), a map coloured by functional group, and a **ratsnest render** (how a layout engineer
  judges placement);
- a placement DRC (courtyards, holes, board edge, fab limits) and the fit report: outline, mounting holes, connector positions
  and cable sides, tallest parts against the enclosure or host, keep-outs;
- the reserved RF corridors and power channels, the net classes (section 3) and the layer plan (section 5);
- the numbered list in the reply: each connector mouth; pin 1 and polarity of every polarised part; tall parts against the
  enclosure; the RF corridor; test pads and hand-fit parts reachable with an iron; silk labels;
- a KiCad review copy (KiCad only from 2026-10-09: no Altium copy);
- open questions with recommended answers, and on a resubmission, what changed since the last one.

**Gate B (power):**
- per-layer renders of the power copper and a colour map of the planes and islands;
- a DRC of the power copper against the fab's rules;
- the power gate table: every high-current path's resistance, drop, loss and worst via current against its limit;
- the ground side: ground vias of caps and ICs, return paths of the high-current loops, hot-loop areas of the switchers;
- on a pour-first board, the ground map: every GND pad coloured by how it joins ground (via in the pad, stub to the
  exposed pad, own via, decoupling via, pour only, via added by the reach check) over the predicted L1 / L6 pour;
- each decoupling cap's distance and via path to its pin;
- a per-layer map of the routing room left, and the power trunks that break a layer's direction (exceptions to approve);
- the layer-rules check (`check_layer_rules.py`) and its allow-list: each approved track on a plane layer, with the reason;
- the trial route (`pcb.py <board> trial`): the frozen gate B copy routed on a scratch copy, with its open-link count and
  a map of where the opens are (`gateB/trial_route.json`, `gateB/trial/route_budget.png`); on a board with gate R,
  `approve-b` refuses without it (`GATE_B_TRIAL`);
- the voltage-spacing check (`voltage_spacing`, a gate B record check, docs/02 section 44): board.py NET_VOLTAGE
  gives each net's worst-case volts, gate B installs IPC-2221B gaps (masked copper B4, exposed pads A6, inner B1) as
  rules in the board's `.kicad_dru`, and `gateB/voltage_spacing.json` lists any gap still short;
- the numbered list in the reply: each rail's path with its drop and busiest via; the ground map; each island; the tidy
  scan's list;
- a KiCad review copy;
- what is locked from here on, and a note that the power gate runs again after routing.

**Gate R (final copper; `gateR/`):** the finished board every finish gate passed on, frozen with its rules: the layer
PDF, top and bottom renders, a KiCad review zip, and the review sheet (each copper layer, the owner's hand edits to keep,
revert or fix, each finish gate, the copper style, the parts the owner supplies or fits). The fab stage builds only from
the board gate R approved.

**After gate R:** the fab package (all gates with hashes, fab outputs, renders, review findings and open items). Ordering
stays the owner's decision.
