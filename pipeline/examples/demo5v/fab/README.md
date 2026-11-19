# demo5v rev A fab package

Only the owner orders. Nothing here has been uploaded or ordered.

## Made from

- Board: `demo5v.kicad_pcb` (routed), gate A `7c78047974bf90c8308e7ba75f3593255a2d75ee520615a1f4de98dabfe9566b` (approved)
- Gate B copy: `577ff87a5590db482920d237175590e5136941fbed44a7d3a8ee1685b5c274e6` (approved)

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
- board SHA-256 ed1c376fd3e23751383dbeb95d613e9bc853b6383216d8393bf0a398c91a7434

Built with KiCad 10.0.8, Freerouting 2.5.0, Java 25.0.5.0.3, playbook c49cc64.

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
