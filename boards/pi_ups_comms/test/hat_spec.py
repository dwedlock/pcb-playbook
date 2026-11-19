"""Single spec of what the Pi-side test script expects from the mother_hat board.

Used by BOTH `hat_selftest.py` (runs on the Pi) and `verify_spec.py` (runs on the PC against the schematic netlist and the
routed PCB), so 'the board works with the script' is checked mechanically rather than by eye.

Pure data + tiny helpers, standard library only (must run on a stock Raspberry Pi OS).
"""

# ---- Pi 5 40-pin header: physical pin -> BCM GPIO (28 GPIOs)
PIN_TO_BCM = {3: 2, 5: 3, 7: 4, 8: 14, 10: 15, 11: 17, 12: 18, 13: 27, 15: 22, 16: 23, 18: 24, 19: 10, 21: 9, 22: 25, 23: 11,
              24: 8, 26: 7, 27: 0, 28: 1, 29: 5, 31: 6, 32: 12, 33: 13, 35: 19, 36: 16, 37: 26, 38: 20, 40: 21}
BCM_TO_PIN = {v: k for k, v in PIN_TO_BCM.items()}

# ---- I2C devices: name -> (bus, 7-bit address). Bus 1 = header pins 3/5 (GPIO2/3); bus 9 = ID pins 27/28 (GPIO0/1)
# as the bit-banged i2c-gpio bus the HAT+ spec uses (sudo dtoverlay i2c-gpio i2c_gpio_sda=0 i2c_gpio_scl=1 bus=9).
I2C = {
    # rev B: the BQ24133 charger is standalone (no I2C); rev A's BQ25798 sat at 0x6B
    "ina226": (1, 0x40),       # battery monitor; 0xFE = 0x5449 'TI', 0xFF = 0x2260 or 0x2261 (die revisions)
    "as3935": (1, 0x01),       # lightning sensor (ADD1=0, ADD0=1); reg0 default 0x24
    "sam_m10q": (1, 0x42),     # GNSS DDC
    "hat_eeprom": (9, 0x50),   # CAT24C32 ID EEPROM (probed only when bus 9 exists)
}

# ---- GPIO roles: BCM -> (net name on the board, direction seen from the Pi, note)
GPIO = {
    0: ("ID_SD", "i2c0", "HAT ID EEPROM only"),
    1: ("ID_SC", "i2c0", "HAT ID EEPROM only"),
    2: ("I2C_SDA", "i2c1", "INA226, AS3935, SAM-M10Q"),
    3: ("I2C_SCL", "i2c1", "same bus"),
    4: ("ME_RXD", "uart2_tx", "Pi TX -> ME25LS03 P1.09 (RX)"),
    5: ("ME_TXD", "uart2_rx", "ME25LS03 P1.08 (TX) -> Pi RX"),
    6: ("AS_IRQ", "in", "AS3935 IRQ, active high"),
    10: ("LED_DATA_3V3", "spi_mosi", "SPI0 MOSI -> SN74AHCT1G125 -> 8x SK6812"),
    12: ("GNSS_RXD", "uart4_tx", "Pi TX -> SAM-M10Q RXD"),
    13: ("GNSS_TXD", "uart4_rx", "SAM-M10Q TXD -> Pi RX"),
    14: ("BL_RXD", "uart0_tx", "Pi TX -> BL5340PA P0.22 (RX)"),
    15: ("BL_TXD", "uart0_rx", "BL5340PA P0.24 (TX, pad 3: outer ring, the inner-ring P0.20 pad cannot be escaped) -> Pi RX"),
    16: ("BL_RTS", "uart0_cts", "BL5340PA RTS -> Pi CTS"),
    17: ("BL_CTS", "uart0_rts", "Pi RTS -> BL5340PA CTS"),
    18: ("I2S_BCLK", "i2s", "Pi master BCLK -> BL5340PA P1.06 via 33 ohm"),
    19: ("I2S_LRCK", "i2s", "Pi master LRCLK -> BL5340PA P1.07 via 33 ohm"),
    20: ("I2S_DIN", "i2s", "BL5340PA P1.08 (SDOUT) -> Pi DIN via 33 ohm"),
    21: ("I2S_DOUT", "i2s", "Pi DOUT -> BL5340PA P1.09 (SDIN) via 33 ohm"),
    22: ("BL_NRST_PI", "out_od", "BL5340PA nRESET via 1k (open-drain style: drive low, release to input)"),
    23: ("BL_IRQ", "in", "BL5340PA P0.23"),
    24: ("ME_NRST_PI", "out_od", "ME25LS03 nRESET via 1k"),
    25: ("ME_IRQ", "in", "ME25LS03 P1.10"),
    26: ("GNSS_PPS", "in", "SAM-M10Q TIMEPULSE"),
    27: ("PWR_IRQ", "in", "INA226 ALERT, open drain, 10k pull-up to 3V3_H: idles HIGH"),
    # bench test pads (2026-09-30): nothing else on these nets. SPI0 claims all four while config.txt has dtparam=spi=on
    7: ("PI_GPIO7", "spare", "test pad IO7 (SPI0 CE1)"),
    8: ("PI_GPIO8", "spare", "test pad IO8 (SPI0 CE0)"),
    9: ("PI_GPIO9", "spare", "test pad IO9 (SPI0 MISO)"),
    11: ("PI_GPIO11", "spare", "test pad IO11 (SPI0 SCLK)"),
}
UNUSED_BCM = ()                # every header GPIO now has a net
SPARE_BCM = (7, 8, 9, 11)      # only a bench test pad on the net: the self-test never drives or checks them

# ---- Expected connectivity: (description, [(role, pad), ...]) - every listed pad must sit on ONE net
# roles are the keys of design.ROLE. Header pad numbers are physical pin numbers.
CONNECTIONS = [
    ("I2C1 SDA", [("j_pi", "3"), ("u_ina", "4"), ("u_as", "13"), ("u_gnss", "9")]),
    ("I2C1 SCL", [("j_pi", "5"), ("u_ina", "5"), ("u_as", "11"), ("u_gnss", "12")]),
    ("PWR_IRQ (INA226 ALERT)", [("j_pi", "13"), ("u_ina", "3"), ("r_pwr_irq", "1")]),
    ("AS3935 IRQ", [("j_pi", "31"), ("u_as", "10")]),
    ("ID_SD", [("j_pi", "27"), ("u_eep", "5"), ("r_id_sd", "2")]),
    ("ID_SC", [("j_pi", "28"), ("u_eep", "6"), ("r_id_sc", "2")]),
    ("UART2 Pi TX -> ME RX", [("j_pi", "7"), ("u_me", "31")]),
    ("UART2 ME TX -> Pi RX", [("j_pi", "29"), ("u_me", "10")]),
    ("ME IRQ", [("j_pi", "22"), ("u_me", "29")]),
    ("ME reset (Pi side)", [("j_pi", "18"), ("r_me_rst", "1")]),
    ("ME reset (module side)", [("r_me_rst", "2"), ("u_me", "2"), ("r_me_pu", "2"), ("j_me_swd", "3")]),
    ("UART4 Pi TX -> GNSS RXD", [("j_pi", "32"), ("u_gnss", "14")]),
    ("UART4 GNSS TXD -> Pi RX", [("j_pi", "33"), ("u_gnss", "13")]),
    ("GNSS PPS", [("j_pi", "37"), ("u_gnss", "7"), ("r_pps_pu", "2")]),
    ("UART0 Pi TX -> BL RX", [("j_pi", "8"), ("u_bl", "12")]),
    ("UART0 BL TX -> Pi RX", [("j_pi", "10"), ("u_bl", "3")]),
    ("UART0 Pi RTS -> BL CTS", [("j_pi", "11"), ("u_bl", "11")]),
    ("UART0 BL RTS -> Pi CTS", [("j_pi", "36"), ("u_bl", "15")]),
    ("BL IRQ", [("j_pi", "16"), ("u_bl", "60")]),
    ("BL reset (Pi side)", [("j_pi", "15"), ("r_bl_rst", "1")]),
    ("BL reset (module side)", [("r_bl_rst", "2"), ("u_bl", "54"), ("j_bl_swd", "3"), ("r_bl_pu", "2")]),
    ("I2S BCLK Pi side", [("j_pi", "12"), ("r_i2s_bclk", "1")]),
    ("I2S BCLK module side (+ test pad BCK)", [("r_i2s_bclk", "2"), ("u_bl", "9"), ("tp_i2s_bclk", "1")]),
    ("I2S LRCK Pi side", [("j_pi", "35"), ("r_i2s_lrck", "1")]),
    ("I2S LRCK module side (+ test pad LRC)", [("r_i2s_lrck", "2"), ("u_bl", "8"), ("tp_i2s_lrck", "1")]),
    ("I2S DIN (BL SDOUT) Pi side", [("j_pi", "38"), ("r_i2s_din", "1")]),
    ("I2S DIN module side (+ test pad SDO)", [("r_i2s_din", "2"), ("u_bl", "7"), ("tp_i2s_sdout", "1")]),
    ("I2S DOUT (BL SDIN) Pi side", [("j_pi", "40"), ("r_i2s_dout", "1")]),
    ("I2S DOUT module side (+ test pad SDI)", [("r_i2s_dout", "2"), ("u_bl", "5"), ("tp_i2s_sdin", "1")]),
    ("LED data 3V3 -> buffer A", [("j_pi", "19"), ("u_led", "2")]),
    ("LED chain start", [("u_led", "4"), ("r_led", "1")]),
    # XL-2020RGBC-SK6812B pads: 1 DO, 2 NC, 3 GND, 4 DI2, 5 DI1, 6 VDD. NC is tied to DI1; LED0's DI2 also takes the chain input.
    ("LED0 DI1/DI2/NC", [("r_led", "2"), ("led0", "5"), ("led0", "4"), ("led0", "2")]),
    *[(f"LED{n} DO -> LED{n + 1} DI1 (+NC)", [(f"led{n}", "1"), (f"led{n + 1}", "5"), (f"led{n + 1}", "2")]) for n in range(7)],
    *[(f"LED{n} DI1 -> LED{n + 1} DI2 (backup data)", [(f"led{n}", "5"), (f"led{n + 1}", "4")]) for n in range(7)],
    ("5 V rail (header 2+4, buck OR, LED VDD)", [("j_pi", "2"), ("j_pi", "4"), ("q_or", "5"), ("u_orr", "8"), ("u_3v3", "3"), ("led0", "6"), ("led7", "6"), ("u_led", "5")]),
    ("Pi 3V3 rail -> 3V3_H buck EN (STANDBY gating)", [("j_pi", "1"), ("j_pi", "17"), ("u_3v3", "4"), ("u_eep", "8")]),
    # rev B (BQ24133 + selector): SYS is fed by RAC (R44) from the adapter or by the BATFET Q4 from the pack
    ("SYS: RAC, charger PVCC, BATFET -> LM73606 PVIN", [("r_ac", "1"), ("u_chg", "2"), ("u_chg", "3"), ("q_bat", "1"), ("q_bat", "2"),
                                                         ("q_bat", "3"), ("u_buck", "20"), ("u_buck", "21"), ("u_buck", "22")]),
    ("Adapter after the selector FET -> RAC", [("q_ac", "7"), ("q_ac", "8"), ("r_ac", "4")]),
    ("Selector FET common source", [("q_ac", "1"), ("q_ac", "3"), ("r_cmsrc", "2"), ("r_acgs", "2"), ("c_acgs", "2")]),
    ("Selector FET gates", [("q_ac", "2"), ("q_ac", "4"), ("r_acdrv", "2"), ("r_acgs", "1"), ("c_acgs", "1"), ("c_acgd", "1")]),
    ("BATFET gate", [("q_bat", "4"), ("r_batdrv", "2")]),
    # R14, R44 and R45 are split-pad Kelvin footprints (Device:R_Shunt): 1/4 power, 2/3 sense. Sense nets reach only their IC.
    ("Battery current path (charger side)", [("r_sr", "1"), ("q_bat", "5"), ("q_bat", "8"), ("c_bat1", "1"), ("r_shunt", "4")]),
    ("RAC Kelvin sense + -> charger ACP", [("r_ac", "3"), ("u_chg", "6")]),
    ("RAC Kelvin sense - -> charger ACN", [("r_ac", "2"), ("u_chg", "5")]),
    ("RSR Kelvin sense + -> charger SRP", [("r_sr", "3"), ("u_chg", "16")]),
    ("RSR Kelvin sense - -> charger SRN", [("r_sr", "2"), ("u_chg", "15")]),
    ("Pack + (connector side of the shunt)", [("r_shunt", "1"), ("j_bat", "1")]),     # rev B: no BQ25798 BATP sense R
    ("Shunt Kelvin sense, charger side -> INA226 IN+", [("r_shunt", "3"), ("u_ina", "10")]),
    ("Shunt Kelvin sense, pack side -> INA226 IN- and VBUS", [("r_shunt", "2"), ("u_ina", "9"), ("u_ina", "8")]),
    ("eFuse out -> selector FET, AVCC and OVPSET feeds (+ TVS D11)", [("u_efuse", "18"), ("u_efuse", "19"), ("u_efuse", "20"), ("q_ac", "5"),
                                                                    ("q_ac", "6"), ("r_avcc", "1"), ("r_ovp1", "1"), ("d_tvs2", "1")]),
    ("12 V after reverse-polarity FET -> eFuse in", [("q_rev", "5"), ("u_rev", "8"), ("u_efuse", "1"), ("u_efuse", "2"), ("u_efuse", "3"), ("u_efuse", "6")]),
    ("Charger inductor (SW)", [("u_chg", "1"), ("u_chg", "24"), ("l_chg", "1"), ("c_bst", "2")]),
    ("Charger inductor -> RSR", [("l_chg", "2"), ("r_sr", "4")]),
    ("Buck inductor (SW)", [("u_buck", "1"), ("u_buck", "2"), ("u_buck", "3"), ("u_buck", "4"), ("u_buck", "5"), ("l_buck", "1")]),
    ("Buck BIAS from its output", [("u_buck", "8"), ("l_buck", "2"), ("r_fbt", "1")]),
    ("Buck VCC (pins 7, 17) and SYNC/MODE high (forced PWM)", [("u_buck", "7"), ("u_buck", "17"), ("c_vcc5", "1")]),
    ("Buck RT (2.2 MHz)", [("u_buck", "9"), ("r_rt", "1")]),
    ("LoRa antenna path", [("u_me", "36"), ("r_lora_s", "1")]),
    ("LoRa SMA", [("r_lora_s", "2"), ("j_lora", "1")]),
    ("AS3935 antenna", [("u_as", "3"), ("l_ant", "1"), ("c_ant", "1"), ("r_ant", "1")]),
    ("GND (spot checks)", [("j_pi", "6"), ("j_pi", "39"), ("u_chg", "22"), ("u_chg", "25"), ("u_buck", "31"), ("u_bl", "1"), ("u_bl", "97"), ("u_me", "1"),
                           ("u_as", "17"), ("u_gnss", "1"), ("j_lora", "2"), ("h1", "1"),
                           ("tp_me_gnd", "1"), ("tp_bl_gnd1", "1"), ("tp_bl_gnd2", "1"), ("tp_bl_gnd3", "1"), ("tp_gnss_gnd", "1"),
                           ("tp_led_gnd", "1")]),
    # ---- bench test pads (2026-09-30): each spare pin shares a net with its pad and nothing else (pad numbers from the land data)
    ("Pi GPIO9 -> pad IO9", [("j_pi", "21"), ("tp_pi_gpio9", "1")]),
    ("Pi GPIO11 -> pad IO11", [("j_pi", "23"), ("tp_pi_gpio11", "1")]),
    ("Pi GPIO8 -> pad IO8", [("j_pi", "24"), ("tp_pi_gpio8", "1")]),
    ("Pi GPIO7 -> pad IO7", [("j_pi", "26"), ("tp_pi_gpio7", "1")]),
    ("ME P0.03 (pad 33) -> 0.3", [("u_me", "33"), ("tp_me_p0_03", "1")]),
    ("ME P0.02 (pad 32) -> 0.2", [("u_me", "32"), ("tp_me_p0_02", "1")]),
    ("ME P1.12 (pad 30) -> 1.12", [("u_me", "30"), ("tp_me_p1_12", "1")]),
    ("ME P1.11 (pad 28) -> 1.11", [("u_me", "28"), ("tp_me_p1_11", "1")]),
    ("ME P1.13 (pad 27) -> 1.13", [("u_me", "27"), ("tp_me_p1_13", "1")]),
    ("ME P1.14 (pad 26) -> 1.14", [("u_me", "26"), ("tp_me_p1_14", "1")]),
    ("ME P1.15 (pad 25) -> 1.15", [("u_me", "25"), ("tp_me_p1_15", "1")]),
    ("ME P1.04 (pad 21) -> 1.4", [("u_me", "21"), ("tp_me_p1_04", "1")]),
    ("ME P1.05 (pad 20) -> 1.5", [("u_me", "20"), ("tp_me_p1_05", "1")]),
    ("BL P1.02 (pad 37) -> B1.2", [("u_bl", "37"), ("tp_bl_p1_02", "1")]),
    ("BL P1.03 (pad 38) -> B1.3", [("u_bl", "38"), ("tp_bl_p1_03", "1")]),
    ("BL P0.08 (pad 27) -> B8", [("u_bl", "27"), ("tp_bl_p0_08", "1")]),
    ("BL P0.09 (pad 25) -> B9", [("u_bl", "25"), ("tp_bl_p0_09", "1")]),
    ("BL P0.10 (pad 22) -> B10", [("u_bl", "22"), ("tp_bl_p0_10", "1")]),
    ("BL P0.11 (pad 23) -> B11", [("u_bl", "23"), ("tp_bl_p0_11", "1")]),
    ("BL P0.12 (pad 20) -> B12", [("u_bl", "20"), ("tp_bl_p0_12", "1")]),
    ("BL P0.16 (pad 17) -> B16", [("u_bl", "17"), ("tp_bl_p0_16", "1")]),
    ("BL P0.26 (pad 2) -> B26", [("u_bl", "2"), ("tp_bl_p0_26", "1")]),
    ("BL P0.28 (pad 53) -> B28", [("u_bl", "53"), ("tp_bl_p0_28", "1")]),
    ("BL P1.10 (pad 57) -> B1.10", [("u_bl", "57"), ("tp_bl_p1_10", "1")]),
    ("BL P1.15 (pad 45) -> B1.15", [("u_bl", "45"), ("tp_bl_p1_15", "1")]),
    ("GNSS EXTINT (pad 19) -> EXT", [("u_gnss", "19"), ("tp_gnss_ext", "1")]),
    ("LED7 DO (pad 1) -> DO", [("led7", "1"), ("tp_led_do", "1")]),
    ("+3V3_H bench pads", [("u_gnss", "17"), ("tp_bl_3v3a", "1"), ("tp_bl_3v3b", "1")]),
    ("+5V bench pad", [("j_pi", "2"), ("tp_led_5v", "1")]),
]

# nets that must NOT be shorted together (each entry is a pair of roles/pads on different nets)
MUST_DIFFER = [
    (("j_pi", "2"), ("j_pi", "6")),           # 5 V vs GND
    (("j_pi", "1"), ("j_pi", "2")),           # 3V3 vs 5 V
    (("u_chg", "2"), ("j_pi", "2")),          # SYS vs 5 V
    (("u_efuse", "1"), ("u_chg", "2")),       # 12 V vs SYS
    (("q_ac", "5"), ("q_ac", "7")),           # adapter vs RAC side of the selector (the RBFET blocks back-feed)
    (("q_bat", "1"), ("q_bat", "5")),         # SYS vs pack (BATFET)
    (("u_chg", "1"), ("r_sr", "1")),          # charger SW vs BAT
    (("u_chg", "6"), ("r_ac", "4")),          # RAC Kelvin sense pads are their own nets, not the power nets
    (("u_chg", "5"), ("r_ac", "1")),
    (("u_chg", "16"), ("r_sr", "4")),         # RSR Kelvin sense pads likewise
    (("u_chg", "15"), ("r_sr", "1")),
    (("j_bat", "1"), ("j_pi", "2")),          # pack vs 5 V
    (("u_as", "3"), ("u_as", "17")),          # antenna vs GND
    (("u_ina", "10"), ("r_sr", "1")),         # Kelvin sense + is its own net, not the BAT power net
    (("u_ina", "9"), ("j_bat", "1")),         # Kelvin sense - is its own net, not the pack power net
    (("led0", "6"), ("led0", "1")),           # LED VDD vs DO (the old 4-pad footprint shorted these)
    (("tp_bl_3v3a", "1"), ("tp_bl_gnd1", "1")),   # bench pads: rail vs GND
    (("tp_led_5v", "1"), ("tp_led_gnd", "1")),
    (("tp_led_do", "1"), ("tp_led_5v", "1")),
    (("tp_pi_gpio8", "1"), ("tp_pi_gpio7", "1")),  # the two pads that share the gap north of J4
    (("tp_pi_gpio9", "1"), ("tp_pi_gpio11", "1")), # and the two south of it
]
