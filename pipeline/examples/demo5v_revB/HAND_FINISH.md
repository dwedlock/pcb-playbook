# demo5v: connections left for hand-finishing

Board `demo5v.kicad_pcb`. 0 open connection(s) after the routing stage (scripted lines, Freerouting, the A* finish). Positions: KiCad page mm, and board frame mm (origin at the board's lower-left corner, y up).
Route each in KiCad (interactive router, push and shove), keep its net class width and clearance, then rerun the finish stage, `python pipeline/pcb.py <board dir> finish` (DRC 0 / 0, power gate, layer rules).
Before routing, set KiCad's grid to 0.1 mm with fast grids of 0.05 and 0.025 mm (Alt+1, Alt+2); the 0.5 mm default doesn't match the parts. It is a KiCad-wide preference, set once per PC (playbook docs/01 section 0).

| # | Net | From | To | Board frame (from -> to) | Near | Suggested layer |
|---|---|---|---|---|---|---|

## DRC errors still on the board: 0


## Other finish gates that fail

- every track H/V/45 (copper_style.py --layers all --nets .)

## By net

