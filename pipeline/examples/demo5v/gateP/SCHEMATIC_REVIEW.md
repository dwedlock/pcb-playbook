# demo5v rev B: independent schematic review

Parts hash reviewed: 1cd064b5e1d1b1ddff79ffffe2e1da608af916ffec29d983e7551b847c8d515c

The reviewer was given only the schematic PDF, parts.json, the BOM (with STOCK_CHECK.csv), the approved scope and the
datasheets of the ordered parts. The design scripts and the designer's review sheet were not read. parts.json was taken
as the authority on connectivity; every net and every part's pin-to-net map was printed from it and checked.

Summary: no certain wiring error was found. Every IC, transistor, diode and connector pin matches the datasheet of the
ordered part, and the loop polarities, latch logic and trip polarities are right. One footprint is for the wrong package
variant (finding 2), and two items weaken the hardware safety story (findings 1 and 3). The rest are risks to verify and
improvements.

## Findings

| # | Severity | Refs and nets | What is wrong | Evidence | Suggested fix |
|---|---|---|---|---|---|
| 1 | RISK | U5 pin 39 (PB3) on CLRn; U5 pin 40 (PB4) on OUT_EN | The microcontroller sits directly on the two safety nets. If firmware drives PB3 push-pull high, it fights the open-collector trips (U9 outputs, Q6, SW2) and can hold CLRn above the 0.8 V VIL of U8, so a hardware trip may not clear the latch, and pressing SW2 shorts a driven-high pin to GND. If firmware drives PB4 high, it fights U8's Q output while Q is low and can lift the D10 cathode, releasing DRIVE without any clock edge. So a firmware bug can defeat the "needs no firmware" trips and can turn the output on without the latch. | parts.json: CLRn = U5.39, U8.6, U9.1, U9.7, Q6.3, SW2.1, D11.3, R45.2; OUT_EN = U5.40, U8.5, D10.1, R46.1. The datasheet for C548409 Table 6 and the datasheet for C81720 Table 22 (25 mA per pin) show both drivers are strong. | Make the hardware win whatever the firmware does: feed PB3 through a Schottky (anode on CLRn, cathode on PB3) so the MCU can only pull CLRn low, and read CLRn through a separate 10k if a read is needed; put 10k in series with PB4 (read only). At minimum document open-drain on PB3 and input-only on PB4 as a firmware rule and test it in the self-test. |
| 2 | RISK (certain mismatch) | U8 74LVC1G74DP-Q100H, footprint Package_SO:TSSOP-8_3x3mm_P0.65mm | The ordered part is in SOT505-2 (lead span HE 3.9 to 4.1 mm, foot Lp 0.33 to 0.47 mm). The KiCad footprint is drawn for SOT505-1 (HE 4.9 mm): its pads run 1.6 to 2.7 mm from centre, while the SOT505-2 feet sit about 1.5 to 2.05 mm from centre. The heel of each foot lands on or past the pad's inner edge, there is no heel fillet, and 0.65 mm of pad sticks out past the toe. It will probably solder but the joint is weak and it is the wrong land pattern for the order code. | The datasheet for C548409 Table 1 (DP = SOT505-2) and the SOT505-2 dimension table (HE 3.9/4.1, Lp 0.33/0.47); the KiCad footprint's pads at x = +/-2.15 mm, 1.1 mm long, and its description citing sot505-1. | Make a project footprint from the SOT505-2 drawing (pad centres about +/-1.8 mm, about 0.9 x 0.4 mm), or choose a part in the package the stock footprint fits (for example the DC/VSSOP8 variant with a matching footprint). |
| 3 | RISK | U9A over-current trip, R48/R49 (OC_REF 1.245 V = 0.62 A), CC loop (U7B) | The scope says the output latches off "when the load stays over the limit longer than a set time". In hardware, U9A trips only above a fixed 0.62 A; while the current loop works it holds the current at the set limit (at most 0.5 A), so U9A never fires on a short. The timed trip at the user limit, and the "trip into a short in under 50 ms" test, rely on firmware. With the firmware stopped and no watchdog reset, a short is held at the set limit with up to about 5.8 V x 0.5 A = 2.9 W in Q1 until the over-temperature trip at about 87 C on the copper. That is safe for Q1 (Tj max 175 C) but slow, and it is not the latch-on-limit the scope describes. | parts.json U9 pins 1 to 3 and R47/C34; the datasheet for C2892547 (1.0 k at 87 C); the datasheet for C36220 (Tj 175 C). | Either add a hardware "in limit for longer than T" detector (for example a comparator on CC_O pulling below CV_O or on DRIVE_MON, with an RC timer, wired into CLRn), or record in the scope that the timed trip is firmware and that the firmware must enable the independent watchdog, so a crash resets the MCU and NRST clears the latch through D11. |
| 4 | RISK | C1, C3 to C7, L1, D2, F1, J1 VBUS | At plug-in the boost's inductor-and-diode path charges every +6V capacitor straight from VBUS: C1 10 uF plus C3, C4, C5, C6 (4 x 22 uF) and C7 10 uF, about 80 to 110 uF before DC bias derating. USB 2.0 allows 10 uF (50 uC) at attach. L1 with these capacitors also rings: +6V_SW can overshoot to about twice VBUS before the MT3608 starts. Some hubs and laptop ports will trip or brown out other devices. | parts.json nets VBUS_F, /power/+6V_SW, +6V; BOM descriptions of C1 ("USB allows about 10 uF at plug-in") consider C1 only. The datasheet for C84817 recommends 22 uF at the input, which pushes the same way. | Add inrush control on VBUS_F (a slew-rate-limited load switch or a P-FET soft start ahead of L1), or accept and record the non-compliance. Check that the overshoot on +6V_SW stays inside the 25 V capacitors and the 15 V AMS1117 input (it does on paper). |
| 5 | RISK | FB1 GZ2012D601TF, rated 0.5 A in the BOM | FB1 carries the whole +6V load: up to 0.5 A output plus about 10 mA standing sink, plus U3's load (MCU, LEDs, references, about 40 mA), so about 0.55 A at full load and up to 0.62 A just below the hardware trip. That is above the bead's 0.5 A rating, and its DC resistance (not checked, no datasheet supplied) eats into the headroom for a true 5.0 V at 0.5 A. | parts.json: FB1 between /power/+6V_SW and +6V; +6V feeds R23 (the pass path), U3, U9, R13. | Use a bead rated 1 A or more with low DCR (or a 0 ohm link plus capacitors), or move U3's feed ahead of the bead. Recheck the headroom: 6.05 V minus bead drop minus 50 mV (R23) minus about 30 mV (Q1) minus 0.45 V (D5) must stay above 5.0 V. |
| 6 | RISK | D1 SMF6.0A, F1 SMD1812P150TF/24 | For a faulty 20 V source the scope relies on "a 20 V fault opens the fuse". D1 clamps near 8 to 10 V while F1 is still cold; F1 takes about 0.5 s at 8 A and seconds at 3 to 4 A. D1 is rated 200 W for 1 ms and 1.0 W steady, so it will fail before F1 trips. If it fails short the board is safe; if it fails open, VBUS_F rises to 20 V, +6V follows (boost diode path) and U3 (15 V max) and the USBLC6 VBUS clamp are destroyed. | The datasheet for C123790 (PPPM 200 W 10/1000 us, PM(AV) 1.0 W, VC 10.3 V); the datasheet for C32404 (time to trip 0.5 s at 8 A). | Use a larger TVS (SMA or SMB, 400 to 600 W) or an overvoltage cut-off (a P-FET with a zener gate clamp, or an OVP load switch) so the 20 V fault does not depend on how D1 fails. If kept, write the expected failure mode in the scope. |
| 7 | RISK | U3 AMS1117-3.3, C8 22 uF MLCC | The AMS1117 datasheet guarantees stability with a 22 uF solid tantalum output capacitor. The output here is all ceramic (C8 plus C10 to C15), whose ESR is far lower. Many boards work this way, but it is outside the datasheet's stated condition and oscillation would disturb the MCU, the DACs and the references. | The datasheet for C6186, "Stability": "The addition of 22 uF solid tantalum on the output will ensure stability for all operating conditions." | Add about 0.5 to 1 ohm in series with a 22 uF ceramic, or use a tantalum for C8, or pick a regulator specified stable with MLCCs. Check for ringing on +3V3 at bring-up. |
| 8 | RISK | R23, U6 pins 3 and 4, nets +6V and /output/PASS_S | The scope asks for Kelvin connections on the sense resistor, but U6's inputs sit on the power nets themselves (U6.3 on +6V, U6.4 on PASS_S). Nothing in the netlist stops the router joining U6.3 to +6V at a capacitor or via instead of at R23's pad. At 0.5 A each milliohm of shared copper adds 0.5 mV, that is 5 mA of current error, which alone uses the scope's whole 5 mA term. | parts.json nets +6V (25 pins) and /output/PASS_S (Q1.3, R23.2, R24.1, U6.4). | Give the sense lines their own nets (ISNS_P, ISNS_N) joined to +6V and PASS_S by net ties at R23's pads, and pre-route them. |
| 9 | RISK | J1 CC1 and CC2, R1, R2, R9, R10 | The approved scope (must-have 9) puts CC under the low-capacitance ESD array. Only D+ and D- go through U1; CC1 and CC2 reach the MCU's ADC pins through 10k with no clamp. The 10k limits the current, so it is probably survivable, but it is a deviation from the scope. | parts.json CC1 = J1.A5, R1.1, R9.1; CC2 = J1.B5, R10.1, R2.1; U1 pins 1, 3, 4, 6 on USB_DM/USB_DP only. | Add a two-line ESD diode on CC1/CC2 (rated for 5.5 V or more, low capacitance), or record the deviation and its reason in the scope. |
| 10 | RISK | U5 PA4/PA5 (DAC), R19, R21 (1 M), R20/C21, R22/C22 | The design only works with the DAC output buffer off. With the buffer on, the lowest DAC output is 0.2 V: VSET 0.2 V gives about 0.45 V out (not 0 V) and ISET 0.2 V gives about 100 mA minimum limit (not 5 mA). With the buffer off the output impedance is up to 15 k, and the datasheet asks for at least 1.5 M load for 1 % accuracy; R19 and R21 are 1 M, so about 1.5 % gain error that varies with code. | The datasheet for C81720 Table 60 (DAC_OUT min 0.2 V with buffer on; RO 15 k max with buffer off; 1.5 M minimum load for 1 %). | Record "DAC buffer off" as a firmware rule. Raise R19 and R21 to 2.2 to 4.7 M, or keep 1 M and calibrate both set points against the ADC read-back. |
| 11 | RISK | U6 INA180A1, U7B, R23 0.1 ohm, Q3 sink | Offsets stack up against the scope's "limit within 2 % + 5 mA": the INA180 offset is up to +/-500 uV referred to input (+/-5 mA at 0.1 ohm), the MCP6002 offset is up to +/-4.5 mV at ISET (+/-2.25 mA). The roughly 10 mA standing sink also flows through R23, so the limit and read-back include it, and it falls to zero below about 0.8 V out (Q3 saturates behind D6). Without per-board calibration the low end (5 mA limit) cannot meet the scope. | The datasheet for C122228 (VOS +/-500 uV max at VIN+ 12 V); the datasheet for C7377 (VOS +/-4.5 mV); parts.json R29 33 ohm, R30/R31 bias from +3V3A. | Plan a two-point calibration in the self-test (zero and one load) and a sink-current model in firmware, or raise R23 if headroom allows. State in the scope which accuracy is guaranteed before calibration. |
| 12 | RISK | U5 PA15 (pin 38), PB6/PB7 (pins 42, 43), unconnected | The ROM bootloader also listens on USART2 (PA14/PA15) and I2C1 (PB6/PB7). Those pins float here. A floating RX or I2C line picking up noise can make the bootloader select the wrong interface instead of USB DFU. | The datasheet for C81720 section 3 ("USART on pins PA14/PA15, or PA9/PA10 or I2C on pins PB6/PB7 or through the USB DFU interface"); PA10 already has R43. The bootloader application note (not supplied) gives the pin states. | Check the bootloader note for this device; if it does not enable pull-ups, add 10k to 100k pull-ups on PA15, PB6 and PB7. |
| 13 | NOTE | U1 USBLC6-2SC6 pin 5 on VBUS_F, D1 | The USBLC6's internal VBUS clamp breaks down at 6 V minimum, before D1 (6.67 V minimum). On a hot-plug ring to 9 or 10 V the ESD array takes part of the ring current; it is rated for ESD pulses, not for repeated rings. | The datasheet for C7519 Table 2 (VBR 6 V min); the datasheet for C123790 (VBR 6.67 to 7.37 V). | Acceptable for short rings; consider an SMF5.0A-class clamp or an RC on U1 pin 5 if bench tests show heating. |
| 14 | NOTE | R15/R16 (VOUT_ADC, PA6), R32/R33/R34 (FB, U7 pin 2), R11/R12 (VBUS_ADC, PA2) | With +/-12 V on J2 and on a VBUS ring, these inputs are pushed past their rails and held by the input clamp diodes. Checked currents: VOUT_ADC about 0.11 mA (limit +/-5 mA on TTa pins), FB about 0.7 mA at -12 V and 0.15 mA at +12 V (MCP6002 limit +/-2 mA), VBUS_ADC about 0.25 mA at a 10 V ring. All within limits. With the board unplugged and 12 V on J2 these currents partly back-power +3V3A and +3V3 (U4 then holds the latch cleared, so the output stays off). Negative injection on PA6 disturbs other ADC readings while it lasts. | The datasheet for C81720 Table 21 and Table 22 (TTa VIN max 4.0 V, IINJ +/-5 mA); the datasheet for C7377 absolute maximum ratings. | No change needed; optionally add a Schottky from PA6 to GND as the datasheet suggests for pins that can see negative injection. |
| 15 | NOTE | Q6, R53, D13, CLRn | At -12 V on J2, Q6 (common base) is driven with about 2.3 mA but CLRn's pull-up only supplies 0.33 mA, so Q6 saturates and pulls CLRn about 0.4 to 0.5 V below ground. The currents into U8 pin 6, U5 pin 39 and the U9 outputs are small and within their limits, but it is avoidable. | parts.json Q6: 1 = GND (base), 2 = /latch/REV_E (emitter), 3 = CLRn (collector); the datasheet for C20526 pinout. | Optional: 1k in series with Q6's collector, or a Schottky clamp on CLRn to GND. |
| 16 | NOTE | D11, U4, U8 pin 6, R45, C32 | The latch is cleared through a Schottky from U4's push-pull output: CLRn low is about 0.3 V (U4 VOL at 1.2 mA) plus about 0.25 V (BAT54), so about 0.55 V against U8's VIL of 0.8 V: correct, with 0.25 V margin. CLRn's rise through 10k and 1 nF (about 3 us per volt) is slower than U8's recommended 10 ns/V; the Schmitt inputs make this acceptable for an asynchronous reset. | The datasheet for C9965 (VOL 0.3 V at 1.2 mA); the datasheet for C548409 Tables 7 and 8. | No change; keep U4's load small (do not add more loads to SUP_RSTn). |
| 17 | NOTE | Q3 sink, D6, R28 | The standing sink only works above about 0.8 V out (Q3's emitter at about 0.35 V plus saturation plus D6). Below that only R28 (10k) loads the output, so no-load stability and the ability to pull the output down at very low set points rest on R28 and 88 uF (about 0.9 s decay). | parts.json /output/SINK_*, R28. | Check the loop at 0.05 to 0.8 V with no load in simulation or on the bench. |
| 18 | NOTE | Q3 MMBT3904 | With 12 V fed back into J2, Q3 dissipates about 11 V x 11 mA = 0.13 W continuously, in a 200 mW SOT-23 (625 C/W): about 120 C junction at 40 C ambient. Within rating, but hot. | The datasheet for C20526 (PC 200 mW, RthJA 625 C/W). | Acceptable; a SOT-89 or a larger R29 would cool it. |
| 19 | NOTE | J3 debug header | J3 has SWDIO, SWCLK, 3.3 V, GND and the UART, but not NRST, so a probe cannot connect under reset if firmware reconfigures PA13/PA14. NRST is reachable on TP14. | parts.json J3 pins 1 to 6. | Add NRST to J3 (a 1x7 header) or note TP14 in the first-use sheet. |
| 20 | NOTE | U5 VDDA (pin 9) via R5 2.2 ohm | VDDA sits about 5 to 10 mV below VDD (3 to 4 mA of analogue load through 2.2 ohm, including the 1 mA sink bias) and rises a few microseconds after it. The datasheet asks for VDDA first and greater than or equal to VDD at start-up, but allows VDD above VDDA by up to 0.4 V. | The datasheet for C81720 section 3.5.2 and Table 21. | Acceptable; a ferrite bead (lower DC resistance) is the usual choice. |
| 21 | NOTE | U2 MT3608, C1 | From 5.5 V in to 6.05 V out the duty cycle is about 8 % (about 70 ns on-time at 1.2 MHz), so the MT3608 will skip pulses or run in PFM, with more ripple on +6V_SW. The input has 10 uF against the recommended 22 uF. | The datasheet for C84817 ("Input and output ceramic capacitors of 22 uF are recommended"; automatic PFM). | Check +6V ripple and the linear stage's rejection at bring-up. |
| 22 | NOTE | J2, C24 to C27 | The scope's must-have 9 names "a reverse-current block and a clamp diode" on J2. D5 is the block; there is no clamp diode. The 88 uF of output capacitors absorb ESD easily, and +/-12 V is survived without a clamp (checked), but an inductive kick above 25 V would land on the 25 V capacitors and D6 (30 V). | parts.json OUT net. | Optional: a 15 V bidirectional TVS on OUT, or update the scope to match. |
| 23 | NOTE | Schematic PDF | Most connections are drawn as net labels between part blocks laid out in pin-number order, so the PDF does not show signal flow (for example the output stage on page 6). It matches parts.json, but a human reviewer cannot follow the loops from the picture alone. | PDF pages 4, 6 and 8. | Optional: draw the output stage and the latch as wired circuits. |

## What was checked and found correct

Pin tables were read from the datasheet of each ordered part and compared with parts.json and the footprint's pad numbering.

- U1 USBLC6-2SC6: pins 1 and 6 I/O1 (USB_DM), 3 and 4 I/O2 (USB_DP), 2 GND, 5 VBUS. Correct.
- U2 MT3608: 1 SW, 2 GND, 3 FB, 4 EN, 5 IN, 6 NC. EN tied to IN as the datasheet allows. FB divider 200k/22k gives 6.05 V. L1 10 uH (datasheet range 4.7 to 22 uH), Isat 2.35 A max against about 1.1 A peak. D2 SS14 rectifier with cathode on the output. Correct.
- U3 AMS1117-3.3 in SOT-223: 1 GND, 2 VOUT (tab), 3 VIN, footprint SOT-223-3_TabPin2. Output 3.20 to 3.40 V, above U4's 3.00 V maximum threshold. Correct (stability: finding 7).
- U4 MAX809STRG: 1 GND, 2 RESET (active low, push-pull), 3 VCC; threshold 2.93 V, 140 ms minimum timeout. Correct.
- U5 STM32F072CBT6 LQFP48: every connected pin checked against the pin table: VBAT 1, NRST 7, VSSA 8, VDDA 9, PA0/PA1 CC ADC, PA2 VBUS, PA3 +6V, PA4/PA5 DAC_OUT1/2, PA6 VOUT, PA7 ISENSE, PB0 NTC, PB1 DRIVE_MON (all ADC-capable TTa pins), PA8 LED, PA9/PA10 USART1, PA11 USB_DM, PA12 USB_DP, PA13 SWDIO, PA14 SWCLK, PB3/PB4/PB5 latch, BOOT0 44 with 10k pull-down and the BOOT button to 3.3 V, all VDD/VSS/VDDIO2 pins powered and decoupled. Crystal-less USB with HSI48 and CRS is supported. Correct.
- U6 INA180A1 (pinout A): 1 OUT, 2 GND, 3 IN+ (+6V, supply side of R23), 4 IN- (load side), 5 VS (+3V3A). Common mode 6 V within -0.2 to 26 V; gain 20 gives 2.0 V per amp. Correct.
- U7 MCP6002 SOIC-8: 1 OUTA, 2 INA-, 3 INA+, 4 VSS, 5 INB+, 6 INB-, 7 OUTB, 8 VDD. Correct.
- U8 74LVC1G74: 1 CP, 2 D (high), 3 Q-bar (open), 4 GND, 5 Q, 6 RD-bar (CLRn), 7 SD-bar (tied high), 8 VCC. Correct (footprint: finding 2).
- U9 LM393 SOIC-8: 1 OUT A, 2 IN A-, 3 IN A+, 4 GND, 5 IN B+, 6 IN B-, 7 OUT B, 8 VCC (+6V). Inputs stay below VCC - 2 V. Correct.
- Q1 AOD409 TO-252: pad 1 gate, pad 2 (tab) drain, pad 3 source, matching the KiCad TO-252-2 pads. P-channel, source on the supply side, drain to D5. Vgs reaches about -4 V at full drive against Vth -1.2 to -2.4 V; Vgs and Vds within ratings in every case checked (including -12 V on J2, Vds about -17.5 V).
- Q2, Q3, Q6 MMBT3904 and Q4, Q5 SS8550 (SOT-23): 1 base, 2 emitter, 3 collector, from both datasheets. Correct.
- D6, D8, D10, D11 BAT54A: pin 3 common anode, pins 1 and 2 cathodes. All four wired with the intended current direction.
- D7, D9, D13 1N4148W (pin 1 cathode), D2 and D5 SS14 (pad 1 cathode), D1 SMF6.0A (pad 1 cathode, unidirectional), LEDs (pad 1 cathode to GND). Correct.
- J1 TYPE-C-31-M-12: A4/A9/B4/B9 VBUS, A1/A12/B1/B12 GND, A5 CC1, B5 CC2, A6/B6 D+, A7/B7 D-, SBU open, shell to GND; pad names match the KiCad footprint. 5.1k Rd on each CC. Correct.
- SW1, SW2 TS-1187A: A-B and C-D are joined internally; the footprint's pad 1 pair and pad 2 pair match.
- Loop polarities: voltage loop (FB on the inverting input, DRIVE up gives more output), current loop (ISENSE on the inverting input, U7B can only pull DRIVE down through D8), and both anti-wind-up clamps (Q4 into FB, Q5 into CC_N) all give negative feedback.
- Set-point scaling: FB = 0.4 x OUT + about 20 mV, so 5.0 V needs VSET 2.02 V (DAC range is enough); ISET = 2.0 V per amp.
- Latch: comes up cleared (U4 holds CLRn low through D11 for at least 140 ms, and D10 holds DRIVE low), stays cleared after every trip (U9A, U9B, Q6, SW2, NRST, low 3.3 V), and can only be set by a rising edge on CP (SD-bar tied high, CP pulled down by R44 while the pin floats). The only path around the clock edge is firmware driving PB4 (finding 1).
- Trip thresholds: OC_REF 1.245 V = 0.62 A with a 1 ms filter; OT_REF 0.30 V = NTC 1.0 k = 87 C (from the thermistor's R-T table); reverse trip below about -1.2 V with a 0.5 ms filter.
- Set points read 0 while the DAC pins float (R19, R21), so reset and bootloader leave both loops at zero.
- 12 V back-fed and -12 V on J2: D5 blocks back-feed into the pass path; D6 blocks the sink; every pin current stays inside its limit (finding 14).
- Decoupling present on every IC supply pin; USB D+/D- direct to PA11/PA12 with the internal pull-up.

## What could not be verified

- FB1 GZ2012D601TF (C1017) and the green LED 19-217/GHC-YR1S2/6T (C2986059): no datasheet supplied, so the bead's current rating and DC resistance and the LED's forward voltage at about 1 mA (it may be dim from 3.3 V through 1k) were not checked.
- J1 and J2: their datasheet text could not be extracted; pinout was checked against the USB-C standard and the KiCad footprints named for these parts, not against the vendor drawing.
- The ROM bootloader's pin states (finding 12) need the bootloader application note, which was not supplied.
- Loop stability and transient response (the compensation values quoted in the BOM) were reasoned about but not simulated.
- Thermal behaviour of Q1 and placement of TH1 depend on layout.
- Passive part datasheets (resistors, capacitors) were not checked beyond value, package and voltage rating in the BOM.

## Re-check of the changes, parts hash 1a35c519d60eb0bc6d3dd5d125fc013ea3d8604df9dac29c7c36f04d18aa4aaa

Same rules as before: only the rebuilt PDF, parts.json, the BOM, STOCK_CHECK.csv and the datasheets were used.

Connectivity versus the first review: 151 parts and 90 nets, against 144 and 87 before. The only differences are the stated ones: D14, R54 to R58 and U10 added; U5 pins 38, 39, 40, 42 and 43, Q6 pin 3, J3 and U8 (part and footprint) changed; FB1 part changed; R19 and R21 changed from 1M to 10M. The change note names "R22/R24" for the DAC pull-downs, but parts.json shows R19 and R21 changed, while R22 (10k filter) and R24 (1k gate pull-up) are unchanged, which is right. Every other part keeps the same pins on the same nets.

### Each change checked

| Change | Result |
|---|---|
| D14 B5819W (C8598), pad 1 cathode on CLR_DRV (U5 pin 39), anode on CLRn | Correct polarity (SOD-123, marking bar is the cathode). The MCU can now only pull CLRn low. CLRn low through D14 is VOL plus Vf: the datasheet curve gives 0.3 V at 100 mA, so well under 0.3 V at the 0.33 mA from R45, against U8's VIL of 0.8 V. Reverse leakage at 3.3 V is microamps at 25 C and about 0.1 mA at 75 C, easily sunk by every trip source. OK. |
| R57 10k, OUT_EN to OUT_EN_SNS (U5 pin 40) | A firmware drive on PB4 now moves OUT_EN by only a few millivolts against U8's output. OK. |
| U8 SN74LVC1G74DCUR (C70285) on VSSOP-8_2.3x2mm_P0.5mm | Pinout from the datasheet (DCU): 1 CLK, 2 D, 3 Q-bar, 4 GND, 5 Q, 6 CLR, 7 PRE, 8 VCC; matches parts.json. VIL 0.8 V and VIH 2.0 V at 3.0 to 3.6 V. Footprint: DCU is JEDEC MO-187 CA (lead span 3.0 to 3.2 mm, foot 0.20 to 0.35 mm), the same outline as the KiCad footprint. Its 0.35 x 1.25 mm pads cover every foot, reach about 0.4 mm further under the body than TI's 0.3 x 0.8 mm land, and leave 0.15 mm between pads. OK. |
| U10 USBLC6-2SC6 on CC1 (pins 1, 6) and CC2 (pins 3, 4), pin 5 on VBUS_F, pin 2 GND | The pins are right, but connecting pin 5 to VBUS_F adds a new risk (finding 24). |
| FB1 GZ2012D101TF (C1015), 0.8 A | The BOM gives 0.8 A and 0.15 ohm, above the 0.62 A trip current. No datasheet was supplied for C1015, so the rating is taken from the BOM, not checked. |
| R19, R21 now 10M | The DAC load error with its buffer off is now about 0.15 %, inside the datasheet's 1.5M guidance. A floating-pin side effect is in finding 25. |
| R54, R55, R56 100k pull-ups on PA15 (pin 38), PB6 (pin 42), PB7 (pin 43) | Right pins, all to +3V3. OK. |
| Q6 collector through R58 470R (net REV_C) to CLRn | At -12 V, Q6 saturates near -0.55 V. R45's 0.33 mA across R58 puts CLRn at about -0.35 V, and R58 limits the current into the clamps on U8 pin 6 and the U9 outputs to well under 1 mA. That is inside U8's -0.5 V input rating. When the detector first trips, Q6 needs only about 0.25 mA to take CLRn under 0.8 V. OK. |
| J3 1x7: 1 +3V3, 2 SWDIO, 3 SWCLK, 4 NRST, 5 GND, 6 TX, 7 RX | Correct. GND has moved from pin 4 to pin 5, so the first-use sheet and the silk must show the new order. OK. |

### Status of the earlier findings

| # | Status |
|---|---|
| 1 | Fixed (D14 and R57). |
| 2 | Fixed (TI DCU part on a matching VSSOP-8 footprint). |
| 3 | Not changed (open: the timed trip at the user's limit is still firmware only; record it with the watchdog rule, or add the hardware timer). |
| 4 | Not changed (open: USB inrush). |
| 5 | Fixed, going by the BOM's 0.8 A rating (no datasheet supplied). |
| 6 | Not changed (open: D1 against a 20 V source). |
| 7 | Not changed (open: AMS1117 with ceramic output only). |
| 8 | Not changed (open: Kelvin sense on the power nets). |
| 9 | Fixed by U10, but U10's pin 5 connection adds finding 24. |
| 10 | Fixed (10M loads); see finding 25. |
| 11 | Not changed (open: calibration plan). |
| 12 | Fixed (R54 to R56). |
| 13 | Not changed (note). |
| 14 | Not changed (note; all currents within limits). |
| 15 | Fixed (R58). |
| 16 | Changed: the low levels still pass (through D11 about 0.55 V; through D14 and R58 below 0.3 V; VIL 0.8 V). The TI part does not claim Schmitt-trigger inputs, so CLRn's slow RC edge is now outside its 10 ns/V figure. On CLR a slow or noisy edge can only clear the latch, never set it, so this stays an accepted note. |
| 17 | Not changed (note). |
| 18 | Not changed (note). |
| 19 | Fixed (NRST on J3 pin 4). |
| 20 | Not changed (note). |
| 21 | Not changed (note). |
| 22 | Not changed (note). |
| 23 | Not changed (note). |

### New findings

| # | Severity | Refs and nets | What is wrong | Evidence | Suggested fix |
|---|---|---|---|---|---|
| 24 | RISK | U10 pin 5 on VBUS_F; CC1, CC2 | The USBLC6 has steering diodes from each I/O pin up to its VBUS pin. Before a source turns VBUS on, it drives its Rp current into CC (80, 180 or 330 uA) while VBUS_F is still at 0 V. U10's upper diode then conducts into VBUS_F and clamps CC at about one diode drop (roughly 0.5 to 0.7 V) instead of the 0.9 to 1.7 V that Rd alone would give. With a 3 A source (330 uA), CC can sit below the source's Ra/Rd threshold of about 0.8 V, so the source may read an Ra and never apply VBUS. The same current also charges VBUS from CC, which a source checks is near 0 V before switching on. | The datasheet for C7519 Figure 1 (diodes from I/O1 and I/O2 to VBUS); parts.json U10.5 on VBUS_F. | Leave U10 pin 5 unconnected (the I/O pins are then clamped through the internal zener at about 6 to 7 V, which is fine for CC), or use a CC ESD part that clamps to GND only. Test attachment with a 1.5 A and a 3 A USB-C source. The BOM row for U1 and U10 still says "ESD array on D+ and D-". |
| 25 | NOTE | R19, R21 (10M), C21, C22, U5 PA4/PA5 | The pull-downs now set the floating level only loosely. A floating TTa pin may leak up to +/-0.1 uA (digital input, the reset state) or +/-0.2 uA (analogue mode), which is +/-1 to 2 V across 10M. C21 also decays with a 10 s time constant. The latch is still cleared at reset, so the output stays off; this only weakens the "set points 0 V while the pin floats" backup and the scope's "both set points 0 at reset" check. | The datasheet for C81720 Table 53 (Ilkg). | 2.2M to 4.7M keeps the load error at 0.3 to 0.7 % and the worst-case float near 0.2 to 1 V. Or have the self-test check the set points only after the DACs are driven. |
| 26 | NOTE | U5 pin 39, D14, CLRn | Since D14 was added, the MCU can no longer read CLRn: PB3 sits behind D14 and reads CLR_DRV. Firmware now learns about a trip only from OUT_EN_SNS. A trip source that is still active only shows up as a set attempt that fails. | parts.json CLR_DRV = D14.1, U5.39. | Accept and write it into the firmware and self-test notes (TP12 for the bench), or read CLRn on a spare pin through 10k. |
| 27 | NOTE | U8 SN74LVC1G74DCUR | Stock is 4,341: above the 1,000 rule but thin, and an Extended part. | STOCK_CHECK.csv. | Note a second source in the same MO-187 outline with the same pinout. |

## Re-check, parts hash 0b2697b90764016a2649ddd0a90e6a7db7fec28b04001e7e533411e788e7918c

Same rules: outputs and datasheets only. Compared with hash 1a35c519..., parts.json differs only in R19 and R21 (10M to 2M, C22976) and U10 pin 5 (now on its own unconnected net). That is 91 nets against 90 before, because the open pin has its own net. Nothing else changed.

| # | Status |
|---|---|
| 24 | Fixed. With U10 pin 5 open, the CC lines no longer have a path into VBUS_F, so the source's Rp current and CC level are as Rd alone sets them. The datasheet for C7519 neither allows nor forbids an open VBUS pin. Its rail-to-rail topology (section 2.1: VCL+ = VBR of the internal clamp + VF, VCL- = -VF) means an I/O pin then clamps to GND at about 7 V (VBR 6 V min plus one diode) at low current, and up to the Table 2 values (12 V at 1 A, 17 V at 5 A, I/O to GND) on a strike. That stands off the CC range (2.04 V normal, 5.5 V fault), and the 10k resistors R9 and R10 protect the MCU from the rest. The line capacitance may differ a little from the 3.5 pF figure, which was measured with VBUS biased; that does not matter on CC. |
| 25 | Fixed. With 2M, the DAC load error with the buffer off is at most about 0.75 % (15k / 2M), inside the datasheet's 1.5M guidance for 1 %. A floating pin's leakage (+/-0.1 to 0.2 uA) now moves a set point by at most about +/-0.2 to 0.4 V, and C21 decays with about a 2 s time constant. The latch still holds the output off at reset. |
| 26, 27 | Not changed (notes). |

New: none. A minor carry-over: the BOM description shared by U1 and U10 still says "ESD array on D+ and D-"; it should mention CC for U10.

## Re-check, parts hash fd878502b22a96454378024960b21caf0653988da4a96eda8062d81d39671b95

Written by the board's own thread, not independently: the change is one land pattern, re-opened on the owner's card
2026-11-20 ("Re-open gate P for U8's land"). Compared with hash 0b2697b9, parts.json differs in two ways only:

- U8's footprint is now `demo5v:VSSOP-8_2.3x2mm_P0.5mm_TI_DCU0008A`, drawn from TI's DCU0008A land pattern example in
  the SN74LVC1G74 datasheet (8X 0.3 x 0.85 mm pads, 0.5 mm pitch, rows 3.1 mm apart centre to centre, NSMD 0.05 mm).
  KiCad's generic VSSOP-8 land (0.35 mm pads, 0.15 mm gaps) broke the board's 0.2 mm power clearance between U8's
  +3V3 and GND pins and their neighbours at gate A. Same pin numbers, same nets, same part and order code.
- Twelve net names moved with the MCU page split (/mcu/X -> /mcu_1/X, /mcu/BOOT0 -> BOOT0): the same pins and classes,
  and the gate P match pairs them by pins (the owner's card 2026-11-20, "Match nets by their pins").

Findings 1 to 27: unchanged by this. New: none.
