"""cs_probe rev A bring-up: the test list (source; edit this, then run gen_bringup.py).

Parts are named by their design role (boards/sense_probe/scripts/design.py, for example "u_chg"), never by reference:
gen_bringup.py reads each footprint's Role from the board (boards/sense_probe/cs_probe.kicad_pcb), so a renumbered board
cannot point a test at the wrong part. The firmware names parts in its messages the same way (REF_U_CHG in the code,
written out as "U2" by the generator into gen_refs.h).

Every test names the parts it talks to or measures (`roles`, "direct"). gen_bringup.py reads the board's netlist
(boards/sense_probe/cs_probe.net) and gives every other part the tests of the parts it shares a signal net with
("indirect"): a part with a wrong value or a short usually shows there, a missing one may not. Parts that sit only on
supply rails take the tests of their rail (RAIL_TESTS). A part no test reaches must be listed in NOT_TESTED with a
reason, or the generator stops.

Test ids are short and stable: the firmware prints `RESULT <id> PASS|FAIL|SKIP|CHECK <detail>`.
mcu: 's3' runs on the ESP32-S3, 'rp' on the RP2350 (the S3 sends TEST <id> over the link and prints its answer),
'both' runs on the S3 and uses the RP2350 through link commands.
flags: 'ask' the test needs the person (look, listen, press, plug; OK = yes, BACK = no, or y / n / s on the console);
'optional' an extra bench step that can be skipped without leaving the board unproven.
"""

TESTS = [
    # id, mcu, title, direct roles, flags
    ("s3_chip", "s3", "ESP32-S3 module: chip, 16 MB flash, 8 MB PSRAM; it runs, so the 3V3 buck-boost is up",
     ["u_s3", "u_3v3", "l_3v3"], ""),
    ("s3_pins_idle", "s3", "S3 pins: idle level of every pulled net matches the netlist", [], ""),
    ("s3_pins_short", "s3", "S3 pins: no two safe nets shorted (drive one, watch the rest)", [], ""),
    ("i2c_bus", "s3", "I2C through the switch at 0x75: lines idle high; with no channel only the switch answers, on "
     "channel 0 exactly the board's eleven parts, on channel 1 (the sockets, port off) only the switch",
     ["u_i2c_mux", "r_s3_sda_pu", "r_s3_scl_pu", "r_i2c_sda", "r_i2c_scl", "r_qwa_sda_pu", "r_qwa_scl_pu"], ""),
    ("charger_id", "s3", "BQ25619 charger answers at 0x6A with its part number (the run writes no charger register)", ["u_chg"], ""),
    ("charger_status", "s3", "BQ25619 status: USB input good at 500 mA (PSEL high), no faults, NTC normal",
     ["u_chg", "th_bat", "l_chg", "r_psel", "r_ts1", "r_ts2", "u_own_ovp", "q_own_ovp", "r_batsns"], ""),
    ("gauge", "s3", "MAX17048 gauge: version, cell voltage in range and close to VSYS", ["u_gauge"], ""),
    ("bat_ina", "s3", "INA226 0x45 (battery): IDs, VSYS in range, battery current plausible",
     ["u_bat_ina", "r_bat_shunt", "r_bat_snsp", "r_bat_snsn", "q_bat_rev", "f_bat", "j_bat"], ""),
    ("dac_codes", "s3", "MCP4728 0x60 power-up codes in its EEPROM: A 0, B 0, C 3283 (1.2 V target supply), D 240 (the "
     "INA240's reference), internal reference, gain 1; stored once if the DAC is blank (asks first)", ["u_bn_dac"],
     "ask"),
    ("expander", "s3", "TCA6408A 0x20: power-up state; controls read back (bench switch requests low only)", ["u_exp"], ""),
    ("expander2", "s3", "TCA6408A 0x21: power-up state; Lepton CS, the 3V3 mode line, the discharge gate and the spares "
     "read back; converter EN low; PGOOD in; the watchdog kick toggles", ["u_exp2", "r_bb_ps_pu", "r_bn_dis_pd"], ""),
    ("watchdog", "s3", "Watchdog U60: kicks stopped with the target supply on at 3.3 V: the expanders and the I2C switch "
     "reset 1.12 to 2.24 s later for 140 to 280 ms, VIO goes off, and kicking again brings the bus back",
     ["u_wd", "r_wd_kick_pd", "r_exp_rst_pu", "u_i2c_mux", "u_exp", "u_exp2"], ""),
    ("ina_pt", "s3", "INA226 0x41 (pass-through): IDs, bus voltage", ["u_pt_ina"], ""),
    ("ina_vt", "s3", "INA226 0x40 (target supply): IDs, bus voltage", ["u_vt_ina"], ""),
    ("pd_phy", "s3", "FUSB302B 0x22: device ID", ["u_pd"], ""),
    ("bench_parts", "s3", "Bench supply at rest: INA226 0x44 and INA236 0x43 IDs, the DAC's outputs at their "
     "power-up codes (A 0, B 0, D 240), the socket at 0 V", ["u_bn_ina", "u_bn_ua", "u_bn_dac", "r_bn_snsp", "r_bn_snsn"],
     ""),
    ("lcd", "s3", "Screen: colour bars and backlight (look)", ["j_lcd", "q_lcd_bl", "r_lcd_leda"], "ask"),
    ("buttons", "s3", "Buttons UP, OK, DOWN, BACK (press each)", ["sw_up", "sw_ok", "sw_down", "sw_back", "d_qon"],
     "ask"),
    ("led_rgb", "s3", "Status LED red, green, blue (look)", ["d_led", "r_led_di"], "ask"),
    ("lora", "s3", "LoRa1262: reset, BUSY, status and default sync word over SPI", ["u_lora"], ""),
    ("cc1101", "s3", "CC1101: crystal starts, part number and version over SPI", ["u_cc", "y_cc"], ""),
    ("s3_wifi", "s3", "S3 radio: Wi-Fi scan sees at least one network", ["u_s3"], ""),
    ("rp_swd", "s3", "RP2350 debug port: the S3 reads its DPIDR over SWD", ["u_rp", "r_swclk_pd"], ""),
    ("rp_link", "s3", "RP2350 answers over the link (its firmware runs from the flash on the 12 MHz crystal)",
     ["u_rp", "u_rp_flash", "y_rp", "u_1v1"], ""),
    ("rp_run", "s3", "RP2350 RUN: the S3 holds it in reset and lets it go", ["u_rp", "r_rp_run"], ""),
    ("rp_link_pins", "s3", "Link wires SCK, MISO, IRQ: each way, no swaps or shorts", ["u_rp"], ""),
    ("rp_link_spi", "both", "Link as SPI (mode 3, 1 MHz): 256 bytes each way under one chip-select, none dropped or "
     "shifted (review finding 18)", ["u_rp", "u_s3"], ""),
    ("rp_chip", "rp", "RP2350: chip revision (A2 has erratum E9, finding 12), clocks, die temperature, flash JEDEC ID",
     ["u_rp", "u_rp_flash", "y_rp"], ""),
    ("rp_pins_idle", "rp", "RP2350 pins: idle level of every pulled net matches the netlist", [], ""),
    ("rp_pins_short", "rp", "RP2350 pins: no two safe nets shorted", [], ""),
    ("meter_adc", "rp", "ADS1220: registers, AVDD 3.0 V, VBIAS = AVDD/2, offset, temperature",
     ["u_madc", "u_avdd", "u_mtr_oa", "fb_avdd", "r_vb_t", "r_vb_b", "r_vbias_iso"], ""),
    ("meter_zero", "rp", "Meter with open leads: volts and current read zero",
     ["u_madc", "j_vohm", "j_ma", "j_com", "f_ma", "r_shunt", "d_shunt_p", "d_shunt_n", "r_div_t1", "r_div_t2",
      "r_div_b", "d_tap_clamp", "d_mtr_tvs"], ""),
    ("scope_adc", "rp", "ADS7042: buffered tap reads VBIAS (mid scale), low noise", ["u_sadc", "u_mtr_oa", "r_sadc_in"],
     ""),
    ("ohms", "rp", "Ohms relays, open leads: the source relay lifts the socket by the expected amount, the sense "
     "relay alone lifts it through its 100 kOhm hold resistor, each off returns",
     ["u_ohm_sw", "d_ohm_src", "r_ref1", "r_ref2", "r_ohm_led", "r_ohm_sns", "r_ohm_en_pd", "u_ohm_sns_sw",
      "r_ohm_sns_led", "r_ohm_sns_en_pd", "r_ohm_sns_hold"], ""),
    ("out_fault", "rp", "Output fault line idles high (pass-through and bench switches, CC protector)",
     ["u_pt_ef", "u_pd_prot", "u_bn_ef", "u_bn_bat", "q_pt_flt", "q_bn_flt", "q_bn_bat_flt", "r_out_fault"], ""),
    ("pen_idle", "rp", "Pen socket empty: button line high through its pull-up, aux input near 0 V",
     ["r_pen_btn", "r_pen_btn_pu", "r_pen_aux", "r_pen_aux_pd", "d_pen_btn_j", "d_pen_aux_j"], ""),
    ("rf_detector", "both", "AD8319 RF detector: off reads 0 V, on reads the no-signal level", ["u_rfdet", "u_rf_sw"],
     ""),
    ("vio_supply", "both", "Target supply from DAC channel C (read back, power-down bits 00): 1.8, 3.3 and 5.0 V by "
     "INA226 and ADC, then off", ["u_vt", "l_vt", "u_vt_ina", "u_vio_clamp", "r_vt_shunt", "r_vt_fbt", "r_vt_fbb",
                                  "r_vt_inj", "r_vt_dac", "c_vt_dac", "r_vt_set_pu", "r_vt_en", "r_vt_en_pd",
                                  "r_vio_mon_t", "r_vio_mon_b", "u_bn_dac"], ""),
    ("probe_pullups", "both", "Probe pins at 3.3 V: pull-ups off read low, on read high (IO0-7); LA8-15 read low",
     ["u_pu", "u_io0", "u_io1", "u_io2", "u_io3", "u_io4", "u_io5", "u_io6", "u_io7", "u_la", "j_probe"], ""),
    ("buzzer", "both", "Buzzer beeps (listen)", ["bz", "q_bz", "d_bz", "r_bz", "r_bz_g"], "ask"),
    ("vio_step", "both", "Target supply floor and steadiness: the lowest setting trimmed to 1.20-1.22 V on U44 (its code "
     "stored), then 1.2 and 1.8 V untrimmed while Wi-Fi listens and the buzzer sounds: within 1 %, 3V3 steady in "
     "forced PWM (review finding 4; corrections C3, C4)",
     ["u_vt", "u_vt_ina", "r_vt_inj", "r_vt_dac", "c_vt_dac", "u_3v3", "u_bn_dac", "r_bb_ps_pu"], ""),
    ("qwiic", "s3", "Qwiic port on: 3.3 V switch and I2C repeater up, the main bus still answers exactly as before",
     ["u_qw_sw", "u_qw_i2c", "u_qw_esd", "u_lep_esd1", "r_qw_sda_pu", "r_qw_scl_pu"], ""),
    ("lepton_path", "both", "Lepton port: its CS (expander 0x21) puts the data buffer on the scope ADC's data line",
     ["u_lep_buf", "r_lep_miso", "r_lep_miso_pd", "r_lep_cs_pu"], ""),
    ("bench_first", "both", "Bench supply first power-up (5 V limited on USB-C IN, scope, then a 10 ohm load): on at "
     "0 V, set-point line from 1 and 12 V, 5 and 20 V, the 20 to 5 V step, 1.0 / 3.3 / 5.0 V loaded, current limit and "
     "its floor (findings 8, 9), off",
     ["u_bn_ef", "q_bn_dio", "q_bn_hs", "q_bn_flt", "r_bn_ef_sns", "u_bn", "q_bn_qh1", "q_bn_ql1", "q_bn_qh2",
      "q_bn_ql2", "l_bn", "r_bn_cs_sns", "d_bn_boot1", "d_bn_boot2", "r_bn_hg1", "r_bn_fb_t", "r_bn_fb_b", "r_bn_inj",
      "r_bn_conv_en", "r_bn_conv_en_pd", "r_bn_pg", "u_bn_isns", "u_bn_oa", "d_bn_or", "r_bn_cv_t", "r_bn_cv_b",
      "r_bn_cv_bias", "r_bn_cv_set", "r_bn_cc_s", "r_bn_cc_set", "r_bn_shunt", "u_bn_ina", "u_bn_dac", "q_bn_byp",
      "u_bn_pv", "q_bn_pv", "r_bn_pv", "r_bn_rng_pu", "j_bench", "q_pti_ovp", "u_pti_ovp", "r_pt_mon_t", "r_pt_mon_b",
      "c_bn_rng"], "ask"),
    ("bench_dis", "both", "Bench discharge (0x21 P5: Q21 through TH2 / TH3) empties the socket from 12 V within 200 ms "
     "with no load; with the optional 470 uF, three pulses from 20 V timed cold and warm (correction C7)",
     ["q_bn_dis", "th_bn_dis1", "th_bn_dis2", "r_bn_dis_pd"], "ask"),
    ("bench_bat", "both", "Bench supply from the battery feed: 3.3 V into the same 10 ohm load",
     ["u_bn_bat", "q_bn_bat_dio", "q_bn_bat_hs", "r_bn_bat_ef_sns", "u_bn"], ""),
    ("bench_ua", "both", "uA range: a 10 kohm load reads 0.33 mA on the INA236; a low limit closes the bypass and latches",
     ["u_bn_ua", "r_bn_rng", "d_bn_rng", "q_bn_byp", "u_bn_pv", "q_bn_pv", "r_bn_rng_pu"], "ask"),
    ("probe_loop", "both", "Probe loopback (jumpers IOn to LA(n+8)): every channel both levels",
     ["j_probe", "u_io0", "u_io1", "u_io2", "u_io3", "u_io4", "u_io5", "u_io6", "u_io7", "u_la"], "ask optional"),
    ("passthrough", "both", "USB pass-through with a source on USB-C IN: PT_VIN follows USB-C IN 8 to 46 ms after the "
     "plug-in (the cut-off's turn-on), the FUSB302B sees which CC line carries it, the switch goes on and off, it is "
     "refused unless USB-C IN reads under 5.5 V (findings 7, 17), and with a load on OUT the INA226 alert opens it",
     ["j_pt_in", "j_pt_out", "u_pt_ef", "u_pt_ina", "q_pt_dio", "q_pt_hs", "d_pt_neg", "u_pd", "u_pd_prot",
      "q_pt_flt", "q_pti_ovp", "u_pti_ovp", "r_pti_ovp_vs", "r_pti_ovp_gs", "r_pti_en", "r_pd_vbus", "d_pd_vbus",
      "r_ptin_bleed"], "ask optional"),
    ("j3_cutoff", "both", "USB-C IN over-voltage: a lab supply raised from 20 V towards 24 V with the bench input switch "
     "on and the converter off; the switch's own cut-off (22.4 V, 21.4 to 24.0 V) and the cut-off at J3 (23.06 V, 22.59 "
     "to 23.53 V) open, PT_VIN is empty within 150 ms, 'source too high' above 23 V; both recorded (findings 2, 17; "
     "correction C2)", ["u_pti_ovp", "q_pti_ovp", "d_pti_ref1", "d_pti_ref2", "r_pti_ov_t", "r_pti_ov_b",
                        "r_pt_mon_t", "r_pt_mon_b", "u_bn_ef", "r_bn_ov_t", "r_bn_ov_b", "q_bn_flt", "r_ptin_bleed"],
     "ask optional"),
    ("charging", "s3", "Charging from the own USB-C: charge state and red LED (look)",
     ["j_usb", "u_chg", "d_chg", "r_chg_led", "j_bat"], "ask optional"),
    ("pen", "both", "Probe pen in its socket: button, LED blinks, aux input",
     ["j_pen", "d_pen_btn_j", "d_pen_led_j", "d_pen_aux_j", "r_pen_led"], "ask optional"),
    ("qwiic_dev", "s3", "Qwiic accessory (MLX90640 or any other) answers behind the repeater", ["j_qw"],
     "ask optional"),
    ("lepton", "both", "FLIR Lepton on its port: CCI booted at 0x2A, VoSPI packets with good CRCs",
     ["j_lep", "u_lep_cs", "u_lep_buf", "u_lep_esd2", "u_lep_esd3", "r_lep_sck", "r_lep_sck_pu", "r_lep_cs"],
     "ask optional"),
    ("meter_short", "rp", "Meter with V/ohm shorted to COM: volts zero, scope ADC noise, the short read four-wire (both "
     "relays) and through the source relay alone: the difference is the source relay, 17 to 35 ohm; stored as this "
     "board's zero (review findings 11 and 13)",
     ["u_ohm_sw", "u_ohm_sns_sw", "r_ref1", "r_ref2", "u_madc", "u_sadc", "r_div_b", "r_ohm_sns_hold"], "ask optional"),
    ("reset_off", "s3", "Reset with outputs on (VIO 3.3 V, bench 5 V): the RESET button turns them off in hardware (D48 "
     "resets the expanders), a software restart in the boot code or by the watchdog first (finding 6, correction C6; "
     "key w after a run)", ["u_exp", "u_exp2", "u_bn_dac", "d_exp_rst", "sw_s3_rst"], "ask optional"),
]

# Parts that only touch supply rails (decoupling, bulk, bleed, clamps) take the tests of their rail. A rail is proven
# when a part fed from it works and, where the board can measure it, when it reads in range.
RAIL_TESTS = {
    "3V3": ["s3_chip", "i2c_bus", "rp_link"],
    "3V3_S3": ["s3_chip"],
    "1V1": ["rp_link", "rp_chip"],
    "AVDD": ["meter_adc"],
    "AVDD_IN": ["meter_adc"],
    "VSYS": ["bat_ina", "charger_status"],
    "VSYS_BB": ["s3_chip"],
    "VSYS_VT": ["vio_supply"],
    "VBAT": ["gauge", "bat_ina"],
    "VBAT_P": ["bat_ina"],
    "BAT_CONN": ["bat_ina", "gauge"],
    "BAT_F": ["bat_ina", "gauge"],
    "VBUS_OWN": ["charger_status"],
    "VBUS_OWN_IN": ["charger_status"],
    "PMID": ["charger_status"],
    "REGN": ["charger_status"],
    "VIO": ["vio_supply", "probe_pullups"],
    "VT_BB": ["vio_supply"],
    "CC_VDD": ["cc1101"],
    "RFDET_VCC": ["rf_detector"],
    "RP_ADC_AVDD": ["rf_detector", "vio_supply"],
    "RP_VREG_AVDD": ["rp_link"],
    "PT_VIN": ["passthrough", "bench_first"],
    "PTI_VBUS": ["passthrough", "bench_first", "j3_cutoff"],
    "PT_VEF": ["passthrough"],
    "PT_VOUT": ["passthrough"],
    "PU_RAIL": ["probe_pullups"],
    "QW_3V3": ["qwiic", "lepton_path"],
    "BENCH_VIN": ["bench_first", "bench_bat"],
    "BN_VOUT": ["bench_first"],
    "BN_OUT1": ["bench_first"],
    "BENCH_OUT": ["bench_first", "bench_ua"],
    "BN_VCC": ["bench_first"],
}

# Nets never treated as signal links between parts when spreading coverage (they join everything).
GROUND = {"GND"}

# Parts no firmware test reaches, by role, with the reason. The report lists them to be looked at by eye or on the bench.
NOT_TESTED = {
    "h1": "mounting hole (mechanical)",
    "h2": "mounting hole (mechanical)",
    "h3": "mounting hole (mechanical)",
    "h4": "mounting hole (mechanical)",
    "tp_gnd": "GND test pad (meter probe ground)",
}

# Pin nets the short test never drives (console, USB, reset, links tested elsewhere, outputs that switch power,
# analog inputs).
NO_DRIVE = {
    "s3": {"S3_USB_DN", "S3_USB_DP", "S3_TXD0", "S3_RXD0", "RP_RUN", "RP_SWDIO", "RP_SWCLK", "LINK_SCK", "LINK_MOSI",
           "LINK_MISO", "LINK_CS_N", "LINK_IRQ", "S3_SDA", "S3_SCL", "PWR_INT", "LED_DATA"},
    "rp": {"LINK_SCK", "LINK_MOSI", "LINK_MISO", "LINK_CS_N", "LINK_IRQ", "PT_EN", "PD_TAP_EN", "OHM_EN", "OHM_SNS_EN",
           "BUZZER", "RFDET_OUT", "VIO_MON", "PT_VBUS_MON", "OUT_FAULT_N", "PEN_AUX"},
}

# Pin nets whose idle level is not checked (driven by another part, or analog).
NO_IDLE = {
    "s3": {"S3_USB_DN", "S3_USB_DP", "S3_TXD0", "S3_RXD0", "LINK_SCK", "LINK_MOSI", "LINK_MISO", "LINK_CS_N"},
    "rp": {"RFDET_OUT", "VIO_MON", "PT_VBUS_MON", "LINK_SCK", "LINK_MOSI", "LINK_MISO", "LINK_CS_N", "LINK_IRQ",
           "PEN_AUX"},
}

# Expected I2C addresses: address -> (role, value prefix). The board's parts sit on channel 0 of the I2C switch U59
# (I2C_SDA / I2C_SCL); the switch itself sits on the S3's own lines (S3_SDA / S3_SCL) and answers on every channel. The
# generator checks each part's lines, that its value starts with the prefix, and, for the TCA6408A, TCA9546A, INA226
# and INA236, that its address pins give this address. The firmware uses ADDR_<ROLE> from gen_tests.h, so the address
# is written in this one place.
I2C = {
    0x20: ("u_exp", "TCA6408APWR"),   # ADDR low (high would be 0x21)
    0x21: ("u_exp2", "TCA6408APWR"),
    0x22: ("u_pd", "FUSB302BMPX"),   # FUSB302B: 0x22 (the 01 / 10 / 11 grades are 0x23-0x25)
    0x36: ("u_gauge", "MAX17048"),
    0x40: ("u_vt_ina", "INA226"),
    0x41: ("u_pt_ina", "INA226"),
    0x43: ("u_bn_ua", "INA236A"),    # INA236A: 0x40-0x43 by A0 (INA236B would be 0x44-0x47)
    0x44: ("u_bn_ina", "INA226"),
    0x45: ("u_bat_ina", "INA226"),
    0x60: ("u_bn_dac", "MCP4728"),   # address bits 000 from the factory, kept in its EEPROM (LDAC on GND)
    0x6A: ("u_chg", "BQ25619"),
    0x75: ("u_i2c_mux", "TCA9546APWR"),   # 0x70 + A2 A1 A0 = 1 0 1
}

# The switch's channels: channel -> the nets its SDx / SCx pins must be on (checked against the netlist).
I2C_CHANNELS = {0: ("I2C_SDA", "I2C_SCL"), 1: ("QWA_SDA", "QWA_SCL")}
