# demo5v rev B fab package

Only the owner orders. Nothing here has been uploaded or ordered.

## Made from

- Board: `demo5v.kicad_pcb` (routed), gate A `1aa824c34beb5d236eebcc911db22bed2b2b992404819fdcd771c32faea7cc93` (approved)
- Gate B copy: `d046f8e3d9f8be6263c1cb58c41dfa17a148d0133b6f79fa3d8f628eb27fbe91` (approved)

## Final DRC (full, schematic parity)

- errors: 0
- unconnected items: 0
- schematic parity: 0 error(s), 154 warning(s) (footprint fields such as MPN not copied from the symbols, fiducials not in the schematic)

## Finish gates (gates.json)

- DRC (0 errors, 0 unconnected, 0 schematic parity errors): PASS
- schematic ERC (0 errors): PASS
- power gate (every path; trace heating, IPC check 5): PASS
- via-in-pad (via_in_pad.py; IPC-4761): PASS
- small-chip thermal balance (tombstone.py; IPC-7351): PASS
- stencil and exposed-pad paste (paste_check.py; IPC-7525, IPC-7093): PASS
- impedance lines: width, reference plane, vias (ref_plane.py; IPC-2141A): PASS
- keep-outs and screw heads (keepout_check.py): PASS
- approved gate B copper kept (canon.py --kept): PASS
- copper style (copper_style.py): PASS
- every track H/V/45 (copper_style.py --layers all --nets .): PASS
- no stub, overshoot or doubled track in the routed copper (track_tidy.py --check): PASS
- board SHA-256 a53ff6e0d9fd2f35f1c33a93d81665eb92a01ba2168ca4fe8965930dd3f959e0

Built with KiCad 10.0.8, Freerouting 2.5.0, Java 25.0.5.0.3, playbook 0fcaf06+changes.

## Order-day settings (JLCPCB)

- 70 x 45 mm, 4 layers, 1.6 mm, JLC standard stack (engine/stackup4.py), HASL lead-free
- assembly: Economic PCBA, top side only, one reflow (smallest part 0603, finest pitch 0.5 mm)
- J2 (2-way screw terminal) is through-hole: JLC hand-solders it; J3 is not fitted
- surface finish: as the settings above say, on the order form; the KiCad stack-up field still says HAL lead-free (the stack-up module's default), which no fab file carries
- CPL: Fabrication Toolkit output with "Apply automatic translations" ticked (the footprints' FT fields from jlc_cpl.py; `cpl_check.csv` checks every row against the part's EasyEDA pads)
- run the full DRC and the stock check (stock_check.py) again on order day

## Consigned parts (the owner supplies them to JLC)

- none

What the owner buys (consigned, hand-fit, not stocked at the fab): `SHOPPING_LIST.md`, with BOM upload files for DigiKey, Mouser and LCSC.

## BOM: 56 lines (jlc/bom.csv)

## Files

- `IPC_REVIEW_FAB.json`
- `IPC_REVIEW_FAB.md`
- `SHOPPING_LIST.md`
- `arrival`
- `cpl_check.csv`
- `demo5v.step`
- `demo5v_bottom.png`
- `demo5v_layers.pdf`
- `demo5v_schematic.pdf`
- `demo5v_top.png`
- `drc_final.json`
- `drc_final.rpt`
- `gates.json`
- `jlc`
- `paste_check.json`
- `shopping_digikey.csv`
- `shopping_lcsc.csv`
- `shopping_mouser.csv`
