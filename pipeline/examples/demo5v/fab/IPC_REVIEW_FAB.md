# demo5v: IPC review items, gate FAB

Each item needs a person's eye; the board's own figures are filled in. Tick each box in the review reply. Source: playbook docs/11-ipc-rules.md.

**R2. Coating plan** (IPC-CC-830, IPC-HDBK-830). The scope says this board is not coated (board.py CONFORMAL_COAT = False), so nothing is masked. The voltage-spacing check judges every pad at the uncoated column.
- [ ] Reviewed

**R6. Bare-board arrival check** (IPC-A-600 class 2), before any part goes on (docs/10, arrival review):
- Solder mask on every pad's edge, no mask on pads; mask registration within the pad's own clearance.
- Annular rings: no breakout at vias that carry current; a breakout of 90 degrees or less elsewhere is class 2 acceptable.
- Holes plated and clean; no lifted copper; edges routed clean, no delamination (haloing in from the edge at most half the way to the nearest copper, and at most 2.5 mm).
- Bow and twist at most 0.75 % (a board with SMT parts): lay it on glass, a 100 mm board may lift 0.75 mm.
- Silkscreen legible and off the pads; the HASL finish covers every pad with no bare copper, and the fine-pitch pads are flat enough to seat their part (no solder humps or bridges between pads).
- [ ] Checked on each board of the order

**R7. Solder-joint check** (IPC-A-610 class 2; limits from public training summaries), for the camera inspection of the fab's joints and after hand fitting:
- Chip parts (0201 to 1206): side overhang at most 50 % of the termination width; end joint at least 50 % of the termination width; a visible wetted fillet.
- QFN, LGA and other bottom-terminated parts: no toe fillet needed; no bridges; the part sits flat (check the exposed pad by X-ray only if a joint is in doubt).
- Gull-wing leads: heel fillet present, side overhang at most 50 % of the lead width, no bridges.
- Through-hole: solder visible on both sides on plated holes, at least 75 % vertical fill.
- No solder balls bigger than 0.13 mm or within 0.13 mm of a conductor; no flux left before coating.
- [ ] Checked on each board
