# demo5v rev B: gate B review sheet (power copper)

Approval hash `d046f8e3d9f8be6263c1cb58c41dfa17a148d0133b6f79fa3d8f628eb27fbe91`, built on gate A `1aa824c3`. It
replaces `646ba9a5`, which the owner approved and then re-opened (card, 2026-11-22) to straighten the GND stubs at the
USB-C socket (item 17). Only four GND stubs changed; every other item reads as before. Answer each item OK, change or
question; then type:

    demo5v gate B approved d046f8e3, items 1 to 17 OK

Pictures: `L1_top_signal_parts.png`, `L3_power_signal.png`, `L4_bottom_signal.png` (seen from below), `ground_map.png`,
`plane_map.png`, `trial/route_budget.png`. Drops and via currents: `power_gate.txt` (rail currents are the scope's peak
amps; each rail's "max drop" is split between its legs).

| # | Item | Result | Recommended |
|---|---|---|---|
| 1 | Placement and checks | Placement is gate A's (0 differences). DRC 0 errors, 0 power or ground opens, 0 dangling copper, 0 copper warnings. Copper style (one width per run, 45 degree corners): PASS. | OK |
| 2 | VBUS, J1 to the fuse F1, 0.9 A | 1.1 of 50 mV | OK |
| 3 | VBUS_F, F1 to the boost inductor L1, 0.9 A | 19.7 of 100 mV | OK |
| 4 | +6V, boost diode D2 to FB1, then FB1 to the sense resistor R23, 0.6 A | 0.7 of 50 mV, then 24.6 of 50 mV; busiest via 0.60 of 1.5 A | OK |
| 5 | Output stage, 0.55 A: R23 to Q1, Q1 to D5, D5 to J2.1 | 1.0 and 0.2 of 30 mV (inside the loops); 12.6 of 50 mV to J2 (the scope's 0.05 V) | OK |
| 6 | +3V3, U3 to the MCU, 0.1 A | 1.4 of 100 mV. A fixed 3.3 V line on L3 under U5 ties U5.24, U5.36, U5.48, the latch U8 and TP5 together, because the router joined them differently on each run. U5.36's cap C12 sits 5.7 mm away (gate A item 7) and reaches it through that line. | OK |
| 7 | Ground | J1 to J2: 0.7 mV; J1 to the boost: 1.0 mV, busiest via 0.61 of 1.0 A. L2 solid, pours on L1 and L4, 39 GND vias, every GND pad reaches the pour (`ground_map.png`). | OK |
| 8 | Decoupling | 20 of 24 caps are joined to their pin on L1. C2 (U1's VBUS pin), C12 (U5.36), C18 (NRST) and C28 (U7.8, see item 16) go through vias. | OK |
| 9 | Current sense, R23 to U6 | U6's two inputs run as their own tracks, but they meet R23's pads at the pad centres, not the inner edges the gate P note asked for. The pad copper adds up to about 0.5 % gain error, which the firmware's calibration takes out. The +6V trunk now enters R23.1 from the right, clear of both taps. | OK, or "change" to move both taps to the inner edges |
| 10 | Heat copper for Q1's tab | 64 mm2 of L1 copper (down to D5's anode) and 71 mm2 on L4 under it, joined by 15 vias around the pad (none in it). All of it is kept off R34, R35, Q4 and TH1, so their wires can still get out. The firmware's TH1 limit still sets the continuous power, measured at bring-up. | OK |
| 11 | Other checks | Keep-outs, via in pad, small-chip spokes, copper style: all PASS. Copper under four IC bodies: U1 and U2 GND, U7 +3V3A, U9 +3V3A and +6V (`under_body.txt`). | OK |
| 12 | Trial route of this frozen copy | 3 connections open, all three tiny gaps inside CLR_DRV's own L4 track, 0 DRC errors. The opens move between runs (`646ba9a5` left CC1 and OT_REF). The route stage keeps the CC1 and OT_REF links drawn on 2026-11-22 as hand routes, and anything left goes on the hand-finish list. | OK |
| 13 | Copper balance: L2 95 % against L3 6 % | Flagged by the IPC review (`IPC_REVIEW_B.md`, R5) | GND fill on the free L3 area at the finish stage |
| 14 | L3 direction | L3's 3.3 V line runs mostly across a layer whose signals run up and down. L3 is the power and signal layer, so the 15 % wrong-way rule does not apply to it. | OK |
| 15 | Your five screenshots, laid as fixed copper at one width with 45 degree corners | (a) +3V3 round U5's corner (pins 44 to 48 and 1 to 5) and C12 to C15: one 0.5 mm run from U3's tab, then 0.3 mm to each cap, no loops. (b) PASS_S to R24 round Q1's gate pad: one 0.3 mm run with no jogs; R23 to Q1's source one 0.5 mm 45 degree step. (c) +3V3 round U4.3, C10, C8 and U3's output pin: 0.4 mm throughout (0.4 because the gap between R6.2 and C7.1 is 0.92 mm). (d) VBUS_F to TP3: 0.5 mm all the way, moved to y 39.25 so it no longer narrows past C21.2. (e) +3V3A at U5.9: one link to C16, C16 to C17, TP6 on its own 0.5 mm trunk; the caps no longer get a second link beside the first (a pipeline bug, fixed). | OK |
| 16 | Knock-on changes from item 15 | Fixing those runs took away joins the router used to make nearby, so these are fixed copper too: VBUS_F on to R11 (L4); +3V3A from U7.8 by a via down L3 to C28 and across to R34 (an L1 run beside U7's pins boxed in its outputs in a trial route), and its two halves joined by one L3 run up to R30; +6V as one 0.5 mm trunk from FB1 down L4 under U3 to R23 (it had wandered 105 mm round the board), with a straight L3 branch up to U9, C33, TP4 and the read-back divider R13. | OK |
| 17 | GND via stubs drawn by the fan-out step | Three stubs at the USB-C socket J1 (pads A1/B12 and B1/A12) and one at the regulator U3.1 ran from a pad corner at 51 to 82 degrees, so the final copper check failed them. The fan-out tool now draws every stub across, up or at 45 degrees (lesson 84). The vias stay where they were; the power and ground figures are unchanged. | OK |

KiCad review copy: the project files' `KiCad_review/demo5v/gateB/` or `demo5v_gateB_d046f8e3.zip` (open `demo5v.kicad_pro`, close without saving).
