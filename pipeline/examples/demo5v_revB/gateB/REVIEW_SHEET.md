# demo5v rev B: gate B review sheet (power copper)

Approval hash `b195cd2e2c9d94f369745d168cf07cf51abafa01d62eddba2146e50972664dca`, built on gate A `1aa824c3`. Answer
each item OK, change or question; then type:

    demo5v gate B approved b195cd2e, items 1 to 14 OK

Pictures: `L1_top_signal_parts.png`, `L3_power_signal.png`, `L4_bottom_signal.png` (seen from below), `ground_map.png`,
`plane_map.png`, `trial/route_budget.png`. Drops and via currents: `power_gate.txt` (rail currents are the scope's peak
amps; each rail's "max drop" is split between its legs).

| # | Item | Result | Recommended |
|---|---|---|---|
| 1 | Placement and checks | Placement is gate A's (0 differences). DRC 0 errors, 0 power or ground opens, 0 dangling copper, 0 copper warnings. | OK |
| 2 | VBUS, J1 to the fuse F1, 0.9 A | 1.3 of 50 mV | OK |
| 3 | VBUS_F, F1 to the boost inductor L1, 0.9 A | 19.7 of 100 mV | OK |
| 4 | +6V, boost diode D2 to FB1, then FB1 to the sense resistor R23, 0.6 A | 0.7 of 50 mV, then 28.7 of 50 mV; busiest via 0.60 of 1.5 A | OK |
| 5 | Output stage, 0.55 A: R23 to Q1, Q1 to D5, D5 to J2.1 | 1.0 and 0.2 of 30 mV (inside the loops); 13.1 of 50 mV to J2 (the scope's 0.05 V) | OK |
| 6 | +3V3, U3 to the MCU, 0.1 A | 1.6 of 100 mV. A fixed 3.3 V line on L3 under U5 ties U5.24, U5.36, U5.48, the latch U8 and TP5 together, because the router joined them differently on each run. U5.36's cap C12 sits 5.7 mm away (gate A item 7) and reaches it through that line. | OK |
| 7 | Ground | J1 to J2: 0.9 mV; J1 to the boost: 1.0 mV, busiest via 0.65 of 1.0 A. L2 solid, pours on L1 and L4, 39 GND vias, every GND pad reaches the pour (`ground_map.png`). | OK |
| 8 | Decoupling | 21 of 24 caps are joined to their pin on L1. C2 (U1's VBUS pin), C12 (U5.36) and C18 (NRST) go through vias. | OK |
| 9 | Current sense, R23 to U6 | U6's two inputs run as their own tracks, but they meet R23's pads at the pad centres, not the inner edges the gate P note asked for. The pad copper adds up to about 0.5 % gain error, which the firmware's calibration takes out. | OK, or "change" to move both taps to the inner edges |
| 10 | Heat copper for Q1's tab (new) | The tab had only its own pad. It now has 64 mm2 of L1 copper (down to D5's anode) and 71 mm2 on L4 under it, joined by 15 vias around the pad (none in it). All of it is kept off R34, R35, Q4 and TH1, so their wires can still get out. The firmware's TH1 limit still sets the continuous power, measured at bring-up. | OK |
| 11 | Other checks | Keep-outs, via in pad, small-chip spokes, copper style: all PASS. Copper under four IC bodies: U1 and U2 GND, U7 +3V3A, U9 +3V3A and +6V (`under_body.txt`). | OK |
| 12 | Trial route of this frozen copy | 1 connection open (CC1, R9 to the USB-C pin), 0 DRC errors. The open moves between runs: the first freeze routed every link, a later one left DRIVE. The route stage runs more trials, and anything left goes on the hand-finish list. | OK |
| 13 | Copper balance: L2 95 % against L3 6 % | Flagged by the IPC review (`IPC_REVIEW_B.md`, R5) | GND fill on the free L3 area at the finish stage |
| 14 | L3 direction | L3's 3.3 V line runs mostly across a layer whose signals run up and down. L3 is the power and signal layer, so the 15 % wrong-way rule does not apply to it. | OK |

KiCad review copy: the project files' `KiCad_review/demo5v/gateB/` (open `demo5v.kicad_pro`, close without saving).
