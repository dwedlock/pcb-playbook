# Sense bench probe (`cs_probe`) rev A

**Status: built, most functions tested, rest in progress** (ordered 2026-11-20, arrived 2026-12-11). The files in `fab/jlc/` are the ones
sent to the fab. Do not build from this until its status says verified, unless you are ready to find its faults yourself.

A pocket bench tool that an AI assistant drives from a phone over Bluetooth, for checking other boards:

- a multimeter (up to 50 V) with a slow scope;
- a 16-channel logic analyser;
- an I2C / SPI / UART / 1-Wire / GPIO tool with a 1 to 5 V target supply;
- an SWD programmer;
- an "is something sending" check for BLE, Wi-Fi, LoRa and 433 MHz;
- a USB-C pass-through tester (power, power cycling, enumeration, serial, flashing, PD).

An ESP32-S3 module (phone link, radio, USB host) talks over SPI to an RP2350B (capture and the bus engine).
184 x 86 mm, 8 layers, about 620 placed parts on the top side, 190 BOM lines, JLCPCB Standard assembly.

It is the largest board the pipeline has taken from scope to a fab package: gates A and B approved by the owner, every
finish gate passing (`fab/gates.json`), no connection left for hand routing. One independent schematic review found no
wiring error; its corrections were made before the order (`DESIGN_NOTES_revA.md`, "Review corrections").

## What is here

| Path | What |
|---|---|
| `SCOPE_cs_probe.md` | the scope and must-haves the owner answered |
| `DESIGN_NOTES_revA.md` | what the schematic and placement do and why, block by block, with datasheet references |
| `REV_B_WISHLIST.md` | what is already known to be worth changing |
| `board.py`, `scripts/` | the sources: settings, every part and net (`design.py`), placement, symbols, footprints |
| `cs_probe.kicad_*`, `cs_probe.net`, `cs_probe.pretty/` | the KiCad 10 project generated from the sources (open `cs_probe.kicad_pcb`) |
| `fab/jlc/` | the Gerber and drill zip, BOM and pick-and-place prepared for the order |
| `fab/` | the fab package's own README (order-day settings, gate results), schematic PDF, renders, shopping lists, the arrival check sheet |
| `HW_TESTS.json`, `KNOWN_ISSUES.md` | every hardware test on board 0003 and every known fault (K1 to K20); the report is in `Hardware Test Reports/` |
| `arrival/`, `bench/` | the arrival scores and photos, and the bench days with their console logs |
| `firmware/` | the bring-up firmware: a self-test of every part for the ESP32-S3 and the RP2350, a bench mode with a Wi-Fi page, prebuilt images and the Web Serial test page (`firmware/README.md`) |

## Read before you rely on it

- **`KNOWN_ISSUES.md`** lists what is already known to be wrong or untidy on this revision.
- **[`DISCLAIMER.md`](../../DISCLAIMER.md) applies:** this is not a certified product or professional advice. Follow your
  local electrical and licensing rules and get qualified advice before building or selling anything from it.
- **Unproven until its bring-up is finished.** Measurements so far are in `HW_TESTS.json` and the Hardware Test Reports. `REV_B_WISHLIST.md` lists known weak spots, for
  example a supply above 23 V that makes contact badly at USB-C IN.
- **It measures up to 50 V and switches power to a device under test.** Treat it as a design to study.
- **Not everything is published.** The gate folders (frozen copies, review sheets, the approvals record), the run
  logs and the market notes stay private; documents here still mention them. The hashes in `fab/README.md` and
  `fab/gates.json` are those of the private originals: the board and schematic here differ from them in one line, the
  title block's company field, which is blank. The Gerber zip is byte for byte the one in the order package.
- **The sources do not rebuild on their own yet.** `board.py` borrows footprints from a sibling board (`FP_LIBS`) that
  is not published. The board file carries every footprint it uses, so KiCad opens it complete.
- Three parts are fitted by hand after assembly (D3, D4, D11); `fab/README.md` says why.

Hardware files: CERN-OHL-P v2. Scripts: MIT. Text: CC BY 4.0 (`LICENSE.md` at the top of the repository).
