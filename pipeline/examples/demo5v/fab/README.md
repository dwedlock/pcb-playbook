# demo5v rev A fab package

Only the owner orders. Nothing here has been uploaded or ordered.

## Made from

- Board: `demo5v.kicad_pcb` (routed), gate A `42a0df6d647f35ffb35705686ff649644d9f940002dc879e236f8d71bf6bf285` (approved)
- Gate B copy: `94150e0e1df5366c73c79612aa3bb3bb1cb07b8d56d4fd8f274a52d7a152fa2a` (approved)

## Final DRC (full, schematic parity)

- errors: 0
- unconnected items: 0
- schematic parity: 0 error(s), 16 warning(s) (footprint fields such as MPN not copied from the symbols, fiducials not in the schematic)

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
- board SHA-256 580ac544c045a2605e4098f90a2e4efae0d067e91ea863770c321438d9b0c710

Built with KiCad 10.0.8, Freerouting 2.5.0, Java 25.0.5.0.3, playbook 88e44c9+changes.

## Order-day settings (JLCPCB)

- 30 x 22 mm, 2 layers, 1.6 mm, JLC standard stack (engine/stackup2.py)
- assembly: Economic PCBA, top side only, one reflow (smallest part 0402, finest pitch 0.5 mm on J1)
- J2 (1x4 2.54 mm header, C124378) is through-hole: JLC hand-solders it (4 joints a board, THT fee)
- PCBA remark: "Please solder the 4 USB-C shell legs on J1 (plated holes with no paste opening)."
- nothing overhangs the outline (J1's mouth is flush with the left edge); nothing to source first
- surface finish: HAL lead-free (the board's stack-up)
- CPL: Fabrication Toolkit output with "Apply automatic translations" ticked (the footprints' FT fields from jlc_cpl.py; `cpl_check.csv` checks every row against the part's EasyEDA pads)
- run the full DRC and the stock check (stock_check.py) again on order day

## Consigned parts (the owner supplies them to JLC)

- none

What the owner buys (consigned, hand-fit, not stocked at the fab): `SHOPPING_LIST.md`, with BOM upload files for DigiKey, Mouser and LCSC.

## BOM: 9 lines (jlc/bom.csv)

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
