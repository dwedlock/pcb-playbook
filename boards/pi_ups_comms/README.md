# Raspberry Pi UPS and Communications (working name `mother_hat`) rev B

**Status: built, bring-up under way** (2026-11). Five boards were made and two assembled. Board 1 has passed its
self-test with every fitted part answering; the items still open are listed in `BRINGUP_mother_hat_revB.md`. It is not
verified yet.

A Raspberry Pi 5 HAT+ that keeps the Pi running through power cuts and gives it radios:

- 12 V in, with a fuse, reverse-polarity FET, TVS and an eFuse (under and over-voltage cut-off);
- a 2S lithium pack charger with adapter / battery selection (BQ24133), so the Pi rides through a supply dip;
- a 5.1 V, 5 A buck (LM73606) feeding the Pi through an ideal-diode ORing FET, and a 3.3 V rail for the radios;
- pack voltage and current monitor (INA226 on a Kelvin shunt);
- Bluetooth LE Audio module (BL5340PA), LoRa module (ME25LS03, SX1262), GNSS (SAM-M10Q), lightning sensor (AS3935),
  eight SK6812 status LEDs.

65 x 84 mm, 6 layers, about 210 footprints (test pads included), JLCPCB.

**This board predates the pipeline in `pipeline/`.** It was made with its own one-off scripts (`scripts/`), the ones
the first lessons in `docs/02` came from. They are published as a record, not as a starting point: start a new board
with `pipeline/new_board.py`.

## What is here

| Path | What |
|---|---|
| `REV_B.md` | what rev B changed from rev A and why (two chips with hidden joints replaced), with the design values |
| `BRINGUP_mother_hat_revB.md` | the bring-up log: every fault found on board 1 and how it was fixed |
| `scripts/design.py` | the single source for parts and nets; the other scripts generate and check everything else |
| `mother_hat.kicad_*`, `mother_hat.net`, `mother_hat.pretty/` | the KiCad 10 project |
| `fab/revB/` | Gerber and drill zip, BOM, pick-and-place, schematic and layer PDFs, STEP; `jlc/` holds the assembly BOM and CPL |
| `test/` | the Pi-side self-test, its spec, a simulation of it against the netlist, and a mutation test |
| `arrival/` | the check sheet used on the boards before first power |
| `gates.json` | the seven gates of `scripts/after_route.sh`, run on the files here |

## Read before you rely on it

- **`KNOWN_ISSUES.md`** lists what is already known to be wrong or untidy on this revision.
- **[`DISCLAIMER.md`](../../DISCLAIMER.md) applies.** This board charges a lithium pack and handles up to 5 A. It is not
  certified, and nothing here is professional advice. Follow your local rules and get qualified review before building it.
- **How this copy differs from the built boards.** The built boards carry a private project name on the bottom silk
  and in the title block. Here the bottom silk reads "Pi UPS + Comms rev B" and the title block is neutral. Nothing else
  changed: all six copper layers, both masks, both paste layers, the top silk, the outline and the drill files are
  identical to the files the boards were made from, and the pick-and-place file is byte for byte the same.
- **The assembly BOM that was ordered had a fault:** it marked R3 and R18 as not fitted (they were grouped with R10,
  which really is not fitted), so the fab left them off and they were fitted by hand. `fab/revB/mother_hat_revB_bom.csv`
  here is regenerated and correct; `fab/revB/jlc/mother_hat_revB_jlc_bom.csv` is the file as ordered. Check both before
  you order.
- **Faults found in bring-up so far** (all on hand-fitted or reworked joints, none in the copper): a solder bridge under
  the GNSS module, twice; one unsoldered Kelvin sense pad; one module joint needing reflow. The GNSS module's patch
  antenna soaks up hot-air heat, so later boards use a GNSS module with an external antenna.
- **Not tested yet:** charging at full current, the two radio modules (chip IDs over SWD), GNSS PPS, the LEDs.
- The documents mention files that are not published (rev A's README and review checklist, vendor datasheet extracts in
  `ref/`, gate folders). Some scripts need those to run.

Hardware files: CERN-OHL-P v2. Scripts: MIT. Text: CC BY 4.0 (`LICENSE.md` at the top of the repository).
