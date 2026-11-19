# demo5v: connections left for hand-finishing

Board `demo5v.kicad_pcb`. 0 open connection(s) after the routing stage (scripted lines, Freerouting, the A* finish). Positions: KiCad page mm, and board frame mm (origin at the board's lower-left corner, y up).
Route each in KiCad (interactive router, push and shove), keep its net class width and clearance, then rerun the finish stage, `python pipeline/pcb.py <board dir> finish` (DRC 0 / 0, power gate, layer rules).

| # | Net | From | To | Board frame (from -> to) | Near | Suggested layer |
|---|---|---|---|---|---|---|

## DRC errors still on the board: 0


## By net

