"""Raspberry Pi UPS and Communications (mother_hat) rev B - single source of truth for parts and connections.

6-layer Raspberry Pi 5 HAT+, Standard class (ID EEPROM 0x50) that also powers the Pi (spec ch.4/6 Power HAT+ supply rules):
12 V boat input -> eFuse -> BQ24133 2S charger + adapter/battery selector -> SYS -> LM73606 5.1 V buck ->
Pi 5 header, + BL5340PA (LE Audio/BLE), ME25LS03 (LoRa AU915), SAM-M10Q GNSS, AS3935 lightning, INA226, 8x SK6812.
See README_revA.md for every assumption and REV_B.md for what rev B changes.  ROLE maps a readable role name to the
reference designator (used by gen_pcb).
"""
from symdefs import named
import test_pads            # bench test pads (spare pins -> 1.0 mm pads): nets, pads and geometry live in test_pads.PADS

R0402, R0603, R1206, R2512 = ("Resistor_SMD:R_0402_1005Metric", "Resistor_SMD:R_0603_1608Metric",
                              "Resistor_SMD:R_1206_3216Metric", "Resistor_SMD:R_2512_6332Metric")
C0402, C0603, C0805, C1206 = ("Capacitor_SMD:C_0402_1005Metric", "Capacitor_SMD:C_0603_1608Metric",
                              "Capacitor_SMD:C_0805_2012Metric", "Capacitor_SMD:C_1206_3216Metric")
TP = "TestPoint:TestPoint_Pad_D1.0mm"

PARTS, ROLE = {}, {}
_cnt = {}


def _add(prefix, role, part, ref=None):
    """Next free designator for prefix, or an explicit ref (rev B: keeps rev A numbers where a part stays)."""
    if ref is None:
        _cnt[prefix] = _cnt.get(prefix, 0) + 1
        ref = f"{prefix}{_cnt[prefix]}"
    assert ref.startswith(prefix) and ref[len(prefix):].isdigit(), ref
    assert role not in ROLE, role
    assert ref not in PARTS, ref
    PARTS[ref] = part
    ROLE[role] = ref
    return ref


def R(role, val, a, b, xy, desc="", fp=R0402, ref=None):
    return _add("R", role, ("Device:R", val, fp, {"1": a, "2": b}, xy, desc), ref)


def C(role, val, a, b, xy, desc="", fp=C0402, ref=None):
    return _add("C", role, ("Device:C", val, fp, {"1": a, "2": b}, xy, desc), ref)


def TPT(role, name, net, xy, desc="", fp=TP, ref=None):
    return _add("TP", role, ("Connector:TestPoint", name, fp, {"1": net}, xy, desc), ref)


def IC(prefix, role, lib, value, fp, pins, xy, desc="", ref=None):
    return _add(prefix, role, (lib, value, fp, pins, xy, desc), ref)


def grid(x0, y0, dx, dy, cols):
    """Endless position generator: cols per row, row-major."""
    i = [0]

    def nxt():
        k = i[0]
        i[0] += 1
        return (x0 + (k % cols) * dx, y0 + (k // cols) * dy)
    return nxt


# ============================================================ 12 V input, reverse-polarity ideal diode, eFuse
IC("J", "j_vin", "Connector_Generic:Conn_01x02", "12V IN", "Connector_Molex:Molex_Micro-Fit_3.0_43045-0200_2x01_P3.00mm_Horizontal",
   {"1": "+12V_RAW", "2": "GND"}, (35, 55), "Boat 12 V input, Molex Micro-Fit 43045-0200. Pin 1 = +12 V, pin 2 = GND. Fuse in the loom too")
IC("F", "f1", "Device:Fuse", "5A 125V 0451005.MRL", "Fuse:Fuse_Littelfuse-NANO2-451_453", {"1": "+12V_RAW", "2": "+12V_F"}, (75, 55),
   "One-time input fuse, Littelfuse Nano2 5 A 125 V (300 A interrupting at 32 VDC). Clears hard faults upstream of the eFuse "
   "(shorted TVS/FET/input cap); the eFuse does the resettable 4.5 A limiting")
IC("U", "u_rev", "mother_hat:LM74700DDF", "LM74700MDDFREP", "Package_TO_SOT_SMD:SOT-23-8",
   named("LM74700DDF", {"ANODE": "+12V_F", "EN": "+12V_F", "VCAP": "REV_VCAP", "GND": "GND", "CATHODE": "VIN_D",
                        "GATE": "REV_GATE", "NC": None}),
   (115, 60), "Ideal-diode controller: reverse-polarity protection for the 12 V input")
IC("Q", "q_rev", "mother_hat:NFET_TDSON8", "BSC014N04LSI", "mother_hat:Infineon_PG-TDSON-8_FL",
   named("NFET_TDSON8", {"G": "REV_GATE", "D": "VIN_D", "S": "+12V_F"}), (150, 60), "Reverse-polarity FET (source = input side)")
C("c_rev_vcap", "0.22uF 25V X7R", "REV_VCAP", "+12V_F", (100, 88),
  "LM74700 charge-pump cap (VCAP to ANODE); datasheet minimum 0.1 uF effective at 12.4 V, so 0.22 uF", C0603)
C("c_in1", "10uF 50V", "+12V_F", "GND", (128, 88), "12 V input bulk", C1206)
IC("D", "d_tvs", "Device:D_Zener", "SMBJ18A", "Diode_SMD:D_SMB", {"1": "VIN_D", "2": "GND"}, (150, 88),
   "Unidirectional TVS after the reverse FET: clamps <= 29.2 V at 20.6 A (25 C) for the TPS16630 IN and LM74700 CATHODE (60 V). "
   "The charger relies on the eFuse OVP (19 V) plus D11 during the OVP delay. A sustained input above ~20 V makes D1 conduct "
   "and opens F1 (fail-safe)")
C("c_in2", "10uF 50V", "VIN_D", "GND", (170, 88), "eFuse input bulk", C1206)
C("c_in3", "100nF 50V", "VIN_D", "GND", (182, 88), "eFuse input HF")
IC("U", "u_efuse", "mother_hat:TPS16630", "TPS16630PWPT",
   "Package_SO:HTSSOP-20-1EP_4.4x6.5mm_P0.65mm_EP3.4x6.5mm_Mask2.96x2.96mm_ThermalVias",
   named("TPS16630", {"IN": "VIN_D", "P_IN": "VIN_D", "UVLO": "EF_UVLO", "OVP": "EF_OVP", "SHDN": None, "MODE": "GND",
                      "dVdT": "EF_DVDT", "ILIM": "EF_ILIM", "OUT": "VIN_EF", "FLT": "EF_FLT", "PGOOD": None, "IMON": None,
                      "NC": None, "GND": "GND", "PAD": "GND"}),
   (225, 70), "eFuse: UVLO ~9 V, OVP ~19 V, 4.5 A limit, auto-retry. SHDN floats (internal pull-up)")
R("r_uv1", "137k 1%", "VIN_D", "EF_UVLO", (190, 105), "UVLO/OVP divider top: UVLO rises at 9.0 V, OVP cuts at 19.0 V")
R("r_uv2", "11k 1%", "EF_UVLO", "EF_OVP", (200, 105), "UVLO/OVP divider middle")
R("r_uv3", "10k 1%", "EF_OVP", "GND", (210, 105), "UVLO/OVP divider bottom")
C("c_dvdt", "22nF 50V", "EF_DVDT", "GND", (220, 105), "dV/dt soft start, ~5 ms ramp at 12 V")
R("r_ilim", "4.02k 1%", "EF_ILIM", "GND", (230, 105), "Overload limit = 18/R = 4.5 A")
TPT("tp_flt", "EF_FLT", "EF_FLT", (250, 105), "eFuse fault (open drain)")
C("c_ef_out1", "10uF 50V", "VIN_EF", "GND", (240, 88), "eFuse output", C1206)

# ============================================================ BQ24133 charger / adapter-battery selector (rev B)
# Rev A's BQ25798 is a HotRod part (hidden joints, no home rework), so rev B uses the BQ24133 (the owner, 2026-10-26, decision
# card): standalone, set by resistors, no I2C. When OVPSET qualifies the adapter (VIN_EF 5.3-16.8 V), Q3's back-to-back N-FETs
# connect it through RAC (R44) to SYS; otherwise the pack feeds SYS through the P-FET Q4. The buck charges the pack from SYS
# through L1 and RSR (R45). Explicit designators: parts that stay keep their rev A numbers (L1, D2, R8-R10, R12, R13, C15, C17,
# C24, C25), the rest reuse rev A's charger numbers, the overflow starts after rev A's last numbers (Q3, Q4, R37-R45), and
# C26, C27 and TP2 stay unused. The counters are set back to rev A's values at the end, so the later sections keep theirs.
_c = grid(300, 190, 16, 16, 6)
IC("U", "u_chg", "mother_hat:BQ24133", "BQ24133RGYR", "Package_DFN_QFN:Texas_RGY_R-PVQFN-N24_EP2.05x3.1mm",
   named("BQ24133", {"AVCC": "CHG_AVCC", "PVCC": "SYS", "ACP": "ACP", "ACN": "ACN", "ACDRV": "CHG_ACDRV",
                     "CMSRC": "CHG_CMSRC", "OVPSET": "CHG_OVPSET", "ISET": "CHG_ISET", "ACSET": "CHG_ACSET", "CELL": None,
                     "TS": "TS", "TTC": "CHG_TTC", "STAT": "CHG_STAT", "SW": "SW1", "BTST": "CHG_BTST", "REGN": "REGN",
                     "SRP": "SRP", "SRN": "SRN", "BATDRV": "CHG_BATDRV", "VREF": "CHG_VREF", "PGND": "GND", "AGND": "GND"}),
   (330, 130), "2S charger, 4.2 V/cell (CELL floating = 2 cells, TI table 9-1), 1.6 MHz. Charges on its own from the resistor "
   "settings, before and without the Pi", ref="U3")
IC("Q", "q_ac", "mother_hat:NFET2_SO8", "AO4884", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
   named("NFET2_SO8", {"G1": "AC_G", "G2": "AC_G", "S1": "AC_S", "S2": "AC_S", "D1": "VIN_EF", "D2": "VIN_AC"}), _c(),
   "ACFET (half 1, drain = adapter) + RBFET (half 2, drain = RAC), common source (TI fig 10-3). 40 V, < 16 mOhm at 4.5 V gate",
   ref="Q3")
R("r_acdrv", "4.02k 1%", "CHG_ACDRV", "AC_G", _c(), "ACDRV to the FET gates (TI 4.02k): with R41 and R42, >= 500k ACDRV-CMSRC",
  ref="R40")
R("r_cmsrc", "4.02k 1%", "CHG_CMSRC", "AC_S", _c(), "CMSRC to the common source (TI 4.02k): sets the turn-on speed", ref="R41")
R("r_acgs", "499k 1%", "AC_G", "AC_S", _c(), "Gate-source pull-down, holds Q3 off unpowered (TI fig 10-3 RGS)", ref="R42")
C("c_acgd", "4.7nF 50V", "AC_G", "VIN_EF", _c(), "ACFET gate-drain cap (TI EVM 4.7 nF): slows Q3 turn-on, SYS inrush ~1 A "
  "(60 uA ACDRV pump / 4.7 nF ~ 13 V/ms into ~60 uF)", ref="C20")
C("c_acgs", "47nF 25V", "AC_G", "AC_S", _c(), "ACFET gate-source cap (TI EVM 47 nF): keeps Q3 off on a hot-plug dV/dt",
  ref="C21")
IC("R", "r_ac", "Device:R_Shunt", "10m 1% 1W WSL2512R0100FEA", "mother_hat:R_WSL2512_Kelvin_4pad_7m-500m",
   {"1": "SYS", "2": "ACN", "3": "ACP", "4": "VIN_AC"}, _c(),
   "RAC, adapter current sense 10 mOhm (input limit IDPM = VACSET / (20 x RAC)). Kelvin pads: ACP/ACN go only to U3. "
   "Pin 1 is the SYS end so the sense pads face U3 with SYS toward PVCC (the part is not polarised)", ref="R44")
C("c_acpn", "100nF 50V", "ACP", "ACN", _c(), "ACP-ACN differential filter (TI)", ref="C13")
C("c_acp", "100nF 50V", "ACP", "GND", _c(), "ACP common-mode filter (TI)", ref="C14")
R("r_avcc", "10R", "VIN_EF", "CHG_AVCC", _c(), "AVCC filter (TI: 10 ohm from the input)", R0603, ref="R5")
C("c_avcc", "1uF 50V", "CHG_AVCC", "GND", _c(), "AVCC bypass (TI 1 uF), next to pin 4", C0603, ref="C7")
R("r_ovp1", "1M 1%", "VIN_EF", "CHG_OVPSET", _c(), "OVPSET divider top: adapter valid from 5.3 V (0.5 V) to 16.8 V (1.6 V)",
  ref="R38")
R("r_ovp2", "105k 1%", "CHG_OVPSET", "GND", _c(), "OVPSET divider bottom. Above 16.8 V Q3 opens and SYS runs from the pack "
  "(PVCC/SW are 20 V abs max, 17 V working); the eFuse OVP stays at 19 V", ref="R39")
for n, ref in ((1, "C8"), (2, "C9")):
    C(f"c_pvcc{n}", "10uF 50V", "SYS", "GND", _c(), "PVCC / buck-charger input, next to pins 2/3 and 22/23 (TI >= 10 uF, "
      "20 uF for 2.5 A)", C1206, ref=ref)
C("c_pvcc_hf", "100nF 50V", "SYS", "GND", _c(), "PVCC HF, next to pins 2/3", ref="C10")
IC("L", "l_chg", "Device:L", "3.3uH IHLP2525CZER3R3M01", "Inductor_SMD:L_Vishay_IHLP-2525", {"1": "SW1", "2": "CHG_L"}, _c(),
   "Charger inductor 3.3 uH (TI table 10-2 for 2 A), IHLP-2525CZ-01 (rated to 5 MHz). LC 3.3 uH x ~20 uF = 20 kHz "
   "(TI: 15-25 kHz)", ref="L1")
C("c_bst", "47nF 25V", "CHG_BTST", "SW1", _c(), "Bootstrap (TI 0.047 uF)", ref="C15")
C("c_regn", "1uF 25V", "REGN", "GND", _c(), "REGN 6 V LDO (TI 1 uF to PGND). 0402 so the BATDRV/OVPSET/ACSET vias fit "
  "beside it", ref="C17")
IC("R", "r_sr", "Device:R_Shunt", "10m 1% 1W WSL2512R0100FEA", "mother_hat:R_WSL2512_Kelvin_4pad_7m-500m",
   {"1": "BAT", "2": "SRN", "3": "SRP", "4": "CHG_L"}, _c(),
   "RSR, charge current sense 10 mOhm (TI). Kelvin pads: SRP/SRN go only to U3; SRN also sets the 8.4 V regulation. "
   "Pin 1 is the BAT end, beside R14 pad 4, so the sense pads face U3 (the part is not polarised)", ref="R45")
C("c_srpn", "100nF 25V", "SRP", "SRN", _c(), "SRP-SRN differential filter (TI)", ref="C16")
C("c_srn", "100nF 25V", "SRN", "GND", _c(), "SRN common-mode filter (TI)", ref="C22")
for n, ref in ((1, "C24"), (2, "C25")):
    C(f"c_bat{n}", "22uF 25V", "BAT", "GND", _c(), "Charger output (TI 20 uF for 2 A): ~11 uF each at 8.4 V", C1206, ref=ref)
IC("Q", "q_bat", "mother_hat:PFET_SO8", "AO4407A", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
   named("PFET_SO8", {"G": "BAT_G", "S": "SYS", "D": "BAT"}), _c(),
   "BATFET: pack to SYS when no adapter (source = SYS, drain = pack, TI). 30 V, < 17 mOhm at the 6 V BATDRV swing", ref="Q4")
R("r_batdrv", "1k", "CHG_BATDRV", "BAT_G", _c(), "BATDRV to the BATFET gate (TI 1k)", ref="R43")
for n, ref in ((1, "C18"), (2, "C19")):
    C(f"c_sys{n}", "10uF 50V", "SYS", "GND", _c(), "SYS bulk: SYS follows the adapter up to 16.8 V, so 50 V parts", C1206,
      ref=ref)
C("c_sys_hf", "100nF 50V", "SYS", "GND", _c(), "SYS HF, at Q4 / R44", ref="C23")
C("c_vref", "1uF 25V", "CHG_VREF", "GND", _c(), "VREF 3.3 V bypass (TI 1 uF to AGND); same part as C17", ref="C11")
R("r_iset1", "100k 1%", "CHG_VREF", "CHG_ISET", _c(), "ISET divider top: VISET 0.423 V -> ICHG = VISET / (20 x 10 mOhm) = 2.1 A",
  ref="R6")
R("r_iset2", "14.7k 1%", "CHG_ISET", "GND", _c(), "ISET divider bottom (precharge and termination 0.21 A)", ref="R7")
R("r_acset1", "100k 1%", "CHG_VREF", "CHG_ACSET", _c(), "ACSET divider top: VACSET 0.597 V -> IDPM = 3.0 A (rev A's input limit)",
  ref="R11")
R("r_acset2", "22.1k 1%", "CHG_ACSET", "GND", _c(), "ACSET divider bottom", ref="R37")
C("c_ttc", "100nF 16V X7R", "CHG_TTC", "GND", _c(), "Fast-charge safety timer 5.6 min/nF -> 9.3 h (TI range 1-10 h)",
  ref="C12")
R("r_ts1", "5.23k 1%", "CHG_VREF", "TS", _c(), "TS divider top (TI fig 10-1: 5.23k/30.1k with a 103AT, 0-45 C)", ref="R8")
R("r_ts2", "30.1k 1%", "TS", "GND", _c(), "TS divider bottom (TI fig 10-1)", ref="R9")
R("r_ntc_fix", "10k 1%", "TS", "GND", _c(),
  "R10: stand-in for the 10k NTC at 25 C, NOT FITTED (the owner 2026-10-04: the pack NTC goes on J3). Fit it only for a bench run "
  "without a pack NTC: with both fitted TS reads hot and charging stops; with neither TS reads cold and charging is refused",
  ref="R10")
R("r_stat", "1.5k", "CHG_VREF", "STAT_A", _c(), "STAT LED resistor (TI fig 10-1: 1.5k from VREF)", ref="R12")
IC("D", "d_stat", "Device:LED", "GREEN", "LED_SMD:LED_0603_1608Metric", {"1": "CHG_STAT", "2": "STAT_A"}, _c(),
   "Charger status: on = charging, off = done or no adapter, 0.5 Hz blink = fault (TI table 9-2)", ref="D2")
R("r_pwr_irq", "10k", "PWR_IRQ", "+3V3_H", _c(), "PWR_IRQ pull-up (INA226 ALERT; rev A also had the BQ25798 INT here)",
  ref="R13")
_cnt.update(U=3, R=13, C=27, L=1, D=2, TP=2)   # rev A's counters after its charger section: R14 and on keep their numbers

# ============================================================ battery connector, shunt, INA226
IC("J", "j_bat", "Connector_Generic:Conn_01x02", "PACK 2S", "Connector_Molex:Molex_Micro-Fit_3.0_43045-0200_2x01_P3.00mm_Horizontal",
   {"1": "BATP_CONN", "2": "GND"}, (440, 60), "External 2S Li-ion pack (pack has its own BMS). Pin 1 = pack +, pin 2 = pack -. "
   "Harness: 18 AWG (0.82 mm2, 8.5 A derated per PS-43045), 43030 crimps, 43025-0200 receptacle")
IC("J", "j_ntc", "Connector_Generic:Conn_01x02", "NTC 10k", "Connector_JST:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal",
   {"1": "TS", "2": "GND"}, (440, 100), "Pack NTC (103AT, 10k at 25 C). R10 (R_NTC_FIX) is not fitted")
IC("R", "r_shunt", "Device:R_Shunt", "5m 1% 1W WSL25125L000FEA", "mother_hat:R_WSL2512_Kelvin_4pad",
   {"1": "BATP_CONN", "2": "ISNS_N", "3": "ISNS_P", "4": "BAT"}, (480, 60),
   "Battery current shunt, Vishay WSL2512 5 mOhm. Split Kelvin pads: sense nets ISNS_P (charger side) / ISNS_N (pack side) "
   "go only to the INA226")
IC("U", "u_ina", "Sensor_Energy:INA226", "INA226AIDGSR", "Package_SO:MSOP-10_3x3mm_P0.5mm",
   {"1": "GND", "2": "GND", "3": "PWR_IRQ", "4": "I2C_SDA", "5": "I2C_SCL", "6": "+3V3_H", "7": "GND", "8": "ISNS_N",
    "9": "ISNS_N", "10": "ISNS_P"}, (520, 100),
   "Battery voltage/current monitor, I2C 0x40. IN+ = charger side, IN- = pack side of R14, so + = charging current into the pack "
   "(this order lets the Kelvin pair reach the pins without crossing). VBUS tied to IN- (pack voltage), as on TI's INA226EVM")
C("c_ina", "100nF", "+3V3_H", "GND", (555, 90), "INA226 VS")

# ============================================================ 5.1 V buck (LM73606) + ideal-diode ORing
# Rev B: rev A's LM61495 is a HotRod part, so U5 is the LM73606 (the owner, 2026-10-26). Same numbers as rev A: R15 (rev A's
# reserved slot) is now RT, R19 (rev A's feed-forward R) stays unused and C31 becomes an unfitted CFF.
_b = grid(480, 200, 16, 16, 6)
IC("U", "u_buck", "mother_hat:LM73606", "LM73606RNPR", "mother_hat:LM73606_RNP0030A_WQFN-30",
   named("LM73606", {"PVIN": "SYS", "EN": "EN5", "SYNC/MODE": "VCC5", "RT": "RT5", "SS/TRK": None, "FB": "FB5",
                     "PGOOD": "BUCK_PG", "NC": "GND", "SW": "SW5", "CBOOT": "CB5", "BIAS": "+5V_BUCK", "VCC": "VCC5",
                     "PGND": "GND", "AGND": "GND", "DAP": "GND"}),
   (520, 150), "5.15 V buck: 2.2 MHz forced PWM (SYNC/MODE high, no burst noise near the 500 kHz lightning receiver), internal "
   "soft start (SS/TRK open), BIAS from the output (TI). NC pins to GND (TI)")
IC("L", "l_buck", "Device:L", "1.0uH IHLP2525CZER1R0M01", "Inductor_SMD:L_Vishay_IHLP-2525", {"1": "SW5", "2": "+5V_BUCK"}, _b(),
   "Buck inductor 1.0 uH (TI: >= VOUT / (3.6 x fSW) = 0.65 uH; ripple 14-27 % of 6 A over SYS 8-17 V), IHLP-2525CZ-01: "
   "Isat 22 A, DCR 9/10 mOhm (rev A's charger inductor)")
R("r_rt", "17.4k 1%", "RT5", "GND", _b(), "RT: 2.2 MHz (TI table 1). MUST be fitted: RT open runs at 500 kHz, the AS3935 band")
C("c_boot", "470nF 16V", "CB5", "SW5", _b(), "Bootstrap (TI 470 nF)")
C("c_vcc5", "2.2uF 10V", "VCC5", "GND", _b(), "VCC bypass (TI 2.2 uF), 0402 so it fits right at pin 7 (TI layout rule 6)")
R("r_en5", "100k", "SYS", "EN5", _b(), "EN pull-up to SYS")
R("r_fbt", "41.2k 1%", "+5V_BUCK", "FB5", _b(), "FB divider top: 1.006 V x 5.12 = 5.15 V")
R("r_fbb", "10k 1%", "FB5", "GND", _b(), "FB divider bottom")
_cnt["R"] += 1   # R19 (rev A's feed-forward R) stays unused: no RC feed-forward on the LM73606
C("c_ff", "DNP", "+5V_BUCK", "FB5", _b(), "CFF across R17, not fitted (TI 7.3.10: not needed with RFBT <= 100k); fit 10-47 pF "
  "only if the bench load-step test asks for it")
for n in (1, 2):
    C(f"c_bin{n}", "10uF 50V", "SYS", "GND", _b(), "Buck input bulk: SYS up to 16.8 V, so 50 V parts", C1206)
for n in (1, 2):
    C(f"c_bhf{n}", "100nF 50V", "SYS", "GND", _b(), "Buck PVIN/PGND HF, at pins 20-22 / 23-26", C0402)
for n in range(1, 5):
    C(f"c_bout{n}", "22uF 10V", "+5V_BUCK", "GND", _b(), "Buck output (TI table 3: 44 uF at 5 V, 2.2 MHz)", C0805)
TPT("tp_pg5", "5V_PG", "BUCK_PG", _b(), "spare")
IC("U", "u_orr", "mother_hat:LM74700DDF", "LM74700MDDFREP", "Package_TO_SOT_SMD:SOT-23-8",
   named("LM74700DDF", {"ANODE": "+5V_BUCK", "EN": "+5V_BUCK", "VCAP": "OR_VCAP", "GND": "GND", "CATHODE": "+5V",
                        "GATE": "OR_GATE", "NC": None}),
   (600, 150), "Ideal diode: the HAT only sources current, USB-C on the Pi may also be connected (HAT+ rule)")
IC("Q", "q_or", "mother_hat:NFET_TDSON8", "BSC014N04LSI", "mother_hat:Infineon_PG-TDSON-8_FL",
   named("NFET_TDSON8", {"G": "OR_GATE", "D": "+5V", "S": "+5V_BUCK"}), (640, 150), "ORing FET (source = buck side)")
C("c_or_vcap", "0.22uF 25V X7R", "OR_VCAP", "+5V_BUCK", (600, 180), "LM74700 VCAP (>= 0.1 uF effective at 12.4 V)", C0603)
for n in (1, 2):
    C(f"c_5v{n}", "22uF 10V", "+5V", "GND", (620 + 12 * n, 180), "+5 V output, near the header", C0805)
C("c_5v_hf", "100nF 16V", "+5V", "GND", (660, 180), "+5 V HF")

# ============================================================ +3V3_H buck (TPS62A02A, off when the Pi is in STANDBY)
IC("U", "u_3v3", "Regulator_Switching:TPS62A02ADRL", "TPS62A02ADRLR", "Package_TO_SOT_SMD:SOT-563",
   {"1": "GND", "2": "SW33", "3": "+5V", "4": "+3V3_PI", "5": "FB33", "6": None}, (700, 150),
   "3.3 V/2 A forced-PWM buck. EN follows the Pi's own 3V3 rail so the HAT is off when the Pi is in STANDBY (HAT+ rule)")
IC("L", "l_3v3", "Device:L", "1.0uH IHLP1616BZER1R0M11", "Inductor_SMD:L_Vishay_IHLP-1616", {"1": "SW33", "2": "+3V3_H"}, (740, 150),
   "3.3 V buck inductor: Irms 4.5 A, Isat 5.0 A (need >= 4 A: TPS62A02 limit 3.4 A typ), DCR 24/27 mOhm. Series rated to 1-2 MHz vs "
   "2.4 MHz switching; ripple is only 0.5 A pk-pk, so check its temperature at bring-up")
C("c_3in", "4.7uF 10V", "+5V", "GND", (700, 180), "3.3 V buck input", C0603)
for n in (1, 2, 3):
    C(f"c_3out{n}", "22uF 10V", "+3V3_H", "GND", (720 + 12 * n, 180), "3.3 V output", C0805)
R("r_3t", "100k 1%", "+3V3_H", "FB33", (700, 200), "FB divider top: 3.31 V")
R("r_3b", "22.1k 1%", "FB33", "GND", (712, 200), "FB divider bottom")

# ============================================================ Raspberry Pi header (female socket on the BOTTOM side)
HDR = {"1": "+3V3_PI", "2": "+5V", "3": "I2C_SDA", "4": "+5V", "5": "I2C_SCL", "6": "GND", "7": "ME_RXD", "8": "BL_RXD",
       "9": "GND", "10": "BL_TXD", "11": "BL_CTS", "12": "I2S_BCLK", "13": "PWR_IRQ", "14": "GND", "15": "BL_NRST_PI",
       "16": "BL_IRQ", "17": "+3V3_PI", "18": "ME_NRST_PI", "19": "LED_DATA_3V3", "20": "GND", "21": None,
       "22": "ME_IRQ", "23": None, "24": None, "25": "GND", "26": None, "27": "ID_SD", "28": "ID_SC", "29": "ME_TXD",
       "30": "GND", "31": "AS_IRQ", "32": "GNSS_RXD", "33": "GNSS_TXD", "34": "GND", "35": "I2S_LRCK", "36": "BL_RTS",
       "37": "GNSS_PPS", "38": "I2S_DIN", "39": "GND", "40": "I2S_DOUT"}
HDR.update(test_pads.PI_PINS)    # pins 21/23/24/26 (GPIO9/11/8/7, SPI0) -> bench test pads (2026-09-30), nothing else on them
IC("J", "j_pi", "Connector_Generic:Conn_02x20_Odd_Even", "Pi 5 GPIO", "mother_hat:PinSocket_2x20_HAT_Bottom", HDR, (700, 320),
   "2x20 through-hole female socket, body on the BOTTOM side (mates with the Pi's header), tails soldered from the top. 5 V on pins 2+4, 3V3 on 1+17. "
   "Pins 21/23/24/26 (SPI0 GPIO9/11/8/7) go only to bench test pads")
# HAT ID EEPROM on GPIO0/1 only
IC("U", "u_eep", "Memory_EEPROM:24LC32", "CAT24C32WI-GT3", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
   {"1": "GND", "2": "GND", "3": "GND", "4": "GND", "5": "ID_SD", "6": "ID_SC", "7": "EE_WP", "8": "+3V3_PI"}, (760, 260),
   "HAT+ ID EEPROM, I2C address 0x50, 16-bit addressing (HAT+ spec). WP high = protected")
R("r_id_sd", "3.9k", "+3V3_PI", "ID_SD", (800, 240), "ID bus pull-up (HAT spec)")
R("r_id_sc", "3.9k", "+3V3_PI", "ID_SC", (812, 240), "ID bus pull-up (HAT spec)")
R("r_wp", "1k", "+3V3_PI", "EE_WP", (824, 240), "EEPROM write-protect pull-up, 1k per HAT+ spec (WP has an internal pull-down); short TP to GND to program")
TPT("tp_wp", "EE_WP", "EE_WP", (836, 240), "Short to GND to program the EEPROM")
C("c_eep", "100nF", "+3V3_PI", "GND", (800, 290), "EEPROM VCC")

# ============================================================ 8x XL-2020RGBC-SK6812B status LEDs (5 V), driven from SPI0 MOSI via a 5 V buffer
IC("U", "u_led", "74xGxx:74AHCT1G125", "SN74AHCT1G125DBVR", "Package_TO_SOT_SMD:SOT-23-5",
   {"1": "GND", "2": "LED_DATA_3V3", "3": "GND", "4": "LED_BUF", "5": "+5V"}, (820, 150),
   "3.3 V -> 5 V level shift for the WS2812-protocol LED chain (OE tied low)")
C("c_led_buf", "100nF 16V", "+5V", "GND", (850, 130), "Buffer VCC")
R("r_led", "330R", "LED_BUF", "LED_D0", (850, 150), "Data series resistor")
C("c_led_bulk1", "22uF 10V", "+5V", "GND", (880, 130), "LED chain bulk", C0805)
C("c_led_bulk2", "22uF 10V", "+5V", "GND", (892, 130), "LED chain bulk", C0805)
_l = grid(820, 200, 46, 30, 4)
for n in range(8):
    # DI1 = main data in; NC must be tied to DI1 (datasheet); DI2 = the previous LED's DI1 net (skips a dead LED); DO -> next DI1
    IC("D", f"led{n}", "mother_hat:LED_SK6812", "XL-2020RGBC-SK6812B", "mother_hat:LED_XL-2020RGBC-SK6812B_2.0x2.0mm",
       named("LED_SK6812", {"DI1": f"LED_D{n}", "NC": f"LED_D{n}", "DI2": f"LED_D{max(n - 1, 0)}", "VDD": "+5V",
                            "DO": (f"LED_D{n + 1}" if n < 7 else test_pads.PIN_NETS["led7"]["DO"]), "GND": "GND"}),
       _l(), f"Status LED {n + 1} of 8 (battery gauge / debug)")
for n in range(8):
    C(f"c_led{n}", "100nF 16V", "+5V", "GND", (820 + (n % 4) * 46, 270 + (n // 4) * 12), "LED decoupling")

# ============================================================ BL5340PA (LE Audio / BLE), Pi link over UART0 + I2S
BLD = {"GND": "GND", "NC": None, "VDD": "+3V3_BL", "VDD_HV": "+3V3_BL", "VBUS": None, "D+": None, "D-": None,
       "nRESET": "BL_NRST", "SWDIO": "BL_SWDIO", "SWDCLK": "BL_SWCLK",
       "P0.22": "BL_RXD", "P0.24": "BL_TXD", "P0.21": "BL_CTS", "P0.19": "BL_RTS", "P0.23": "BL_IRQ",
       "P1.06": "BL_I2S_BCLK", "P1.07": "BL_I2S_LRCK", "P1.08": "BL_I2S_SDOUT", "P1.09": "BL_I2S_SDIN"}
_gpio = ["P0.26", "P0.20", "P0.27", "P0.25", "P0.17", "P0.16", "P0.15", "P0.12", "P0.10", "P0.11", "P0.13", "P0.09",
         "P0.03", "P0.08", "P0.02", "P0.01", "P0.00", "P1.02", "P1.03", "P1.15", "P0.05", "P1.13", "P1.14", "P1.12",
         "P1.11", "P0.28", "P1.10", "P0.18", "P0.14", "P0.06", "P0.07"]
BLD.update({g: None for g in _gpio})            # spare GPIOs: left unconnected on rev A ...
BLD.update(test_pads.PIN_NETS["u_bl"])          # ... except the 12 broken out to bench test pads (bottom, under the module)
IC("U", "u_bl", "mother_hat:BL5340PA", "BL5340PA-453-00076", "mother_hat:BL5340PA_453-00076", named("BL5340PA", BLD), (1000, 330),
   "LE Audio / BLE 5.4 + nRF21540 PA/LNA, external antenna (MHF4). Talks to the Pi over UART0 (GPIO14-17) and I2S (GPIO18-21)")
IC("FB", "fb_bl", "Device:FerriteBead", "600R@100MHz BLM18KG601SN1D", "Inductor_SMD:L_0603_1608Metric", {"1": "+3V3_H", "2": "+3V3_BL"}, (920, 130),
   "BL5340PA supply filter (VDD ripple must stay < 10 mV)")
for n in (1, 2):
    C(f"c_bl{n}", "10uF 10V", "+3V3_BL", "GND", (940 + 12 * n, 130), "BL5340PA VDD bulk", C0805)
for n in (1, 2, 3):
    C(f"c_blh{n}", "100nF", "+3V3_BL", "GND", (940 + 12 * n, 150), "BL5340PA VDD HF")
for nm, a, b, x in (("bclk", "I2S_BCLK", "BL_I2S_BCLK", 920), ("lrck", "I2S_LRCK", "BL_I2S_LRCK", 932),
                    ("din", "I2S_DIN", "BL_I2S_SDOUT", 944), ("dout", "I2S_DOUT", "BL_I2S_SDIN", 956)):
    R(f"r_i2s_{nm}", "33R", a, b, (x, 190), "I2S series termination")
R("r_bl_rst", "1k", "BL_NRST_PI", "BL_NRST", (920, 220), "GPIO22 to nRESET series R (debugger can override)")
IC("J", "j_bl_swd", "Connector:Conn_ARM_SWD_TagConnect_TC2030", "BL SWD", "Connector:Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical",
   {"1": "+3V3_H", "2": "BL_SWDIO", "3": "BL_NRST", "4": "BL_SWCLK", "5": "GND", "6": None}, (1090, 230),
   "Tag-Connect TC2030-NL, BL5340PA (app core) - needs power on 3V3_H")

# ============================================================ ME25LS03 (LoRa AU915 + nRF54L15)
MED = {"GND": "GND", "NC": None, "VCC": "+3V3_LR", "nRESET": "ME_NRST", "SWDIO": "ME_SWDIO", "SWDCLK": "ME_SWCLK",
       "P1.09": "ME_RXD", "P1.08": "ME_TXD", "P1.10": "ME_IRQ", "LR_ANT": "LR_ANT_IN"}
for g in ("P2.08", "P2.10", "P2.09", "P2.06", "P2.07", "P1.07", "P1.06", "P1.02", "P1.03", "P0.04", "P0.03", "P0.02", "P1.12",
          "P1.11", "P1.13", "P1.14", "P1.15", "P2.01", "P2.02", "P2.04", "P1.04", "P1.05"):
    MED[g] = None
MED.update(test_pads.PIN_NETS["u_me"])          # 9 spare GPIOs -> bench test pads (top, east of the module)
IC("U", "u_me", "mother_hat:ME25LS03", "ME25LS03-SX1262-AU915", "mother_hat:Minew_ME25LS03", named("ME25LS03", MED), (1000, 520),
   "nRF54L15 + SX1262, hardware code 1N62TD-1 (AU915). UART2 to the Pi (GPIO4/5)")
IC("FB", "fb_me", "Device:FerriteBead", "600R@100MHz BLM18KG601SN1D", "Inductor_SMD:L_0603_1608Metric", {"1": "+3V3_H", "2": "+3V3_LR"}, (920, 500),
   "LoRa PA supply filter (Minew datasheet recommendation)")
C("c_me1", "10uF 10V", "+3V3_LR", "GND", (940, 500), "ME25LS03 VCC bulk", C0805)
C("c_me2", "100nF", "+3V3_LR", "GND", (952, 500), "ME25LS03 VCC HF")
R("r_me_rst", "1k", "ME_NRST_PI", "ME_NRST", (920, 530), "GPIO24 to nRESET series R")
R("r_me_pu", "10k", "+3V3_LR", "ME_NRST", (932, 530), "nRESET pull-up: 10k beats the Pi 5 GPIO24 default ~50k pull-down (100k would hold the module in reset)")
IC("J", "j_me_swd", "Connector:Conn_ARM_SWD_TagConnect_TC2030", "ME SWD", "Connector:Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical",
   {"1": "+3V3_H", "2": "ME_SWDIO", "3": "ME_NRST", "4": "ME_SWCLK", "5": "GND", "6": None}, (1090, 470),
   "Tag-Connect TC2030-NL, ME25LS03")
R("r_lora_s", "0R", "LR_ANT_IN", "LR_ANT_M", (1070, 560), "LoRa pi network: series element (0 ohm)")
C("c_lora_a", "DNP", "LR_ANT_IN", "GND", (1060, 580), "LoRa pi network: shunt, tune on the bench (DNP)")
C("c_lora_b", "DNP", "LR_ANT_M", "GND", (1080, 580), "LoRa pi network: shunt, tune on the bench (DNP)")
IC("J", "j_lora", "Connector:Conn_Coaxial", "SMA LoRa 915", "mother_hat:SMA_Amphenol_132289_EdgeMount_NoBottomPaste",
   {"1": "LR_ANT_M", "2": "GND"}, (1100, 570), "Edge-mount SMA for the 915 MHz whip (50 ohm line from the module)")

# ============================================================ u-blox SAM-M10Q GNSS (as on NAV54)
IC("U", "u_gnss", "mother_hat:SAM_M10Q", "SAM-M10Q-00B", "RF_GPS:ublox_SAM-M8Q",
   {"17": "+3V3_H", "2": "+3V3_H", "3": "+3V3_H", "7": "GNSS_PPS", "8": "GNSS_SAFEBOOT_N", "18": None,
    "19": test_pads.PIN_NETS["u_gnss"]["19"],     # EXTINT -> bench test pad (bottom)
    "9": "I2C_SDA", "12": "I2C_SCL", "13": "GNSS_TXD", "14": "GNSS_RXD", "1": "GND", "4": "GND", "5": "GND", "6": "GND",
    "10": "GND", "11": "GND", "15": "GND", "16": "GND", "20": "GND"}, (880, 460),
   "GNSS + patch antenna; UART4 (GPIO12/13) + DDC on I2C1 (0x42) + PPS on GPIO26")
C("c_gn1", "10uF 10V", "+3V3_H", "GND", (930, 440), "GNSS VCC bulk", C0603)
for n in (2, 3, 4):
    C(f"c_gn{n}", "100nF", "+3V3_H", "GND", (930 + 12 * (n - 1), 452), "GNSS supply pin")
TPT("tp_safeboot", "SAFEBOOT", "GNSS_SAFEBOOT_N", (960, 470), "GNSS safeboot (short to GND at power-up)")

# ============================================================ AS3935 lightning sensor (advisory storm warning)
IC("U", "u_as", "Sensor:AS3935", "AS3935-BQFT", "Package_DFN_QFN:QFN-16-1EP_4x4mm_P0.65mm_EP2.7x2.7mm",
   {"1": "AS_ACG", "2": "GND", "3": "AS_ANT", "4": "GND", "5": "+3V3_H", "6": "AS_VREG", "7": "+3V3_H", "8": "GND",
    "9": "+3V3_H", "10": "AS_IRQ", "11": "I2C_SCL", "12": None, "13": "I2C_SDA", "15": "AS_VREG", "16": "GND", "17": "GND"},
   (700, 440), "Lightning sensor, I2C mode (SI=VDD) address 0x01 (ADD0=1, ADD1=0), regulator on")
IC("L", "l_ant", "Device:L", "100uH MA5532-AE", "mother_hat:Coilcraft_MA5532-AE", {"1": "AS_ANT", "2": "GND"}, (650, 470),
   "Coilcraft MA5532-AE 500 kHz antenna coil (1029-1)")
C("c_ant", "910pF C0G 2%", "AS_ANT", "GND", (670, 490), "Tank cap: 910 pF + internal tuning (8-120 pF) -> 500 kHz with 100 uH")
R("r_ant", "10k", "AS_ANT", "GND", (690, 490), "Tank damping (datasheet fig. 21 shows R1 without a value): tune on the bench")
C("c_as_bat", "1uF 10V", "+3V3_H", "GND", (740, 420), "CBAT (datasheet)", C0603)
C("c_as_reg", "1uF 10V", "AS_VREG", "GND", (752, 420), "C3 on VREG (datasheet)", C0603)
C("c_as_acg", "10uF 10V", "AS_ACG", "GND", (764, 420), "C2 on ACG (datasheet)", C0603)

# ============================================================ mounting, test points
for n, role in enumerate(("h1", "h2", "h3", "h4"), 1):
    _add("H", role, ("Mechanical:MountingHole_Pad", "M2.5", "mother_hat:MountingHole_2.7mm_M2.5_Pad4.3", {"1": "GND"},
                     (30 + 15 * n, 800), "Pi mounting hole (HAT+ pattern 58 x 49 mm)"))
_add("H", "h5", ("Mechanical:MountingHole_Pad", "M2.5", "mother_hat:MountingHole_2.7mm_M2.5_Pad4.3", {"1": "GND"}, (105, 800),
                 "RF-overhang support hole (no Pi hole under it): standoff to the case. Nylon hardware, 8 mm from the LoRa antenna"))
TPT("tp_5v", "5V", "+5V", (400, 700), "")
TPT("tp_3v3", "3V3_H", "+3V3_H", (412, 700), "")
TPT("tp_sys", "SYS", "SYS", (424, 700), "")
TPT("tp_bat", "BAT", "BAT", (436, 700), "")
TPT("tp_vin", "VIN_EF", "VIN_EF", (448, 700), "")
TPT("tp_gnd1", "GND", "GND", (460, 700), "")
TPT("tp_gnd2", "GND", "GND", (472, 700), "")

# ============================================================ optional 12 V screw terminal (dual footprint with J1)
# Added last so the existing reference designators do not shift. Fit EITHER J1 (Micro-Fit) OR this terminal block.
IC("J", "j_vin_tb", "Connector_Generic:Conn_01x02", "MKDS 1,5/2-5,08",
   "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal", {"1": "+12V_RAW", "2": "GND"}, (35, 95),
   "OPTIONAL 12 V screw terminal, Phoenix MKDS 1,5/2-5,08 (1715721), wire entry facing the left board edge. "
   "Shares J1's position: fit J1 OR this, not both")

# BL5340PA nRESET pull-up (added in rev A review; the Pi 5 GPIO22 powers up with a ~50k pull-down through the 1k series R)
R("r_bl_pu", "10k", "+3V3_BL", "BL_NRST", (932, 220), "nRESET pull-up: keeps the BL5340PA out of reset while GPIO22 floats or is pulled down")

# Second TVS on the charger input (added after the datasheet review): the TPS16630 OVP takes 8.5-14 us to turn off, and during
# that window VIN_EF follows VIN_D, where D1 clamps up to 29.2 V (25 C) against the charger's 30 V abs max (rev A: BQ25798 VBUS;
# rev B: BQ24133 AVCC/ACP/ACN/ACDRV, with Q3 opened by OVPSET within ~1 us so PVCC, 20 V abs max, stays behind it). VBR >= 22.2 V
# stays above the 19 V OVP so it never conducts in steady state; the eFuse 4.5 A limit caps its current, so it clamps ~23-24 V.
IC("D", "d_tvs2", "Device:D_Zener", "SMBJ20A", "Diode_SMD:D_SMB", {"1": "VIN_EF", "2": "GND"}, (260, 88),
   "Unidirectional TVS on VIN_EF (charger input): bounds VIN_EF during the eFuse OVP turn-off delay")

# GNSS PPS pull-up (added after the firmware review, 2026-09-29): the SAM-M10Q TIMEPULSE (pin 7) shares SAFEBOOT_N through an internal
# 1k, and u-blox says nothing may hold it low at start-up (integration manual 3.2.3.2), but the Pi 5 holds GPIO26 with a ~50k pull-down
# after reset. 10k to +3V3_H wins that divider (~2.75 V), the same fix as the module reset lines. Added last: no designator shifts.
R("r_pps_pu", "10k", "+3V3_H", "GNSS_PPS", (944, 220), "PPS pull-up: stops the SAM-M10Q starting in safeboot against the Pi 5 GPIO26 reset pull-down")

# Bench test pads (owner request, 2026-09-30): spare pins on 1.0 mm pads for wiring up other electronics. Added last: no designator shifts
# (TP13 on). Pads, nets, spots and stub copper are all in test_pads.PADS.
for _n, (_role, _lab, _net, _side, _xy, _src, *_rest) in enumerate(test_pads.PADS):
    _desc = f"Bench test pad, silk '{_lab}', {'bottom' if _side == 'B' else 'top'}" + (f" ({_src[0]} pad {_src[1]})" if _src else "")
    TPT(_role, _net, _net, (40 + 12 * (_n % 20), 860 + 12 * (_n // 20)), _desc, fp=test_pads.FP)

# Parts placed on the board but not fitted by default (schematic DNP flag + PCB DNP attribute, marked in the BOM)
DNP = {"j_vin_tb", "c_lora_a", "c_lora_b", "r_ntc_fix", "c_ff"}

# Nets drawn with power symbols (everything else gets a wire/label)
POWER_NETS = {"GND": "power:GND", "+12V_RAW": "power:+12V", "+12V_F": "power:+12V", "VIN_D": "power:+12V",
              "VIN_EF": "power:+12V", "+5V": "power:+5V", "+5V_BUCK": "power:+5V", "+3V3_H": "power:+3V3",
              "+3V3_PI": "power:+3V3", "+3V3_BL": "power:+3V3", "+3V3_LR": "power:+3V3", "SYS": "power:+BATT",
              "BAT": "power:+BATT", "BATP_CONN": "power:+BATT", "REGN": "power:VCC", "VCC5": "power:VCC"}
# Nets fed only through passive pins - need a PWR_FLAG for ERC
FLAGGED = ["GND", "+12V_RAW", "+12V_F", "VIN_D", "CHG_AVCC", "SYS", "BAT", "BATP_CONN", "+5V_BUCK", "+5V", "+3V3_H",
           "+3V3_PI", "+3V3_BL", "+3V3_LR"]


