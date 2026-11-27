# demo5v rev B fab package

Only the owner orders. Nothing here has been uploaded or ordered.

## Made from

- Board: `demo5v.kicad_pcb` (routed), gate A `20f13e38904cc3bf472109a77a762834db02c6c4f15ed9af491330aa621b74f4` (approved)
- Gate B copy: `8905dccdc9b625751567ad543e16116d794b010492633f65d34c2cdbe9fad4b0` (approved)
- Gate R (final copper): `0ac5fcd31cfe944717f9bc714d6b06240288179d831147e3dde06372bde7fc0f` (approved)

## Final DRC (full, schematic parity)

- errors: 0
- unconnected items: 0
- schematic parity: 0 error(s), 154 warning(s) (footprint fields such as MPN not copied from the symbols, fiducials not in the schematic)
- warnings: 113 (connection_width 109, silk_edge_clearance 1, via_dangling 3; each one is listed in `drc_final.rpt`)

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
- inner GND fill and stitching poured (board.py INNER_GND_FILL): PASS
- board SHA-256 988d1459d4ea8037c87f7ffe2d77bb4ba34f604992d706b0afa0a7b67f50dbfa

Built with KiCad 10.0.8, Freerouting 2.5.0, Java 25.0.5.0.3, playbook 891a85a.

## Order-day settings (JLCPCB)

- 70 x 45 mm, 4 layers, 1.6 mm, JLC standard stack (engine/stackup4.py), HASL lead-free
- assembly: Economic PCBA, top side only, one reflow (smallest part 0603, finest pitch 0.5 mm)
- J2 (2-way screw terminal) is through-hole: JLC hand-solders it; J3 is not fitted
- via option: 0.3mm/(0.4/0.45mm), the smallest hole on the board is 0.3 mm (no extra charge; the 0.2 and 0.25 mm options add a 4-wire test and a dearer laminate)
- quantity: 5 boards, all 5 assembled (the scope's 5 off)
- assembly remark: "Please solder the 4 USB-C shell legs on J1 (plated slots with no paste opening). J2 is a through-hole screw terminal: please hand-solder it with its wire entries facing the board edge. J3 is not fitted."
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
