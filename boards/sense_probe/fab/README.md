# cs_probe rev A fab package

Only the owner orders. Nothing here has been uploaded or ordered.

## Made from

- Board: `cs_probe.kicad_pcb` (routed), gate A `49538319792d81fb75a11230833f6af9015229c6b2246f9b7187153967d9d324` (approved)
- Gate B copy: `25fb08e50f359719bb1cae683ace0efc007e7ef70c56e5cc41c722e5c31c61ae` (approved)

## Final DRC (full, schematic parity)

- errors: 0
- unconnected items: 0
- schematic parity: 0 error(s), 202 warning(s) (footprint fields such as MPN not copied from the symbols, fiducials not in the schematic)

## Finish gates (gates.json)

- DRC (0 errors, 0 unconnected, 0 schematic parity errors): PASS
- schematic ERC (0 errors): PASS
- power gate (every path; trace heating, IPC check 5): PASS
- layer rules (check_layer_rules.py): PASS
- via-in-pad (via_in_pad.py; IPC-4761): PASS
- small-chip thermal balance (tombstone.py; IPC-7351): PASS
- stencil and exposed-pad paste (paste_check.py; IPC-7525, IPC-7093): PASS
- impedance lines: width, reference plane, vias (ref_plane.py; IPC-2141A): PASS
- keep-outs and screw heads (keepout_check.py): PASS
- approved gate B copper kept (canon.py --kept): PASS
- copper style (copper_style.py): PASS
- every track H/V/45 (copper_style.py --layers all --nets .): PASS
- no stub, overshoot or doubled track in the routed copper (track_tidy.py --check): PASS
- board SHA-256 72514cf9bf65e138427b724c8198a509b53f1f84dcb70d0e40cd782dabead0f6

Built with KiCad 10.0.8, Freerouting 2.5.0, Java 25.0.5.0.3, playbook a389992.

## Order-day settings (JLCPCB)

- 184 x 86 mm, 8 layers, 1.6 mm (engine/stackup8.py; confirm JLC's exact 8-layer build, outer 3313 prepreg, in its impedance calculator on order day): L1 signal + parts, L2 solid GND, L3 signal (H), L4 signal (V), L5 power islands, L6 signal (H), L7 signal (V), L8 signal
- ENIG, green mask, white silk; IPC class 2
- vias epoxy filled and capped (JLC: free on 6 layers and up; IPC check 1, docs/11)
- assembly: Standard PCBA, top side only, one reflow, by JLC (U7, the ESP32-S3 module, and D26, the WS2812B-2020 LED, are Standard-only; tick baking for D26, MSL 5); the banana sockets J9 to J11, the XT30 J5 and the probe header J16 as through-hole, hand-soldered by JLC after reflow. The owner solders only D3, D4 and D11 (below) and plugs in the screen panel (its ribbon into J15) and the battery (J2)
- edge rails: 5 mm on the left and right edges only, mouse bites, no tab beside J5, J4 or J3 on the right edge (24.5-37.9, 44.9-54.0 and 60.0-69.0 mm down from the top-right corner); none on the top edge (the J9 to J11 barrels overhang it by 14 mm) or the bottom edge (U7's antenna end, J1, J2 and J8); JLC adds its fiducials on the rails (FID1 to FID3 sit 1.5 to 2.0 mm from the edge)
- PCBA remark: the banana sockets J9 to J11 overhang the top edge by 14 mm by design; please solder the 12 USB-C shell legs on J1, J3 and J4 (they have no paste opening); please bake D26
- D3, D4 and D11 (TVS2200DRVR, C523793): JLC had 4 on 2026-11-13 and 15 are needed for 5 boards, so its line is left unticked on JLC's BOM page and the owner fits the three by hand on arrival (the owner 2026-11-07, the cart of that day); if JLC has 15 or more on order day, tick the line instead
- surface finish: ENIG (the board's stack-up)
- CPL: Fabrication Toolkit output with "Apply automatic translations" ticked (the footprints' FT fields from jlc_cpl.py; `cpl_check.csv` checks every row against the part's EasyEDA pads)
- run the full DRC and the stock check (stock_check.py) again on order day

## Consigned parts (the owner supplies them to JLC)

- none

What the owner buys (consigned, hand-fit, not stocked at the fab): `SHOPPING_LIST.md`, with BOM upload files for DigiKey, Mouser and LCSC.

## BOM: 190 lines (jlc/bom.csv)

## Files

- `IPC_REVIEW_FAB.json`
- `IPC_REVIEW_FAB.md`
- `SHOPPING_LIST.md`
- `arrival`
- `cpl_check.csv`
- `cs_probe.step`
- `cs_probe_bottom.png`
- `cs_probe_ibom.html`
- `cs_probe_layers.pdf`
- `cs_probe_schematic.pdf`
- `cs_probe_top.png`
- `drc_final.json`
- `drc_final.rpt`
- `gates.json`
- `jlc`
- `paste_check.json`
- `shopping_digikey.csv`
- `shopping_lcsc.csv`
- `shopping_mouser.csv`
