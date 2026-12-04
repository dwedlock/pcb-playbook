# Workflow: from "I want a board" to fab files

This process does not replace a qualified engineer, an electrician or the rules where you live: read `DISCLAIMER.md`
before you build, power or sell a board made with it.

This is the order of work for every board. Steps in **bold** are gates: do not continue until the gate passes. Every
command here is a stage of `python pipeline/pcb.py <board dir> <stage>` (`pipeline/README.md` lists them all), and
`python pipeline/pcb.py <board dir> next` says which one a board is waiting for. Script names are files in
`pipeline/engine/` or the board's own `scripts/` folder.

## 0. Setup (once per machine)

- Run `python pipeline/setup_check.py`. It lists what it found (KiCad 10 with `kicad-cli` and its python, Poppler,
  Java 21+ and the Freerouting jar, the fab plugin), what is missing for the stage you want to reach, and the environment
  variables to set (`KICAD_CLI`, `KICAD_PY`, `FREEROUTING_JAR`, `JAVA_EXE`). It changes nothing.
- Set `TMP` to a drive with space before builds.
- Set KiCad's PCB grid before anyone hand-routes: 0.1 mm main grid, fast grid 1 at 0.05 mm and fast grid 2 at 0.025 mm
  and the connected-items grid override at 0.05 mm (Preferences > PCB Editor > Grids; Alt+1 and Alt+2 switch to the fast
  grids). KiCad 10 keeps it in the app-wide pcbnew.json, not with a board, so no generator can set it: change it once, with
  KiCad closed and a backup. The 0.5 mm default fights fine-pitch parts (`docs/02` section 12).

## 1. Scope

- Write goals, non-goals, open questions and a decisions log in a scope document. Ask the human the questions that change the design
  (voltage, battery chemistry, connectors, antenna variant, which header pins are free) once, up front, with a recommendation for each.
- **Intake gate:** send the human the template in `docs/06-scope-intake.md`. The ten must-haves block the schematic; the rest must
  arrive before routing. Unknowns get the listed default and go on the open-questions list.
- **Gate S (boards begun from 2026-11-03):** `pcb.py <board> gate-s` freezes the answered scope with a numbered review sheet; the
  owner approves it in typed words before any part is chosen.
- Several boards at once: `docs/09-multi-board-process.md` (one thread, folder and branch per board, a board register, the market
  review at scope, and the effort level for each stage).
- Record the project's hard rules in the scope (for the boat project this began in: advisory-only, offline-first, no
  single point of failure, read-only AI access).
- Answer the hazards line of must-have 10 (`AGENTS.md` rule 10): a board on mains or building wiring, lithium cells, more
  than about 50 V, a vehicle or boat, a safety or medical use, or for sale needs a qualified professional's review and the
  approvals its country requires. Say so in the first scope message and name the reviewer in the scope.

## 2. Parts research (per part; use `kb/` first - it may already be done)

1. Look in `kb/parts/*.json` (or the MCP server `mcp/pcb_kb_server.py`), and in your parts library if you keep one
   (`docs/07-parts-library.md`): a part already on an ordered or tested board, with no open errata, comes with a proven symbol and
   footprint. If the part is there, use it and re-verify only what you doubt.
2. Otherwise: manufacturer datasheet -> `pdftotext -layout` -> grep the pin table -> render figure pages -> note ratings, application circuit,
   package, ordering suffix. See `docs/04-research-datasheets-stock.md`.
3. **Stock gate:** confirm the exact orderable suffix is in stock at a distributor the human uses; record the date and the count.
4. **Rating gate:** for every rail compute absolute maximum vs worst case (surges, hot-plug, back-EMF) and current vs rating with margin.
5. Footprint: KiCad stock if it matches the datasheet's land pattern drawing; otherwise generate one
   (`docs/03-footprints-from-datasheets.md`). Symbols: KiCad library only if it has no hidden/stacked pins, else a custom box symbol.
6. Save what you learned into `kb/parts/<id>.json` (and the footprint into `kb/footprints/`). Future boards reuse it.

## 3. Design data

`pipeline/new_board.py` writes the skeletons; `pipeline/examples/demo5v/scripts/` is a finished small set.

- `scripts/design.py`: every part through the helpers of `engine/design_lib.py` (`R`, `C`, `add`, ...): role, value,
  footprint, `{pin: net}`, description, MPN and LCSC number, in functional groups (`group()`). Use `named()` for
  multi-pin ICs (pin names, not numbers). Nets drawn as power symbols go in `POWER_NETS`. A resistor or capacitor with
  no LCSC number gets one from `passives.py`; one you type in must be the part its value says (`value_codes.py`,
  `docs/02` section 72).
- `scripts/symbols_<name>.py`: the board's own symbols from the datasheets' pin tables.
- `scripts/placement.py`: outline, fixed parts, groups, anchors, net classes. `scripts/power_paths.py`: the high-current
  paths the power gate solves. `board.py`: every setting (`pipeline/board_template/board.py` lists the keys).

## 4. Schematic

`gen_sch.py` (or `gen_sch_pages.py`, a page per group with the parts wired at their pins, when `board.py` sets
`SCH_STYLE = "pages"`) -> `.kicad_sch` + `.kicad_sym`; `kicad-cli sch export netlist`; `check_netlist.py`; `kicad-cli sch erc`.
**Gate:** zero unrouted pins, netlist check OK, ERC clean except library-table notes.
**Gate P (boards begun from 2026-11-03):** `pcb.py <board> gate-p` runs the parts and schematic steps, the live stock gate and
the net-class checks, and freezes the parts (refs, values, footprints, nets, classes) with a review sheet. One independent
reviewer reads the schematic PDF, BOM and datasheets only and writes `gateP/SCHEMATIC_REVIEW.md`; then the owner approves.
The owner's own check is the trace sheets (`trace/TRACE_SHEETS.html`, written by `gate-p`, or by `pcb.py <board> trace` at
any time): the schematic with one kind of net lit at a time, and each micro, radio and power IC beside its datasheet's
typical application, pin by pin (`scripts/typical.py`, typed from the datasheet). Each is a numbered item on the sheet
(`docs/02` section 85).
A part or value change after it re-opens gate P, not a placement round.

## 5. Software contract (do this BEFORE layout)

If a computer talks to the board (a host MCU, a single-board computer), write the contract now, against the netlist: the
host pin map, bus addresses, the pairs that must never short, and the bring-up test code that uses them. Every board gets
test code that checks each part and each net against the board's netlist and prints pass or fail per part
(`board.py` `PART_TESTS` puts each part's test on the gate P sheet). The engine has no board-neutral simulator for this
yet: each board writes its own.
**Gate:** the pin map and addresses in the test code agree with the netlist; the gate P reviewer reads both.

## 6. PCB (staged: `docs/08-staged-layout.md`)

The layout is done in stages with owner approvals, in the order a human would do it (`docs/08` section 1; boards begun before
2026-11-03 hold gates A and B only):
0. **Floorplan:** outline, connector edges, block areas and fan-out room (`pcb.py <board> floorplan`). **Check F: one tap.**
1. **Placement** in functional groups on the real outline; fit, size, keep-outs and heights checked.
   **Gate A: the owner approves the placement** (and, on older boards, parts and library). Stop and wait for an explicit approval.
2. **Power:** planes and islands, the big rails on the outer layers, decoupling; power gate; a trial route of the frozen
   copy (`pcb.py <board> trial`). **Gate B: the owner approves the power routing.** Stop and wait again.
3. **RF** and sensitive nets, then **high-speed** groups, then **low-speed** signals. Adjacent signal layers are orthogonal
   (one horizontal, the next vertical; at most 15 % wrong-way copper per layer).
4. **Finish:** hand finishing, stitching, the final pour, every finish gate. **Gate R: the owner approves the final copper**
   (`pcb.py <board> gate-r`) before any fab file is built.

The stages: `gate-a` (outline, stack-up, placement, keep-outs, net classes, fan-out) -> the owner -> `gate-b` and `trial`
(power copper, planes, the power gate, a trial route) -> the owner -> `route` (scripted RF, sense and high-speed nets,
Freerouting with layer directions, the finish passes, stitching, fill) -> `part-numbers`, `finish` (every gate again on
the routed board, `route/gates.json`) -> `gate-r` -> the owner -> `fab`.
**Gate:** `route/gates.json` all pass: DRC zero errors, zero unconnected items, schematic parity, the power gate, layer
rules, the direction check; renders reviewed at several zooms.

## 7. Hand-off

Fab outputs (gerbers/drill/position/BOM with MPN and stock notes) from the gate R board, renders, the shopping list, and the design
README listing every assumption and every open item the human must decide or verify (reconstructed footprints, unverified pinouts,
sourcing risks). Re-check stock and the CPL on order day: JLC stock moves. The fab stage's order check (the arrival pack,
`docs/10`) must find no part that is fitted in the design but in neither the fab BOM nor the owner's fit list. Never order
boards yourself. When the boards come back, run the arrival inspection (`pcb.py <board> arrival`, `docs/10`) before
fitting a part or applying power.

## 8. Close the loop

Update the scope doc, memory notes, and this repo (`kb/`, `docs/`, `toolkit/`) with anything new. A part or trick you had to work out is
worth thirty seconds now and hours for the next board.

**Library gate:** after every generation that passes its gates, sync the board into the parts library and run its check
(`docs/07-parts-library.md`; do it only when every finish gate passes). When the board is ordered, assembled
or bench-tested, record it; when anything on it is found wrong, open an erratum on the part before fixing the generator.
