# Hardware Test Reports

One report per board revision in this repository: every hardware test run on it, its result, its date and the file that holds the details. A board that has not been built says so.

Report date: 2026-12-12

| Board | Rev | State | Tests | Last test | Last result | Faults without a fix | Report |
|---|---|---|---|---|---|---|---|
| cs_probe | A | ordered (2026-11-20) | 0 | - | - | - | [cs_probe_revA.md](cs_probe_revA.md) |
| demo5v | B | built (2026-12-11) | 13 | 2026-12-12 | PASS | 1 | [demo5v_revB.md](demo5v_revB.md) |
| pi_ups_comms | B | built (2026-11-06) | 14 | 2026-11-14 | PASS | 0 | [pi_ups_comms_revB.md](pi_ups_comms_revB.md) |

How the reports are made: the PCB playbook's `pipeline/engine/hw_tests.py` reads each board folder's `HW_TESTS.json` (the tests, written by `python pipeline/pcb.py <board dir> test-report add ...`, by the arrival scorer, or by hand) and the board's files. Never edit a report: record the test and run it again.

Every report and this index: `python <playbook>/pipeline/engine/hw_tests.py repo <this repository> --branches` (after `git fetch origin`: boards whose design is still on another branch are read from git and marked so).
One board: `python <playbook>/pipeline/pcb.py <board dir> test-report`.

