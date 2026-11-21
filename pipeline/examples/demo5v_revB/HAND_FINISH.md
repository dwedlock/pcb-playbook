# demo5v: connections left for hand-finishing

Board `demo5v.kicad_pcb`. 2 open connection(s) after the routing stage (scripted lines, Freerouting, the A* finish). Positions: KiCad page mm, and board frame mm (origin at the board's lower-left corner, y up).
Route each in KiCad (interactive router, push and shove), keep its net class width and clearance, then rerun the finish stage, `python pipeline/pcb.py <board dir> finish` (DRC 0 / 0, power gate, layer rules).
Before routing, set KiCad's grid to 0.1 mm with fast grids of 0.05 and 0.025 mm (Alt+1, Alt+2); the 0.5 mm default doesn't match the parts. It is a KiCad-wide preference, set once per PC (playbook docs/01 section 0).

| # | Net | From | To | Board frame (from -> to) | Near | Suggested layer |
|---|---|---|---|---|---|---|
| 1 | /latch/OT_REF | Track [/latch/OT_REF] on L1_Top_Signal_Parts, length 1.9753  | Track [/latch/OT_REF] on L1_Top_Signal_Parts, length 0.3917  | (48.22, 27.97) -> (46.06, 27.83) | C33.1, C33.2, R50.2, R51.2 | L1 (short: stay on the parts layer) |
| 2 | CC1 | Track [CC1] on L1_Top_Signal_Parts, length 1.0000 mm | Pad 1 [CC1] of R9 on L1_Top_Signal_Parts | (8.25, 23.75) -> (27.94, 32.25) | J1.A5, R10.1, R9.1, U1.3 | L4_Bottom_Signal (B.Cu, horizontal): vias at both ends |

## DRC errors still on the board: 0


## Other finish gates that fail

- impedance lines: width, reference plane, vias (ref_plane.py; IPC-2141A)
- every track H/V/45 (copper_style.py --layers all --nets .)
- no stub, overshoot or doubled track in the routed copper (track_tidy.py --check)

## By net

- /latch/OT_REF: 1
- CC1: 1
