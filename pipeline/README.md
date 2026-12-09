# pipeline: several boards from scope to a JLCPCB-ready fab package

One board-neutral engine (`engine/`), one entry point (`pcb.py`), one folder per board. The process around it (threads,
gate windows, effort levels, market review) is `docs/09-multi-board-process.md`; the stages and gates are `docs/01`,
`docs/06` and `docs/08`; the IPC checks each gate runs are `docs/11`; the density profiles (house, compact) are `docs/12`. KiCad only. Generated files are never edited by hand. Only the owner orders.

Passing every stage and gate here is not a sign-off by an engineer or an electrician, and it makes no board legal to sell
or safe to connect to mains, lithium cells or high voltage: read `../DISCLAIMER.md` first.

## Set up a machine

```
python pipeline/setup_check.py [--for test|gates|route|fab]
```

says which tools it found (KiCad 10 and its python, the Fabrication Toolkit plugin, `easyeda2kicad`, Poppler, Java and the
Freerouting jar, the 3D models), what is missing for the stage you want to reach, and the environment variables to set. It
changes nothing. Tool paths always come from the environment (`engine/toolpaths.py`), never from the repo.

## Start a board

```
python pipeline/new_board.py <repo>/hardware/<board> --outline "W x H"
```

writes the board folder: `board.py` (settings), `scripts/design.py`, `scripts/placement.py`, `scripts/symbols_<name>.py`,
`scripts/power_paths.py` (skeletons), its own `fp-lib-table` and `sym-lib-table`, `README.md`, `.gitignore`, and
`SCOPE_<name>.md` copied from the template in `docs/06-scope-intake.md` as it stands when you run it (`--scope-template`
takes another copy). It never overwrites a folder that has a `board.py`, a KiCad design or any file it would write.
`examples/demo5v/` is a finished small board.

### A board begun elsewhere

A board someone has already started in KiCad (6 or later) comes in through an import, after its scope and before gate
P. The order is fixed:

1. **Scope first, as for any board.** `python pipeline/new_board.py <repo>/hardware/<board> --begun-elsewhere` in a
   new, empty folder (it refuses a folder that holds a design), then the scope with the owner and gate S. Their files
   are not needed yet.
2. **A copy, never the original.** Ask the owner to upload a copy of the project folder (or a `.zip` of it) and to
   keep their own saved copy, in case this process breaks their work. The import never writes to the path it is
   given: it copies the files into `import/source/`, works from a scratch copy of that, and hashes the given folder
   before and after (a change stops the run).
3. **Review.** `python pipeline/pcb.py <board> import <the copy>` writes `import/IMPORT_REVIEW.md`: which KiCad saved
   it, the circuit (parts, nets, order codes), ERC and DRC under their own settings, DRC under the house rules (what
   their settings let through), schematic against board, how much is placed and routed, their rules and net classes
   beside the house values. It writes no source file.
4. **The owner picks how much to carry.** The review recommends a level and says what each gate will stop on; ask the
   owner with a tap card. Then `python pipeline/pcb.py <board> import-apply <level>`:

| Level | Comes across | Where new work starts |
| --- | --- | --- |
| `redraw` | nothing: their schematic PDF stays as the reference | gate P, the circuit drawn again (a schematic that is wrong) |
| `circuit` | every part with its own reference, value, footprint, order codes and pin nets; their symbols; net classes | the floorplan and gate A: the placement is new |
| `placement` | the circuit, their outline, silk and rule areas, and every part they placed, where they put it | gate B: the copper is new |
| `copper` | the placement, and their tracks, arcs, vias and zones | gate B adds what is missing and checks all of it |

5. **Every gate still runs and is approved in the owner's words**, imported work included. A gate that only reviews
   their work shows it beside the pipeline's: gate P's sheet lists whether the regenerated circuit is still theirs pin
   for pin, gate A's log how many pads sit where their board had them, gate B's `import_copper.json` what copper was
   laid and what stayed behind.

What to expect:

- The schematic is drawn again by the pipeline, a page per sheet of theirs. Their drawing is not kept;
  `import/their_schematic.pdf` is, for the independent review at gate P.
- Symbols of theirs that are not KiCad's own become box symbols with the pins as they drew them, and footprints that
  are not KiCad's own are saved as they sit on their board (`<name>_imported.pretty`). Gate P checks each against
  the datasheet of the exact part: an import carries their mistakes as faithfully as their work.
- The house rules run in full. Their project may have switched checks off (courtyards, silk) or used smaller limits;
  the review lists these, and the gates stop on them. Moving a part at gate A leaves the copper on its nets behind at
  gate B. Their silk text under 1.0 mm is raised to JLC's minimum on the way in (`IMPORT_SILK = "theirs"` in
  `board.py` keeps their sizes, and the silk gate then lists them).
- Gate B checks their copper as it checks its own (necks in a pour, track style, the power gate) and stops on what it
  finds. Their copper is locked, so the tools do not rework it: the owner chooses between an exception in their own
  words, a fix in their KiCad copy and a fresh import, or `import-apply placement` and new copper. In the test on this
  playbook's example board, half routed, gate B closed every link with 0 DRC errors and stopped on 59 copper warnings.
- Parts with no LCSC number fail the stock gate until they have one (`passives.py` picks plain resistors and
  capacitors).
- `import/source/` holds the owner's files. Commit it only in a repository they agreed to; gate B reads their copper
  from it.

Not imported: KiCad 5 and EAGLE projects (open a copy in KiCad, save, upload that), their custom DRC rules, text
variables and simulation models. The import does not judge the design: it does not replace a qualified engineer's
review (`DISCLAIMER.md`).

## Stages

```
python pipeline/pcb.py <board dir> <stage>
```

| Stage | Does | Writes (all inside the board folder) | Stops for |
|---|---|---|---|
| `next` | reads the gate records and prints the one next action: a command to run, or STOP with the line the owner types, and the `docs/02` sections to read first. Start every session with it | | |
| `scope-check` | every must-have answered (no `___`, `<...>`, `yes / no` left), market review table filled | `logs/` | the owner's scope answers |
| `gate-s` | (boards whose `board.py` `GATES` holds S: every board begun from 2026-11-03) scope-check, the frozen scope and its numbered review sheet (`engine/gates_spfr.py`) | `gateS/` | **gate S**: the owner approves |
| `approve-s <hash> "<words>"` | records gate S (full hash, words verbatim, the frozen copy committed) | `APPROVALS.json`, `docs/DECISIONS.md` row | |
| `gate-p` | after gate S: symbols, footprints, schematic (`board.py` `SCH_STYLE`: `pages`, a page per group with the parts wired at their pins, `gen_sch_pages.py`; or `sheet`, one sheet of label stubs, `gen_sch.py`), ERC, netlist and net-class checks, passives, BOM, the live stock gate, schematic PDF; frozen parts (refs, values, footprints, nets with classes, net-class rules; order codes free) and review sheet (each part, each rail from `RAILS`, `STRAPS`, each net class, the stock gate) | `gateP/` | one independent schematic review (`gateP/SCHEMATIC_REVIEW.md`, naming the parts hash), then **gate P** |
| `approve-p <hash> "<words>"` | records gate P; refused without the schematic review or on a stale gate S | `APPROVALS.json` | |
| `trace` | at any time after the schematic is drawn (`gate-p` runs it): the trace sheets, one page for a browser. The schematic with one group of nets lit at a time (each rail in the order power flows, ground, USB, I2C, SPI, UART, the programming header, reset and boot pins, the other signals page by page, the pins left open), what each group reaches, and what looks odd; then each micro, radio and power IC beside its datasheet's typical application, a row a pin (`scripts/typical.py`). Freezes nothing and changes no gate (`engine/trace_sheets.py`, `typical_app.py`) | `trace/` | the owner clicks through the items, ticks each one, and answers them by number on the gate P sheet |
| `floorplan [--rerun]` | after gate P: the placement as it stands, the routing budget, renders; frozen outline, connector sides and edges, holes and keep-outs | `gateF/` | **check F**: one tap |
| `approve-f <hash> "<words>"` | records the floorplan check (the tap's label as the words) | `APPROVALS.json` | |
| `gate-a` | symbols, footprints, KiCad project (first run), schematic, ERC, netlist and net-class checks, passives (JLC numbers), placement, placement DRC, the board's own checks, renders, group map, BOM, schematic PDF, CPL check, placement diff, frozen copy + hash; with `FANOUT_AT_PLACEMENT`, every fine-pitch IC's via rows (small parts nudged out of them first, `FANOUT_NUDGE`) and an escape check that fails any pin with no way out on the top layer; the router visual check (`gateA/routability/`); with `GATE_A_LINK_TRIAL`, the link trial below; with gates P and F, the parts must be the approved ones and the outline and connector edges the approved floorplan | `<name>.kicad_*`, `gateA/` | **gate A**: the owner approves |
| `approve <hash>... "<words>"` | records the owner's words verbatim with the canonical hash (one hash per board of `GATE_A_SET`); with gates S, P, F, each must be approved and current and the gate A copy must carry their parts and floorplan | `APPROVALS.json`, `docs/DECISIONS.md` row | |
| `link-trial` | (planes recipe) gate B's first copper on a scratch copy of the live placement: the power stage, the scripted nets, the via arrays and trunks, the GND pads' vias, then the short local links with their via phase; every short pair it leaves is walled in by the placement, to fix before the gate A approval while a part can still move (a report, not a gate; about 15 min on cs_probe) | `gateA/link_trial/` | |
| `gate-b` | power copper from the approved gate A copy (`GATE_B_RECIPE`: `planes` for 6+ layer island stacks, `routed` for 2/4 layers), on pour-first boards the GND pad roles, the L1 / L6 GND pours, the GND reach check (again on the finished board, a gate B record check) and the ground map (`gateB/ground_map.png`), with `LOCAL_LINKS` every short signal pair laid at its parts before the power copper walls it in (a neck-checked signal via where no one layer holds it; `local_links.py`), with `PIN_ESCAPE` a new via at once for each fine-pitch pin whose fan-out via a pre-link or trunk took (`pin_escape.py --gate-b`, step `pin_escape_b`), with `NET_VOLTAGE` the voltage-spacing check (IPC-2221B gaps written into the `.kicad_dru`, docs/02 section 44), every gate B check, the copper style check, the router visual check (`gateB/routability/`), renders, report (it lists any via array of `POWER_LINK_ARRAYS` with fewer of its vias on the board than `board.py` asks, `power_arrays.py`, and the gate B record then refuses the board), frozen copy + hash; refuses after gate B is approved (`REOPEN_GATE_B=1`); `GATE_B_FROM=<step>` (planes recipe) resumes a stopped run from that step on the board as it stands | `gateB/` | **gate B**: the owner approves |
| `trial` | after `gate-b`, before the review: the frozen gate B copy routed on a scratch copy of the board folder (`GATE_B_PENDING`); open links, DRC errors and a map of the opens | `gateB/trial_route.json`, `gateB/trial/` | goes in the gate B package |
| `approve-b <hash> "<words>"` | records gate B; refused before gate A is approved, and on a board with gate R (`GATE_B_TRIAL`) without a trial route of that copy | `APPROVALS.json` | |
| `route` | from the approved gate B copy: the owner's captured hand routes, scripted sense lines, a via for each fine-pitch pin still to route that has none (`pin_escape.py`, `PIN_ESCAPE`), Freerouting (it, the escapes before it and the tail after it keep out of `placement.ROUTE_KEEPOUTS`), the A* finish (a coarse corridor for long pairs; a piece of routing copper with no pad that an open pair ends on taken out and the pads joined straight, `FINISH_FLOATING`; routing copper ripped up and relaid round an end still walled in, `FINISH_RIPUP`), dangling rounds (never opening a joined net: an item whose deletion alone would split its net stays, or a track is cut back to the copper that joins it), impedance lines over their via budget joined again with dearer vias (`zline_vias.py`), on pour-first boards the GND joins and stitching (`gnd_repair.py`; for a piece no join reaches, `gnd_ripup.py` moves routing copper for its via: off a spot in its fill, out of the room the fill gets back, or off a short track from its pad) and the pour-neck trim (`pour_necks.py`), copper tidy, relief vias beside any via the routing left over its current (`power_vias.py`: GND's paths solved as the power gate solves them, a via of the net put in the same piece of pour beside each hot one, solved again; `POWER_VIAS_NETS` for other nets), 3D bodies, CPL fields, end checks. `ROUTE_FROM=<step>` re-runs the tail from that step on the routed board, then the end checks | `route/` | |
| `capture` | the owner's hand-finished tracks (saved in KiCad) into `hand_routes.json`, replayed by the next `route` | | |
| `tidy` | after hand finishing, stitching and the final pour (any board; the standing finish step of pour-first GND): GND tracks the pour bridges and GND vias no pad rule keeps are removed, each removal proven by a full DRC (0 unconnected, no new error) and the power gate, else put back; then stubs, doubled tracks and needless bends of the routed copper (`track_tidy.py --keep` the gate B board, docs/02 section 73) | `route/gnd_tidy.json` | |
| `finish` | every gate again on the routed board: DRC (0 errors, 0 unconnected, schematic parity), ERC, power gate, layer rules, via-in-pad, small-chip thermal balance, paste, impedance lines (docs/11), keep-outs, approved copper kept, copper style, track tidy (no stub, overshoot or doubled track in the routed copper); `HAND_FINISH.md` lists leftovers; the record names the SHA-256 of each design file the gates ran on (board, schematic, project, rules), the playbook commit and the KiCad, Freerouting and Java versions (`engine/tool_versions.py`) | `route/gates.json` | all gates pass |
| `gate-r` | after `finish` passes on this exact board and gate B is approved: frozen final board with its rules, layer PDF, renders, KiCad review zip, review sheet | `gateR/` | **gate R**: the owner approves |
| `approve-r <hash> "<words>"` | records gate R; `fab` then builds only from that board | `APPROVALS.json` | |
| `part-numbers` | after an order-code change in `design.py` that keeps the footprint and pins (the owner's card 2026-10-19 "At fab time": no gate re-opens): schematic, ERC, netlist and net-class checks, the board's Value / MPN / LCSC fields (`engine/part_numbers.py`, refused if anything else or any copper changes), JLC rotation fields and the CPL check (it stops on a new code with no `jlc_cpl` TABLE row: `jlc_cpl.py fit <board> --only <LCSC> --write`, then run it again), the gate A BOM and the live stock gate; run it after every `route` (which starts from the approved copy) and before `finish`; a `gate-a --rerun` after it still keeps the approved copy (docs/02 section 80) | `gateA/BOM_<name>.csv`, `gateA/STOCK_CHECK.csv`, `gateA/jlc_cpl_check.csv` | fields only |
| `fab` | final DRC, JLC Gerbers + drill zip, BOM and CPL (Fabrication Toolkit CLI, automatic translations on), the BOM merged to one line per LCSC part number (`engine/jlc_bom.py`: JLC leaves a part split over several lines unselected, docs/02 section 59), CPL check against the EasyEDA pads, 3D-body check, STEP, PDFs, renders, interactive BOM, the owner's shopping list (`SHOPPING_LIST.md` plus DigiKey, Mouser and LCSC BOM-upload CSVs: consigned, hand-fit and unsourced parts), `fab/gates.json` (the finish record plus the SHA-256 of the Gerber zip made here; the package is not ready to order if the board changed after the finish gates, docs/02 section 69), fab README, `fab_files.sha256`; with `engine/arrival.py` the order check (`fab/arrival/`: a part fitted in the design but in neither the fab BOM nor the owner's fit list stops the package) | `fab/` | the owner orders |
| `arrival` [`--no-render`], `arrival score <readings.txt>` | when the boards come back (`docs/10`): the arrival pack from the board, `inspect.json` (optional; board.py `FAB_HAND_FIT` counts as the owner's fit list) and the fab BOM, then the owner's meter readings scored against it; each scored sheet is kept dated in `arrival/scores/` and becomes a test in `HW_TESTS.json` | `arrival/` | the owner inspects and measures before fitting or powering anything |
| `test-report`, `test-report add ...`, `test-report state <state>` | the board's hardware test report (below): every hardware test run on it, its date, result and record. No KiCad needed | `HW_TESTS.json`, `<repo>/Hardware Test Reports/<name>_rev<X>.md` | |
| `status` | the gates the board holds, approvals, frozen hashes, finish gates, fab package | | |
| `test [name...]` | every engine `test_*.py` and the board's own `scripts/test_*.py` under KiCad's python with the board's environment; pass counts per file | `logs/test.log` | |
| `run [--kicad] <script> [args]` | one engine or board script with the board's environment (paths are from your folder) | | |

Each stage logs to `logs/<stage>.log` and prints only what matters. Gate A and B approvals use `canon.py`'s hash (UUIDs
stripped, footprints by Role, plus the `.kicad_pro` and `.kicad_dru`), so a gate A rerun reproduces it and a real change is
caught. A gate B rerun does not always reproduce it: `power_join` takes its open pairs from kicad-cli's DRC, and KiCad 10.0.7
reports different unconnected end points on the same file from run to run (three DRCs of one cs_core board gave three
different lists of 65 pairs). The frozen `gateB/` copy is the record; `route` starts from it, never from a rerun.

### Hardware Test Reports

Every repository that holds boards keeps a folder `Hardware Test Reports` at its root (the owner's standing rule,
2026-12-03): one report per board revision, `<name>_rev<X>.md`, and an index, `README.md`. A report lists every hardware
test run on that revision (arrival inspection, power-off resistance, first power, the bring-up test code, functional and
field tests, rework checks), each with its date, the unit it ran on (`board 1`), its result (PASS, FAIL, CHECK, INFO) and
the file that holds the details, then the faults still without a fix, what is still to test, and the procedures and test
code ready to run. A board not built yet gets a report that says so.

The source is the board's record, `HW_TESTS.json` in the board folder; the report is generated from it and never edited
(`engine/hw_tests.py`). Nothing has to be remembered for the report to exist: `new_board.py`, `fab` and `arrival` write
it, and `arrival score` records each scored sheet. Record everything else as it happens:

```
python pipeline/pcb.py <board dir> test-report add --test "First power, 12 V in" --result PASS --unit "board 1" \
    --kind power --summary "idle 1.8 mA, +5V 5.12 V" --record BRINGUP_<name>_revA.md
python pipeline/pcb.py <board dir> test-report add --test "Bring-up self-test" --unit "board 1" --kind code --log selftest.txt
python pipeline/pcb.py <board dir> test-report add ... --result FAIL ... --resolution "U12 reflowed, 2026-11-14"
python pipeline/pcb.py <board dir> test-report state ordered --date 2026-11-20 --note "5 PCBs, 2 assembled"
python pipeline/engine/hw_tests.py repo <repo dir> --branches     # every board's report and the index
```

- `--log` counts a test program's PASS, FAIL and WARN lines (the bring-up test code prints one per part and net) and
  copies the output into the board's `test_logs/` when it is not in the board folder already. A FAIL sets the result.
- A FAIL stays under "Faults without a recorded fix" until its record has a `resolution`.
- `state` records the owner's steps the pipeline cannot see: `ordered`, `built`, `verified`, `superseded`. Without one,
  the report reads the board's own records: `designed` once `fab/README.md` exists, else `in design` with the gates
  approved so far.
- A board that predates the pipeline (no `board.py`) gets a `HW_TESTS.json` by hand with its name and revisions.
- `repo --branches` also reads board folders that are only on other fetched branches, from git, and says so in their
  report; a folder here that holds only the test record leans on the branch that holds its design. `repo --check` exits
  1 when a report or the index is out of date. The per-board runs leave the index alone, so two board branches never
  clash on it: run `repo` on the main branch after a merge.
- A report is rewritten only when something other than its date changed.

### Trace sheets and the datasheet comparison

`trace/TRACE_SHEETS.html` opens from the file system in any browser, with no network. Click an item on the left, or
any wire, and follow what lights up; the list under the drawing names every pin the group reaches. "Find lit" frames
the lit wires, the page buttons with a dot hold part of the item, Ctrl+P prints the item on screen (one sheet a page,
framed on the lit wires) and "Print every item" prints them all. Ticks and notes stay in the browser; "Copy my result
as text" gives a few lines to paste back.

- Groups come from net names, from the pin names of USB and debug connectors, and on through a series resistor.
  `board.py` `TRACE_GROUPS = {"spi": ["FLASH_IO2"], "Current loop": ["ISENSE", "ISET"]}` adds nets to a built-in group
  (`usb i2c spi uart prog reset`) or makes a group; `TRACE_SOURCES = ["VBUS"]` names the rail power enters on when the
  guess is wrong; `TRACE_NOTES = {"U10.5": "why"}` puts the designer's words beside a "look at" line (the line stays).
- `scripts/typical.py` holds `TYPICAL = {"U2": dict(doc=..., url=..., pdf=..., pdf_url=..., figures=[dict(name=...,
  page=1, crop=(x0, y0, x1, y1))], pins={"IN": dict(says="...", want=["rail", "cap>=22u"], why="...")}, ...)}` for
  every micro, radio and power IC, and `TYPICAL_SKIP = {"U4": "why"}` for one that needs none. `says` is what the
  datasheet shows on the pin, typed from the datasheet with its page; `want` is a list of checks against the netlist
  (the full list is at the top of `engine/typical_app.py`); `why` is the reason for a difference. A major IC with no
  entry, a pin with no row and a failed check with no reason are all "LOOK AT" on the page and on the gate P sheet.
- The datasheet PDF goes in `<board>/ref/` (git-ignored; fetched from `pdf_url` when it is not there, and checked to be
  a PDF). The figure is clipped into `trace/figs/` (git-ignored) with Poppler. Vendor drawings never go into the
  repository: a reader without the PDF sees the document, the figure's name and its page instead.
- The tool reads the drawing as geometry and names every wire from KiCad's own netlist. It stops, and writes nothing,
  when a wire group reaches two nets, a wire reaches no pin, or a netlist pin is on no page.

## What the owner approves

1. The scope (`SCOPE_<name>.md`), including the market review.
2. Gate A: parts, symbols and footprints, placement (`gateA/`: renders, BOM, group map, schematic PDF, CPL check).
3. Gate B: power copper (`gateB/`: layer renders, plane map, gate B report, copper style, power gate).
4. The order. Nothing in this pipeline uploads or orders anything.

The owner's words go into `APPROVALS.json` verbatim, with the hash and the commit holding the frozen copy (commit and push it
first).

### Re-opening a gate

One rule, the same for every gate: **changing approved work re-opens its gate, and only the owner re-opens one.** When a
stage refuses because approved work changed (the message says STOP):

1. Stop. Do not set a switch to get past it.
2. Tell the owner what changed, why, and which later gates it rebuilds (a gate A change rebuilds B and R).
3. If the change was not meant, restore the frozen copy from git and carry on.
4. If the owner says to go ahead, run the stage again with `REOPEN_GATE_<X>=1` (S, P, F, A, B or R). The new copy is
   frozen under a new hash and waits for the owner's typed approval like any other gate.

An order-code change that keeps the footprint and pins re-opens nothing (`part-numbers`). To move only a few parts at a
gate A re-open, hold the rest first: `pcb.py <board> run pin_placed` writes `scripts/pinned_revA.json` from the approved
copy, `placement.py` loads it as `PINNED` and pops the parts it re-lays; after the re-run, `render_moves.py <approved>
<new> <out dir>` draws each moved area before and after for the owner.

**A worked example: the owner re-opens the scope.** The demo board `examples/demo5v` rev A (a fixed 3.3 V regulator)
had passed its gates and had a fab package. Before ordering, the owner had a think and asked for more: a USB bench
supply, 0 to 5 V, with a current limit and a safe trip (2026-11-20). That is a scope change, so nothing later carries
over. Rev B was built in `examples/demo5v_revB` and took rev A's place in `examples/demo5v` when its fab package was made
(2026-11-22), so the finished example stayed whole until then. What happened, in order: the order was put on hold; four choices went to the owner as tap cards (how it is set,
voltage range, most current, how heat is handled); the scope was rewritten as rev B with the owner's words at
the top; `scope-check` and `gate-s` froze it under a new hash; and the board waits for the owner's typed approval
before any schematic work. Rev A never held a gate S (it was a two-gate board), so no switch was needed here; had the
old scope been approved, the freeze would have refused until the owner's yes and `REOPEN_GATE_S=1`. The cost of the
change is the lesson: every gate after S is built again, which is why a think before the order is cheap and a think
after it is not.

**A second worked example: the quote re-opens the via size.** The same board, rev B, had passed gate R and had a fab
package. On order day (2026-11-27) the owner read the fab's quote for 5 boards: about A$75 with the 0.2 mm via holes the
board used, A$19.68 with 0.3 mm holes, because the small-hole option also brings a 4-wire test and a dearer laminate.
The owner's words: rework to 0.3 mm and save A$55.68 on this order and on every order placed from the public example.
What that cost, with the times of that day (UTC):

| Step | What changed | Time |
|---|---|---|
| The one setting | `board.py` `VIA_MIN_HOLE = 0.3`; every step that makes a via sizes it through `engine/vias.py` | 05:27 |
| Gate A again | approved placement held with `pin_placed`; fan-out rows 0.6 to 0.65 mm apart; no part moved; frozen, then the owner's typed line | 05:55, approved 06:02 |
| Gate B again | power copper laid again round the larger vias; one neck moved 0.1 mm sideways; trial route 2 open, 0 DRC errors; the owner's typed line | 08:30, approved 10:43 |
| Route, finish | three route runs of about 12 minutes; four links the router could not close with the larger vias laid by script and kept in `hand_routes.json`; every finish gate passed | 10:50 to 12:40 |
| Gate R again | frozen with its review sheet and KiCad copy; the owner's typed line | 12:40, approved 19:59 |
| A stub the gate missed | the fab stage's full DRC warned of a 0.36 mm dead-end stub on a USB line that the gate R sheet had not shown; the owner chose to remove it; one track deleted, gate R frozen again and approved again | 20:57, approved 21:10 |
| Fab package | built from the approved board; the live stock check and one independent pre-order review follow | 21:14 |
| The order | placed by the owner the next day after the order-day checks; the bare boards came to A$19.66 on the fab's quote | 2026-11-28 |

The owner's part was two taps and four typed lines. The schematic, the parts, the floorplan and the placement were not
touched, and the pipeline rebuilt only what the via size reaches. A board laid out by hand would have had its fan-out,
its power copper and its routing redrawn in the editor; here the cost overshoot found at the end cost one working day
of machine time, and nothing before gate A was redone. What went wrong along the way, and the rules that came of it, are
in docs/02 section 90.

### Tidying approved copper after routing

The route stage and `tidy` run `engine/track_tidy.py` on the routing's own copper only (`--keep` the gate B board), and
`finish` fails while a stub, an overshoot or a doubled track is left in it (docs/02 section 73). Faults in approved
gate B copper (a pre-link the router laid a second track along, a fan-out lead routing never used) are the owner's to
release: that is a gate B re-open, by the rule above. After their yes, without routing again:

1. Copy the board folder to a sibling (`<board>__tidy`), as the trial route does, and work there.
2. `pcb.py <copy> run --kicad track_tidy <copy>/<name>.kicad_pcb --refill --approved <copy>/gateB/<name>_power.kicad_pcb
   --ops ops.json --json track_tidy.json` tidies the routed board, approved copper included, and lists the approved
   items that changed. Keep the tidied board aside.
3. Put the frozen gate B board in the live board's place and carry the list onto it:
   `pcb.py <copy> run --kicad regate ops.json <tidied board> <copy>/<name>.kicad_pcb`. Its open-link count must not rise.
4. `REOPEN_GATE_B=1 GATE_B_FROM=lock_all pcb.py <copy> gate-b` runs every gate B check on it and freezes it under a
   new hash; the owner approves it (`approve-b`).
5. Put the tidied board back as the live board and run `finish` (approved copper kept, the power gate on every path,
   track tidy), then `fab`. Copy the folder's results back and delete the sibling.

### Carrying approved copper across a re-opened gate A

The router does not lay the same copper twice. When gate A is re-opened for a change that moves no part and no net (a
title block, a part-number field) and boards with the approved copper are already ordered, the owner can release the
approved copper onto the new placement instead of routing again. That is an exception to "generated files are never
edited", so it needs the owner's words. After their yes:

1. Re-run and approve gate A as usual.
2. Write the approved gate B board as the live board with only the released change applied by a script, and show that
   every footprint, track, via and zone is unchanged.
3. `GATE_B_FROM=lock_all pcb.py <board> gate-b` (routed recipe) runs no copper step: it checks the placement against the
   approved gate A copy, locks the copper, runs every gate B check and freezes it under a new hash; the owner approves it.
4. Do the same for the routed board, then `finish` (approved gate B copper kept, every finish gate) and `fab`. The Gerber
   and drill files must equal the ordered ones.

Record what was carried and why in the board's README.

## A board folder

| File | What |
|---|---|
| `HW_TESTS.json` | the board's hardware test record: its revisions' states and every test (date, unit, result, record), the source of its `Hardware Test Reports` page |
| `board.py` | name, outline, rev, owner; `GATE_A_SET`, gate recipes, `LAYER_STACK`, `GATE_B_CHECKS`, `KEEPOUT_COUNTS`, `COPPER_STYLE`, `COPPER_STYLE_ALL` (finish: every track H, V or 45 degrees), `STEP_ENV`, `SKIP_STEPS`, the fan-out and early-link switches (`FANOUT_AT_PLACEMENT`, `FANOUT_NUDGE`, `FANOUT_NETS_ADD`, `GATE_A_LINK_TRIAL`, `LOCAL_LINKS`, `NO_UNDER_BODY`, `PIN_ESCAPE`), `NET_VOLTAGE` and `VSPACE_GROUPS` (voltage spacing), fab notes (`FAB_SETTINGS`, `FAB_CONSIGNED`, `FAB_HAND_FIT`, `FAB_QTY`); for `planes` boards the power tables (`POWER_LINKS`, `POWER_TRUNKS`, `ISLAND_NETS`, ...). Every key is optional (`board_template/board.py` lists them) |
| `scripts/design.py` | parts wired by pin name, LCSC numbers |
| `scripts/placement.py` | outline, fixed parts, groups, anchors, net classes, routing settings |
| `scripts/symbols_<name>.py` | the board's symbols from the datasheets' pin tables (or `SYMBOLS_BUILDER` writes it) |
| `scripts/power_paths.py` | the high-current paths the power gate solves |
| `scripts/<anything>.py` | a board-only check or step; a script with an engine script's name replaces it for this board |

The engine never names a board: every engine script reads the board through `engine/board_cfg.py` (`PCB_PROJECT`, set by
`pcb.py` and `engine/run.py`). Parts knowledge stays shared: `engine/jlc_cpl.py`'s `TABLE` (JLC rotation and offset per LCSC
number) and `engine/models3d.py`'s `MODELS`. `pcb.py <board> run jlc_cpl fetch <board>.kicad_pcb` then `... fit ... --write`
merges a new board's parts into `TABLE` without dropping any other board's rows; a polarised part with no pin names needs a
hand-checked `HAND:` row.

## Engine tests

The engine's tests import the board's `design` and `placement` modules and need `PCB_PROJECT` and `pcbnew`, so they run
through a board, not on their own:

```
python pipeline/pcb.py pipeline/examples/demo5v test
```

Run them on the demo after any engine change, and on each board that will rerun a gate (2026-11-13 on the demo: 20 of 20
files, 178 checks). CI runs them on every pull request (`.github/workflows/ci.yml`), together with a rebuild of the demo's
gate A, which must reproduce the hash in its `APPROVALS.json`: if an engine change moves the demo's placement, rules or
project settings, rebuild the demo and record new DEMO ONLY approvals in the same pull request (`examples/demo5v/README.md`). A slow board test listed in `board.py` `TEST_SKIP` runs only when named (`test test_escape_mutations`).

## Running boards in parallel

- **One folder, one thread, one branch per board.** Every output, log, temp file (`.tmp/`), Freerouting settings folder
  (`.freerouting/`) and library table of a board stays in its folder; nothing uses a global KiCad library table or a shared
  temp path. Two boards in two processes do not touch each other's files.
- **One stage per board at a time.** `pcb.py` holds `.pcb.lock` in the board folder while a stage runs and refuses a second
  stage on the same board.
- **Shared files, one writer at a time:** the engine (this folder), `jlc_cpl.py`'s `TABLE`, `models3d.py`'s `MODELS`, the
  parts library. Pull, change, commit, push, then the next writer. An engine change reaches a running board only between gates,
  and the rerun must reproduce the approved hash.
- **Sibling boards** (a gate A set, a borrowed footprint library) name each other in `board.py` (`GATE_A_SET`, `FP_LIBS`,
  `RESEARCH_DIR`, `JLC_CACHE`); run their stages one after the other.
- **Checked:** gate A on `examples/demo5v` and cs_io, run at the same time in two processes, gave the same
  approval hashes and the same BOM, CPL check, passives and placement report as running them one after the other.

## Parallel routing trials

Freerouting routes on one thread, and its optimizer is held to one (`FR_THREADS=1`) because more threads give different
copper on every run. So one pass used one core. `engine/route_trials.py` runs N trials of a pass side by side instead,
each on its own copy of the board (`route/trials/<pass>/tNN/`) with one optimizer thread and its own Freerouting user
folder, and keeps the best.

- **N:** `FR_TRIALS`, else `board.py` `FR_TRIALS`, else `cpu_count - 2`, capped by memory (`FR_TRIAL_MEM_GB` per trial,
  default 2) and by `FR_TRIALS_MAX`. N = 1 is the plain `route_fr.py` run.
- **Where:** every Freerouting pass of the route stage (`host` on routed boards, `signals_first` and `planes` on plane
  boards). Gate B runs trials only when `board.py` sets `GATE_B_FR_TRIALS`, a fixed N, so the frozen hash does not depend
  on the machine's core count.
- **Trials:** trial 0 is the pass's own settings (the single run), so N trials never score worse than one. Trial k > 0
  takes its settings from a fixed table by k (`trial_settings`): the DSN's net order shuffled with seed k, via cost,
  rip-up cost, wrong-way cost scale and pass count.
- **Score, lowest wins:** open connections (DRC unconnected items), DRC errors, wrong-way share of the new copper, new
  vias, new track length, then the trial id.
- **Record:** `route/trials/<pass>/trials.json` holds every trial's settings, score and time, and the winner. The winner's
  board, DSN, SES and log replace the pass's own. `FR_TRIAL=<k> FR_THREADS=1 python pipeline/pcb.py <board> run --kicad
  route_fr <pass>` reruns that one trial alone and gives the same copper.
- **Other loops:** `route_fr.py`'s `FR_TRIES` (rerun until the pass's nets close) is a sequential version of the same
  idea; inside a trial it is 1. The engine's other retry loops are fallbacks that stop at the first fit (`power_join`
  tries the straightened path, then the raw one; `route_scripted` checks via spots nearest first) and take seconds, so
  they stay sequential.

## Environment

`KICAD_CLI`, `KICAD_PY` (KiCad's python with `pcbnew`), `KICAD_SHARE`, `FREEROUTING_JAR`, `JAVA_EXE`, `NGSPICE_DLL` and
`FT_PLUGIN_DIR` (the Fabrication Toolkit plugin folder; the interactive BOM plugin sits beside it) come from the
environment (`engine/toolpaths.py`), on Linux and on Windows alike. KiCad's python needs Pillow 12 (10.2 fails in
`power_join`'s drawing). A new board's `.kicad_pro` starts from `engine/templates/kicad10.kicad_pro` unless
`KICAD_PRO_TEMPLATE` names another.
