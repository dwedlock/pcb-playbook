# USB bench supply, 0-5 V 0.5 A (pipeline demo): trace sheets

Board demo5v rev B, 91 nets on 9 schematic page(s). Open TRACE_SHEETS.html, click an item and follow the lit wires with this list beside them.

## T1 Rail VBUS
Check: from its source to every pin it feeds: each supply pin listed is on the right rail, with its capacitor. Pages: usb.
- source: J1 USB-C
- v max: 5.5 V (rings to about 9 V at plug-in; 20 V from a faulty PD charger)
- i max: 0.9 A (5.0 V 0.5 A out); firmware holds it to 0.5 A on a port that does not offer more
- protection: F1 resettable fuse (1.5 A hold), then D1 clamp on VBUS_F
- Comes in at: J1.A4 VBUS, J1.A9 VBUS, J1.B4 VBUS, J1.B9 VBUS
- Goes on through: F1 (PTC 1.5A 24V) to VBUS_F

## T2 Rail VBUS_F
Check: from its source to every pin it feeds: each supply pin listed is on the right rail, with its capacitor. Pages: usb, power, mcu_1, test.
- source: VBUS through F1
- v max: 10.3 V while D1 clamps a ring (U2 26 V, U1 and the capacitors 25 V)
- i max: 0.9 A
- protection: D1 SMF6.0A; a steady 20 V overheats D1 until F1 opens (D1 may not survive)
- Comes from: VBUS through F1 (PTC 1.5A 24V)
- Feeds these supply pins: U1.5 VBUS (USBLC6-2SC6), U2.5 IN (MT3608)
- Other IC pins on it: U2.4 EN (MT3608)
- Goes on through: L1 (10uH 2.35A) to BOOST_SW
- Capacitors to ground (2, 10.1 uF in all): C1 10uF 25V, C2 100nF 50V
- Resistors: R11 10k to VBUS_ADC
- Other parts: D1 SMF6.0A to GND
- Test points: TP3

## T3 Rail BOOST_SW
Check: from its source to every pin it feeds: each supply pin listed is on the right rail, with its capacitor. Pages: power.
- Comes from: VBUS_F through L1 (10uH 2.35A)
- Other IC pins on it: U2.1 SW (MT3608)
- Goes on through: D2 (SS14) to +6V_SW

## T4 Rail +6V_SW
Check: from its source to every pin it feeds: each supply pin listed is on the right rail, with its capacitor. Pages: power.
- source: U2 boost through D2
- v max: 6.2 V (6.05 V set by R3 and R4 at 1 %, U2 reference 2 %; 25 V capacitors)
- i max: 0.6 A
- protection: F1; U2's 4 A switch limit
- Comes from: BOOST_SW through D2 (SS14)
- Goes on through: FB1 (100R 0.8A) to +6V
- Capacitors to ground (2, 44 uF in all): C3 22uF 25V, C4 22uF 25V
- Resistors: R3 200k to BOOST_FB

## T5 Rail +6V
Check: from its source to every pin it feeds: each supply pin listed is on the right rail, with its capacitor. Pages: power, mcu_1, output, latch, test.
- source: +6V_SW through FB1
- v max: 6.2 V
- i max: 0.6 A
- protection: as +6V_SW
- Comes from: +6V_SW through FB1 (100R 0.8A)
- Feeds these supply pins: U3.3 VI (AMS1117-3.3), U9.8 VCC (LM393)
- Other IC pins on it: U6.3 IN+ (INA180A1)
- Goes on through: R23 (0.1R 1%) to PASS_S, U3 (AMS1117-3.3) to +3V3
- Capacitors to ground (4, 54.1 uF in all): C5 22uF 25V, C6 22uF 25V, C7 10uF 25V, C33 100nF 50V
- Resistors: R13 22k to VRAIL_ADC
- Test points: TP4

## T6 Rail PASS_S
Check: from its source to every pin it feeds: each supply pin listed is on the right rail, with its capacitor. Pages: output.
- source: +6V through R23 0.1 ohm
- v max: 6.2 V
- i max: 0.52 A, a few amps for microseconds into a short
- protection: the current loop (U7B), the 0.62 A trip (U9A)
- Comes from: +6V through R23 (0.1R 1%)
- Other IC pins on it: U6.4 IN- (INA180A1)
- Goes on through: Q1 (AOD409) to PASS_D
- Resistors: R24 1k to PASS_G

## T7 Rail +3V3
Check: from its source to every pin it feeds: each supply pin listed is on the right rail, with its capacitor. Pages: power, mcu_1, mcu_2, debug, latch, test.
- source: U3 AMS1117-3.3 from +6V
- v max: 3.37 V
- i max: 0.05 A (0.14 W in U3)
- protection: U3 current limit and thermal shutdown; U4 holds the output stage off below 2.93 V
- Comes from: +6V through U3 (AMS1117-3.3)
- Connector pins: J3.1
- Feeds these supply pins: U4.3 VCC (MAX809S), U5.1 VBAT (STM32F072CBT6), U5.24 VDD_24 (STM32F072CBT6), U5.36 VDDIO2 (STM32F072CBT6), U5.48 VDD_48 (STM32F072CBT6), U8.8 VCC (SN74LVC1G74)
- Other IC pins on it: U8.2 D (SN74LVC1G74), U8.7 SDn (SN74LVC1G74)
- Goes on through: R5 (2.2R) to +3V3A
- Capacitors to ground (8, 27.3 uF in all): C8 22uF 25V, C10 100nF 50V, C11 100nF 50V, C12 100nF 50V, C13 100nF 50V, C14 4.7uF 16V, C15 100nF 50V, C31 100nF 50V
- Resistors: R6 1k to LED_PWR, R7 10k to NRST, R43 100k to UART_RX, R45 10k to CLRn, R54 100k to BL_PA15, R55 100k to BL_PB6, R56 100k to BL_PB7
- Other parts: SW1 BOOT to BOOT0
- Test points: TP5

## T8 Rail PASS_D
Check: from its source to every pin it feeds: each supply pin listed is on the right rail, with its capacitor. Pages: output.
- source: Q1 drain
- v max: 6.2 V
- i max: 0.52 A
- protection: D5 blocks anything fed back from J2
- Comes from: PASS_S through Q1 (AOD409)
- Goes on through: D5 (SS14) to OUT

## T9 Rail +3V3A
Check: from its source to every pin it feeds: each supply pin listed is on the right rail, with its capacitor. Pages: power, mcu_1, output, latch, test.
- source: +3V3 through R5 2.2 ohm
- v max: 3.37 V
- i max: 0.01 A
- protection: as +3V3
- Comes from: +3V3 through R5 (2.2R)
- Feeds these supply pins: U5.9 VDDA (STM32F072CBT6), U6.5 VS (INA180A1), U7.8 VDD (MCP6002)
- Capacitors to ground (5, 6 uF in all): C9 4.7uF 16V, C16 100nF 50V, C17 1uF 25V, C23 100nF 50V, C28 100nF 50V
- Resistors: R30 2.2k to SINK_B, R34 1M to FB, R48 33k to OC_REF, R50 10k to NTC_V, R51 100k to OT_REF
- Test points: TP6

## T10 Rail OUT
Check: from its source to every pin it feeds: each supply pin listed is on the right rail, with its capacitor. Pages: mcu_1, output, latch.
- source: Q1 through D5; or the user's load
- v max: 5.0 V set; 12 V either way from a battery on J2
- i max: 0.5 A
- protection: D5 blocks a back-feed; Q6 switches the output off on a reverse voltage; 25 V capacitors
- Comes from: PASS_D through D5 (SS14)
- Connector pins: J2.1
- Capacitors to ground (4, 88 uF in all): C24 22uF 25V, C25 22uF 25V, C26 22uF 25V, C27 22uF 25V
- Resistors: R15 100k to VOUT_ADC, R28 10k to GND, R32 15k to FB, R53 4.7k to REV_K
- Other parts: D6.3 A (BAT54A)
- Test points: TP1

## T11 Ground
Check: every ground pin of every IC and connector is on it, and nothing that should float is. Pages: usb, power, mcu_1, setpoints, output, debug, latch, test.
- GND: IC ground pins: U1.2 GND (USBLC6-2SC6), U2.2 GND (MT3608), U3.1 GND (AMS1117-3.3), U4.1 GND (MAX809S), U5.8 VSSA (STM32F072CBT6), U5.23 VSS_23 (STM32F072CBT6), U5.35 VSS_35 (STM32F072CBT6), U5.47 VSS_47 (STM32F072CBT6), U6.2 GND (INA180A1), U7.4 VSS (MCP6002), U8.4 GND (SN74LVC1G74), U9.4 GND (LM393), U10.2 GND (USBLC6-2SC6)
- GND: connector pins: J1.A1 GND, J1.A12 GND, J1.B1 GND, J1.B12 GND, J1.SH SHIELD, J2.2, J3.5
- GND: other parts: 33 capacitors (C1, C2, C3, C4, C5, C6, C7, C8, C9, C10, C11, C12, C13, C14, C15, C16, C17, C18, C19, C20, C21, C22, C23, C24, C25, C26, C27, C28, C31, C32, C33, C34, C35), 4 diodes (D1, D3, D4, D12), 4 mounting holes (H1, H2, H3, H4), 1 transistors (Q6), 18 resistors (R1, R2, R4, R8, R12, R14, R16, R19, R21, R26, R27, R28, R29, R31, R33, R44, R49, R52), 1 switches (SW2), 1 thermistors (TH1), 2 test points (TP2, TP15)

## T12 USB
Check: each data and CC line from the connector to its protection and on to the chip; the pair is not swapped. Pages: usb, mcu_1.
- CC1_ADC: U5.10 PA0 (STM32F072CBT6); R9 10k to CC1
- CC2_ADC: U5.11 PA1 (STM32F072CBT6); R10 10k to CC2
- CC1: J1.A5 CC1 (USB-C), U10.1 IO1_A (USBLC6-2SC6), U10.6 IO1_B (USBLC6-2SC6); R1 5.1k to GND (pull-down), R9 10k to CC1_ADC
- CC2: J1.B5 CC2 (USB-C), U10.3 IO2_A (USBLC6-2SC6), U10.4 IO2_B (USBLC6-2SC6); R2 5.1k to GND (pull-down), R10 10k to CC2_ADC
- USB_DM: J1.A7 DN1 (USB-C), J1.B7 DN2 (USB-C), U1.1 IO1_A (USBLC6-2SC6), U1.6 IO1_B (USBLC6-2SC6), U5.32 PA11 (STM32F072CBT6)
- USB_DP: J1.A6 DP1 (USB-C), J1.B6 DP2 (USB-C), U1.3 IO2_A (USBLC6-2SC6), U1.4 IO2_B (USBLC6-2SC6), U5.33 PA12 (STM32F072CBT6)

## T13 UART
Check: each transmit pin goes to a receive pin, at the same voltage. Pages: mcu_1, debug.
- DBG_RX: J3.7 (DEBUG); R42 1k to UART_RX
- DBG_TX: J3.6 (DEBUG); R41 1k to UART_TX
- UART_RX: U5.31 PA10 (STM32F072CBT6); R42 1k to DBG_RX, R43 100k to +3V3 (pull-up)
- UART_TX: U5.30 PA9 (STM32F072CBT6); R41 1k to DBG_TX

## T14 Programming and debug header
Check: every header pin goes to the pin the programmer expects, and the header has a ground and a reference. Pages: mcu_1, debug, latch, test.
- DBG_RX: J3.7 (DEBUG); R42 1k to UART_RX
- DBG_TX: J3.6 (DEBUG); R41 1k to UART_TX
- NRST: J3.4 (DEBUG), U5.7 NRST (STM32F072CBT6), D11.1 K1 (BAT54A); C18 100nF 50V to GND, R7 10k to +3V3 (pull-up); test point TP14
- SWCLK: J3.3 (DEBUG), U5.37 PA14 (STM32F072CBT6)
- SWDIO: J3.2 (DEBUG), U5.34 PA13 (STM32F072CBT6)
- UART_RX: U5.31 PA10 (STM32F072CBT6); R42 1k to DBG_RX, R43 100k to +3V3 (pull-up)
- UART_TX: U5.30 PA9 (STM32F072CBT6); R41 1k to DBG_TX

## T15 Reset and boot pins
Check: each pin has its pull, its capacitor or button, and nothing else holds it. Pages: power, mcu_1, mcu_2, output, debug, latch, test.
- BOOT0: U5.44 BOOT0 (STM32F072CBT6), SW1.2 B (BOOT); R8 10k to GND (pull-down)
- NRST: J3.4 (DEBUG), U5.7 NRST (STM32F072CBT6), D11.1 K1 (BAT54A); C18 100nF 50V to GND, R7 10k to +3V3 (pull-up); test point TP14
- SUP_RSTn: U4.2 RESETn (MAX809S), D10.2 K2 (BAT54A), D11.2 K2 (BAT54A)

## T16 Not on this board: I2C, SPI
Check: the board is meant to have none of these (a bus under another name would be listed with the signals of its page).

## T17 Other signals on page power
Check: each net goes from the pin that drives it to the pins that use it, and to nothing else. Pages: power.
- BOOST_FB: U2.3 FB (MT3608); R3 200k to +6V_SW (divider), R4 22k to GND (divider)
- LED_PWR: ; D3 green to GND, R6 1k to +3V3 (pull-up)

## T18 Other signals on page mcu_1
Check: each net goes from the pin that drives it to the pins that use it, and to nothing else. Pages: mcu_1, latch.
- BL_PA15: U5.38 PA15 (STM32F072CBT6); R54 100k to +3V3 (pull-up)
- BL_PB6: U5.42 PB6 (STM32F072CBT6); R55 100k to +3V3 (pull-up)
- BL_PB7: U5.43 PB7 (STM32F072CBT6); R56 100k to +3V3 (pull-up)
- DRIVE_MON: U5.19 PB1 (STM32F072CBT6); C20 10nF 50V to GND, R17 100k to DRIVE
- LED_RED: ; D4 red to GND, R18 1k to LED_RED_DRV
- LED_RED_DRV: U5.29 PA8 (STM32F072CBT6); R18 1k to LED_RED
- VBUS_ADC: U5.12 PA2 (STM32F072CBT6); R11 10k to VBUS_F (divider), R12 10k to GND (divider)
- VOUT_ADC: U5.16 PA6 (STM32F072CBT6); C19 100nF 50V to GND, R15 100k to OUT (divider), R16 47k to GND (divider)
- VRAIL_ADC: U5.13 PA3 (STM32F072CBT6); R13 22k to +6V (divider), R14 10k to GND (divider)
- CLR_DRV: U5.39 PB3 (STM32F072CBT6); D14 B5819W to CLRn
- OUT_EN_SNS: U5.40 PB4 (STM32F072CBT6); R57 10k to OUT_EN

## T19 Other signals on page setpoints
Check: each net goes from the pin that drives it to the pins that use it, and to nothing else. Pages: mcu_1, setpoints, output, test.
- ISET: U7.5 INB+ (MCP6002); C22 100nF 50V to GND, R22 10k to ISET_DAC; test point TP8
- ISET_DAC: U5.15 PA5 (STM32F072CBT6); R21 2M to GND (pull-down), R22 10k to ISET
- VSET: U7.3 INA+ (MCP6002); C21 1uF 25V to GND, R20 10k to VSET_DAC; test point TP7
- VSET_DAC: U5.14 PA4 (STM32F072CBT6); R19 2M to GND (pull-down), R20 10k to VSET

## T20 Other signals on page output
Check: each net goes from the pin that drives it to the pins that use it, and to nothing else. Pages: mcu_1, output, latch, test.
- CCCL_B: Q5.1 B (SS8550); R40 10k to DRIVE
- CCCL_C: Q5.3 C (SS8550); D9 1N4148W to CC_N
- CC_F: ; C30 100nF 50V to CC_N, R39 100R to DRIVE
- CC_N: U7.6 INB- (MCP6002); C30 100nF 50V to CC_F, D9 1N4148W to CCCL_C, R38 4.7k to ISENSE
- CC_O: U7.7 OUTB (MCP6002), Q5.2 E (SS8550), D8.1 K1 (BAT54A), D8.2 K2 (BAT54A)
- CVCL_B: Q4.1 B (SS8550); R37 10k to DRIVE
- CVCL_C: Q4.3 C (SS8550); D7 1N4148W to FB
- CV_F: ; C29 1uF 25V to FB, R36 3.3k to DRIVE
- CV_O: U7.1 OUTA (MCP6002), Q4.2 E (SS8550); R35 2.2k to DRIVE
- DRV_B: Q2.1 B (MMBT3904); R25 10k to DRIVE, R26 22k to GND (pull-down)
- DRV_E: Q2.2 E (MMBT3904); R27 150R to GND (pull-down)
- PASS_G: Q1.1 G (AOD409), Q2.3 C (MMBT3904); R24 1k to PASS_S (pull-up)
- SINK_B: Q3.1 B (MMBT3904); R30 2.2k to +3V3A (divider), R31 1k to GND (divider)
- SINK_C: Q3.3 C (MMBT3904), D6.1 K1 (BAT54A), D6.2 K2 (BAT54A)
- SINK_E: Q3.2 E (MMBT3904); R29 33R to GND (pull-down)
- DRIVE: D8.3 A (BAT54A), D10.3 A (BAT54A); R17 100k to DRIVE_MON, R25 10k to DRV_B, R35 2.2k to CV_O, R36 3.3k to CV_F, R37 10k to CVCL_B, R39 100R to CC_F, R40 10k to CCCL_B; test point TP10
- FB: U7.2 INA- (MCP6002); C29 1uF 25V to CV_F, D7 1N4148W to CVCL_C, R32 15k to OUT (divider), R33 10k to GND (divider), R34 1M to +3V3A (divider); test point TP11
- ISENSE: U5.17 PA7 (STM32F072CBT6), U6.1 OUT (INA180A1); R38 4.7k to CC_N, R47 10k to ISENSE_F; test point TP9

## T21 Other signals on page latch
Check: each net goes from the pin that drives it to the pins that use it, and to nothing else. Pages: mcu_1, output, latch, test.
- ISENSE_F: U9.2 INA- (LM393); C34 100nF 50V to GND, R47 10k to ISENSE
- LED_ON: ; D12 yellow to GND, R46 1k to OUT_EN
- OC_REF: U9.3 INA+ (LM393); R48 33k to +3V3A (divider), R49 20k to GND (divider)
- OT_REF: U9.6 INB- (LM393); R51 100k to +3V3A (divider), R52 10k to GND (divider)
- REV_C: Q6.3 C (MMBT3904); R58 470R to CLRn
- REV_E: Q6.2 E (MMBT3904); C35 100nF 50V to GND, D13 1N4148W to REV_K
- REV_K: ; D13 1N4148W to REV_E, R53 4.7k to OUT (pull-up)
- CLRn: U8.6 RDn (SN74LVC1G74), U9.1 OUTA (LM393), U9.7 OUTB (LM393), SW2.1 A (OFF), D11.3 A (BAT54A); C32 1nF 50V to GND, D14 B5819W to CLR_DRV, R45 10k to +3V3 (pull-up), R58 470R to REV_C; test point TP12
- NTC_V: U5.18 PB0 (STM32F072CBT6), U9.5 INB+ (LM393); R50 10k to +3V3A (pull-up), TH1 10k B3950 to GND
- OUT_ARM: U5.41 PB5 (STM32F072CBT6), U8.1 CP (SN74LVC1G74); R44 100k to GND (pull-down)
- OUT_EN: U8.5 Q (SN74LVC1G74), D10.1 K1 (BAT54A); R46 1k to LED_ON, R57 10k to OUT_EN_SNS; test point TP13

## T22 Pins left open
Check: each open pin may be left open (the datasheet says so), and none is an input that floats. Pages: usb, power, mcu_1, latch.
- J1 (USB-C): A8 SBU1, B8 SBU2
- U2 (MT3608): 6 NC
- U5 (STM32F072CBT6): 2 PC13, 3 PC14, 4 PC15, 5 PF0, 6 PF1, 20 PB2, 21 PB10, 22 PB11, 25 PB12, 26 PB13, 27 PB14, 28 PB15, 45 PB8, 46 PB9
- U8 (SN74LVC1G74): 3 Qn
- U10 (USBLC6-2SC6): 5 VBUS

## Look at

- supply pin U10.5 VBUS is on unconnected-(U10-VBUS-Pad5), which is not a supply rail (it is not connected). Designer's note: left open on purpose: on VBUS_F its diodes would feed the source's CC current into an unpowered VBUS (the note on U10 in scripts/design.py)
# Major ICs against the datasheet's typical application

## A1 U2 MT3608
Datasheet: MT3608 datasheet, Aerosemi rev 1.1 (https://jlcpcb.com/partdetail/C84817). Figure 1, basic application circuit, page 1

| Pin | Name | On this board | The datasheet shows | Result |
|---|---|---|---|---|
| 1 | SW | BOOST_SW: D2 SS14 to +6V_SW, L1 10uH 2.35A to VBUS_F | the inductor from VIN and the Schottky diode's anode (pin table, page 2) | as the datasheet: ok L1 on the net; ok D2 on the net |
| 2 | GND | GND: ground | ground | as the datasheet: ok on ground |
| 3 | FB | BOOST_FB: R3 200k to +6V_SW (divider), R4 22k to GND (divider) | the divider tap: R1 from VOUT, R2 to ground; VOUT = 0.6 V x (1 + R1/R2) (page 6) | as the datasheet: ok R4 22k to GND; ok R3 200k to +6V_SW. R3 200k and R4 22k give 0.6 x (1 + 200/22) = 6.05 V; the figure's 110k and 15k give 5 V |
| 4 | EN | VBUS_F: rail, 10 pins; 2 capacitors to ground, 10.1 uF | high to run; tie to the input supply for automatic start-up when not used (page 2) | as the datasheet: ok on VBUS_F |
| 5 | IN | VBUS_F: rail, 10 pins; 2 capacitors to ground, 10.1 uF | the input supply, bypassed at the pin; CIN 22 uF ceramic (figure 1, page 6) | differs, reason given: ok on a supply rail (VBUS_F); NOT 10.1 uF to ground (at least 22 uF wanted). Why: 10 uF, not 22 uF: USB allows about 10 uF on VBUS at plug-in (the note on C1 in design.py) |
| 6 | NC | (open): nothing (left open) | no connect | as the datasheet: ok left open |
|  | node | +6V_SW: C3 22uF 25V to GND, C4 22uF 25V to GND, D2 SS14 to BOOST_SW, FB1 100R 0.8A to +6V, R3 200k to BOOST_FB | COUT 22 uF ceramic from the diode's cathode to ground | as the datasheet: ok 44 uF to ground (at least 22 uF wanted). two 22 uF here, then FB1 and three more capacitors on +6V |
- Note: L1 is 10 uH where the figure shows 4.7 uH: inside the 4.7 to 22 uH the datasheet recommends (page 6).
- Note: The output is 6.05 V, not the figure's 5 V: the linear stage after it needs the headroom.

## A2 U3 AMS1117-3.3
Datasheet: AMS1117 datasheet, Advanced Monolithic Systems (https://jlcpcb.com/partdetail/C6186). Figure 1 (adjustable part; the fixed 3.3 V part has no R1, R2 or CADJ), page 4

| Pin | Name | On this board | The datasheet shows | Result |
|---|---|---|---|---|
| 1 | GND | GND: ground | ground on a fixed-voltage part (pin 1 is GND/ADJ, page 1) | as the datasheet: ok on ground |
| 2 | VO | +3V3: rail, 28 pins; 8 capacitors to ground, 27.3 uF | the output and the tab; 22 uF solid tantalum to ground ensures stability (page 4) | differs, reason given: ok 27.3 uF to ground (at least 22 uF wanted). Why: C8 is a 22 uF ceramic, not a tantalum: recorded at gate P as a known limit (review finding 7, the owner's sheet item), to be watched for ringing at bring-up |
| 3 | VI | +6V: rail, 11 pins; 4 capacitors to ground, 54.1 uF | the input, 15 V at most, 1.3 V or more above the output at full load (pages 2 and 3) | as the datasheet: ok on +6V. 6 V in for 3.3 V out; the figure shows no input capacitor, C7 10 uF is fitted |
- Note: The figure's D1 (output to input) is for a crowbar on the input; the datasheet says it is not usually needed, and none is fitted.

## A3 U5 STM32F072CBT6
Datasheet: STM32F072x8/xB datasheet, DocID025004 rev 5 (https://jlcpcb.com/partdetail/C81720). Figure 13, power supply scheme, page 49; Figure 25, recommended NRST pin protection, page 84

| Pin | Name | On this board | The datasheet shows | Result |
|---|---|---|---|---|
| 1 | VBAT | +3V3: rail, 28 pins; 8 capacitors to ground, 27.3 uF | a backup supply of 1.65 to 3.6 V (figure 13) | differs, reason given: ok on a supply rail (+3V3). Why: no backup battery on this board: the pin is tied to +3V3 with its own 100 nF (C15) |
| 3 | PC14 | (open): nothing (left open) | the 32.768 kHz crystal, if one is used (figure 18) | differs, reason given: ok left open. Why: no clock crystal: nothing on this board keeps time |
| 4 | PC15 | (open): nothing (left open) | the 32.768 kHz crystal, if one is used (figure 18) | differs, reason given: ok left open. Why: no clock crystal: nothing on this board keeps time |
| 5 | PF0 | (open): nothing (left open) | the 4 to 32 MHz crystal, if one is used (figure 17) | differs, reason given: ok left open. Why: no crystal: USB runs from the internal 48 MHz oscillator trimmed from the USB data stream (section 3.21, page 27) |
| 6 | PF1 | (open): nothing (left open) | the 4 to 32 MHz crystal, if one is used (figure 17) | differs, reason given: ok left open. Why: no crystal: USB runs from the internal 48 MHz oscillator trimmed from the USB data stream (section 3.21, page 27) |
| 7 | NRST | NRST: J3.4 (DEBUG), D11.1 K1 (BAT54A); C18 100nF 50V to GND, R7 10k to +3V3 (pull-up); test point TP14 | 0.1 uF to ground at the pin; the pull-up is inside the chip, about 40k (figure 25) | differs, reason given: ok 1 x 100 nF to ground (C18). Why: R7 10k to +3V3 as well: leakage through D11 while CLRn is low must not reset the chip (the note on R7); the supervisor's diode D11, the debug header and TP14 are on the net too |
| 8 | VSSA | GND: ground | ground, each VSS pin (figure 13) | as the datasheet: ok on ground |
| 9 | VDDA | +3V3A: rail, 15 pins; 5 capacitors to ground, 6 uF | 10 nF and 1 uF to VSSA at the pin (figure 13) | LOOK AT: NOT no 10 nF capacitor to ground; ok 6 uF to ground (at least 1 uF wanted) |
| 9 | VDDA | +3V3A: rail, 15 pins; 5 capacitors to ground, 6 uF | equal to or higher than VDD (table 24); VDD above VDDA by 0.4 V at most (table 21) | differs, reason given. Why: fed from +3V3 through R5 2.2 ohm, so it sits 5 to 10 mV below VDD and rises a few microseconds after it: inside the 0.4 V of table 21 (gate P review finding 20, accepted) |
| 23 | VSS_23 | GND: ground | ground, each VSS pin (figure 13) | as the datasheet: ok on ground |
| 24 | VDD_24 | +3V3: rail, 28 pins; 8 capacitors to ground, 27.3 uF | 100 nF at each VDD pin and one 4.7 uF for them all, ceramic, at the pins (figure 13) | as the datasheet: ok on +3V3; ok 6 x 100 nF to ground (C10, C11, C12, C13, C15, C31); ok 27.3 uF to ground (at least 4.7 uF wanted) |
| 32 | PA11 | USB_DM: J1.A7 DN1 (USB-C), J1.B7 DN2 (USB-C), U1.1 IO1_A (USBLC6-2SC6), U1.6 IO1_B (USBLC6-2SC6) | USB_DM, no series resistor needed (table 70 note 3, page 99) | as the datasheet: ok on USB_DM |
| 33 | PA12 | USB_DP: J1.A6 DP1 (USB-C), J1.B6 DP2 (USB-C), U1.3 IO2_A (USBLC6-2SC6), U1.4 IO2_B (USBLC6-2SC6) | USB_DP, no series resistor needed; the pull-up is inside the chip (page 99) | as the datasheet: ok on USB_DP |
| 34 | PA13 | SWDIO: J3.2 (DEBUG) | SWDIO after reset, pulled up inside (table 13 note 4, page 40) | as the datasheet: ok on SWDIO |
| 35 | VSS_35 | GND: ground | ground, each VSS pin (figure 13) | as the datasheet: ok on ground |
| 36 | VDDIO2 | +3V3: rail, 28 pins; 8 capacitors to ground, 27.3 uF | its own supply of 1.65 to 3.6 V with 100 nF and 4.7 uF; never present without VDD (figure 13, table 24) | differs, reason given: ok on a supply rail (+3V3); ok 6 x 100 nF to ground (C10, C11, C12, C13, C15, C31); ok 27.3 uF to ground (at least 4.7 uF wanted). Why: tied to VDD (+3V3), so both arrive together and share the one 4.7 uF (C14) and the regulator's 22 uF (C8); its own 100 nF is fitted |
| 37 | PA14 | SWCLK: J3.3 (DEBUG) | SWCLK after reset, pulled down inside (table 13 note 4, page 40) | as the datasheet: ok on SWCLK |
| 44 | BOOT0 | BOOT0: SW1.2 B (BOOT); R8 10k to GND (pull-down) | the boot pin: low starts the user program, high the ROM loader (section 3.3, page 13); no circuit is drawn | as the datasheet: ok R8 10k to GND. R8 10k holds it low; SW1 pulls it to +3V3 while held |
| 47 | VSS_47 | GND: ground | ground, each VSS pin (figure 13) | as the datasheet: ok on ground |
| 48 | VDD_48 | +3V3: rail, 28 pins; 8 capacitors to ground, 27.3 uF | 100 nF at each VDD pin and one 4.7 uF for them all, ceramic, at the pins (figure 13) | as the datasheet: ok on +3V3; ok 6 x 100 nF to ground (C10, C11, C12, C13, C15, C31); ok 27.3 uF to ground (at least 4.7 uF wanted) |

I/O pins (traced on the sheets, not part of the application circuit): 2 PC13 (open), 10 PA0 CC1_ADC, 11 PA1 CC2_ADC, 12 PA2 VBUS_ADC, 13 PA3 VRAIL_ADC, 14 PA4 VSET_DAC, 15 PA5 ISET_DAC, 16 PA6 VOUT_ADC, 17 PA7 ISENSE, 18 PB0 NTC_V, 19 PB1 DRIVE_MON, 20 PB2 (open), 21 PB10 (open), 22 PB11 (open), 25 PB12 (open), 26 PB13 (open), 27 PB14 (open), 28 PB15 (open), 29 PA8 LED_RED_DRV, 30 PA9 UART_TX, 31 PA10 UART_RX, 38 PA15 BL_PA15, 39 PB3 CLR_DRV, 40 PB4 OUT_EN_SNS, 41 PB5 OUT_ARM, 42 PB6 BL_PB6, 43 PB7 BL_PB7, 45 PB8 (open), 46 PB9 (open)
- Note: Each pair of supply pins must have its ceramic capacitors as close as possible to the pins, or under them on the far side (the caution under figure 13): a placement check, made at gate A.
- LOOK AT: U5.9 VDDA: no 10 nF capacitor to ground (the datasheet: 10 nF and 1 uF to VSSA at the pin (figure 13)); no reason recorded

Not compared, with the reason: U4 (MAX809S supervisor: three pins (supply, ground, reset output), no application circuit beyond them)

Other ICs (not a micro, a radio or a power IC): U1 USBLC6-2SC6, U4 MAX809S, U6 INA180A1, U7 MCP6002, U8 SN74LVC1G74, U9 LM393, U10 USBLC6-2SC6
