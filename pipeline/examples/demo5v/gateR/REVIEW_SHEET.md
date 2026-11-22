# demo5v gate R (final copper) review sheet

Approval hash `97ef76e89867581b193954ccfbbad3ff392b8cf789802c4dfc8b02cede906e0e`, built on gate B `d046f8e3d9f8`.

Answer each item OK, change or question (by number), then approve in typed words:

    demo5v gate R approved 97ef76e8, items 1 to 21 OK

| # | Item | Answer |
| --- | --- | --- |
| 1 | Layer F.Cu: 851 track segment(s) (gateR/demo5v_layers.pdf) | |
| 2 | Layer In1.Cu: 0 track segment(s) (gateR/demo5v_layers.pdf) | |
| 3 | Layer In2.Cu: 192 track segment(s) (gateR/demo5v_layers.pdf) | |
| 4 | Layer B.Cu: 170 track segment(s) (gateR/demo5v_layers.pdf) | |
| 5 | Vias: 564 | |
| 6 | the owner's hand-routed copper kept: 43 item(s) in hand_routes.json (keep, revert or fix each) | |
| 7 | Finish gate DRC (0 errors, 0 unconnected, 0 schematic parity errors): PASS | |
| 8 | Finish gate schematic ERC (0 errors): PASS | |
| 9 | Finish gate power gate (every path; trace heating, IPC check 5): PASS | |
| 10 | Finish gate via-in-pad (via_in_pad.py; IPC-4761): PASS | |
| 11 | Finish gate small-chip thermal balance (tombstone.py; IPC-7351): PASS | |
| 12 | Finish gate stencil and exposed-pad paste (paste_check.py; IPC-7525, IPC-7093): PASS | |
| 13 | Finish gate impedance lines: width, reference plane, vias (ref_plane.py; IPC-2141A): PASS | |
| 14 | Finish gate keep-outs and screw heads (keepout_check.py): PASS | |
| 15 | Finish gate approved gate B copper kept (canon.py --kept): PASS | |
| 16 | Finish gate copper style (copper_style.py): PASS | |
| 17 | Finish gate every track H/V/45 (copper_style.py --layers all --nets .): PASS | |
| 18 | Finish gate no stub, overshoot or doubled track in the routed copper (track_tidy.py --check): PASS | |
| 19 | Copper style, every track: PASS | |
| 20 | Parts the owner supplies or fits: consigned none; hand-fit none | |
| 21 | IPC R5, copper balance: 0 mirrored layer pair(s) lopsided; L1_Top_Signal_Parts 73% / 83%, L2_GND 94% / 86% (gateR/IPC_REVIEW_R.md) | |
