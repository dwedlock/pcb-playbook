# cs_probe scope, rev A (working name)

Filled by: Claude; answered by the owner on the 14 scope cards, 2026-10-16 08:38-08:40Z · Parts and placement 2026-10-16: Claude's changes since are listed in DESIGN_NOTES_revA.md

The owner's answers (cards, 2026-10-16): Q1 S3 + RP2350; Q2 50 V, 2 A; Q3 slow 1 MSa/s scope; Q4 16 channels; Q5 USB pass-through, everything; **Q6 add 433 MHz (receive-only CC1101)**; Q7 screen and buttons; Q8 logged, with a phone confirm for flashing and above 5 V; Q9 100 x 60 mm, 4 layers; Q10 2000 mA·h LiPo; Q11 under US$90 per assembled board, 5 off; Q12 maybe sold, so design for it; Q14 cs_probe. Items not on the cards are Claude's defaults; change any by asking. Background and prices were kept in a market notes file that is not published.

## Must-haves

1. **What it does:** a pocket bench tool that Claude drives from the phone over BLE. It works as these six tools.
   - a multimeter (≤ 50 V, with a slow scope);
   - a 16-channel logic analyser;
   - an I2C/SPI/UART/1-Wire/GPIO tool with a 1-5 V target supply;
   - a SWD programmer;
   - an "is something sending" check for BLE, Wi-Fi, LoRa and 433 MHz, plus a broadband detector;
   - a USB-C pass-through tester: power, power cycling, enumeration, serial, flashing and PD.

   Block diagram: ESP32-S3 (phone link, scanning, USB host) talks over SPI to an RP2350B (capture and the bus engine). Around them: the meter front end, the level-shifted probe pins, the SX1262, the RF detector, the USB-C pass-through, the screen, the battery. (Q1-Q7)
2. **Power in:**
   - Source: USB-C 5 V for charging, and a 1S LiPo.
   - Range: lowest 3.0 V (battery), highest 5.5 V on the board's own USB-C. The pass-through path carries up to 20 V (PD) but never feeds the board.
   - Spikes: survive ±60 V on the meter inputs and 25 V on the pass-through.
   - It powers the device under test: yes, through the 1-5 V target supply (500 mA) and the USB pass-through.
   - Bench supply (the owner 2026-10-24, added to rev A on 2026-10-25): 0.8-20 V with a set current limit (up to 6.35 A,
     within the PD contract) from a PD charger on USB-C IN, out of an XT30 socket; read by an INA226. On battery
     alone it runs at up to about 3.5 W; a µA range (10 Ω shunt, INA236, auto range-up) reads sleep currents.
   - Troubleshooting extras (the owner 2026-10-25, "All three"): a probe pen socket (3.5 mm, button + LED + aux in), a
     Qwiic socket for a thermal camera (MLX90640), and a FLIR Lepton socket (Breakout Board v2, the owner 01:47Z). Everything
     must work from a phone with the Claude app (the owner 01:02Z).
3. **Fixed parts** (final suffixes at the parts stage), listed below.
   - ESP32-S3-WROOM-1-N16R8 (certified);
   - RP2350B;
   - SX1262 module (certified, AU915 band; the exact module is chosen at the parts stage);
   - BQ25628RYKR charger (cs_core's circuit; the non-E part, in stock);
   - MAX17048 gauge;
   - INA226 power monitors (INA228 was short at JLC);
   - FUSB302B PD controller, behind a TPD6S300 CC protector;
   - CC1101 (receive-only, 433 MHz);
   - a 2.0" 240 x 320 IPS display (no 1.9" 170 x 320 panel is stocked at JLC; Claude's call).
4. **Outline:** about 100 x 60 mm, with 4 x M3 holes in the corners. (Q9) At placement the parts needed 120 x 80 mm (140 x 80 with the bench supply, 150 x 80 with the troubleshooting extras, 2026-10-25) to
   stay on one side; the owner was asked on a card (2026-10-16) and placement carries on at 120 x 80 until he picks.
   **Today (note added 2026-11-13): 184 x 86 mm.** the owner picked 120 x 80 on the card (2026-10-16 19:57Z); the bench
   supply, the extras and the HotRod swap took it to 170 x 80, and it grew 8 % to 184 x 86 on his words of 2026-11-01
   (gate A 7dd7f3f6, approved that day). History: DESIGN_NOTES_revA.md, "Placement".
5. **Cables:** (designators as on the board of 2026-11-13; the board was renumbered since this list was first written)

   | Connector | What plugs in | Edge | Family | Keyed? |
   | --- | --- | --- | --- | --- |
   | J9 COM, J10 V/Ω, J11 mA | meter leads | top | 4 mm shrouded banana sockets (JLC through-hole) | colour-coded |
   | J16 probe header | 2x10 jumper wires / grabber harness | top | 2.54 mm shrouded box header | yes, shrouded |
   | J1 own USB-C | charger / PC | bottom | USB-C 16-pin | yes |
   | J3 USB-C in | charger or PC that feeds the device under test | right | USB-C 16-pin (USB 2.0 only), 6 A | yes |
   | J4 USB-C out | device under test | right | USB-C 16-pin, 6 A (the USB-A option is dropped) | yes |
   | J2 battery | 1S LiPo pack | inside | JST PH 2-pin (S2B-PH-SM4-TB) | yes |
   | J12, J13, J14 antennas | 433 MHz, LoRa and wideband | inside | u.FL to case antennas | n/a |
   | J5 bench output | crocodile or banana leads | right | XT30PW-F | yes |
   | J6 probe pen | pen with button and LED | top | 3.5 mm 4-pole jack (PJ-320D) | n/a |
   | J7 Qwiic | MLX90640 thermal camera, other I2C modules | top | JST SH 4-pin (SM04B-SRSS-TB) | yes |
   | J8 Lepton | FLIR Lepton Breakout Board v2, SH-to-jumper lead | bottom | JST SH 8-pin (SM08B-SRSS-TB) | yes |
   | J15 screen | the 2.0" panel's ribbon | inside | 12-pin 0.5 mm FPC (FH12) | n/a |

6. **Where it lives:** on the bench and in a pocket, indoors; a 3D-printed case; no IP rating; 0 to 40 °C.
7. **Fab and order:** JLCPCB with assembly; 4 layers; under about US$90 per assembled board; 5 off. (Q9, Q11)
   **Today (note added 2026-11-13): 8 layers.** the owner chose 6 layers on a card (2026-10-16 22:23Z) and 8 layers on
   a card (2026-10-31 19:24Z), each after the routing trials on fewer layers stalled. The cost has moved with the
   bench supply and the layers; the current figure is in the fab package's README.
8. **Datasheets:** Claude fetches them and lists any that need a login.
9. **Tools:** KiCad 10 and the shared pipeline (playbook `pipeline/`), run in the cloud. No Altium.
10. **Hard rules:**
    - **Never do:**
      - power up with an output on (target supply, GPIO drive, USB out and the PD request all default off at power-up and reset);
      - accept more than 50 V without the front end clamping and warning;
      - flash a device unless the person running it on the phone confirms.
    - **Ask me before:** an output above 5 V, and erasing a device. Both gates (A and B) as usual. (Q8)

## Market review

From the market notes (not published) (prices seen 2026-10-16).

| Product | Price seen 2026-10-16 | Closest to | Lacks for us |
| --- | --- | --- | --- |
| Pokit Meter | US$119 | phone multimeter, 1 MSa/s scope, 60 V / 2 A | logic analyser, buses, RF, USB |
| Bus Pirate 6 (RP2350B) | £77.40 | I2C/SPI/UART/1-Wire, 1-5 V supply, follow-along logic | PC only, no meter, no RF |
| RP2350 LogicAnalyzer | US$38 | 24 channels, 100 MSa/s, sigrok | PC only, capture only |
| tinySA Ultra | €125 ex VAT | 100 kHz-6 GHz spectrum | energy only, no names |
| FNIRSI FNB58 | €40 ex VAT | USB power meter, PD detect, BLE app | power only |

- **Build or buy:** a Pokit, a Bus Pirate and an FNB58 together (about US$260) cover most of the functions, but in three units that Claude can't drive.
- **Target cost:** US$60-90 per board assembled at 5 off, plus case and battery. Target sale price: not set (Q12).
- **Only ours does:**
  - one unit;
  - Claude drives every function;
  - BLE, Wi-Fi and LoRa reported with names, not just energy;
  - a USB port that power-cycles, enumerates and flashes.
- **Every comparable has, so ours must too:**
  - true RMS AC volts;
  - continuity with a beeper;
  - sigrok-compatible captures;
  - a 1-5 V target supply with a current limit;
  - USB power logging.
- **Leave out:**
  - mains (CAT ratings);
  - 10 A current;
  - a fast scope;
  - transmitting on 433 MHz (the CC1101 receives only);
  - NFC (Q6).

## Priorities

Rank: reliability, cost, size, speed to first board.

## Electrical

| Rail | Volts | Steady A | Peak A | Feeds |
| --- | --- | --- | --- | --- |
| VBAT | 3.0-4.2 | 0.25 | 1.2 | everything, through the switchers |
| 3V3 | 3.3 | 0.25 | 0.6 | S3 (Wi-Fi peaks), RP2350 I/O, SX1262, logic |
| 1V1 | 1.1 | 0.05 | 0.1 | RP2350 core (an LDO; its switching regulator is unused) |
| AVDD | 3.0 low-noise | 0.02 | 0.05 | meter ADCs, buffers, ohms source |
| VTARGET | 1-5 adjustable | 0.5 | 0.5 limit | device under test, probe-pin VIO |
| USB pass-through | 5-20 | 3 | 5 | device under test (never the board) |

- **Faults to survive:**
  - a shorted target supply (current limit);
  - 60 V on any meter input;
  - 25 V on any probe pin, for a few seconds;
  - a reversed battery;
  - a shorted USB out (eFuse).
- **Isolation:** none. Battery-powered measurements float. With its own USB-C plugged into a PC, COM is tied to PC ground. The app and the silk say so.
- **Battery:** 1S LiPo, 1500-2000 mA·h (Q10), charged at 1 A; about 6-8 h of active use (estimate).
- **Radios:**
  - BLE and Wi-Fi from the S3 module, on its PCB antenna at the case edge;
  - LoRa from the SX1262 module (receive by default, transmit allowed for tests) on u.FL;
  - a receive-only CC1101 for 433 MHz remotes and sensors on u.FL;
  - the broadband detector on u.FL.
- **Noise:** keep the meter front end and its ADC away from the switchers and the S3 antenna, over solid ground.

## Parts

- **Left to Claude:** everything not fixed above; JLC Basic parts preferred.
- **Modules:** certified radio modules, no chip-down radio.
- **Assembly:** JLC assembles the top side.
- **Hand-fitted:** the screen panel (into J11) and the battery (into J2). JLC loads everything else, the sockets and
  the probe header as through-hole.
- **Smallest part size:** 0402.

## Mechanical

- **Case:** 3D printed (JLC 3D printing), with the display window and buttons on top and the battery under the board.
- **Height:** about 25 mm overall.

## Firmware and test

- **Chips running our firmware:** the S3 (phone protocol, the same BLE app as the other Sense boards) and the RP2350 (capture and buses, reusing open-source Bus Pirate and LogicAnalyzer ideas).
- **First flash:** the S3 over its USB-C; the RP2350 through the S3 (SWD from S3 GPIOs) or its own BOOTSEL USB. Test pads for both.
- **Debug aids:** a UART pad row, a status LED, and a 0 Ω link at each rail.
- **Bench test:** a reference voltage and a resistor set, a known I2C device, a known USB device, a Meshtastic node for LoRa.

## Deliverables

The defaults (`docs/06`): JLC Gerbers, BOM and CPL with LCSC numbers, STEP, PDFs, renders, iBOM, gates.json.

## Open questions

- Target sale price: not set (sale is a maybe).
