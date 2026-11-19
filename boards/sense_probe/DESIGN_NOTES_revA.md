# cs_probe rev A: design notes

What the schematic script (`scripts/design.py`) and the placement plan (`scripts/placement.py`) do and why, for the
gate A review. The scope is [SCOPE_cs_probe.md](SCOPE_cs_probe.md); the owner's answers there win over anything here. Small
calls Claude made without asking are marked **(call)** and listed in `docs/DECISIONS.md` too.

The board today: 184 x 86 mm, 8 layers, 660 parts. The sections below are in the order the board grew; the newest
changes are in "Review corrections (2026-11-13)", and where an older section said something that no longer holds it
now says so. The Blocks table and "Review corrections" use today's designators; the dated sections between them
keep the designators of their day (the board was renumbered since).

## Blocks

| Block | Parts | Notes |
| --- | --- | --- |
| Own USB-C (J1) | HRO TYPE-C-31-M-12, USBLC6, LM74502 + AON7262E | 5 V sink only (5.1k Rd), cut off above about 6.6 V. S3 native USB for flashing and console |
| Charger | BQ25619RTWR, 1 µH | cs_cam's circuit. Input limit 500 mA at plug-in, then at most 1.4 A; charge 1.02 A (firmware). Board NTC for JEITA |
| Battery (J2) | JST S2B-PH-SM4-TB, Nano2 3 A, AO3401A, INA226 | Reversed pack blocked; MAX17048 gauge; battery current on R11 (5 mΩ, INA226 0x45). Genuine JST PH 2-pin **(call)** |
| 3V3 | TPS63020 | cs_cam's circuit; always on (off = charger ship mode, OK button wakes); forced PWM since 2026-11-13 |
| AVDD 3.0 V | ME6211C30 behind a bead | meter ADCs, buffers, ohms source |
| 1V1 | TLV74311P | RP2350 core supply (see below) |
| ESP32-S3 | WROOM-1-N16R8 | phone link, scans, LoRa, CC1101, screen, buttons |
| RP2350B | QFN-80, W25Q128, ABM8-272-T3 | capture, buses, meter ADCs, target supply, USB host |
| Meter (J9 COM, J10 V/Ω, J11 mA) | ADS1220, ADS7042, OPA2328 (TLV9062 until 2026-11-13), 2 x TLP176GA | below |
| USB pass-through (J3 IN, J4 OUT) | LM74502 + AON7262E cut-off at J3, LM74900 + 2 x AON7140, INA226, FUSB302B + TPD6S300, TS3USB221A | below, and "Review corrections" C2 |
| Bench supply (J5, XT30) | LM74900 switches, LM5175 + 4 x AON7262E, MCP4728, TLV9062, INA240, INA226, µA range | below |
| CC1101 (J12 u.FL) | cs_core's 433 MHz circuit | receive only |
| LoRa (J13 u.FL) | NiceRF LoRa1262 (SX1262, 16 x 16 mm) | below |
| RF detector (J14 u.FL) | AD8319, TPS22918 | below |
| Screen and controls (J15) | 2.0" 240 x 320 ST7789 panel on a 12-pin FH12, 4 front buttons, buzzer, RGB LED | below |
| Target supply (VIO) | TPS631000, INA226, TL431; set by the MCP4728 | below |
| Probe pins (J16) | 2x10 shrouded header, 560R + BAV99 per pin, 8 x 74LVC1T45, 74LVC8T245 | below |
| Slow controls and reset | 2 x TCA6408A, TCA9546A I2C switch, STWD100 watchdog | "Review corrections" C5, C6 |

## Meter front end

- COM is board ground.
- **Volts:** 2 x 4.7 MΩ (1206) and 240 kΩ 0.1 % to VBIAS (AVDD/2, buffered). ±56 V gives ±1.40 V at the tap. The
  ADS1220 reads the buffered tap minus VBIAS (AIN0-AIN3, PGA bypassed, 2.048 V internal reference). Input resistance
  9.64 MΩ. Compensation caps 5.1 pF / 91 pF to tune at bring-up. True RMS AC from the 1 MSPS ADS7042, on the same
  buffered tap ("Review corrections" C1: until 2026-11-13 the ADS1220's filter hung on the tap itself).
- **Current:** mA socket, 3 A Nano2 fuse, 25 mΩ 2 W shunt to COM; two SS34 clamp the shunt until the fuse opens.
  2 A gives 50 mV (AIN1 against AVSS, negative currents down to -4 A within the input range).
- **Ohms below ~10 kΩ:** AVDD, Schottky, Rref 9.98 kΩ (2 x 4.99 kΩ 0.1 %), the source photorelay U36, V/Ω socket.
  The ADS1220's sense line (AIN2 and REFN0) reaches the socket through a second photorelay, U61, and the 22 kΩ
  R123 (since 2026-11-13: "Review corrections", "After the review thread's check"). So it measures the socket
  itself against the voltage across Rref and the source relay (REFP0/REFN0): R / (Rref + RON), ratiometric, so
  AVDD drift cancels. The source relay's on-resistance (17 Ω typical, 35 Ω maximum at 25 °C, rising about 0.5 % per
  kelvin: Toshiba's table and RON-Ta curve) is 0.17 to 0.35 % of the scale, taken out by one calibration point, and
  moves the reading about 0.002 % per kelvin. Until that change the sense line left from the source side of the
  relay, and those 17 to 35 Ω sat in every reading as an offset that moved 0.1 to 0.2 Ω per kelvin. Firmware still
  nulls with the leads shorted, for the leads themselves.
- **Ohms above 10 kΩ:** both relays stay off; VBIAS drives ~150 nA through the divider; R = V(socket) / I.
- **Continuity and diodes:** the low-ohms path, about 0.27 mA and 2.7 V open circuit.
- **Faults:** 60 V on the V/Ω socket with the relays on pushes about 5.7 mA through Rref and 2.5 mA through the
  22 kΩ sense resistor into clamps to 3V3 (a big rail), never into AVDD. With the relays off nothing conducts below
  the SMAJ70CA's 70 V standoff. Both relays are the TLP176GA (400 V off-state) **(call)**: a 60 V part had no
  margin. Each off relay hangs its 70 pF (typical) on the socket, so volts and scope mode see about 140 pF there.
- The relays' land is KiCad's for the TLP3123 (the same Toshiba 2.54SOP4 package), checked pad by pad against the
  TLP176GA drawing on 2026-11-13 ("Review corrections" C15). Each LED resistor (R122, R248) is 220 Ω: 8.8 mA,
  6.7 mA worst case, against Toshiba's recommended minimum of 5 mA. Toshiba recommends -20 to 65 °C for the part.
- **Sockets (call):** Amass 24.245 shrouded right-angle 4 mm sockets (C7437326/7), loaded by JLC as through-hole; their
  front faces sit on the top edge, V/Ω 19.05 mm from COM so dual plugs fit. The land is JLC's own (EasyEDA); which pin
  is the contact is to check on a sample.

## RP2350

- **Core supply (call):** the RP2350's switching regulator is not used. The polarity-marked 3.3 µH inductor it needs
  (AOTA-B201610S3R3-101-T) has 4 in stock at JLC, and its layout is the most critical on the chip. A TLV74311 LDO feeds
  DVDD instead (RP2350 datasheet 6.3.7, figure 24): VREG_FB to GND, VREG_LX open. Cost: ~60-130 mW more at full speed.
  Firmware sets VREG.HIZ at start-up.
- Crystal exactly as the hardware design guide: ABM8-272-T3, 15 pF, 1 kΩ (Extended, 5894 in stock).
- Recovery: the S3 drives SWD and RUN (IO45 / IO3 / IO1); BOOTSEL button and test pads.
- GPIO: 0-7 probe IO, 8-15 logic inputs, 16-23 directions, 24-27 S3 link (SPI1 slave), 28 link IRQ, 29 spare (test
  pad), 30 pass-through switch, 31 CC tap power, 32-35 ADS1220 (SPI0), 36-38 ADS7042 (PIO), 39 ohms relay, 40-47 ADC:
  RF detector, spare (test pad), probe VIO, J3 VBUS, spare (test pad), buzzer, target set PWM, output faults.
  The spare pins go to test pads **(call)**. Since then GPIO29, 41 and 44 went to the pen socket ("Troubleshooting
  extras"); GPIO46 lost the target supply's PWM to the DAC ("Review corrections" C4) and switches the ohms sense
  relay now.

## ESP32-S3

- N16R8 as the scope says (octal PSRAM, so IO35-37 stay unconnected; IO45 pulled low for 3.3 V flash).
- GPIO: 0 BACK/BOOT, 1 RP RUN, 2 link IRQ, 3 RP SWDIO, 4-6 LoRa BUSY/DIO1/NRST, 7 CC1101 GDO2 **(call: the LoRa
  module has no RXEN pin)**, 8-9 I2C (to the I2C switch since 2026-11-13), 10 LoRa CS, 11-13 shared SPI (LoRa, CC1101, screen), 14 screen CS, 15-16 CC1101
  CS/GDO0, 17-18 UP/OK, 19-20 USB, 21 screen DC, 38 DOWN, 39-42 link SPI (master), 45 RP SWCLK, 46 backlight, 47 shared
  interrupt, 48 status LED. UART0 on test pads.

## USB pass-through

- J3 in and J4 out are both on the right-hand edge **(call; the scope had J6 on the left)**: the 5 A path stays short.
  USB 2.0 only, so 16-pin receptacles (HRO TYPE-C-31-M-12, 6 A).
- Power flows J3 to J4 only, through an LM74900 switch with its own 5 mΩ (a TPS259470 eFuse until 2026-10-26; see
  "HotRod swap"): off at reset, breaker 6.4 A, OV 22.4 V, reverse blocking. TVS2200 on both sides. Since 2026-11-13
  J3's VBUS first passes an over-voltage cut-off that opens above about 23 V and is built for a 48 V charger
  ("Review corrections" C2).
- INA226 (0x41) on the 10 mΩ shunt through 10 Ω + 100 nF filters **(call)**.
- CC straight through J3 to J4. Two receptacles in series only pass CC when both plugs sit the same way round; the
  FUSB302 sees which CC carries the source and the app asks for a plug to be flipped **(call)**.
- FUSB302B behind a TPD6S300: the FUSB302's CC pins are 6 V parts. The TPD6S300 is powered from an RP2350 pin only
  after firmware clears the FUSB302's power-up Rd, so the tap never loads CC uninvited.
- D+/D- of J4 through a TS3USB221A to J3 (default) or the RP2350's USB (host, full speed).
- Host mode powers the device from J3's source: the board has no 5 V rail **(call)**.
- The USB-A option footprint is dropped **(call)**: no room on the edge, and the USB-C OUT does everything it would.

## LoRa

- NiceRF LoRa1262 (SX1262 with TCXO, C5356643), on the shared SPI with its own CS, BUSY, DIO1 and reset; its antenna pad
  goes through a pi pad set (0 Ω fitted, the two shunts not fitted) to a u.FL. FCC-certified; no RCM listing seen.
- Land: KiCad's RFM95W land (NiceRF says it is the same package). Pin numbers and pad sizes checked against NiceRF's
  datasheet V2.1 on 2026-11-13 ("Review corrections" C15).

## RF detector

- AD8319 log detector (1 MHz-10 GHz, about 45 dB range) on the wideband u.FL: 49.9 Ω termination, 47 nF coupling,
  VOUT tied to VSET (measurement mode), 1 kΩ / 1 nF to the RP2350's ADC0. A pi pad set at the u.FL (0 Ω fitted) takes an
  attenuator if strong signals need one.
- Powered through a TPS22918 that the expander at 0x20 switches **(call)**: off at reset, 0 mA when not scanning.
- Datasheet: Rev. D (9/2017; the owner's PDF, 2026-11-14). The LFCSP land was drawn from Rev. 0's outline (CP-8-1),
  is pad for pad JLC's own land for this part, and matches Rev. D's outline CP-8-23 ("Review corrections" C15).

## Screen and controls

- **Screen (call):** a 2.0" 240 x 320 ST7789 panel (HS20HS072RX pin order) on a 12-pin 0.5 mm FH12. No 1.9" 170 x 320
  panel is stocked at JLC; the owner may source one himself. The panel plugs in by hand. Backlight: 33 Ω from VSYS, AO3400A
  on the low side (S3 IO46, off at reset).
- Four front buttons (UP, OK, DOWN, BACK) in a column on the left; RESET and BOOTSEL on the board.
- Buzzer: MLT-5020 magnetic, AO3400A, 1N4148W flyback, 10 Ω from 3V3 (RP2350 GPIO45). Polarity to check on a sample.
- Status LED: WS2812B-2020 (MSL 5a: JLC bakes it).

## Target supply (VIO)

- TPS631000 buck-boost from VSYS, set by current injection into FB from channel C of the MCP4728:
  Vout = 5.201 - 2.4375 x VT_SET, so 1.2-5.2 V ("Review corrections" C4; until 2026-11-13 a filtered RP2350 PWM,
  Vout = 5.345 - 1.393 x Vdac, which followed 3V3). Forced PWM, so it also sinks the probe clamps' fault current.
- EN is off at reset (expander request, 100 kΩ pull-down). The INA226 (0x40) measures it; its latched ALERT pulls EN low,
  so the current limit is a resettable fuse **(call: no separate current-limit switch)**.
- TL431 shunt clamp at 5.66 V on VIO **(call)**: it covers two probe pins held at 25 V with VIO off. Above that VIO is
  not protected beyond the clamp's 100 mA.
- The converter reuses the charger's 1 µH FXL0420 **(call)**.
- VIO is header pin 1 (VOUT/VREF): with the converter off a target can feed VIO itself.

## Probe pins

- Each pin: header, 560 Ω 0805 anti-surge resistor, BAV99 clamp to VIO and GND, 1 MΩ pull-down.
- IO0-7: one 74LVC1T45 each (DIR low = input at reset), A side to the RP2350 through 100 Ω **(call: limits a direction
  clash)**; switched 10 kΩ pull-ups from a TPS22918 off VIO (off at reset). VCCA decoupling one cap per pair
  **(call)**.
- LA8-15: one 74LVC8T245, B to A only.
- 25 V on a pin for a few seconds: about 41 mA into VIO, held by the TL431.

## Bench supply (added 2026-10-25)

The owner asked (2026-10-24) for USB power negotiation and a set-voltage, set-current output, and chose "Rev A now" on the
card (2026-10-25 00:09Z). Gates A and B re-open.

- **Source:** USB-C IN (J3). The FUSB302B asks J3's charger for up to 20 V (PD sink, firmware), only while J4 is
  empty. The own USB-C (J1) stays a 5 V charging port. On battery alone a third switch feeds the converter from VSYS
  (2.5 W out since the HotRod swap; see "Troubleshooting extras" below); the 1.2-5.2 V target supply works either way.
- **Input switch:** a second power switch on PT_VIN with the pass-through's values, off at reset (expander P5 through
  1 kΩ, 100 kΩ pull-down). It keeps the converter's input caps off J3's VBUS until firmware asks (USB's
  sink-capacitance limit) and soft-starts them. A TPS259470 at first; an LM74900 with two AON7140 since 2026-10-26.
- **Converter (replaced 2026-10-26):** the 10-25 design used a TPS55289 with all four FETs inside: set points over I2C
  (0x74, behind a PCA9306 because its pins were rated to its own VCC), its own current loop on the 10 mΩ shunt, a
  4.7 µH APS0650, and its OE bit as the off state **(call: no separate output switch)**. The HotRod swap replaced it
  with an LM5175 four-switch controller set by an MCP4728 DAC and two integrators: 0.8-20 V in 5.3 mV steps, current
  limit in 2.5 mA steps up to 6.35 A (a worst-case part reaches 20.0 V at light load, 19.9 V at 6.35 A). Values,
  compensation and off state: "HotRod swap (2026-10-26)" below.
- **Readings:** the 10 mΩ 2512 shunt after the output caps feeds the current loop's INA240 and the INA226 at 0x44
  (volts, amps and watts); the pass-through INA226 does not see this path. Usable power is the PD contract's (for
  example 20 V 3 A = 60 W).
- **Output:** TVS2200 (22 V standoff), 1 µF, 47 kΩ bleeder, XT30PW-F socket on the right edge above J4 (female on the
  source side; XT30 to crocodile or banana leads). Pad 1 + (square end), pad 2 - (chamfered end), from the 3D body and
  the XT30 convention: check the moulded marks on a sample before ordering **(call: XT30 instead of the 2-pin terminal
  first mentioned; polarised, 15 A, small)**. XT30 - is board ground, as COM.
- **Off at reset:** pull-downs hold both input switches and the converter's EN off until firmware writes them (the S3
  writes the expanders low at boot); the DAC starts at code 0 and the bleeder empties the output. Since 2026-11-13
  the expanders are also reset in hardware when the S3 resets or hangs, and a switched discharge empties the output
  in tens of milliseconds ("Review corrections" C6, C7).
- **Board:** 20 mm wider (140 x 80). Everything right of x 110 below y 44 (J3, J4, their TVS clamps, J3's data ESD and
  CC2 clamp) moved 20 mm right with the edge; every other part keeps its approved spot. The TPS55289 was laid out as
  TI's example (SLVSGA9A figure 10-1); the board is 170 x 80 since the HotRod swap, and the LM5175 cell took its place.
- **Cost (estimate):** the 10-25 TPS55289 cell was about US$5.6 of parts. The LM5175 cell that replaced it is about
  US$10 (+US$4.5 a board), and its nine new Extended part types (LM5175, the 8 mΩ sense resistor, MCP4728, INA240 and
  five resistor values) add about US$3 each at JLC. INA226, TVS2200, the shunt and the 10 µF 50 V caps are already on
  the board or Basic.

## Troubleshooting extras (added 2026-10-25)

The owner's plan for this board (2026-10-25 00:58Z): Claude reads the probe and sees the faulty board through a camera, and
tells the user where to put the probes and power. He tapped "All three" (00:59Z) on the extras card and asked that it
all work from a phone (01:02Z), then (01:47Z) that the thermal port also take his FLIR Lepton.

- **µA range on the bench output:** BN_OUT1 → 10 Ω 0.1 % → BENCH_OUT, read by an INA236 at 0x43 (current mode: 10 nA
  bias at most, 625 nV steps, so about 63 nA steps and 2 mA full scale). An AON7410 shorts the 10 Ω; its gate is lifted
  8 V above BENCH_OUT by a VOM1271 photovoltaic driver, so it works anywhere from 0.8 to 20 V. Range up is hardware: the
  INA236's ALERT (shunt over limit, latched) lets 10 kΩ pull BN_RNG_ON high, the AO3400 lights the driver's LED and the
  bypass closes in about 0.3 ms; an SS34 held the drop near 0.3 V until then (since 2026-11-13 an M7 with 100 µF
  across the shunt: "Review corrections" C9). Range down is firmware (INA226 below about 2 mA). ALERT is released
  at power-up, so the bypass starts closed; the output itself is off at reset.
- **Battery feed:** a second switch from VSYS onto BENCH_VIN, off at reset (expander P6, 100 kΩ pull-down). Since the
  HotRod swap it is LM74900 U18 on a 20 mΩ sense: breaker 1.25 A (0.94-1.53), so firmware caps the bench output at
  2.5 W on battery. On 2026-10-25 it was a TPS259470 at 1.0 A (about 3.5 W out). Both switches block reverse current
  and OR into BENCH_VIN; firmware turns on one at a time. A USB-PD power bank on J3 gives full power **(call)**.
- **Probe pen socket:** a 3.5 mm 4-pole jack (PJ-320D): tip = button (10 kΩ pull-up, 1 kΩ in), ring 1 = LED (100 Ω),
  ring 2 = aux analogue in (10 kΩ, 1 MΩ to GND), sleeve GND; BAV99 clamps on each line. RP2350 GPIO29, ADC1, ADC4 (the
  three test pads that were there). A pen with a button and LED lets Claude say "touch here, press when ready". The
  maker's drawing gives 1 sleeve, 2 ring 2, 3 ring 1, 4 tip: check on a sample.
- **Qwiic socket (thermal camera):** JST SH 4-pin at the top edge for an MLX90640 (0x33) or any Qwiic module. 3.3 V
  through a TPS22918 (expander P7, off at reset), I2C through a TCA9517A powered from that rail (an unpowered or shorted
  module cannot hold the board's bus), USBLC6 at the socket. Since 2026-11-13 the repeater sits on its own channel
  of an I2C switch, so a module's address can no longer clash with a chip on the board ("Review corrections" C5).
- **FLIR Lepton socket (J8, bottom edge):** JST SH 8-pin: 1 GND, 2 3V3, 3 SDA, 4 SCL (as Qwiic), 5 GND, 6 SCK, 7 MISO,
  8 CS. To the Lepton Breakout Board v2's 2x10 header (FLIR 250-0577-00): socket pin 1-8 to header pin 1, 2, 5, 8, 19,
  7, 12, 10, with an 8-way SH-to-jumper lead. Power and I2C (CCI 0x2A) are the Qwiic port's (the breakout takes 3-5.5 V;
  the Lepton draws up to 650 mW during a shutter event). Video is VoSPI (mode 3, up to 20 MHz), read by the RP2350's PIO
  on the scope ADC's pins (GPIO37 SCK, GPIO38 data): neither MCU had a free pin. CS comes from a second expander (0x21,
  10 kΩ pull-up) and also enables two SN74LVC2G125 buffers, so the cable joins the scope ADC's bus only while the Lepton
  is selected; the buffers run from the port's switched rail (Ioff: an unpowered breakout is not fed through its pins).
  Scope and thermal capture take turns. VSYNC, RESET_L and PW_DWN_L are not wired: the breakout pulls them up; firmware
  resyncs with CS high for 185 ms and resets by cycling QW_EN **(call)**. The Lepton (160 x 120, radiometric) and the
  MLX90640 (32 x 24) can share the bus.
- **Connector mouths (fix):** JST SH and PH side-entry sockets open on their nail (MP) side. The earlier placement had
  the battery socket (J2) and the Qwiic socket facing into the board; both are turned 180° and the side-entry check now
  uses the right direction (the EasyEDA 3D models and KiCad's fab outline agree).
- **Board:** 150 x 80 mm (from 140 x 80): parts right of x 125 moved 10 mm right; the µA block, battery feed and the
  bench INA226 went into the new strip. The pen jack and Qwiic socket share the top edge right of the probe header.
  Since the HotRod swap the board is 170 x 80 and the level shifter is gone (see its Layout).
- **Phone only:** the probe joins the phone's hotspot over 2.4 GHz Wi-Fi (on an iPhone, "Maximise Compatibility"),
  set up once over BLE in the companion app; the Claude app on the phone reaches it through the project's connector
  (cloud MCP, not built yet; added once on claude.ai from the phone's browser, paid plan). The user sends photos of the
  faulty board from the phone camera into the chat (live video is not confirmed); thermal frames and captures come back
  as images through the connector. Confirmations (an output above 5 V, flashing) use the probe's own OK button. The S3
  can reflash the RP2350, so updates need no PC. Full bench power needs a USB-PD power bank on J3.
- **Cost (JLC prices at 10 off):** µA range about US$3.50, Lepton port about US$2.10, Qwiic about US$1.15, battery
  feed about US$1.10, pen about US$0.10: about US$8 a board. Nine new JLC part types (PJ-320D, SM04B, SM08B, AON7410,
  the 10 Ω 0.1 %, VOM1271, INA236, TCA9517A, SN74LVC2G125) add about US$27 an order. All pass the stock gate (INA236
  1830, VOM1271 3406). These are 10-25 figures: the battery-feed price and the TPS259470 stock (3422 for three) are
  from before the HotRod swap.

## HotRod swap (2026-10-26)

The owner asked (2026-10-26 09:10Z) for no TI "HotRod" package (flip-chip-on-lead QFN) on any board; here that replaced the
charger, the 3V3 converter, the three TPS259470 eFuses and the bench converter. Gate A was re-run (618 footprints, 577
fitted parts, 0 overlaps, placement DRC 0 errors, JLC CPL 0 mismatches) and awaits the owner's approval (hash b175ebb9, after the placement review moved 9 parts).
Gate B follows; the TPS259470 accepted-via exceptions (DECISIONS 2026-10-17, 2026-10-25) lapse. Stock: JLC, 2026-10-26
15:04-17:27Z.

### Charger, own USB-C and 3V3

- **Charger U2: BQ25619RTWR** (SLUSDF8F), cs_cam's cell, at I2C 0x6A with the QON wake and hold-OK reset kept. No ILIM
  pin: PSEL gives 500 mA at each plug-in (DS p.18), then firmware sets IINDPM, at most 1.4 A for the 1.8 A SW rating
  (DS p.7). BATSNS reads R11's cell-side pad through a 0R (DS p.21).
- **J1 over-voltage cut-off (call):** the BQ25619's VBUS is 22 V abs max (DS p.7), and a faulty charger, or J4 looped
  into J1 at 20 V, would exceed it. An LM74502 drives one AON7262E, drain on J1 (SNOSDE5A fig. 9-10 p.18): off above
  6.57 V typ (6.02-7.12 V), on again below 6.01 V typ (5.50 V min), so a 5 V plug-in ring cannot latch a 5.25 V charger
  out; a 20 V hot plug never turns the FET on (DS p.5-6). Firmware cannot command it; it draws 66 µA, from J1 only.
- **Battery current:** R11, the old 0R link, is a 5 mΩ shunt read by an INA226 at 0x45 (ALERT off at power-up). Its bus
  pin is on VSYS, so its 830 kΩ (DS p.5) draws nothing in ship mode. The 2 A battery budget reads it: the BQ25619 does
  not measure battery current.
- **3V3 U4: TPS63020DSJR** (SLVS916I), cs_cam's cell on KiCad's stock DFN-14: 1.5 µH (3.0 A peak, DS eq. 2 p.14), 3
  x 22 µF, 3.28 V (DS p.15), always on. Power save until 2026-11-13, forced PWM since ("Review corrections" C3).
- **Stock and second sources:** BQ25619 2,832, LM74502 7,154, TPS63020 22,461, AON7262E 3,833. BQ25601RTWR (C468236,
  3,989) with the BATSNS 0R off (firmware differs); LM74502HDDFR (C5219202, 4,636; recheck Cdvdt); TPS63021DSJR
  (C202140, 1,218; fixed 3.3 V).
- **Open:** scope the LM74502's VS and SRC at unplug; measure the pack current in ship mode. (Closed 2026-11-13: 3V3
  in power save could reach 3.54 V against the S3's 3.6 V; the converter now runs in forced PWM, C3.)

### Power switches U10, U17, U18: LM74900

- **Part:** LM74900QRGERQ1 (SNOSDE6C), common drain (DS p.26 fig. 9-1) with two AON7140: Q_dio (DGATE) is an ideal diode
  that blocks reverse current within 0.95 µs (DS p.9); Q_hs (HGATE) is the load switch (soft start 2.0 V/ms, eq. 2,
  p.19). A timed breaker, not a limiter: past ILIM for 1.75 ms Q_hs turns off and retries every 2.7 s (DS p.20); a short
  cuts it after the RISCP / CISCP filter plus 3-5.5 µs (DS p.22).

| | U10 pass-through, U17 bench input | U18 battery feed |
| --- | --- | --- |
| Sense | 5 mΩ | 20 mΩ |
| Breaker (DS eq. 3, p.19) | 6.4 A (5.1-7.6) | 1.25 A (0.94-1.53) |
| Short circuit (eq. 6, p.22) | 10.9 A, 33 µs filter | 2.0 A, 19 µs filter |
| OV (p.7) | 22.4 V (21.4-24.0), on again below 20.6 V | none: VSYS stays under 4.6 V |

- **Off at power-up and reset:** EN and SLEEP, tied, sit on a pull-down (U10 from RP2350 GPIO30, 4.7k since
  2026-11-13, C11; U17 / U18 from expander 0x20 P5 / P6, 100k): the charge pump is off, the gates are held on their
  sources (DS p.18-19) and Q_hs's body diode blocks the input.
- **Fault line (call):** TI does not say what FLT does with EN low (DS p.4), and all three are off at reset. So each FLT
  has its own 100k pull-up and reaches OUT_FAULT_N only through an AO3400A, gate on that switch's EN node, source on
  FLT. Off, Vgs = 0 and the body diode is reverse biased, so a disabled switch can never hold the shared line low and
  mask U12 or the others.
- **40 V FETs (call):** TI asks for 60 V FETs with one bidirectional TVS, or 40 V with two back-to-back TVS, against
  reverse-battery transients (DS p.33). USB has no negative input: one unidirectional TVS2200 per side holds A between
  about -1 V and 28 V (breakdown 24.6 V min, above the 24.0 V worst-case OV trip), so 40 V FETs suffice.
- **U10 sense:** its own 5 mΩ, not the INA226's 10 mΩ (R48): after Q_hs, CS+ and CS- would sit 20 V apart with the
  switch off (±0.3 V allowed, DS p.5). The INA226 at 0x41 stays independent; its ALERT at 5.5 A makes firmware drop
  PT_EN, signed and logged, since the breaker passes up to 7.6 A and J3 / J4 are 6 A parts.
- **U18:** the breaker cuts the feed rather than limiting it, so firmware caps the bench output at 2.5 W on battery
  (0.9 A in at VSYS 3.3 V) and enables one of U17 / U18 at a time. It starts from VSYS 3.55-3.75 V worst case
  (DS p.6-8); a DNP BAT54WS across Q_dio would lower that to about 3.3 V.
- **Stock and second source:** LM74900 2,995, AON7140 2,419. LM74910QRGERQ1 (C22427891, 1,938) has the same pins; its
  EasyEDA land is turned 90°. No second-source FET is checked.
- **Bring-up and open:** read each FLT with EN low; hot-plug a live 20 V cable into J3 with both switches off and scope
  PT_VEF and BENCH_VIN (gate kick up to about 1 V against Q_hs's 1.4 V threshold). After an OV trip a 21 V source can
  hold a worst-case switch off (firmware reports "source too high"). For the owner: auto-retry or latch-off. Gate B
  checks these paths at 7.6 A since 2026-11-13 (C10).

### Bench converter U19: LM5175

- **Part:** LM5175PWPR (SNVSA37A), a four-switch buck-boost controller, with four AON7262E (60 V) and one 8 mΩ sense
  resistor under both low-side FETs (DS eq. 22 p.23; buck valley limit 6.65-12.25 A, boost peak 14.9-27.6 A, p.7). About
  402 kHz; MODE 49.9k gives DCM (no reverse current into BENCH_VIN) and hiccup (DS p.16, p.19). The 4.7 µH SRP1265A
  (Isat 28 A) clears both limits, so a dead short cannot saturate it. It was the only stocked plain-package route to
  0.8-20 V.
- **Set points into FB (call, for the owner to confirm):** HDRV2 stays off during soft start (DS p.15, p.18), so a set point
  held on SS (the brief) would carry a buck load through QH2's body diode. SS keeps its own 1 µF; the set points pull
  the output down from the 20.7 V hardware maximum by injecting current into FB through 15k. An MCP4728 at 0x60
  (DS22187E p.29) sets voltage (5.27 mV per code) and current (2.5 mA per code, to 6.35 A); TLV9062 integrators, CV on
  BN_OUT1 and CC on an INA240A1 across the bench shunt, drive FB through a BAT54C OR. Their caps return to the OR node,
  so CV and CC hand over without a jump. A 1M from 3V3 adds 58.6 mV to the CV input (910k from AVDD and 58.4 mV since
  2026-11-13, C9); without it, amplifier A could start low at code 0 and the output follow SS toward 20.7 V.
- **Loops (simplified model):** the 15k makes a 1/42.5 AC divider with the FB network, so Rc1 2.2k and Cc1 220 nF (zero
  at 329 Hz, DS eq. 43-44 p.26) put the inner loop near 14 kHz in buck and 2.6-3.6 kHz in boost, low enough for 470 µF
  on the socket. CV crosses near 53 Hz, 10x under the inner loop even with 470 µF; CC up to about 3.9 kHz at a short,
  73-90° in the model. The 0.16 s soft start lets CV follow a restart within 0.6 V.
- **Off at power-up and reset:** U17 and U18 are off; EN comes from expander 0x21 P1 through 12k / 10k (EN = 0.45 x 3V3:
  it runs only above 2.84 V, so a brownout stops it before the set-point amplifiers lose their range, DS p.6); QH1, the
  only FET that could pass BENCH_VIN out, has a gate pull-down; the DAC loads code 0 (DS22187E p.24); the 47k bleed
  empties the output. PGOOD reaches 0x21 P2, whose INT is on PWR_INT.
- **Losses:** hottest QL2 0.76 W (+42 °C) at 5 to 20 V 1.3 A; the sense resistor 1.2 W at a short (2 W part); the VCC
  regulator up to 0.85 W at 22 V in, so the PowerPAD needs thermal vias.
- **Stock and second sources:** LM5175 5,505, PMR100 8 mΩ 1,968, MCP4728 18,383, INA240 6,286, SRP1265A 2,207.
  LM5176PWPR (C442493, 4,997) needs MODE 93.1k, is CCM only (fit the DNP SMAJ22A and bleed on BENCH_VIN) and needs 4.2 V
  in (no battery feed). SMF25M2FR008T (C845313, 2,588) for the 8 mΩ has no EasyEDA land.
- **Bring-up and open:** scope a 20 V dead short, and hiccup, VCC-UV and switch-retry restarts at a 5 V set point; step
  the load and 470 µF at 3.6 V and 5 V in. The set-point chain draws about 5.6 mA from 3V3, always. For the owner: FB
  injection; TI's E2E threads on HDRV2 (behind a captcha). Closed 2026-11-13 by "Review corrections": the limit
  now works down to a few mA (C8; before, only the firmware trip limited below about 150 mA), an S3 reset now drops
  the output (C6; before, it kept its last set point), and 0x60 no longer clashes with Qwiic modules (C5).

### Layout

The board grew to 160 x 80 for the new parts, then to 170 x 80 for the set-point loop beside the LM5175's FB pin. The
pass-through runs in a column by J3 / J4 (ideal-diode FET, 5 mΩ, switch FET, 10 mΩ shunt: 30 mm of 5 A copper, 90
before), U10 west of it; U17's row runs west from J3. The LM5175 stage, TI's SNVSA37A figure 29 cell turned so power
flows west to east, sits in the middle, with its output shunt, µA range and set-point loop north and north-east of it, toward the
XT30. U18 and U4
sit on the bottom edge, U2 above the own USB-C with the J1 FET between them. LM74900 exposed pads are no-net islands
without vias (DS p.4, p.48). Known compromises:

- U10's DGATE and sense pins face away from their FET and sense resistor: DGATE takes a via, and the Kelvin legs run
  round the IC.
- U17's and U18's HGATE each need a via.
- The LM5175's gate-drive traces cross the sense resistor and cap column, about 10 mm.
- The LM74900 dV/dt caps sit up to about 7 mm from their gate resistor; their middle node carries only slew current.

## Review corrections (2026-11-13)

The schematic review of 2026-11-13 found no wiring error and listed sixteen corrections, rows C1 to C16 of
"Corrections before the order" in the review sheet. The owner asked for all of them before he orders (2026-11-13 01:46Z)
and skipped his gate approvals again (02:05Z: "I will review at the end"). His one change list is
[RUN_LOG_20261113.md](RUN_LOG_20261113.md). Where a row left the circuit open, the choice below is Claude's
**(call)**. The board has 660 parts (615 before): 45 new ones, numbered after every existing part so that no
designator moved, and 28 changed in place. Gates A and B re-open. Datasheet pages and sections are in
`scripts/design.py` beside each part.

| Row | What changed | Parts |
| --- | --- | --- |
| C1 | Both meter ADCs read the buffered tap, through a better buffer | R124 moved to SCOPE_BUF; U35 OPA2328; C115 91 pF; TP20 moved |
| C2 | Over-voltage cut-off at USB-C IN, built for a 48 V charger | Q20, U58, D44-D47, R232-R237, C197-C201; R51 150 kΩ |
| C3 | 3V3 converter in forced PWM unless firmware asks for power save | R238; expander 0x21 P3 |
| C4 | Target supply set by the DAC, no longer by a PWM that followed 3V3 | DAC channel C; R152 56 kΩ, R153 150 kΩ, R155 100 kΩ |
| C5 | Qwiic and Lepton sockets on their own I2C segment | U59 TCA9546A, C202, R239, R240, R243, R244 |
| C6 | Hardware off when the S3 resets or hangs | U29 and U55 TCA6408A; U60 STWD100, D48, R241, R242, C203-C206, TP28 |
| C7 | Fast discharge of the bench output | TH2, TH3, Q21, R245; expander 0x21 P5 |
| C8 | Bench current limit down to a few mA | DAC channel D on the INA240's reference pins |
| C9 | µA range: low-leak clamp, start-up bias from AVDD | D12 M7, C207 100 µF, R95 910 kΩ |
| C10 | Pass-through and bench input copper checked at 7.6 A | gate B |
| C11 | 4.7 kΩ pull-downs on RP2350 pins | R28, R37, R46, R53, R147 and the eight direction pull-downs R198 to R219 |
| C12 | OK button straight on the charger's QON | SW5, D2 |
| C13 | I2C pull-ups 1.5 kΩ | R25, R26 |
| C14 | Layer count and size in the paperwork | title block, design.py, placement.py, scope file |
| C15 | Lands checked against the makers' drawings | no land changed (the AD8319 against its Rev. D outline on 2026-11-14); R122 220 Ω (relay LED) |
| C16 | Four layout items from the rev B wishlist | recorded when gates A and B are rebuilt |
| After the check | Bleed resistor at USB-C IN; second relay for low-ohm readings; two lands at the cut-off's enable pin | R246; U61, R247 to R249, R123 moved; R250, R251 (not fitted) |

### C1 Meter: both ADCs read the buffered tap

- R124, the meter ADC's 1 kΩ filter resistor, starts at the buffer's output (SCOPE_BUF). Only the divider, its
  compensation capacitors, the BAV199 clamp and the buffer's input sit on the 234 kΩ tap. The 30 to 50 mV offset
  that the ADC's 3 to 5 nA of input current made there (finding 13) is gone.
- **Buffer U35: OPA2328DGKR in place of the TLV9062 (call: the row said "no part changes").** The TLV9062 hands over
  between two input pairs at 1.6 to 2.2 V on its 3.0 V supply, which is +4 to +28 V at the socket. Its offset moves
  by a few mV there (0.1 V at the socket), and a zero taken at 0 V cannot cover that. The OPA2328 has one input pair
  over the whole range, 50 µV of offset at most (2 mV at the socket, covered by the leads-shorted zero), 10 pA of
  bias at 85 °C (2 µV on the tap) and 40 MHz, on the same VSSOP-8 pins. It draws 7.6 mA from AVDD, 7 mA more.
- **Flat within 1 dB to 100 kHz, by calculation:** top 9.4 MΩ x 2.55 pF = 23.97 µs; bottom 240 kΩ x (C115 91 pF +
  about 9 pF of clamp, buffer input and track) = 24.0 µs. With the part tolerances (5.1 pF ±0.25 pF, 91 pF ±1 %,
  the stray ±3 pF) the two differ by 8.8 % at most: ±0.73 dB above the 6.6 kHz corner. The buffer and the scope
  ADC's 100 Ω + 470 pF (3.4 MHz) add nothing by 100 kHz. Bring-up still tunes the top pair. The meter ADC's own 1 kΩ
  + 10 nF filter is 16 kHz, as before.
- C115 is 91 pF C0G 1 % (100 pF while the filter hung on the tap). TP20 moved from the tap to the scope ADC's input,
  behind 100 Ω: a probe there loads neither the tap nor the buffer.

### C2 USB-C IN: over-voltage cut-off for a 48 V charger

- **Why:** CC1 and CC2 run straight from J3 to J4, so a device on J4 can negotiate 28, 36 or 48 V (USB PD EPR) with
  J3's charger through the board, and a faulty charger can put it there unasked. Everything on J3's VBUS was a 20 V
  design.
- **What (call):** one switch in front of everything else. J3's VBUS pins are the new net PTI_VBUS, and only parts
  rated for a 48 V charger at +5 % (50.4 V) touch it. Q20 (AON7262E, 60 V) has its drain on J3 and its source on
  PT_VIN and is driven by U58 (LM74502, 65 V pins), the same circuit as J1's cut-off (SNOSDE5A figure 9-10). Behind
  it PT_VIN keeps what it had: both LM74900 switches with their 40 V FETs, 50 V capacitors and 22.4 V cut-offs, and
  D3. Re-rating the two switches for 48 V was tried first: it put 60 V and 75 V nets through their QFN pins and the
  bench corner, 82 spacing faults on the routed board.
- **Cut-off level:** PTI_VBUS, two LM4040C10 references in series (D44, D45: 20.00 V), R234 6.8 kΩ, the OV pin, R235
  4.7 kΩ to ground. It opens at 23.06 V (22.59 to 23.53 V over -40 to 85 °C) and closes again 0.26 V lower. A 20 V
  contract at +5 % plus 0.5 V (21.5 V) passes with 1.09 V to spare and a 21 V PPS request at +5 % (22.05 V) with
  0.54 V, and the switch opens 1.07 V before D3's 24.6 V minimum breakdown. A plain divider on the OV pin's ±7 %
  threshold spans more than that window, hence the references.
- **Speed:** the gate is pulled to the source within about 1.3 µs of the OV pin crossing (1 µs at most with 4.7 nF
  on the gate, plus 0.3 µs for the 50 nF here). Ahead of that the references have to follow J3, and TI allows them
  20 µs to settle from start-up (LM4040 datasheet 8.2.2.5). A PD source slews 30 mV/µs at most between contracts,
  so PT_VIN can follow up to 0.6 V past the trip point: 24.1 V at most, still under D3's 24.6 V. (These notes said
  "less than 0.1 V" until the review thread's check.)
- **Opening under load:** if J3 goes past 23 V while J4 or the bench draws current, the cable's current moves into
  the snubber and J3 jumps by I x 6.8 Ω for under a microsecond: to 57 V at 5 A, and to about 66 V at 7.6 A, where
  D46 shares it. Q20 carries a 72 V, 10 µs spike rating (AON7262E page 1), which also covers the hot plug's 59.2 V.
  R236 takes 0.4 kW for that microsecond (3 kW allowed at 10 µs). Bring-up takes one scope shot of it.
- **Hot plug of a live 48 V source:** the FET is off before and during it: C199 (47 nF) and R233 (1 MΩ) from gate to
  source hold the gate, and the driver has no supply yet. The clamp D46 (SMBJ51A: 51 V standoff, breakdown 56.7 to
  62.7 V) starts too high to hold the ring under the FET's 60 V by itself, so R236 6.8 Ω + C201 1 µF damp it. Model
  (source 50.9 V, cable 0.2 to 3 µH and 30 to 150 mΩ, 0.6 to 3 nF on the node, the TVS not helping): peak 53.4 to
  54.5 V; 59.2 V with 5 nF on the node. Bring-up repeats it on a current-limited 48 V supply with a scope on PT_VIN.
- **Turn-on:** after every plug-in the gate driver waits for its charge-pump capacitor, 22 ms typical (8 to 46 ms).
  PT_VIN then rises at 57 V/ms, 0.14 A into the 2.4 µF behind the switch.
- **The other parts on J3's node:** the monitor divider is R51 150 kΩ over 10 kΩ (1/16: 50.4 V reads 3.15 V at the
  RP2350's ADC pin; firmware multiplies by 16, was 11). The FUSB302B's VBUS pin (28 V absolute) sits behind R237
  4.7 kΩ and D47, a 24 V Zener, because PT_VIN can reach D3's 28.4 V clamp level. D47 holds 25.2 V at most at 25 °C
  and about 26.6 V hot (taking the +20 mV/K usual for a 24 V Zener; its maker gives no figure). The FUSB302B's
  datasheet gives no input current for that pin, so bring-up measures R237's drop at 5 V.
- **Unplugged (R246, R233):** R246, 10 kΩ from PT_VIN to ground, empties J3's 3.4 µF with a 34 ms time constant, so
  a 20 V charge is under the LM74502's power-on level (2.2 to 3.1 V) within 75 ms; the board's own 0.2 mA took
  about half a second. Under that level, with EN low or with its charge pump in under-voltage, the chip ties its
  gate pin to the source itself (SNOSDE5A 8.3.3; these notes said the datasheet was silent on it). R233's 1 MΩ
  keeps the gate empty when the chip has no supply at all. R246 costs 2 mA from a 20 V source.
- **Limits:**
  - The board does not pass an EPR contract through: above 23 V the device on J4 loses VBUS and both ends start
    again.
  - A CC pin shorted to a 48 V VBUS inside a plug is not covered (the CC clamps and the TPD6S300 are 24 V parts).
  - J3 itself is a 20 V connector by its maker's drawing; 48 V on it is a fault the board survives, not a working
    condition.
  - This switch has no current limit and no reverse blocking (the LM74900 switches behind it do both). It adds
    6.2 mΩ to J3's path: 0.58 W at 7.6 A, hot.
  - One corner is not closed: a source above 23 V that makes contact while the switch is still closed. It takes a
    supply that puts more than 23 V on a USB-C plug unasked, and one of two things. A second plug within 75 ms of
    pulling one that fed the board (half a second before R246). Or a contact that breaks and comes back: J3's own
    1.1 µF runs down through the references to the closing level in 15 to 30 ms from 48 V, the switch closes on
    what is left (about 7 V) and stays closed for the 30 to 40 ms R246 needs, so a break of roughly 20 to 70 ms
    meets a closed switch; a shorter one meets it open.
    The cut-off then opens once the references have answered (a few µs for a large step by the LM4040's figure 9,
    20 µs allowed) plus 1.3 µs. Until it has, D3 clamps PT_VIN against the cable's inductance: about 30 A from a
    28 V source, inside its 40 A, 20 µs rating; 60 to 100 A for those few microseconds from a 48 V source on a
    short cable, past it.
    Opening that current is harder than "Opening under load" above. The snubber takes only (V - 29 V) / 6.8 Ω and
    D46 about (V - 60 V) / 3 Ω, so J3 runs up until Q20 avalanches at PT_VIN plus its breakdown, about 95 V. There
    the snubber carries about 10 A, D46 12 to 30 A and Q20 the rest: 20 to 80 A for 1 to 2 µs. That is a few mJ
    against its 79 mJ, but past its 23 A avalanche current rating (AON7262E page 1). From a 28 V source Q20's
    share is under 10 A, inside.
    So after this corner on a 36 or 48 V source D3 and Q20 may need replacing (D3 is hand-fitted, Q20 is not). A
    Q20 that failed short leaves the cut-off defeated with no sign on the board, so firmware checks for it
    ("Firmware notes"). Nothing behind D3 sees more than its clamp level while D3 holds. (Until the review
    thread's second check these notes named only D3.) Bring-up measures the references' answer with the switch
    off. The rev B wishlist has the way to close the corner, and R250 and R251 are the lands to try it on a rev A
    board ("After the review thread's check").
  - D3 stays, and stays hand-fitted with D4 and D11: JLC had 4 TVS2200 on 2026-11-13. JLC fits the new clamp D46.

### C3 3V3 in forced PWM

- U4's PS/SYNC is the net BB_PS: R238 (100 kΩ to 3V3) gives forced PWM at power-up and after every expander reset;
  expander 0x21 P3 can pull it low for power save. 3V3 no longer steps by the 2.5 to 3.5 % of power-save mode as the
  load crosses about 100 mA, which closes the 3.54 V worry in "HotRod swap".
- **Idle cost:** in forced PWM the converter loses about 22 to 30 mW at light load (TI's figure 11 for the fixed
  3.3 V version: about 50 % efficiency at 10 mA, 10 % at 1 mA), 6 to 8 mA from the battery, against 25 µA in power
  save.
- Power save holds only while the S3 keeps kicking the watchdog (C6): in deep sleep the expander resets and the
  converter is back in forced PWM. The board's off state is the charger's ship mode, as before.

### C4 Target supply set by the DAC

- The set point comes from channel C of the MCP4728 (VT_SET), whose 2.048 V reference does not follow 3V3; the
  RP2350's PWM pin (GPIO46) is free. Vout = 5.201 - 2.4375 x VT_SET: 5.2 V at code 0, 3.3 V at 1560, 1.8 V at 2791,
  1.2 V at 3283; 1.22 mV per code. R152 is 56 kΩ and R153 150 kΩ.
- 3V3 moving 3 % moves VIO by about 0.3 mV (the DAC's -57 dB supply rejection): 0.03 % at 1.2 V.
- **The sense is falling, and a factory-fresh DAC holds code 0, the 5.2 V top.** So: the converter is off in
  hardware at power-up and at every S3 reset (its enable is on the reset expander, with a pull-down); bring-up
  stores the 1.2 V code in the DAC's EEPROM once; firmware writes channel C and reads it back before it enables the
  converter; and with no DAC drive at all R155 (100 kΩ to 3V3) puts the set point under the converter's range.
- Untrimmed, the output is within about ±0.2 V worst case (DAC offset, gain and reference, 1 % resistors): firmware
  trims against the INA226 at 0x40.

### C5 Sockets on their own I2C segment

- U59, a TCA9546A switch at 0x75, sits between the S3 and both buses: channel 0 is the board's eleven chips,
  channel 1 the repeater to the Qwiic and Lepton sockets. Firmware selects one channel at a time, so a module at a
  board address is never on the wires together with the board's chip. That closes the MCP4728's 0x60 clash.
- The one address a module cannot use is the switch's own 0x75: the switch answers there on every channel. Firmware
  cannot always see such a module (a read of the switch's register comes back changed only if the module's byte
  differs in the bits read), so the user notes name the address.
- The switch's RESET is on EXP_RST_N: after any reset no channel is selected, and a module that holds the bus low is
  cut off within the watchdog's 2.24 s.
- Pull-ups: 10 kΩ on the S3's side and on channel 1's board side, 1.5 kΩ on the board's bus (C13).

### C6 Hardware off when the S3 resets or hangs

- Both expanders are TCA6408A, the TCA9534's land, registers and port pins with a RESET pin: U55 at 0x20, U29 at
  0x21. EXP_RST_N resets them and the I2C switch. Every expander pin is an input within 600 ns, and the pull
  resistors then turn off the bench converter, the bench input switch, the battery feed, the target supply, the
  socket power, the probe pull-ups, the RF detector and the discharge, deselect the Lepton, hold the screen in reset
  and put the USB data lines back on the pass-through.
- Two things pull EXP_RST_N low: the S3's EN through D48 (the RESET button and power-up: at once), and U60, an
  STWD100 watchdog, whenever its input has seen no edge for 1.6 s (1.12 to 2.24 s), for 210 ms each time. The kick
  is expander 0x21 P4, which firmware toggles about every 250 ms.
- A hung S3, a software or watchdog restart and USB download mode all stop the kicks, so every expander output is
  off 2.24 s after the last one at most. With nothing kicking, the reset repeats every 1.3 to 2.5 s. Flashing is not
  disturbed: EN is only read, never driven, and the expanders are not needed in download mode.
- **Watchdog part (call):** a TPS3823 was the first pick. Its non-A version, the only one JLC stocks, can latch its
  reset low for good when its input moves while reset is asserted (SLVS165O 7.3.4), which the expander's own reset
  would do to it. The STWD100 ignores its input during the pulse.
- **Not covered:** the RP2350's own outputs (pass-through switch, probe directions, CC tap power, ohms relay) do not
  go through the expanders. They fall to their pull-downs when the RP2350 resets; a hung S3 with a running RP2350 is
  for the RP2350's firmware to notice on the link ("Firmware notes").

### C7 Fast discharge of the bench output

- TH2 and TH3, two 33 Ω PTC thermistors in parallel, from BN_OUT1 through Q21 (AO3400A) to ground, on while
  firmware holds BN_DIS high (expander 0x21 P5), 200 ms at most.
- 470 µF from 20 V to 1 V takes 3 x 16.5 Ω x 470 µF = 23 ms (about 35 ms with both 20 % high, 40 ms at 0 °C).
- With a 20 V source or a battery left on the socket each PTC trips within tens of milliseconds and then passes a
  few tens of mA for as long as the voltage stays, up to its 24 V: the path limits itself. Before it trips it
  carries 0.82 A at most at 20 V (its lowest resistance is 33 Ω x 0.8 x 0.92 = 24.3 Ω), under its 0.9 A, which it
  would reach at 21.9 V. **Firmware gives no discharge pulse while BN_OUT1 reads above 21 V.**
- **Off at reset (call):** a discharge that is on by default would drain a battery left on the socket. The 47 kΩ
  bleeder stays for the slow case.
- The 49 mJ each PTC takes should warm it by about 25 K (an estimate from its mass). Murata's resistance curve
  (page 3 of the catalogue sheet; these notes said there was none) reads 1.15 times the 25 °C value at 0 °C, 0.92
  times from 40 to 60 °C, 1.0 again near 70 °C, 2 times at 100 °C and 10 times near 115 °C. So two pulses in a row
  run on the flat part and are not slowed; a third straight after ends near 100 °C at twice the resistance.
  Bring-up times the discharge cold and at a second and third pulse.

### C8 Bench current limit down to a few mA

- DAC channel D (BN_IREF, about 120 mV, code 240) lifts both reference pins of the INA240, and the limit is set as
  B = D + I x 0.2 V/A. Both ends now sit clear of ground, where the INA240 cannot swing below 1 to 10 mV and the DAC
  cannot go below its 0 to 20 mV zero scale, and both come from the DAC's one reference.
- **Floor, by calculation:** bring-up finds the zero on each board (the B code where a known small load just trips
  the limit) and stores it. From there: one DAC step 2.5 mA, DAC step error 1.9 mA (0.75 LSB), the INA240's
  common-mode rejection over 20 V of output 2.0 mA (120 dB), drift under 1 mA over 30 K. About 7 mA worst case,
  about 4 mA typical. Before the zero search the limit can sit up to about 0.2 A off.
- Power-up codes, stored in the DAC's EEPROM once at bring-up: A = 0, B = 0, C = 3283 (1.2 V on the target supply),
  D = 240.

### C9 µA range

- **Clamp D12: an M7 in place of the SS34.** The Schottky leaked 0.3 % of the reading at 2 mA. A silicon junction at
  the range's 82 mV full scale passes about 44 nA at 25 °C and 0.19 µA at 50 °C by the usual 1N4007 model (Is about
  10 nA, n about 1.9): 0.002 % of 8.19 mA. The maker states no limit this low, so bring-up measures it.
- **What the socket sees during a load step before the bypass closes:** C207, 100 µF across the 10 Ω shunt, charges
  first, so the drop grows as I x 10 Ω x (1 - e^(-t / 1 ms)): about 0.1 V for a 20 mA step and 0.3 V for 100 mA by
  the time the bypass has closed. Steps of several hundred mA reach the diode: 0.9 V (1.1 V at 1 A) for about
  0.3 ms, where the SS34 held 0.3 V.
- The voltage loop's start-up bias comes from AVDD through R95, 910 kΩ (58.4 mV): the 3.0 V LDO does not step with
  the load as 3V3 can.

### C11 Pull-downs on RP2350 pins

- The RP2350's A2 stepping can hold a released pad near 2.2 V through about 120 µA of leakage while its input is
  enabled (erratum E9); 8.2 kΩ or less to ground overcomes it. Every pull-down on a pin firmware might release is
  now 4.7 kΩ: the eight probe directions (R198 to R219), the link interrupt R28, the CC tap's power R53, the two
  ohms relays R37 and R247, the buzzer gate R147 (behind its 100 Ω) and the pass-through enable R46 (5.7 kΩ from
  the pin, with its 1 kΩ).
- Load on each driving pin: 0.70 mA for a direction pin, the link interrupt or the buzzer; 0.84 mA for the CC tap
  (with the TPD6S300's 135 µA); 0.58 mA for the pass-through enable (the switch's EN then sits at 2.72 V against the
  1.05 V it needs); 9.5 mA for each ohms relay with its LED (8.8 mA in the LED since C15's 220 Ω; firmware sets
  those pins' 12 mA drive). About 27.4 mA in all if every one is high, of the 100 mA the RP2350 allows its pins
  together.
- The ADC pins keep their dividers (10 kΩ and more): firmware keeps their digital inputs off, which removes the
  leak there (E9; "Firmware notes").

### C12 OK button on QON

- SW5 sits straight between the charger's QON and ground, so a press puts 0 V on QON (through the Schottky it sat
  one diode drop up). The S3's OK input reaches the button through D2, both halves in parallel with their anodes on
  the S3's pin: a press reads about 0.3 V there, and with the button open the diodes block, so the pin never sees
  QON's pull-up to the battery.

### C13 I2C pull-ups

- R25 and R26 are 1.5 kΩ (4.7 kΩ before the review, 2.2 kΩ in the first round of corrections). Rise from 30 % to
  70 %, taking 160 pF for the board's bus (the routed rev A bus had 270 mm of track and 15 vias per line, nearer
  135 pF): 177 to 194 ns against the 300 ns that 400 kHz allows. The S3 side's 10 kΩ helps only up to the switch's
  pass voltage (1.6 to 2.8 V). With 2.2 kΩ the same sum gives 244 to 279 ns, too near the limit for a guessed
  capacitance; the review thread's check asked for 1.5 kΩ.
- A low bit sinks 2.5 mA with the S3 side's 10 kΩ (2.7 mA with 3V3 at +5 %), under the 3 mA every chip on the bus
  must sink at 0.4 V.
- Firmware still starts the bus at 100 kHz, and bring-up measures the rise on the re-routed board before 400 kHz
  is used.

### C14 Paperwork

- The title block and `design.py` say 8 layers; `placement.py`'s header and the scope file carry dated notes for
  8 layers (the owner, 2026-10-31) and 184 x 86 mm (2026-11-01).

### C15 Lands against the makers' drawings

Checked on 2026-11-13 from the makers' own datasheets (fetched from JLC's datasheet store for each part number).
No land changed. One resistor value changed, and one drawing is still missing.

- **Relays U36 and U61, TLP176GA** (Toshiba, 2019-06-17; package 2.54SOP4, Toshiba 11-5H1) against KiCad's
  `SO-4_4.4x3.9mm_P2.54mm`:

  | | Toshiba's drawing | The land |
  | --- | --- | --- |
  | Pitch | 2.54 ± 0.25 mm | 2.54 mm |
  | Over the lead tips | 7.0 ± 0.4 mm | pads from 4.5 to 8.1 mm |
  | Foot | 0.6 ± 0.3 mm long, 0.4 ± 0.1 mm wide | pad 1.8 x 0.6 mm |
  | Body | 4.4 ± 0.25 by 3.9 ± 0.25 mm, 2.1 mm high | 4.4 x 3.9 mm |
  | Pins | 1 anode, 2 cathode, 3 and 4 the drains, counter-clockwise | the same |

  At the worst tolerances the pad still shows 0.35 mm past the toe, 0.15 mm behind the heel and 0.05 mm each side.
  JLC's own land for C516859 has the same pitch and pin order with shorter pads (1.3 mm).
- **Relay LED (found in the same datasheet):** Toshiba recommends 5 mA at least through the LED (7.5 typical, 25 at
  most); the trigger current is 3 mA at most at 25 °C and about 1.3 times that at 65 °C by its curve. With 330 Ω the
  worst case was 4.8 mA (3V3 low by 3 %, LED at 1.3 V, the RP2350 pin's 57 Ω at its 12 mA drive). R122 is now
  220 Ω **(call)**: 6.7 mA worst case, 8.8 mA typical, 10.5 mA at most; R248, the second relay's, is the same. The
  relay's on-resistance is 17 Ω typical and 35 Ω maximum, not "17 Ω at most" as these notes said. The second
  relay, U61, takes it out of low-ohm readings ("After the review thread's check").
- **LoRa module U40, LoRa1262-915TCXO** (NiceRF LoRa126X datasheet V2.1, 2022-06) against the land copied from
  KiCad's RFM95W:

  | | NiceRF's drawing (p.10) | The land |
  | --- | --- | --- |
  | Over the module's pad edges | 16.00 ± 0.2 mm | pads from 12.1 to 18.0 mm |
  | Pads | 8 a side at 2.00 ± 0.1 mm, the first 1.00 ± 0.1 mm from the end | the same positions |
  | Pad | 1.70 ± 0.1 mm long, 1.20 ± 0.1 mm wide | 2.95 x 1.27 mm |
  | Height | 2.10 ± 0.15 mm | - |

  Each land pad covers its module pad, with 0.25 mm more towards the middle and 1.0 mm past the module's edge for
  the fillet on the castellation. Page 8 numbers the pins on a top-view photo: 1 to 8 along one side and 9 to 16
  back along the other, counter-clockwise, as on the land; its pin table matches the symbol pin for pin, and so
  does JLC's symbol for C5356643. The note "pin 1 to check on a sample" is closed.
- **RF detector U42, AD8319ACPZ-R7:** the land is drawn from Analog Devices' Rev. 0 outline (CP-8-1: 2 x 3 mm, eight
  leads at 0.5 mm, exposed pad 1.74 x 0.45 mm). It is pad for pad JLC's own land for C21652 (rows 0.90 mm from
  the centre, pads 0.28 x 0.705 mm against our 0.25 x 0.70 mm, the same exposed pad, the same pin order), and
  JLC's symbol has the same pin names. **Rev. D checked 2026-11-14** (the owner's PDF; figure 39, CP-8-23): body 3.00 x
  2.00 x 0.75 mm; leads 0.23 mm wide (0.18 to 0.30) and 0.40 mm long (0.30 to 0.55) at 0.50 mm; exposed pad 1.74 x
  0.45 mm (1.59 to 1.89 by 0.30 to 0.60), at least 0.20 mm from the leads; pins 1 to 4 along one long side and 5
  to 8 back along the other; the pin table (INHI, COMM, CLPF, VSET, VOUT, TADJ, VPOS, INLO, pad to COMM) matches
  the symbol and the netlist pin for pin. These are CP-8-1's nominal sizes, so **the land stays as it is**: each
  0.70 x 0.25 mm pad covers its lead with 0.25 mm toe and 0.05 mm heel, the exposed-pad land equals the nominal
  pad, and 0.33 mm separates it from the lead pads (enough for the largest pad and the longest lead).
- **Level shifters at 1.2 V:** U45 to U52 are Nexperia 74LVC1T45GW (datasheet Rev. 10, 2023-08-04) and the
  eight-bit one is Nexperia 74LVC8T245PW (Rev. 6, 2023-08-10). Both list 1.2 V to 5.5 V on either supply in their
  recommended operating conditions. At exactly 1.2 V the input thresholds (0.8 and 0.2 of the supply) and the
  output levels at 100 µA (within 0.1 V of the rails) are guaranteed; drive and speed there are typical figures
  only (1.09 V at 3 mA; about 8 ns through the part with 3.3 V on the other side). Nothing is specified under
  1.2 V. So 1.2 V is the floor with no margin below it: firmware trims the lowest target-supply setting to read
  1.20 to 1.24 V, never under ("Firmware notes"), and a target that feeds the VIO pin itself from a rail under
  1.20 V is outside the translators' data.

### After the review thread's check

The review thread checked the corrected schematic (commit 0555692) and the six new parts' datasheets on 2026-11-13:
no wiring error, and a list of notes. Each is folded in where it belongs: C2 (the 0.6 V, opening under load, the
PPS line, R237, what the chip does with its gate), C7 (the PTC's curve and the 21 V rule), C13 (1.5 kΩ) and
"Firmware notes" (the boot and bus rules). Two of them brought parts, and its second check brought two lands:

- **R246, 10 kΩ from PT_VIN to ground (0805).** See C2, "Unplugged". 40 mW at 20 V, 81 mW at D3's 28.4 V clamp
  level.
- **Ohms sense relay U61 (TLP176GA) with R247, R248 and R249; R123 moved (call, with a card open to the owner).** The
  C15 check found that the source relay is 17 to 35 Ω, sat in every low-ohm reading and moved 0.1 to 0.2 Ω per
  kelvin. U61 puts the ADC's sense line (AIN2 and REFN0, through R123) on the socket itself, past the source
  relay. The reading becomes R / (Rref + RON): the source relay's resistance is 0.17 to 0.35 % of the scale, one
  calibration point, and its drift 0.002 % per kelvin. U61 carries only the ADC's nanoamps, so its own resistance
  drops microvolts.
  - GPIO46, free since C4, switches it through R248 (220 Ω); R247 (4.7 kΩ) holds it off at reset. A pin of its
    own, so firmware can also read the old way (U61 off) and gets the source relay's resistance as the difference:
    a self-test at every start.
  - R249, 100 kΩ from OHM_REFN to the sense line (0805), keeps the ADC's pins on a defined level while U61 is off,
    and the old reading runs through it. With both relays on it adds RON x RON / 100 kΩ to the zero: 0.003 Ω
    typical, 0.012 Ω at most. The review thread suggested 1 MΩ on the ADC's side of R123. There it would let 2.2 %
    of the source relay's drop back into the reading, and through 1 MΩ the old reading would shift by millivolts
    with the ADC's input current, so it is 100 kΩ on the relay's side of R123.
  - Faults: 60 V on the socket with one relay on and the other off puts 46 to 51 V and 26 mW at most on R249
    (99 V in a surge; an 0805 is a 150 V part with 0.9 mm between its pads). R123 still limits the current into
    the sense line's clamp to 2.5 mA.
  - Cost: each off relay adds 70 pF to the socket, so volts and scope mode see about 140 pF there. One more
    Extended part to load (JLC had 2,305 on 2026-11-13).
  - The owner chose "Add it now" on its card (2026-11-13 19:54Z), so it stays in rev A.
- **Second check (commit 519b6cd, same day):** no wiring error and nothing to undo. It corrected one limit text
  (the corner at USB-C IN can cost Q20 as well as D3: C2, Limits), gave the firmware rule that goes with it
  ("Firmware notes"), and asked for OHM_RM in the voltage-spacing table at half the socket's voltage (32 V at
  60 V, 58 V in a surge), which goes in with the placement.
- **R250 (0 Ω) and R251 (not fitted): two 0603 lands at U58's enable pin (call; the review thread offered them as
  an option).** 0603, not 0402: in a surge up to 82 V sits across R251 (PTI_OVP_EN, board.NET_VOLTAGE), and an
  0402 land's 0.48 mm gap is under IPC-2221B's 0.5 mm for 51 to 100 V on an exposed termination; the 0603's is
  0.85 mm. The circuit is the one the review checked: EN/UVLO is still on VS, now through R250, and R251's
  land to ground is empty. Without R250 the pin is open, and the chip's own 3 µA sink holds the switch off
  (SNOSDE5A 8.3.4), so a missed part fails safe.
  - What they are for: with a resistor in each land the pin gets a divider from VS, which makes an input
    under-voltage lockout (8.3.4). Together with a 0.22 µF capacitor in C201's place that is the rev B idea for
    closing the corner above, and it can now be tried on a rev A board at bring-up.
  - Values to start the trial with: 20 kΩ in R250 and 10 kΩ in R251. The pin's thresholds are 1.16 to 1.32 V
    rising and 1.03 to 1.24 V falling, and it sinks 3 to 5 µA (6.5), so the switch is released between 3.5 and
    4.1 V and cut off between 3.1 and 3.8 V: a 5 V source still passes. Arithmetic, not measured.
- **Not fitted as a change:** that lockout and the smaller snubber capacitor. They change the hot-plug circuit the
  review has just checked, to cover a fault that needs two things to go wrong at once, and the smaller capacitor
  damps a long cable less. Rev A carries the lands; the fitted change is on the rev B wishlist.

### Left as printed limits

Not changed, unless the owner asks: the meter input has no mains rating (finding 14) and its mA fuse breaks 50 A; the
probe pins keep their 560 Ω and 25 V limits (finding 15); the bench socket has no reverse-battery protection
(finding 17). That the bench supply and the pass-through share J3 (finding 7) is a firmware rule.

## I2C and controls

- I2C on 3V3, from the S3 through the TCA9546A switch at 0x75 (since 2026-11-13, C5). Channel 0, the board's bus
  (1.5 kΩ): BQ25619 0x6A, MAX17048 0x36, TCA6408A 0x20 and 0x21, INA226 0x40 (target), 0x41 (pass-through), 0x44
  (bench) and 0x45 (battery), INA236 0x43 (µA range), FUSB302B 0x22, MCP4728 0x60 (bench and target set points).
  Channel 1, behind the Qwiic repeater: the MLX90640 (0x33), the Lepton's CCI (0x2A) or any module not at 0x75.
  Every interrupt shares one open-drain line (PWR_INT).
- Expander 0x20 drives the slow controls: P0 USB data select, P1 probe pull-ups, P2 RF detector, P3 target
  converter, P4 screen reset, P5 bench input switch, P6 battery feed, P7 Qwiic port. Expander 0x21: P0 Lepton CS, P1
  bench converter EN, P2 its PGOOD (input), P3 3V3 power save (low = on), P4 the watchdog kick, P5 bench discharge,
  P6 and P7 spare. Each control has a pull resistor to its off state: off until firmware writes it, and off again
  whenever EXP_RST_N resets the expanders (C6). Until 2026-11-13 they were TCA9534s, which have no reset pin.
- Output faults share OUT_FAULT_N to the RP2350: the CC protector (U12) and the three LM74900 switches, each through an
  AO3400A gated by its own enable, so only an enabled switch can pull it low.

## Placement

- **Outline (the owner, 2026-10-16 19:57Z, on a card):** 120 x 80 mm instead of about 100 x 60. The 426 parts' courtyards cover about
  5,170 mm², 86 % of 100 x 60; the auto-placer fitted 244 of 408 there. At 120 x 80 they cover 54 % (cs_core: 52 %), and
  every part stays on the top side.
- Edges: sockets and the probe header on the top edge, the pass-through pair on the right, the S3 antenna, LoRa, own
  USB-C and battery lead on the bottom, the buttons on the left. The screen sits over the middle (x 40-92, y 20-56,
  outlined on User.Drawings); its ribbon folds under its left edge into J11.
- Hand-placed: the 16-channel probe strip under the header (560 Ω row, two staggered BAV99 rows, 1 MΩ row, then the
  eight 74LVC1T45s and the 74LVC8T245), the RF detector's input chain, the RP2350 (turned so its probe pins face the
  strip) and the pass-through shunt. Everything else is auto-placed from group seeds, decoupling caps first at their
  pins.
- **Gate A re-open (2026-10-16, after the owner's 20:33Z approval):** laying the power copper on a copy showed parts
  without a pin anchor far from their pins: the charger's, 3V3 buck-boost's and VIO converter's capacitors and
  inductors 3 to 8 mm away, the CC1101's 433 MHz match scattered, and four supply caps 4 to 20 mm from their pins (op
  amp V+, flash VCC, RP2350 VREG_VIN and QSPI_IOVDD). The fix holds every other part at its approved spot
  (`scripts/pinned_revA.json`, from the approved copy) and re-lays only those clusters, the charger, 3V3 and 433 MHz
  ones as cs_core's proven cells. U37 (I2C expander) moved 6.5 mm right to make room for the 3V3 inductor. RP2350
  VREG_VIN's 4.7 µF sits 3.7 mm from its pin (C36 holds the spot at the pin; the on-chip regulator is off, so VREG_VIN
  only feeds the reset and brown-out blocks) **(call)**.
- **Layers (re-open):** 6 layers, playbook rule 9 (L1 signals + parts, L2 GND, L3 signals H, L4 signals V, L5 power
  islands, L6 signals), JLC06161H-3313 as cs_core. On 4 layers the power-copper trial left 56 supply links open and a
  signal-routing trial did not finish one pass in 22 minutes with 547 links open. RF lines 0.16 mm and USB pairs
  0.2/0.15 mm for this stack. The owner chose 6 layers on the card (2026-10-16 22:23Z).
- **Since then:** the outline grew to 140, 150 and 170 x 80 mm (bench supply, extras, HotRod swap). The charger
  and 3V3 clusters are now cs_cam's BQ25619 and TPS63020 cells, and the power switches and bench converter were
  re-laid in the swap (see "HotRod swap", Layout).
- **Today: 8 layers, 184 x 86 mm.** the owner chose 8 layers on a card (2026-10-31 19:24Z) after two 6-layer routes
  stalled: L1 signals + parts, L2 GND, L3 signals H, L4 signals V, L5 power islands, L6 signals H, L7 signals V, L8
  signals. The board grew 8 % to 184 x 86 mm on his words of 2026-11-01 ("slightly larger to allow you to have a
  better Fan out and vias"), with every fine-pitch IC fanned out at placement (`docs/DECISIONS.md`, both dates).

## Loading and cost

- JLC loads every part it stocks, the sockets and the probe header as through-hole, on the top side in one reflow.
- Hand-fitted: the screen panel (into J15) and the battery (into J2), and the three TVS2200 clamps D3, D4 and D11,
  which JLC is short of (4 in stock on 2026-11-13).
- Cost estimate: about US$126 a board at 5 off, about US$81 at 20 off on 4 layers; on 6 layers about US$134 and US$84
  (the bare board's price is an estimate, not a JLC quote; breakdown in `gateA/GATE_A_REVIEW.md`). Eleven
  resistor and capacitor values were moved to JLC Basic parts to cut the Extended-part fee **(call)**. This estimate
  predates the bench supply, the extras and the HotRod swap; their costs are in those sections.

## Firmware notes from the schematic

- RP2350: VREG.HIZ = 1 first; ohms relays, pass-through switch, target switch, CC tap all start off. Set both ohms
  relay pins (GPIO39 the source relay, GPIO46 the sense relay) to 12 mA drive before they are first set high: each
  carries about 9.5 mA (11.2 mA at most), and at the default 4 mA drive a relay's LED could get as little as
  4.6 mA, under Toshiba's 5 mA. Set up the ADC
  pins with their digital inputs off
  (`adc_gpio_init`): with the input on, the A2 stepping's leak (erratum E9) would hold the J3 monitor near 1.1 V on
  an empty socket, which reads as 18 V. The J3 monitor is x 16 (was x 11); more than 23 V there means the cut-off
  at J3 is open ("source too high").
- Cut-off check (review thread's second check, 2026-11-13): the cut-off has tripped by 23.6 V at the latest. So
  when the J3 monitor reads above that (use 24.6 V until bring-up has calibrated the monitor: its resistors and
  the ADC can be 4 % off), PT_VIN must be empty about 150 ms later. PT_VIN is read through the FUSB302B (VBUSOK,
  or its VBUS measurement). If it still reads a voltage, Q20 has failed short: report "cut-off failed", keep the
  pass-through and the bench input off, and keep saying so until someone clears it. A failed Q20 shows no other
  sign. Bring-up tries one more check: on a healthy board PT_VIN follows J3 by 8 to 46 ms at every plug-in, so a
  plug-in where both rise together would give the same warning at ordinary voltages.
- RP2350 and the link: the expanders' hardware reset does not reach the RP2350's own outputs (pass-through switch,
  probe directions, CC tap power, ohms relays). It runs its own watchdog, and when the S3 stops talking on the link
  it puts the outputs it owns in the state the link protocol defines for a lost S3.
- FUSB302: clear Switches0 PDWN1/PDWN2 before powering the TPD6S300; VCONN switches off; auto-GoodCRC off when sniffing.
- I2C switch (0x75): select channel 0 (the board) or channel 1 (the sockets) before every transfer, never both.
  On channel 1 address 0x75 for nothing but the switch itself. Start the bus at 100 kHz; use 400 kHz only once
  bring-up has measured the rise (300 ns allowed, 177 to 194 ns calculated).
- Watchdog: toggle expander 0x21 P4 about every 250 ms, from a task that also checks the main loop is alive (never
  from a timer alone). Kick first, then switch outputs on. Without a kick for 1.12 to 2.24 s the expanders and the
  I2C switch are reset for 140 to 280 ms, and again every 1.3 to 2.5 s. After a reset pulse the switch has no
  channel selected and every expander pin is an input: re-select, write each expander's output register before
  its configuration register, and log it. A first access can fall inside a pulse: retry for 300 ms.
- At boot, before the first kick: write both expanders' configuration registers to all inputs and deselect the I2C
  switch. A restart that is back inside 1.12 s gets no reset pulse, and the outputs would stay as the crashed code
  left them (review thread's check, 2026-11-13).
- After any reset pulse, clock the board's bus free before using it (nine clocks with SDA released, then a stop):
  a pulse can cut the I2C switch off in the middle of a byte and leave a chip holding SDA low.
- TCA6408A (0x20, 0x21): the TCA9534's registers (input 0, output 1, polarity 2, configuration 3).
- 3V3 converter: forced PWM by default; expander 0x21 P3 low selects power save (it returns to forced PWM at every
  expander reset, so also in deep sleep).
- Holding OK for 8-12 s (BQ25619 tQON_RST, DS p.13) resets the whole board through the charger's QON, with USB in too
  once BATFET_RST_WVBUS is set (DS p.25). A QON wake from ship mode sets EN_HIZ: clear it (DS p.25).
- BQ25619 (0x6A) at boot: watchdog off, ICHG 1.02 A, SYS_MIN 3.2 V, VAC OVP 6.4 V, BATFET_RST_WVBUS 1. Write IINDPM,
  at most 1.4 A, after every plug-in and before EN_HIZ is cleared (PSEL gives 500 mA until then).
- MCP4728 (0x60): Fast Write or Multi-Write only (Sequential and Single Write also program the EEPROM, DS22187E
  p.34), and never a General Call, which reaches every part on the bus. Raise the converter's EN (0x21 P1) only with
  DAC A at code 0, let the soft start finish (0.10-0.20 s), then ramp DAC A at 1 V/ms or slower. Turn off in reverse:
  DAC A to 0, EN low, then the input switch. On a PGOOD fall (0x21 P2) with EN high, set DAC A to 0 and log it.
- MCP4728 power-up codes: the one EEPROM write, at bring-up, stores A = 0, B = 0, C = 3283 (1.2 V on the target
  supply) and D = 240 (the INA240's 120 mV reference), internal reference, gain 1. Firmware checks them at boot and
  refuses to enable either supply if they differ.
- Bench current limit: D stays at 240. B = the board's stored zero + I / 2.5 mA per code. The zero comes from
  bring-up (the B code where a known small load just trips the limit); without it the limit can be 0.2 A off.
- Target supply: write DAC channel C, read it back, then raise its enable (0x20 P3). The read-back must show the
  power-down bits at 00 too: a power-down write with the 1 kΩ option pulls the set point to ground, which is the
  5.2 V top (DS22187E, PD1 and PD0). Trim against the INA226 at
  0x40. The floor is 1.20 V as read there: the level shifters are specified from 1.2 V (C15) and the converter
  regulates down to 1.2 V. The nominal code for it is 3283; a board may need a few codes more or less, and firmware
  stops raising the code when the reading reaches 1.20 V (aim for 1.22 V at the lowest setting).
- Low ohms: both relays on (GPIO39 the source, GPIO46 the sense line); volts and scope mode: both off. One gain
  point per board against a known resistor takes out the source relay's 0.17 to 0.35 %; null with the leads
  shorted for the leads. At start, read once with the sense relay off as well: the difference is the source
  relay's resistance (17 to 35 Ω expected), a check of both relays.
- Bench discharge: pulse 0x21 P5 high for 200 ms at most, with the converter off or its set point already lowered
  and the µA bypass closed; end the pulse once the bench INA226 reads the target voltage. No pulse while BN_OUT1
  reads above 21 V (a source or battery left on the socket: C7). A third pulse straight after two runs on warm
  PTCs and takes longer.
- µA range: with the range armed, run the INA236's shunt conversion at 140 or 204 µs with no averaging, so ALERT
  closes the bypass quickly. Readings settle with the 1 ms of the 100 µF across the shunt.
- OK button: the S3's pin reads about 0.3 V when pressed (through D2), 3.3 V open.
- OUT_FAULT_N low: U12 or an enabled LM74900. Drop the enables one at a time to find which.
- Battery budget (gate B review, 2026-10-25): on battery alone, hold the pack at 2 A (J2 is a 2 A JST PH and the
  battery copper is checked at 2 A). Read the battery INA226 (0x45, on R11; the BQ25619 does not measure battery
  current); above 2 A for a second, lower the bench supply's current limit, then turn its battery feed U18 off. With
  the bench feed (1 A on 10-25; now a 2.5 W cap under a 1.25 A breaker), VIO at 0.5 A from 5.2 V and the 3V3
  peak, the pack could otherwise reach 2.9 A at a 3.0 V cell. Write the VIO INA226 ALERT limit at 0.50 A, the limit
  the power gate checks.
