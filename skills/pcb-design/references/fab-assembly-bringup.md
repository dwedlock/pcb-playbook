# Fab, assembly and bring-up (placeholders until the first builds)

**Status 2026-11-03: no board made with the scripted pipeline has been built.** This file is the checklist to run on the
first three builds and the place their lessons go. Every line marked `PENDING` stays that way until a real board fills it.
When a section is filled, move the rule into `SKILL.md` (short) and `docs/02-lessons-learned.md` (with the story), and
delete the placeholder.

## The first three builds

| Board | How it was made | Order | Assembly | Test code | Result |
|---|---|---|---|---|---|
| mother_hat rev B | Its own repo's scripts (rev A generators, updated), routed in the cloud, 7 finish gates | JLC 2026-10-31: 5 PCBs, 2 Economic-assembled; arrives about mid-November | JLC fits 135 parts; the owner fits U10 to U13, L4 and solders J1, J2, J4, J7 | `test/hat_selftest.py` | Arrived 2026-11-06 (ENIG; rev A's Altium set came as bare copper, `docs/02` section 54). Visual check passed on both assembled boards (`docs/10`); R3 and R18 to fit; resistance and first power PENDING |
| cs_probe rev A | The shared pipeline (`pcb.py`), 8 layers, 184 x 86 mm | Planned by the owner for the weekend of 2026-11-07 | JLC loads all 577 parts; pre-order the crystals and TVS parts through JLC Global Sourcing | `firmware/cs_probe_bringup` (the board's own repo) | PENDING |
| NAV54L (NAV54 rev 2) | The shared pipeline, 4 layers, 120 x 35 mm | Planned for the same weekend | PENDING | `nav54l_test` (the board's own repo) | PENDING |

## What to record for each board

Write it as a dated log in the board's folder (`BRINGUP_<board>_<rev>.md`), then copy the lessons here. Each test also
gets one line in the board's `HW_TESTS.json` (`pcb.py <board> test-report add`), which writes the board's page in the
repository's `Hardware Test Reports` folder: date, unit, test, result, and the log as its record.

1. **Order.** Files hash, options chosen (assembly level, surface finish, via tier, stencil), the fab's DFM questions and the
   answers, cost, order and arrival dates.
2. **Arrival.** Bare-board inspection; the fab's photos against our renders; any part missing, turned or bridged, by
   reference; silk legibility.
3. **Before power.** Resistance from each rail to GND against the expected value; polarity of every diode, electrolytic,
   LED and IC pin 1.
4. **First power.** Current-limited supply: the limit set, the current drawn, each rail's voltage against expected,
   temperatures after five minutes.
5. **Test code.** Pass or fail per part and per net; anything it missed; anything it reported wrongly.
6. **Faults.** For each: symptom, root cause, the stage that should have caught it, and the check or rule added (stage, tool,
   commit).
7. **Measured against predicted.** Power gate drop against measured drop at load; switcher and inductor temperatures; RF
   (RSSI or range) against expectation; standby current against budget.
8. **Hand work.** Which hand-fit parts and reworks were hard, and how long they took.

## Questions these builds must answer

| Question | Answer |
|---|---|
| Does a board that passed every gate work on first power? | PENDING |
| Did JLC's placement match our CPL corrections (rotation table)? Which parts were turned? | PENDING |
| Do the power gate's predicted drops match measurement, and within what margin? | PENDING |
| Did the test code find every fault, with no false reports? | PENDING |
| Did the 0.2 mm via tier, ENIG, vias in pads and pour-first GND cause any fab or assembly issue? | PENDING |
| Can the owner hand-solder and rework every hand-fit part and package we chose? | PENDING |
| Did the Economic and Standard assembly choices hold? | PENDING |
| How long from arrival to "every function checked"? | PENDING |

## Lessons from builds made before this pipeline

These boards were made with older scripts. Their lessons are already rules; keep them.

- **NAV54 rev D** (the boat project, built 2026-10-07): SCL stuck low hung the first I2C read (rule: bus timeouts, FAIL and continue);
  the RGB LED did not light; a flaky module USB-C was the only console (rule: programming and UART headers); an IMU jammed
  half-powered on 3 of 5 modules (rule: load switch with discharge, pull-ups on the switched rail).
- **mother_hat rev A** (hand-built): a 5 V short, root cause not yet found (debug map in the project files). PENDING: add
  the root cause and the check that would have caught it.
- **mother_hat rev B, the order** (2026-11-03, before the boards arrived): the JLC BOM left out R3 and R18 (both 10k 0402,
  the eFuse's OVP divider bottom and the 5 V buck's feedback divider bottom). The board's own BOM script grouped parts by
  value, so they shared a line with R10, which is DNP, and the whole line went DNP. Rule: every part fitted in the design
  is in the fab's assembly BOM or on the owner's fit list, checked by `arrival.py` (its orphan check) before the order.

## Sections to write after the builds

Each becomes a short section of `SKILL.md` stage 11 or 12.

- Ordering checklist (replaces the order notes in `SKILL.md`): PENDING. First line, from rev B: build the arrival pack
  with `fab_bom` set and clear every STOP in it before the order.
- Arrival inspection: the procedure is `docs/10-arrival-inspection.md` (2026-11-03): an `inspect.json` per board,
  `pipeline/engine/arrival.py` for the pack (camera checklist, probe points with power-off resistance and first-power
  voltage ranges, maps, photo windows) and its `score` for the owner's readings, and the placer's `inspect_photo.py` for
  per-part photo sheets. Packs for the first three builds: project files `pcb/inspect/`. PENDING: what it caught and
  missed on real boards.
- First power-on procedure: `docs/10` step 3 (current-limited, the sheet's order, five-minute heat check). PENDING: real
  idle currents in place of the estimates.
- What good bring-up test code checks, taken from the faults it found or missed: PENDING
- Debugging a dead or shorted rail: `docs/10` section 4 (bare board first, split the rail, current injection and a
  millivolt map, then lift parts in the pack's bridge-spot order). PENDING: rev A's root cause.
- Rework at home: which packages and pads worked: PENDING
