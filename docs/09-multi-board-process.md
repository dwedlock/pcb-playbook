# Running several boards at once: scope to JLC-ready

How to push two or more boards through the whole process in parallel, from scoping to a fab package that is ready to order, with
the owner's time spent only where it matters: the scope, the gates and the order. Written 2026-10-15 for a weekend of several boards, after the first field sensor board (cs_core, cs_io) showed where the time goes (most of it went on hand-offs between
a cloud reviewer and the PC that ran KiCad, and on figures typed into several documents).

The stages, gates and rules of `docs/01-workflow.md`, `docs/06-scope-intake.md` and `docs/08-staged-layout.md` all still apply. This
file adds how to run them side by side, the steps that save time, and the effort level for each stage.

## 1. The shape

- **One thread per board.** Each board gets its own project thread, its own folder and its own branch. That thread is the only
  writer for that board. Two boards never share a folder, a KiCad project or a library name.
- **KiCad runs in the cloud.** The project's cloud environment installs KiCad, Freerouting (on Java 25) and ngspice at session
  start, so each board thread builds, checks and renders by itself. The owner's PC is for looking at boards in KiCad and
  hand-finishing leftovers, not for running the pipeline.
- **One engine, pinned.** The scripts live once, board-neutral, in this repo (`pipeline/`). A board folder holds only its own data
  (`design.py`, placement, rules, approvals) and the engine commit it was built with. An engine change goes in through its own pull
  request and reaches a running board only between gates. Rerunning a stage on the new engine must reproduce the approved hash;
  if it doesn't, that gate re-opens and the owner is told why.
- **Commands.** `python pipeline/new_board.py <folder>` starts a board; `python pipeline/pcb.py <folder> <stage>` runs
  `scope-check`, `gate-s`, `gate-p`, `floorplan`, `gate-a`, `approve`, `gate-b`, `trial`, `approve-b`, `route`,
  `capture`, `finish`, `gate-r`, `fab`, `arrival`, `test` and `status`
  (`pipeline/README.md`). Each stage stops at its gate and says what the owner does next; `fab` exits with an error unless
  the package is ready to order.
- **A board register.** One shared file lists every board, its stage and what it waits on (a `BOARDS.md` in a folder every board's session can read). The board's thread updates its own row at each stage change and changes nothing else.
- **Shared resources, one writer at a time.** The parts library and this playbook take one writer at a time: pull, change,
  commit, push, then the next thread. Library updates come from boards through the `lib_*` tools, never by hand.
- **Only the owner orders.** The process ends at a checked fab package and the order-day DRC.

## 2. Stages, checks and effort levels

Effort is the thinking level a thread runs at (low, medium, high, xhigh, max). Higher costs more usage and is slower; lower is
cheaper but misses more. A thread that is waiting for the owner uses nothing, whatever its level, so the level only matters while
it works.

| # | Stage | The thread does | The owner does | Ends when | Effort |
|---|---|---|---|---|---|
| 1 | Scope | Drafts the scope and the market review (section 4) with a recommended answer for every item; `gate-s` | Answers the must-haves, picks from the market review, approves the scope sheet | **Gate S** approved | **high** |
| 2 | Parts | Exact part numbers from `kb/` and the parts library first, then research; stock, datasheets, ratings | Supplies login-walled datasheets | Stock and rating gates pass; BOM cost against target | **high** |
| 3 | Schematic | `design.py`, generate, netlist check, ERC, net classes with voltage clearances, contract and spec checks; `gate-p`; one independent schematic review | Reviews the parts sheet, approves or sends a numbered fix list | **Gate P** approved | **high**; the review **xhigh** |
| 3b | Floorplan | Outline, connector edges, blocks, routing budget; `floorplan` | One tap | **Check F** tapped | **medium** |
| 4 | Placement | Groups, keep-outs, renders, fit report, gate A package | Reviews, approves or sends a numbered fix list | **Gate A** approved | **high**; fix lists **medium** |
| 5 | Power | Islands, trunks, vias, power gate, layer rules, copper style, a trial route (`trial`), gate B package | Reviews, approves or sends fixes | **Gate B** approved | **high**; fix lists **medium** |
| 6 | Routing | Scripted RF and sensitive nets, then high-speed, then Freerouting for the rest | Nothing | Router finished, leftovers listed | **medium** (mostly tool run time) |
| 7 | Hand-finish | Lists the leftovers with positions; captures the owner's tracks into the scripts | Finishes leftovers in KiCad, says "capture" | 0 unconnected | **low** |
| 8 | Finish gates | Stitch, pour, DRC repair, every gate again, `gates.json`; `gate-r` | Reviews the final copper sheet and the KiCad review zip | **Gate R** approved | **medium** |
| 9 | Fab package | JLC Gerbers, drill, BOM and CPL (LCSC numbers, rotation corrections), STEP, PDFs, renders, README, from the gate R board; the order check (arrival pack: no part left in neither the fab BOM nor the owner's fit list) | Nothing | Package built from the gated files | **medium** |
| 10 | Pre-order review | One independent reviewer against the scope, the datasheets and the lessons | Reads the findings | Findings fixed or accepted | **xhigh** |
| 11 | Order | Order-day DRC against the fab's current limits | Orders | Board ordered | **low** |
| 12 | Arrival and bring-up | The arrival pack (`arrival`, `docs/10`) and scoring of the readings, then checklist, probe firmware, dated log, debugging | Photographs and meters each board before fitting anything, then assembles and runs the bench | Arrival checks pass; every function checked | **high** |

Boards begun before 2026-11-03 (`board.py` without `GATES`) hold gates A and B only: their parts and schematic sit inside gate A,
and there is no gate S, check F or gate R.

Why these levels: scope, parts, schematic and the first pass of each gate are where a wrong call costs a whole round later, so they
get high. Fix lists after a review are narrow and well specified, so medium does them. Routing and the fab package are mostly
tools running, so medium is enough. The pre-order review is the last cheap chance to catch a mistake, so it gets one reviewer at
xhigh rather than several at high. Max is for a stuck problem only, and only when the owner asks for it.

**How a thread changes its level.** A thread changes its own effort level only on the owner's own words. The owner gives them once
per board, in the message that starts the board ("follow the effort table"); from then on the thread switches at each stage start,
to the level in the table, and says so on its status line. The owner can override at any time ("effort medium", or "approved,
effort high" in a gate approval), and the override holds until the next stage start. Without that standing instruction, the
thread's gate message ends with the level it suggests for the next stage, written so the owner can reply with it, for example
"approved, effort medium". A thread never goes above the table's level on its own.

## 3. Running boards side by side

- **Stagger the boards by one stage.** While the owner reviews board 1's gate A, board 2 is still placing; when board 2 reaches
  gate A, board 1 is doing power. Each review then finds the owner with one package, not two arriving together.
- **Gate windows.** The owner names the times they will look (for example 09:00, 13:00, 18:00 on a weekend). Threads aim their gate
  packages at the next window and do the next board-independent work meanwhile (the next board's parts research, the router
  set-up, the fab rules file). A thread never starts the next stage of its own board before the gate is approved.
- **One review sheet per gate.** One page per board per gate: renders, the check table, open questions with a recommended answer
  each, and what changed since the last look. Every number on it comes from the gate's JSON output, never typed.
- **Fix lists by designator.** The owner's changes come as numbered points naming parts by designator, ideally with a circled
  screenshot. The thread answers point by point and resubmits once.
- **One reviewer per list.** Each fix list gets one reviewer, not a panel. Panels cost several times the usage and, on the first
  board, found little the single reviewer missed.
- **Long runs are detached.** Freerouting and other long runs start in the background, with their output in the board folder, so
  a restarted session doesn't lose them. Each cloud session has its own machine, so two boards' router runs don't compete.
- **The register tells the owner where everything is.** A one-line question in the project chat ("where are the boards?") is
  answered from it.

## 4. Market review (part of the scope)

Before parts are chosen, the scope thread looks at what already exists and what it costs, so the board's features and budget are
set against the market rather than guessed. The thread does the research and writes it up; the owner picks.

- **Comparable products:** three to five products that do the same job or most of it, each with the price (and where it was
  seen, with the date), the functions, the power source, the size and the connectivity, and what it lacks for our use.
- **Build or buy:** if one of them does the job well enough for less than our board would cost, say so plainly. Buying it may be
  the right call.
- **Price targets:** the BOM and assembly cost per board at the planned quantity, and, if it might be sold, a target sale price.
  The parts stage checks the BOM against this target.
- **What makes ours worth building:** the functions none of them has (for the field sensor boards: reached by an AI assistant through the phone,
  offline LoRa, signed and logged switching), and the functions every one of them has that ours must match.
- **What to leave out:** features the comparables carry that nobody here needs. Each one dropped is parts, routing and cost saved.

Sources are the makers' own pages and the shops' listings, dated, and never a summary. Prices change: a price is a dated
observation, not a fact.

## 5. Steps that save time

From the first board, in rough order of what they saved or would have saved:

1. **Ask everything at scope, once** (`docs/06`), including the look rules for copper (H/V runs, 45-degree corners, one width per
   trunk, trunks grouped in corridors) and the layer count. Rules that arrive after the copper is built cost a round.
2. **Outline sized for routing, not just fit:** about 1.5 times the placement-fit area. A dense first board did not route neatly on
   8 layers and grew to a bigger case.
3. **Proven parts first:** `kb/`, the parts library and the previous boards' blocks (charger, buck, radio match) before new parts.
   Prefer JLC Basic parts: each Extended part adds a loading fee and often a stock risk.
4. **Every part has a 3D body and JLC placement corrections** before gate A, so the assembler's preview matches and nothing is
   rotated at order time.
5. **Fab rules file before the first fill** (`.kicad_dru` written from one cited limits table).
6. **Machine checks before the owner sees anything:** DRC, power gate, layer rules, escape check, and the copper style check
   (`copper_style.py`: off-angle runs, staircases, width steps, zone-plus-track duplicates; at finish every track on every layer
   is held to H, V and 45 degrees). The owner's eye is for judgement, not for finding what a script can.
7. **Generated figures:** the review sheet, the decisions log and the design notes take their numbers from the gate outputs.
8. **Canonical hashes for approvals:** a rerun reproduces the hash, so an approval survives regeneration and a real change is
   caught.
9. **Script the sensitive nets before the router:** RF feeds, crystals, Kelvin pairs, USB. On 2-layer boards, script USB-C first or
   go to 4 layers (lessons section 10).
10. **Self-contained briefs and files:** every stage can start in a fresh thread from the board folder and the register alone.
11. **Lessons after every gate** into `docs/02`, in the session that records the approval.

## 6. A weekend with two boards

A plan to aim at, not a promise. A small board (2 or 4 layers, under about 100 parts) can make it in a weekend; a dense one
will not, and the register shows where it stopped.

| When | Board 1 | Board 2 | The owner |
|---|---|---|---|
| Friday | Scope and market review | Scope and market review | Answers both scopes in one sitting |
| Friday night | Parts, schematic | Parts, schematic | Asleep |
| Saturday morning | Placement, gate A package | Parts and schematic finish | Gate A, board 1 |
| Saturday midday | Power, gate B package | Placement, gate A package | Gate A, board 2 |
| Saturday afternoon | Routing (router runs) | Power, gate B package | Gate B, boards 1 and 2 |
| Saturday night | Finish gates, leftovers list | Routing | Asleep |
| Sunday | Hand-finish capture, fab package, pre-order review | Finish gates, hand-finish, fab package, review | Hand-finishes, reads the reviews, decides on ordering |

To start a board, the owner writes one message in the project chat, for example: "New board: <name>. Follow the multi-board
process and the effort table." The project starts its thread, the thread copies the scope template into the board folder, adds
the board's row to the register and starts the market review.
