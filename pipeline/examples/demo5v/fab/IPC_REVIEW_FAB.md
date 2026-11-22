# demo5v: IPC review items, gate FAB

Each item needs a person's eye; the board's own figures are filled in. Tick each box in the review reply. Source: playbook docs/11-ipc-rules.md.

**R2. Coating plan** (IPC-CC-830, IPC-HDBK-830; J-STD-001 for cleaning). Every board is coated after testing; mask these before coating, and clean flux off first.
- Keep bare: J1 (USB-C), J2 (OUT 0-5V), J3 (DEBUG), SW1 (BOOT), SW2 (OFF), TP1 (OUT), TP2 (GND), TP3 (VBUS_F), TP4 (+6V), TP5 (+3V3), TP6 (+3V3A), TP7 (VSET), TP8 (ISET), TP9 (ISENSE), TP10 (DRIVE), TP11 (FB), TP12 (CLRn), TP13 (OUT_EN), TP14 (NRST), TP15 (GND)
- Sensors that breathe or see (gas, humidity, pressure, light, microphones, cameras) stay bare or get their maker's cover; buttons and connectors stay bare.
- Spacing: the voltage-spacing check judges bare pads at the uncoated column; a coated pad may use IPC-2221B's coated column (A7) only after the board is coated.
- [ ] Reviewed

**R6. Bare-board arrival check** (IPC-A-600 class 2), before any part goes on (docs/10, arrival review):
- Solder mask on every pad's edge, no mask on pads; mask registration within the pad's own clearance.
- Annular rings: no breakout at vias that carry current; a breakout of 90 degrees or less elsewhere is class 2 acceptable.
- Holes plated and clean; no lifted copper; edges routed clean, no delamination (haloing in from the edge at most half the way to the nearest copper, and at most 2.5 mm).
- Bow and twist at most 0.75 % (a board with SMT parts): lay it on glass, a 100 mm board may lift 0.75 mm.
- Silkscreen legible and off the pads; the ENIG finish even, no black pads.
- [ ] Checked on each board of the order

**R7. Solder-joint check** (IPC-A-610 class 2; limits from public training summaries), for the camera inspection of the fab's joints and after hand fitting:
- Chip parts (0201 to 1206): side overhang at most 50 % of the termination width; end joint at least 50 % of the termination width; a visible wetted fillet.
- QFN, LGA and other bottom-terminated parts: no toe fillet needed; no bridges; the part sits flat (check the exposed pad by X-ray only if a joint is in doubt).
- Gull-wing leads: heel fillet present, side overhang at most 50 % of the lead width, no bridges.
- Through-hole: solder visible on both sides on plated holes, at least 75 % vertical fill.
- No solder balls bigger than 0.13 mm or within 0.13 mm of a conductor; no flux left before coating.
- [ ] Checked on each board
