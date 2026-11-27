# demo5v rev B: gate A review sheet (placement), re-opened 2026-11-27

Approval hash `20f13e38904cc3bf472109a77a762834db02c6c4f15ed9af491330aa621b74f4`, built on gate P `fd878502` and
check F `74551cc3`. It replaces the approved `1aa824c3`. Answer each item OK, change or question; then type:

    demo5v gate A approved 20f13e38, items 1 to 12 OK

Why it re-opened: on order day the fab's quote showed the 0.2 mm via option at about A$75 for 5 boards and the 0.3 mm
option at A$19.68. The owner: "Lets Rework to 0.3 mm and save A$55.68 on this order and on every order anyone places
from the public example." An independent pre-order review the same day found that the scope had asked for 0.3 mm vias
all along, and that the silk labels the scope lists were not drawn.

Pictures: `placement_top.png`, `placement_bottom.png` (parts and silk), `ratsnest.png`, `route_budget.png`,
`routability/routability.png`. `placement_diff.txt` compares this placement with the approved one.

| # | Item |
|---|---|
| 1 | **No part moved.** All 143 auto-placed parts are held at their approved spots (`scripts/pinned_revB_1aa824c3.json`); the placement diff against the approved `1aa824c3` shows 0 differences. Outline 70 x 45 mm and connector edges are the approved floorplan (gate F match: SAME). |
| 2 | **Via sizes.** Every signal and ground via is 0.45 mm pad / 0.3 mm hole (it was 0.35 / 0.2 and 0.45 / 0.2). The Power class stays 0.6 / 0.3. One setting does it: `board.py` `VIA_MIN_HOLE = 0.3`. The board's rules file now refuses any via hole under 0.3 mm, so a smaller one fails DRC at every later gate. |
| 3 | **The fab option this buys:** JLC "0.3mm/(0.4/0.45mm)", no surcharge, no forced 4-wire test. |
| 4 | **IC fan-out.** 28 of 28 signal pins have their via; the two staggered rows are 0.65 mm apart (0.6 before) so that neighbouring 0.3 mm holes keep the fab's 0.5 mm. Escape check: 0 pins with no way out. |
| 5 | **Rail vias placed at gate A:** the 12 small ones are now 0.45 / 0.3; the 6 at 0.6 / 0.3 are unchanged. |
| 6 | **Scope check added.** Gate A now compares the scope's "Signal via tier" line with the board's via and stops when the board's is smaller. Today: scope 0.3 / 0.45 mm, board 0.45 / 0.3 mm, pass. This check would have caught the difference before gate A the first time. |
| 7 | **Silk labels, top:** "+" and "-" beside J2 (+ on the pin 1 side), "OUT 0-5 V 0.5 A" along the right edge, "BOOT" at SW1, "OFF" at SW2, "PWR" at the green LED. |
| 8 | **Silk labels, bottom** (no parts there): "+", "-" and "OUT 0-5 V 0.5 A" at J2, "OUT" and "GND" at the two wire loops, and J3's seven pin names (3V3, SWDIO, SWCLK, NRST, GND, TX, RX). |
| 9 | **Test pad names are not on silk** (the owner's pick 2026-11-27, "Keep 70 x 45, names on the map"). The top has no room for a name or a number beside 6 of the 13 pads. The printed map in the arrival pack names them, and `KNOWN_ISSUES.md` lists it for the next revision. "ON" and "LIMIT" at the other two LEDs did not fit beside their LEDs and are left off. |
| 10 | Parts, values, footprints, nets and classes are the approved gate P (match: SAME). Via pad and hole sizes are no longer part of that comparison (the owner's pick 2026-11-27, "Via size belongs to gate A"); they are items 2 to 5 here. |
| 11 | Routing room with the larger vias: wire demand p95 0.61, max 1.19, 0 % of the board over 1.0; 4,854 free via sites for 58 IC signal pads; router check 0 pins blocked or boxed in. Gate B's trial route is the real test. |
| 12 | Unchanged checks, run again: placement DRC 0 errors (warnings: J2's silk arrow past the edge, 28 fan-out vias not yet joined), paste PASS, JLC placement file 131 rows with 0 mismatches, 24 decoupling caps within their limits. |
