# demo5v rev B: gate A review sheet (placement)

Approval hash `1aa824c34beb5d236eebcc911db22bed2b2b992404819fdcd771c32faea7cc93`, built on gate P `fd878502` and
check F `74551cc3`. Answer each item OK, change or question; then type:

    demo5v gate A approved 1aa824c3, items 1 to 18 OK

Pictures: `placement_top.png` (parts), `group_map.png` (blocks), `ratsnest.png` (connections still to route),
`route_budget.png` (wire demand), `routability/routability.png` (crowding), `case_and_addons.png`.

| # | Item |
|---|---|
| 1 | Outline, holes and connector edges are the approved floorplan (gate F match: SAME). 70 x 45 mm, 4 layers, M3 holes in the corners. |
| 2 | Parts, values, footprints, nets and classes are the approved gate P (match: SAME). 12 MCU nets carry the new page name (`/mcu_1/...`, `BOOT0`); the check pairs them by pins (your card, 20 Nov). |
| 3 | All 143 placed parts on the top side (one reflow), 0 courtyard overlaps, placement DRC 0 errors. Warnings only: J2's silk arrow runs past the right edge (JLC clips it) and 28 fan-out vias not yet joined. |
| 4 | USB block on the left edge: J1, the ESD arrays U1 (D+/D-) and U10 (CC) beside its pins, F1 and the TVS D1 on VBUS straight after. |
| 5 | Boost (U2 MT3608, L1, D2, its caps) in a tight loop at bottom left; FB1 and the +6V caps follow it. |
| 6 | LDO U3 and the supervisor U4 along the bottom edge, their caps at their pins. |
| 7 | MCU U5 centre-left; 24 decoupling caps each within their limit of their own supply pin (pin-anchor check 0 over). BOOT0 pull-down R8 and NRST parts at their pins; the three boot-loader pull-ups R54-R56 at the left. |
| 8 | Current sense: R23 (0.1 ohm, 1206) with U6 INA180 beside it; U6's two inputs get routed from R23's pad ends as a Kelvin pair at gate B. |
| 9 | Output stage: Q1 (DPAK) right of centre with room for its heat copper, TH1 at its tab, the output caps and J2 on the right edge (wire entries facing out). |
| 10 | Trip latch U8 on TI's own land (gate P re-opened, 20 Nov), U9 comparators and their clamps between the set-point amplifiers and Q1. |
| 11 | Test pads TP3-TP15 in one labelled column down the middle (x 33.5 mm, 2.6 mm apart) for probes; TP1/TP2 wire loops by the output. |
| 12 | LEDs D3 (power), D4 (red), D12 (output on) along the top edge; SW1 BOOT top left, SW2 OFF top right, both reachable with a finger. |
| 13 | J3 (1x7, not fitted) on the top edge for SWD or a UART. |
| 14 | Routing room: wire demand p95 0.61, max 1.19, 0 % of the board over 1.0; 4,854 free via sites for 58 IC signal pads. Router check: 0 pins blocked or boxed in. Busiest area: between U5 and the test-pad column (6 hot spots); gate B's trial route tests it. |
| 15 | Paste: PASS at JLC's 0.12 mm stencil; Q1's tab keeps KiCad's 90 % four-window paste (your card, 20 Nov). Hand-solder lands: none needed (J2 is through-hole). |
| 16 | JLC placement file: 131 rows, 0 mismatches against JLC's own footprints (pin 1 and the LEDs' cathodes checked by pin name). |
| 17 | Polarity marks (IPC R4, `IPC_REVIEW_A.md`): 30 polarised parts, each with its own silk mark; check the render shows each beside its part. |
| 18 | Three fiducials, clear of the M3 pads (bottom left, bottom right, right edge). Stock 20 Nov: 56 lines, 0 under 1,000. |
