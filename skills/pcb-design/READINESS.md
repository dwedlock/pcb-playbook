# Is the PCB process ready to be a skill? (2026-11-03, updated 2026-11-06)

Short answer: **the design half is ready, the build half is not.** The process from scope to a fab package has run
on nine boards through both owner gates. No board made with it has been built, so everything after the order is still a
guess. The skill in this folder is a framework: the design stages are written out, the fab, assembly and bring-up stages are
placeholders (`references/fab-assembly-bringup.md`).

## Evidence

| Stage | Boards that reached it | Proven? |
|---|---|---|
| Scope with must-haves and tap cards | 9 (cs_core, cs_io, cs_probe, cs_obd, cs_cam, cs_ptz, cs_rad, cs_hive, NAV54L), hdmi_tx started | Yes |
| Parts, stock and rating gates, packages rule | 9 (the gate A boards below) | Yes; the no-HotRod sweep re-did 17 parts on six boards |
| Schematic from `design.py`, ERC, netlist check | 9 | Yes |
| Gate A approved in typed words, hash recorded | 9 (cs_core, cs_io, cs_probe, cs_obd, cs_cam, cs_ptz, cs_rad, NAV54L, mother_hat rev B) | Yes |
| Gate B approved | 9 (the same boards) | Mostly; three new gate B rules in the last four days (below) |
| Routed and hand-finished | cs_io, cs_core rev A, mother_hat rev B, cs_ptz (3 links left), NAV54L (0 open), cs_probe rev A (0 open, no hand finishing, 2026-11-06) | Mostly; cs_probe (8 layers, 577 parts) went from 49 open links on its first route to none with the tools version 1.1 names (route 22) |
| Finish gates all pass, fab package built | cs_io, cs_core rev A, mother_hat rev B, cs_probe rev A (2026-11-06) | Yes, on four boards |
| Ordered | mother_hat rev B (2026-10-31) | Once, and it was made with its own repo's scripts, not the shared pipeline |
| Assembled, powered, tested | none from this process | **No** |

The two boards that have been built came from older processes, and both have open faults: NAV54 rev D (SCL stuck low, LED
dark, flaky USB-C) and mother_hat rev A (a 5 V short, cause not yet found).

## What would make a skill go stale today

1. **Gate B is still moving.** Island necks (2026-10-31), fan out every IC at placement (11-01) and the gate B tidy review
   (11-02) each changed the gate B procedure, and five boards re-did gate B on 11-02 and 11-03 because of them. The skill
   carries these as house defaults; their detail stays in `docs/02`. From 11-04 to 11-06 cs_probe added the link trial,
   the local links, no copper under IC bodies, pin escapes, the rip-up finish and the GND joins (`docs/02` sections 46 to
   57); version 1.1 names them, and they reach main with cs_probe's pull request (#17), which waits on the owner's merge.
2. **Main was behind the boards (fixed 2026-11-03).** Lessons and engine tools (`island_necks`, `link_prune`, `gnd_reach`,
   `tidy`, `part-numbers`) sat on six unmerged branches with clashing section numbers. The cs_probe, cs_cam, cs_rad,
   NAV54L and cs_obd branches are now merged into main and `docs/02` is renumbered (9 to 41, old numbers mapped at
   section 9). cs_ptz's lessons and parts data are in; its engine changes (via nudge in `route_fr`, `GND_FANOUT=pins`,
   via twinning in `power_assist`) clash with the newer engine in six files and wait for the cs_ptz thread to merge
   them with its board as the test.

## Recommendation

- **Now (done 2026-11-03):** the branches are merged; the skill is version 1.0, with the owner's gate structure from the
  same day's process review (gates S, P, A, B, R and the one-tap floorplan check, numbered review sheets, five more scope
  questions; `docs/02` section 42). The new stages ran end to end on the demo board only. Use the skill on the next board
  stage (cs_hive's parts stage, the first gate P, or cs_core rev B) and fix what it misses.
- **Now (done 2026-11-06):** version 1.1 adds the tools that took cs_probe rev A to a fab package with no link left for
  the owner, and the board template turns on `FANOUT_AT_PLACEMENT` and `NO_UNDER_BODY` for every new board.
- **Wait for the builds** for the fab, assembly and bring-up half. mother_hat rev B arrives about mid-November; cs_probe and
  NAV54L are planned for order the weekend of 2026-11-07, so about late November. Fill the placeholders from those three
  as version 1.2, once at least one board has passed bring-up.

## How the skill is built

- `SKILL.md` is the order of work, the rules that never bend, the owner's house defaults and the stage table. It stays short
  and points at the playbook for detail, so a new lesson lands in one place (`docs/02`) and the skill rarely needs editing.
- The playbook repo stays the toolchain: the skill does not work without `pipeline/`, `kb/` and `docs/`.
- It says "the owner", not a name, so it can go into the planned public repo once project names in the examples are scrubbed.
