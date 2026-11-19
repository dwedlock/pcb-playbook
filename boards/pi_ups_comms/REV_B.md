# mother_hat rev B: no HotRod parts

Rev B is rev A with its two TI HotRod chips replaced: U3, the 2S charger, and U5, the 5 V buck. A HotRod package has every
joint under the body, so a home-built board cannot be inspected or touched up. Both replacements are QFNs with their pins at
the edge (the LM73606 has wettable flanks); only the centre ground pad is hidden. Everything else stays as rev A
(`README_revA.md`): outline, layer stack, connectors, input protection, INA226, radios, header, LEDs.

Rev A as ordered is commit `ed446e2` on this repo. Its fab files stay in `fab/`.

## Decisions

| Date (2026) | Decision | the owner's words / source |
|---|---|---|
| 10-26 08:52Z | Replace U5 with a QFN or leaded part. | "Can you have a look at replacing U5 with something that is a QFN or legged IC. A QFN I can touch up and inspect with tools I have, the hotrod package was not a good design choice for at home manufacture." |
| 10-26 09:10Z | No TI HotRod parts on any board. U5 becomes the LM73606RNPR recommended in the U5 investigation. | "very good, please get all of the threads to change their TI HotRod chips. It doesnt go down well." |
| 10-26 09:33Z | U3 becomes the BQ24133RGYR (standalone charger), not the BQ25713 (I2C charger, about 25 more parts). | Decision card "Pick the charger to replace the BQ25798 in mother hat rev B": BQ24133 (standalone). |
| 10-26 | Charge 2.1 A, input limit 3.0 A, charger OVP 16.8 V, 9.3 h safety timer (values below). | Claude's call: one resistor each, flagged at gate A. |
| 10-26 | Keep rev A's layer stack (playbook rule 9's new stack is not applied): rev B only swaps two areas. | Claude's call, flagged at gate A. |
| 10-26 20:43Z | Gate A approved with the open items at their defaults (rev A stack, 2.1 A charge, STAT LED only, KiCad RGY land pattern). | "mother_hat gate A approved 5c44a044" |
| 10-30 05:55Z | Gate A re-approved (C30 moved 0.3 mm) and gate B approved, open items at their defaults (pours filled at finish, test scripts updated before fab). | "mother_hat gate A approved ea9c8218, gate B approved 42571be2" |

## What changes

| Ref | Rev A | Rev B |
|---|---|---|
| U3 | BQ25798RQMR, HotRod VQFN-29, I2C 0x6B, buck-boost NVDC | BQ24133RGYR, VQFN-24 3.5 x 5.5 mm with thermal pad, standalone, adapter/battery selector |
| Q3 (new) | - | AO4884 dual N-FET: ACFET + RBFET between VIN_EF and SYS |
| Q4 (new) | - | AO4407A P-FET: BATFET, pack to SYS when there is no adapter |
| R44, R45 (new) | - | 10 mOhm WSL2512 shunts on Kelvin footprints: RAC (input current) and RSR (charge current) |
| L1 | 1.0 uH IHLP2525CZER1R0M01 | 3.3 uH IHLP2525CZER3R3M01 (same footprint) |
| U5 | LM61495RPHR, HotRod VQFN-16 | LM73606RNPR, WQFN-30 6 x 4 mm, wettable flanks |
| L2 | 0.82 uH SRP7028A-R82M (none at JLC) | 1.0 uH IHLP2525CZER1R0M01 (rev A's L1 part) |
| SYS, buck input caps | 25 V | 50 V: SYS now follows the 12 V input, up to 16.8 V |

SYS is the adapter (VIN_EF) when OVPSET sees it as valid, otherwise the pack through Q4. On rev A it sat at 7-8.4 V. The
LM73606 takes up to 36 V. Between 16.8 and 19 V input (the eFuse OVP) the hat runs from the pack and does not charge.

The Pi loses the charger's I2C registers and the boot writes (IINDPM, ICHG, PFM_FWD_DIS, watchdog). The INA226 still reads
pack volts and amps. STAT drives the LED only: no spare Pi GPIO was free. `test/hat_spec.py`, `hat_selftest.py` and
`sim_selftest.py` still describe the BQ25798 and get updated before the fab package.

## Settings (all from the datasheets' equations)

| Setting | Parts | Value |
|---|---|---|
| Charge voltage | U3 CELL floating | 8.4 V (2 cells x 4.2 V) |
| Charge current | R6 100k / R7 14.7k from VREF, RSR R45 10 mOhm | VISET 0.423 V -> 2.1 A; precharge and termination 0.21 A |
| Input current limit (DPM) | R11 100k / R37 22.1k, RAC R44 10 mOhm | VACSET 0.597 V -> 3.0 A (rev A's IINDPM); charging backs off first |
| Adapter window | R38 1M / R39 105k from VIN_EF | valid 5.3-16.8 V (OVPSET 0.5 / 1.6 V) |
| Safety timer | C12 100 nF | 9.3 h (5.6 min/nF; TI allows 1-10 h). A pack over about 14 Ah may time out before full |
| Pack temperature | R8 5.23k / R9 30.1k from VREF, 103AT NTC on J3 | 0-45 C window (TI fig 10-1); R10 (10k stand-in) not fitted |
| Q3 turn-on | R40/R41 4.02k, R42 499k, C20 4.7 nF, C21 47 nF | ~13 V/ms, about 1 A into SYS (TI EVM values) |
| Buck output | R17 41.2k / R18 10k | 5.15 V (VFB 1.006 V) |
| Buck frequency | R15 17.4k | 2.2 MHz forced PWM (SYNC/MODE tied to VCC). R15 must be fitted: RT open gives 500 kHz, the AS3935's band |
| Buck soft start | SS/TRK open | internal 3.5-6.3 ms |

## Reference designators

Every rev A part that stays keeps its number (188 parts). Parts that stay in the charger area keep theirs too: L1, D2, R8-R10,
R12, R13, C15, C17-C19, C23-C25. The freed charger numbers are reused for new parts (R5-R7, R11, C7-C14, C16, C20-C22), new
parts beyond those take Q3, Q4 and R37-R45, and C26, C27, TP2 and R19 are unused. R15, reserved on rev A, is now RT.
`design.py` gives these designators explicitly and resets its counters after the charger section.

## Footprints

- LM73606: `mother_hat:LM73606_RNP0030A_WQFN-30`, built by `scripts/extract_lm73606_fp.py` from TI's example board layout
  (datasheet page 52) and stencil (page 53, eight exposed-pad openings, 74 % coverage).
- BQ24133: KiCad's `Texas_RGY_R-PVQFN-N24_EP2.05x3.1mm`, which cites TI's BQ24133 datasheet. TI's current datasheet
  (SLUSAF7D) and package sheet (MPQF143E) no longer carry the RGY land pattern drawing, so it was checked against the pinout
  and package outline only.
- RAC and RSR: `mother_hat:R_WSL2512_Kelvin_4pad_7m-500m` (Vishay's 7 mOhm-0.5 Ohm land pattern, split like rev A's R14).

## Placement (gate A)

Only the power area is placed again; everything else keeps rev A's exact position (134 parts unchanged, 40 moved, 43 new or
changed: `gateA/renders/placement_changes.csv`). U3 sits at the centre with R44 (RAC) on its right and R45 (RSR) on its left,
L1 below it; Q3 sits between the eFuse and the charger, Q4 below R45; U5 sits above and left of U3 with L2 above it. To make
room the eFuse group (U2, C3, C5, C6, R1-R4) moved right, D11 moved onto the eFuse output and U8 moved up 6 mm.

- C11, C17 (1 uF) and C30 (2.2 uF) are 0402 so the BATDRV/OVPSET/ACSET vias and the VCC cap fit at their pins.
- R44 and R45 have their ends set so each Kelvin sense pad sits at the end it senses: R44 pin 1 SYS, 2 ACN, 3 ACP, 4 VIN_AC;
  R45 pin 1 BAT, 2 SRN, 3 SRP, 4 CHG_L.
- The parts table with JLC codes and stock is `gateA/PARTS_revB.csv`; open items with the defaults are in
  `gateA/GATE_A_REVIEW.md`.

## Gates

Placing the two areas again re-opens gate A; routing their power re-opens gate B. Both need the owner's typed approval.

| Gate | State |
|---|---|
| Schematic, netlist check, ERC | Pass 2026-10-26: 682 pins in 135 nets, ERC 0 errors 0 warnings |
| A (parts, library, placement) | **Approved** 2026-10-26 20:43Z ("mother_hat gate A approved 5c44a044"); re-opened at gate B (C30 moved 0.3 mm) and **re-approved** 2026-10-30 05:55Z as `ea9c8218` (`APPROVALS.json`, `gateA/`) |
| B (power routing) | **Approved** 2026-10-30 05:55Z: "mother_hat gate A approved ea9c8218, gate B approved 42571be2" (`APPROVALS.json`, `gateB/`) |
| Routing and finish gates | **All 7 pass** 2026-10-30 (`gates.json`, board sha256 `5452bfdfef1b`): DRC 0 errors / 0 unconnected / 0 parity, power paths, via in pad, ERC, spec vs PCB pad nets, simulated Pi self-test, mutation test. Gate B copper kept: 417 of 417 items (`canon.py --kept`) |
| Fab package | Built 2026-10-30 in `fab/revB/` (gerbers zip, drill, pos, BOM, STEP, IPC-2581, ODB++, PDFs, shopping list and carts). **Ordered** by the owner from JLCPCB 2026-10-31: 5 PCBs, 2 Economic-assembled, US$251.70 before shipping (`jlc/JLC_QUOTE_20261031.md`) |

## Routing (2026-10-30, in the cloud)

`scripts/route.py 12` then `scripts/after_route.sh --fresh` (Linux twins of the PowerShell scripts: `after_route.sh`,
`make_fab.sh`; KiCad only, no KiCad 6 / Altium copy). Run with **Freerouting 2.4.1** (`FREEROUTING_JAR`), the version rev A used:
2.5.0 left 19 connections open and the repair's long detours made 23 DRC errors; 2.4.1 left 5. Two routing-only changes:

- `preroute.SIG_ROUTES`: U3 pins 17-19 (ACSET, OVPSET, BATDRV) escape to three staggered vias between the pins and C17.
  Freerouting left one of them open on every run.
- `route.patch_dsn`: J4's pads are 0.1 mm larger on the inner layers in the router's copy, so its vias keep JLC's 0.30 mm from a
  via hole to the header's inner pad copper (one via sat at 0.294 mm).

Result: 1470 tracks, 464 vias before the repair; the repair closed 6 short gaps (+3V3_H, +5V, the eFuse divider top on
VIN_D, the AVCC/OVPSET feed on VIN_EF, CHG_ACDRV). Signal vias stay 0.55/0.3 mm like rev A, so the board needs no
small-hole price tier. `power_pours.py` keeps corridors only for rails whose pads did not move.

Power check on the routed board: every path passes, worst via 1.21 A of 1.5 A (SYS, battery FET to buck).

The STEP and 3D renders use KiCad's stock models fetched from kicad-packages3D. Six have no stock model there (U2's HTSSOP-20,
a QFN-16, the J1/J2 Micro-Fit, J3's JST PH, F1, the GNSS) and the modules have none either, so those parts are missing from
`fab/revB/mother_hat_revB.step`.


## Arrival (2026-11-03, before the boards came)

- **R3 and R18 are not in the JLC order.** `scripts/make_bom.py` grouped parts by value, so R3, R10 and R18 (all 10k 1%
  0402) shared one line, and R10 being DNP marked the whole line DNP; `jlc/make_jlc.py` then left all three out. R3 is the
  eFuse's UVLO/OVP divider bottom (without it U2 stays off and its UVLO/OVP pins see 12 V); R18 is the 5 V buck's feedback
  divider bottom (without it +5V_BUCK sits near 1 V). The owner fits both by hand on each assembled board **before first
  power**: they lead the arrival sheet's "fit before power" list and are on his fit list. The ordered files in
  `fab/revB/` stay as ordered (they are the record); `make_bom.py` now keys its lines on DNP too and stops if the DNP
  marks differ from the design's.
- **Arrival check:** `inspect.json` here drives the playbook's `pipeline/engine/arrival.py`, which writes `arrival/`: the
  camera checklist, probe points with power-off resistance and first-power voltage ranges, and the maps. Procedure:
  playbook `docs/10-arrival-inspection.md`. Its orphan check (every fitted part is in the fab BOM or on the owner's fit
  list) is what found R3 and R18.
