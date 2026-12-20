# cs_probe rev B wishlist

Board-only changes for the next revision, collected from the gate reviews. Each line names where it was decided.
Rev A is not changed for these, with one exception: the schematic review of 2026-11-13 (row C16) asked for the
first four at the re-layout that follows its corrections. Which of them were done is recorded here when gates A
and B are rebuilt.

| Item | Why | From |
|---|---|---|
| Give the charger U2's GND pin 15 the PMID-loop ground TI asks for | SLUSFA4C 11.1 layout step 1 (the PMID HF cap's GND straight to the IC's GND on L1) is not met in rev A: the locked CHG_SW bar runs between C3.2 and pin 15 (0.22 mm of L1 left), so C3's return goes through a via, L2 and the via under the chip (about 3.6 mm2 of loop along that return, hand estimate; gate_b_report's table gives 1.54 mm2, the pad-centre polygon). The same cell as cs_core rev A, which accepted it. Fix: take SW down to L6 by several vias at pin 16 and at L1.1, then join C3.2 to pin 15 on L1 | gate B review 2026-10-26 (docs/DECISIONS.md); core REV_B_WISHLIST |
| Tie the VIO converter's input HF cap C139.2 to U41.7 on L1 | In rev A C139.2 reaches U41.7 only through their vias and L2: the C138 - U41.4 - C139 VSYS_VT link, U41.5's EN exit and the 3V3 / VT_FB links enclose the gap. Turn C139 or move it west of U41.5 | gate B review 2026-10-26 |
| Put each INA226 beside its shunt | U20 (bench) sits 40 mm from R64, so its Kelvin pair is a 44 mm L6 run with an L1 hop over the PT_VOUT trunk; U11 and U42's legs need an L6 hop each to cross their own IN- links | gate B review 2026-10-26 |
| Lay the USB pass-through (J3 to U14 to J4) as a coupled 90 ohm pair, lengths matched | Rev A lays each line as a single 0.2 mm track (KiCad's DRC does not check coupling): from J3 to J4 D+ runs 78.8 mm with 3 vias and D- 82.0 mm with 5 (3.2 mm apart). Full speed does not mind; a 480 Mbit/s device wants coupled lines matched to about a millimetre. Rev A should still work over a path this short (inferred, not measured: the bench test's known device should include a high-speed one) | cs_probe run log 2026-11-06 (RUN_LOG_20261104.md, judgement calls) |
| Close the open corner at USB-C IN | A supply above 23 V that makes contact while the cut-off is still closed puts tens of amps into D3 for the microseconds the cut-off needs, and opening that current from a 36 or 48 V supply takes Q20 past its 23 A avalanche current rating (DESIGN_NOTES C2, Limits). D3 and Q20 may then need replacing, and a Q20 that failed short defeats the cut-off with no sign but firmware's check. The switch is closed without a source for up to 75 ms after a plug is pulled, and for 30 to 40 ms after a live supply above 23 V loses contact: the 1.1 uF left on J3 spreads to about 7 V over all 3.5 uF, which holds the LM74502 on until the 10 kohm bleeder has emptied it. Idea: leave less charge on J3 (a 0.22 uF snubber capacitor spreads to about 2.4 V) and give U58 an input under-voltage lockout on EN/UVLO (a divider from VS; 20 kohm over 10 kohm releases between 3.5 and 4.1 V and cuts off between 3.1 and 3.8 V with the pin's 3 to 5 uA sink current counted, so 5 V sources still pass), so what is left can no longer hold the switch closed. Rev A carries the lands to try it: R250 (0 ohm fitted) and R251 (empty) at U58's EN/UVLO, and C201 for the 0.22 uF. For a fitted change, size the upper resistor for 48 V (20 kohm takes 51 mW there, near an 0402's 62 mW). Before that: bring-up measures the hot-plug ring (the smaller capacitor damps a long cable less, and a larger snubber resistor raises the jump when the switch opens under load) and how fast the two LM4040 references answer a step | review corrections 2026-11-13, C2 (DESIGN_NOTES "After the review thread's check"); the review thread's second check for Q20 and the lands |

## Row C16 of the schematic review (2026-11-13): the first four items at the re-layout

The review left each item to the designer's call, with a note of which were done. Designators below are today's
(the table above keeps those of its day: the board was renumbered on 2026-11-01).

| Item | Done in rev A? | Why |
|---|---|---|
| Charger PMID loop ground | No, stays above | The charger is U2 (BQ25619) with its PMID HF cap C3 just south of it. C3.2 reaches the chip's GND by a via and L2, which lies 0.0994 mm under L1 on this 8-layer stack, so the return leaves L1 only for that depth. The fix above takes the switch node through vias onto an outer layer (L8), which puts the noisiest node's copper on the bottom face; it waits for a rev B that re-places the charger cell. |
| VIO converter's input HF cap to its GND pin on L1 | No, stays above | The converter is U43 (TPS631000) with its 100 nF input cap C165 just south of it, C165.1 tied to the VIN pin (4) on L1. C165.2 reaches GND pin 7 through two vias and L2 (0.0994 mm under L1). An L1 tie would have to pass pins 5 (EN) and 6 (MODE, on 3V3), whose links leave east. Bring-up measures VSYS_VT's ripple at C165 to decide rev B. |
| Each INA226 beside its shunt | Yes, since the 184 x 86 placement (2026-11-01) | Centre to centre: U11 to R48 9.4 mm, U20 to R86 16.0 mm, U44 to R158 7.6 mm, U57 to R11 10.8 mm, each Kelvin pair pre-linked from the shunt's pads. U44's pair runs on L8 for most of its way. |
| USB pass-through as a coupled 90 ohm pair | Decided at routing | Recorded with the route below. |

## Done in rev A after all

| Item | What was done | When |
|---|---|---|
| Take the ohms relay out of the low-ohms reading | A second TLP176GA (U61) puts the ADC's sense line on the socket itself, through the 22 kohm sense resistor; the first relay's 17 to 35 ohm is a 0.17 to 0.35 % scale term now (DESIGN_NOTES "After the review thread's check"). the owner chose "Add it now" on its card (2026-11-13 19:54Z) | 2026-11-13 |
| Print the button names on the silkscreen: OK at SW5, BACK at SW2, UP at SW4, DOWN at SW6 (and RESET at SW1, BOOT at SW3) | Rev A prints only the SW numbers, so every test prompt has to name the switch number | the owner, bring-up 2026-12-13 |
