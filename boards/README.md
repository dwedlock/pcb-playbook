# Boards

Real boards made with this playbook, each with an honest status. A board is listed here before it is proven, so read
its status before you copy anything from it.

| Status | It means |
|---|---|
| **designed** | every gate passed and the fab package is built; nothing has been made |
| **ordered** | the files here are the ones sent to the fab; no board has been powered yet |
| **built** | assembled boards exist and bring-up is under way; faults found so far are in its bring-up log |
| **verified** | at least one board passed its whole bring-up checklist; the log is in its folder |

| Board | What it is | Layers, size | Status | Since |
|---|---|---|---|---|
| [`sense_probe`](sense_probe/) | a pocket bench probe an AI drives from a phone: meter, logic analyser, bus tool, SWD, USB-C tester | 8, 184 x 86 mm | built, most functions tested, rest in progress (arrived 2026-12-11) | 2026-11 |
| [`pi_ups_comms`](pi_ups_comms/) | Raspberry Pi UPS and Communications: a Pi 5 HAT+ with a 2S pack charger, 5 A supply, LoRa, Bluetooth, GNSS and a lightning sensor (made with the scripts that came before the pipeline) | 6, 65 x 84 mm | built | 2026-11 |
| [`demo5v`](../pipeline/examples/demo5v/) | the pipeline's worked example: a USB bench supply, 0 to 5 V, current limit, latched trip | 4, 70 x 45 mm | rev B built and tested on board 1 (self-test 34 of 34; four bench fault tests to come; 5 boards, all assembled, arrived 2026-12-11; gates S to R approved); rev A (3.3 V supply) replaced before ordering | 2026-11 |

"Verified" covers the functions its bring-up checklist tests, on the boards that were built, at room temperature. It is
not a certification, and it says nothing about your build. The Safety section of the top-level `README.md` applies to
every board here, and so does [`DISCLAIMER.md`](../DISCLAIMER.md): none of these boards is certified, and building one
is your own engineering responsibility under your local rules.

## Found something wrong?

Good. These boards are published as they are, small flaws included, and the first person to report a real one is
credited: [`FINDINGS.md`](FINDINGS.md).

## What a board folder holds

- `README.md`: what the board does, its status, and which files are sources;
- `KNOWN_ISSUES.md`: everything already known to be wrong or untidy on this revision. Every board has one, findings
  are added to it, and the next revision works through the list;
- the sources (`scripts/design.py`, `scripts/placement.py`, `board.py`) and the KiCad project generated from them;
- `fab/`: the files as ordered (Gerbers, drill, BOM, pick-and-place) with their checksums;
- the bring-up log, once boards exist;
- `HW_TESTS.json`: every hardware test run on the board, with its date and result. It writes the board's page in
  [`Hardware Test Reports`](../Hardware%20Test%20Reports/README.md) at the top of this repository, which says "none yet"
  until a board has been built.

Board files are hardware designs under CERN-OHL-P v2; their scripts are MIT (`LICENSE.md`).
