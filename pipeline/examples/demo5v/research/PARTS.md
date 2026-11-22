# demo5v rev B: parts and where each pinout came from (gate P)

Every part is in JLCPCB assembly stock on 2026-11-20 (`gateP/STOCK_CHECK.csv`). Each pinout below was read from the
datasheet LCSC serves for that exact order code (fetched 2026-11-20, each checked to be a real PDF), then typed into
`scripts/symbols_demo5v.py` by pin name. Datasheets are not copied into this repo: open
`https://jlcpcb.com/partdetail/<order code>` for the same file.

| Ref | Part | Order code | Pinout as used | Ratings that matter here |
| --- | --- | --- | --- | --- |
| J1 | HRO TYPE-C-31-M-12 | C165948 | 16 contacts A1..B12 and the shell, as rev A | 5 V 3 A |
| F1 | SMD1812P150TF/24 | C32404 | two pads | holds 1.5 A, trips 3 A, 24 V |
| D1 | SMF6.0A | C123790 | cathode bar to VBUS_F | stand-off 6 V, breakdown 6.67 V min, clamps 10.3 V at 19.4 A |
| U1, U10 | USBLC6-2SC6 | C7519 | 1 and 6 I/O1, 3 and 4 I/O2, 2 GND, 5 VBUS | 3.5 pF a line, 8 kV contact |
| U2 | MT3608 | C84817 | 1 SW, 2 GND, 3 FB, 4 EN, 5 IN, 6 NC | FB 0.6 V, 1.2 MHz, 4 A switch, IN and EN 26 V abs max |
| L1 | FNR5040S100MT | C167967 | two pads | 10 uH, 2.35 A heating, 2.7 A saturation, 83 milliohm |
| D2, D5 | SS14 | C2480 | cathode bar | 40 V, 1 A |
| FB1 | GZ2012D101TF | C1015 | two pads | 100 ohm at 100 MHz, 0.8 A, 0.15 ohm (JLC listing; LCSC serves no datasheet) |
| D14 | B5819W SL | C8598 | cathode bar | 40 V 1 A Schottky |
| U3 | AMS1117-3.3 | C6186 | 1 GND, 2 OUT and the tab, 3 IN | 1 A, drop-out 1.3 V, 15 V in max |
| U4 | MAX809STRG | C9965 | 1 GND, 2 RESET (active low, push-pull), 3 VCC | 2.93 V threshold, 240 ms |
| U5 | STM32F072CBT6 | C81720 | LQFP-48 table in the datasheet; PA11 D-, PA12 D+, PA4 and PA5 the DACs | no USB series resistors needed, pull-up built in |
| U6 | INA180A1IDBVR | C122228 | 1 OUT, 2 GND, 3 IN+, 4 IN-, 5 VS (the A-pinout DBV) | gain 20, common mode to 26 V |
| Q1 | AOD409 | C36220 | 1 gate, 2 and tab drain, 3 source | -60 V, threshold -1.2 to -2.4 V, 55 milliohm at -4.5 V, 40 to 50 C/W on a board |
| Q2, Q3, Q6 | MMBT3904 | C20526 | 1 base, 2 emitter, 3 collector | 40 V, 200 mA |
| Q4, Q5 | SS8550 Y2 | C8542 | 1 base, 2 emitter, 3 collector | -25 V, emitter-base -5 V |
| D6, D8, D10, D11 | BAT54ALT1G | C92068 | 1 and 2 cathodes, 3 the common anode | 30 V, 200 mA |
| D7, D9, D13 | 1N4148W | C81598 | cathode bar | 75 V, 150 mA |
| U7 | MCP6002T-I/SN | C7377 | 1 OUTA, 2 INA-, 3 INA+, 4 VSS, 5 INB+, 6 INB-, 7 OUTB, 8 VDD | 1 MHz, rail to rail, input current 2 mA max into the clamps |
| U8 | SN74LVC1G74DCUR | C70285 | 1 CLK, 2 D, 3 Q-bar, 4 GND, 5 Q, 6 CLR (low clears), 7 PRE (low sets), 8 VCC | 1.65 to 5.5 V; DCU VSSOP-8, TI land pattern 0.3 x 0.8 mm pads on a 3.1 mm span, inside KiCad's VSSOP-8_2.3x2mm pads. Replaced 74LVC1G74DP (SOT505-2, 4.0 mm lead span) after the review: KiCad's TSSOP-8_3x3mm pads are drawn for the 4.9 mm SOT505-1 |
| U9 | LM393DR2G | C7955 | 1 OUTA, 2 INA-, 3 INA+, 4 GND, 5 INB+, 6 INB-, 7 OUTB, 8 VCC | open collector; inputs work from 0 V to VCC - 1.5 V |
| TH1 | KNTC0603/10KF3950 | C2892547 | two pads | 10k at 25 C, B 3950 |
| SW1, SW2 | TS-1187A-B-A-B | C318884 | pads 1-1 and 2-2, closed when pressed | KiCad's own footprint for this part |
| J2 | MX126-5.0-02P-GN01-Cu-S-A | C5188434 | 1 OUT+, 2 GND | 5.0 mm pitch, 10 A; KiCad's own footprint for this part |
| D3, D4, D12 | 19-217/GHC-YR1S2/6T, KT-0603R, KT-0603Y | C2986059, C2286, C2287 | cathode mark | 0603 |

Not verified by anything but the datasheet: every part (nothing is built yet). Login-walled datasheets: none.
