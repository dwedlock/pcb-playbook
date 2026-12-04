# demo5v gate R (final copper) review sheet

Approval hash `0ac5fcd31cfe944717f9bc714d6b06240288179d831147e3dde06372bde7fc0f`, built on gate B `8905dccdc9b6`.

Answer each item OK, change or question (by number), then approve in typed words:

    demo5v gate R approved 0ac5fcd3, items 1 to 22 OK

| # | Item | Answer |
| --- | --- | --- |
| 1 | Layer F.Cu: 981 track segment(s) (gateR/demo5v_layers.pdf) | |
| 2 | Layer In1.Cu: 0 track segment(s) (gateR/demo5v_layers.pdf) | |
| 3 | Layer In2.Cu: 189 track segment(s) (gateR/demo5v_layers.pdf) | |
| 4 | Layer B.Cu: 180 track segment(s) (gateR/demo5v_layers.pdf) | |
| 5 | Vias: 559 | |
| 6 | the owner's hand-routed copper kept: 45 item(s) in hand_routes.json (keep, revert or fix each) | |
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
| 19 | Finish gate inner GND fill and stitching poured (board.py INNER_GND_FILL): PASS | |
| 20 | Copper style, every track: PASS | |
| 21 | Parts the owner supplies or fits: consigned none; hand-fit none | |
| 22 | IPC R5, copper balance: 0 mirrored layer pair(s) lopsided; L1_Top_Signal_Parts 70% / 82%, L2_GND 93% / 85% (gateR/IPC_REVIEW_R.md) | |
