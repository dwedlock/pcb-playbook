# demo5v rev B: gate B review sheet (power copper), re-opened 2026-11-27

Approval hash `8905dccdc9b625751567ad543e16116d794b010492633f65d34c2cdbe9fad4b0`, built on gate A `20f13e38`. It
replaces `d046f8e3`, superseded when the owner re-approved gate A with 0.3 mm via holes. Answer each item OK, change or
question; then type:

    demo5v gate B approved 8905dccd, items 1 to 12 OK

Pictures: `L1_top_signal_parts.png`, `L3_power_signal.png`, `L4_bottom_signal.png` (seen from below), `ground_map.png`,
`plane_map.png`, `trial/route_budget.png`. Drops and via currents: `power_gate.txt`.

| # | Item | Result | Recommended |
|---|---|---|---|
| 1 | Placement and checks | Placement is gate A's (0 differences). DRC 0 errors, 0 power or ground opens, 0 dangling copper, 0 copper warnings. Copper style (one width per run, 45 degree corners, no stairs or doubled tracks): PASS. | OK |
| 2 | Via sizes | 112 vias: 75 at 0.45 / 0.3 mm, 35 at 0.6 / 0.3, 2 at 0.5 / 0.3. None under a 0.3 mm hole (the old copy had 79 with 0.2 mm holes and 2 at 0.25). | OK |
| 3 | How much copper changed | The same generators and router laid it again from the same sources. 236 of the 399 old track pieces and 66 of the 115 old vias are exactly where they were; the rest were laid again, mostly on OUT, +3V3, VBUS_F and +3V3A. Please look at the L1 and L4 pictures as you did last time. | Look, then OK |
| 4 | VBUS, J1 to F1, 0.9 A; VBUS_F, F1 to L1, 0.9 A | 2.3 of 50 mV; 25.6 of 100 mV, busiest via 0.90 of 1.5 A | OK |
| 5 | +6V, D2 to FB1, then FB1 to R23, 0.6 A | 0.7 of 50 mV, then 24.5 of 50 mV; busiest via 0.60 of 1.5 A | OK |
| 6 | Output stage, 0.55 A: R23 to Q1, Q1 to D5, D5 to J2.1 | 1.0 and 0.2 of 30 mV; 13.1 of 50 mV to J2 (the scope's 0.05 V) | OK |
| 7 | +3V3, U3 to the MCU, 0.1 A | 1.4 of 100 mV | OK |
| 8 | Ground | J1 to J2 0.8 mV, J1 to the boost 0.8 mV, busiest via 0.60 of 1.5 A. L2 solid, pours on L1 and L4, 37 GND vias, every GND pad reaches the pour (`ground_map.png`). | OK |
| 9 | One track the tool moved | The router laid a +3V3 run beside R57 0.05 mm nearer its pads than last time, so it stayed 0.375 mm wide for 1.9 mm and the style check stopped the gate. The tidy step now moves such a segment sideways (here 0.05 mm) so the full 0.5 mm fits. | OK |
| 10 | Other checks | Keep-outs, via in pad, small-chip spokes: PASS. Copper under three IC bodies (`under_body.txt`). Copper balance L2 95 % against L3 7 %, as before: GND fill on the free L3 area at the finish stage. | OK |
| 11 | Trial route of this frozen copy | 2 connections open, 0 DRC errors (the old copy: 3 open). The finish step closes the last links, as on 2026-11-22. | OK |
| 12 | Finishing links from the old copper retired | The 43 link pieces drawn on 2026-11-22 to close the old board's last opens (CC1, OT_REF, BL_PB6 and others) had 0.2 mm vias and sat where the new copper now runs; the first trial route with them gave 17 DRC errors, one a VBUS_F to CC1 short. `hand_routes.json` is removed and the links are made again on the new copper. | OK |

Carried over from the last gate B sheet and unchanged in the sources: the fixed runs from your five screenshots, the
Kelvin taps at R23 (pad centres, in `KNOWN_ISSUES.md`), and the heat copper for Q1's tab.

KiCad review copy: the project files' `KiCad_review/demo5v/gateB/` or `demo5v_gateB_8905dccd.zip` (open
`demo5v.kicad_pro`, close without saving).
