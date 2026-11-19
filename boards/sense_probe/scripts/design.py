"""cs_probe rev A netlist: every part, its pins' nets, its footprint and its LCSC number (the source of the schematic,
the netlist and the BOM; generated files are never edited by hand).

A pocket bench probe that Claude drives from the phone over BLE (SCOPE_cs_probe.md): an ESP32-S3 (phone link, radio
scans, UI) talks over SPI to an RP2350B (logic capture, bus engine, meter ADCs, USB host). Parts are wired by pin NAME
(symdefs.named) on symbols from symbols_cs_probe.py; resistors and capacitors without an LCSC number take theirs from
passives.py (JLC Basic first). Decisions and their reasons: ../DESIGN_NOTES_revA.md.
Run: python pipeline/pcb.py <board dir> run design   (lint)."""
from design_lib import (PARTS, ROLE, GROUPS, group, add, R, C, L, FB, D, LED, TP, link, IC, nets, lint,  # noqa: F401
                        R0402, R0603, R0805, R1206, C0402, C0603, C0805, C1206)
from symdefs import named

BOARD = dict(name="cs_probe", title="cs_probe pocket bench probe", rev="A", date="2026-11-13",
             comment="ESP32-S3 + RP2350B; meter, logic, buses, USB pass-through, bench supply, radio check; 8 layers",
             notes=["cs_probe rev A (generated from scripts/design.py - do not hand-edit).",
                    "Power: own USB-C -> LM74502 over-voltage switch (cuts off above ~6.6 V) -> BQ25619 1S charger -> VSYS -> "
                    "TPS63020 3V3 (forced PWM); AVDD 3.0 V LDO (meter); 1V1 LDO (RP2350 core).",
                    "I2C (3V3) from the S3 through a TCA9546A switch at 0x75. Channel 0, the board: BQ25619 0x6A, MAX17048 "
                    "0x36, TCA6408A 0x20 / 0x21 (Lepton CS), INA226 0x45 (battery) / 0x40 (target) / 0x41 (pass-through) / "
                    "0x44 (bench), INA236 0x43 (uA range), FUSB302B 0x22, MCP4728 0x60 (bench and target set points). "
                    "Channel 1, the Qwiic and Lepton sockets behind the repeater: MLX90640 0x33, FLIR Lepton CCI 0x2A.",
                    "USB-C IN (PD up to 20 V) -> LM74502 over-voltage cut-off (opens above about 23 V, parts on J3 rated for a "
                    "48 V charger) -> the pass-through switch and the bench supply's switch (LM74900 each).",
                    "Bench supply: LM74900 switch -> LM5175 buck-boost 0.8-20 V, set current (MCP4728 + INA240 loops) -> 10 mOhm "
                    "-> XT30.",
                    "Every output (target supply, bench supply, probe drive, USB out, PD request, ohms source) is OFF at power-up and reset "
                    "(pull resistors); the two expanders are reset in hardware while the S3 is held in reset and by a watchdog "
                    "the S3 must keep kicking (2.24 s at most). Switching is logged, flashing and >5 V need a phone confirm "
                    "(firmware).",
                    "COM is board ground. Measurements float on battery; with the own USB-C on a PC, COM is the PC's ground."])

GND = "GND"
SOD323 = "Diode_SMD:D_SOD-323"
SOT23 = "Package_TO_SOT_SMD:SOT-23"
TP_FP = "TestPoint:TestPoint_Pad_D1.0mm"
SW = dict(sym="cs_probe:SW_TS1187A", fp="cs_core:SW_TS-1187A", mpn="TS-1187A-B-A-B", lcsc="C318884")
PFET = dict(mpn="AO3401A", lcsc="C15127")          # JLC Basic
NFET = dict(mpn="AO3400A", lcsc="C20917")          # JLC Basic
# LM74900-Q1 power switch cell (the owner 2026-10-26: no TI HotRod parts; replaces the TPS259470 eFuses). TI's
# common-drain topology (DS p.26 fig. 9-1): Q_dio (DGATE, source on the input A) is the ideal diode that blocks reverse
# current; Q_hs (HGATE, source on OUT) is the load switch with soft start, OV cut-off and the circuit breaker. The sense
# resistor runs from the common drain (VS, C, RSET, RISCP) to Q_hs's drain (CS-). A timed breaker, not a current
# limiter: above ILIM for T_OC it turns Q_hs off and retries after T_RETRY (DS p.20); above the SCP level it turns off
# once the RISCP / CISCP filter passes it, plus 3-5.5 us (DS p.10, p.22). Off at power-up and reset: EN and SLEEP (tied,
# DS p.25) sit on a pull-down (100k behind an expander pin, 4.7k behind the RP2350's: en_pd below), so the charge pump
# is off and HGATE / DGATE are held on OUT / A inside the IC (DS
# p.18-19, p.24 8.4.1); Cdvdt (27 nF to GND) and RG keep a hot-plug edge on the drain under Q_hs's 1.4 V threshold (about 0.1 V for slow
# edges, up to about 1 V for microsecond ones: bring-up check), and
# Q_hs's body diode blocks the input. Fault line: each FLT has its own pull-up and reaches the shared OUT_FAULT_N only
# through an AO3400A whose gate is the cell's EN node, so a switch that is off can never hold the shared line low,
# whatever its FLT does while disabled (DESIGN_NOTES_revA.md, HotRod swap).
LM749 = dict(sym="cs_probe:LM74900", mpn="LM74900QRGERQ1", lcsc="C20345498",     # JLC 2,995 (Extended), 2026-10-26
             fp="Package_DFN_QFN:Texas_RGE0024C_VQFN-24-1EP_4x4mm_P0.5mm_EP2.1x2.1mm",
             ds="https://www.ti.com/lit/ds/symlink/lm74900-q1.pdf")             # 2nd source LM74910QRGERQ1 C22427891
FET40 = dict(mpn="AON7140", lcsc="C2758662", ds="https://www.aosmd.com/res/datasheets/AON7140.pdf")  # JLC 2,419
FET33_FP = "cs_probe:AOS_DFN-8_3.3x3.3mm_EP"     # build_footprints.aos_dfn33(): AON7140 and AON7262E, AOS PO-00093


EN_PD_100K = ("100k", dict(mpn="0402WGF1003TCE", lcsc="C25741"))      # Basic: an expander pin's switch (high-Z at reset)
# an RP2350 pin's switch: a pad the firmware releases with its input on can hold itself near 2.2 V through about 120 uA
# of leakage, which only 8.2 kOhm or less to ground overcomes (RP2350 datasheet, erratum E9, stepping A2). 1k + 4.7k =
# 5.7k from the pin; driven, EN sits at 3.3 V x 4.7 / 5.7 = 2.72 V (EN on by 1.05 V at most, LM74900 DS p.7)
EN_PD_RP = ("4.7k", {})


def lm74900_cell(r, u_role, vin, vout, en_req, en_f, en_src, sns, rilim, riscp, ov, what, latch=False,
                 start_diode=False, en_pd=EN_PD_100K):
    """One LM74900 switch: controller, two AON7140 back to back, sense resistor and support parts.
    r: role and net stem ('pt' -> r_pt_*, PT_*); u_role: the controller's role (kept from the TPS259470); vin / vout:
    the input (A, Q_dio source) and output (OUT, Q_hs source) nets; en_req -> 1k -> en_f: the enable request and the
    EN / SLEEP node; en_src: where the request comes from; sns, rilim, riscp: (value, R() keywords); ov: ((value, kw) top, (value, kw) bottom) for the OV
    ladder from SW, or None (OV to GND, SW open); what: the controller's description.
    latch: 100k across CTMR, the breaker latches off until EN toggles (DS p.21) instead of retrying (open point).
    start_diode: False (none), "dnp" (footprint only) or True: a BAT54WS across Q_dio, a VS start-up floor nearer A
    (U18 on a low battery; open point)."""
    p = r.upper()
    vd1, vd2, flt = f"{p}_VD1", f"{p}_VD2", f"{p}_FLT_N"
    IC("U", u_role, LM749["sym"], LM749["mpn"], LM749["fp"],
       named("LM74900", {"DGATE": f"{p}_DG", "A": vin, "SW": f"{p}_OV_SW" if ov else None, "UVLO": vd1,
                         "OV": f"{p}_OVLO" if ov else GND, "EN": en_f, "SLEEP": en_f, "NC8": None,
                         "TMR": f"{p}_ITIMER", "IMON": None, "ILIM": f"{p}_ILM", "FLT": flt, "GND": GND,
                         "HGATE": f"{p}_HG", "OUT": vout, "SLEEP_OV": None, "NC17": None, "ISCP": f"{p}_ISCP",
                         "CS-": vd2, "CS+": f"{p}_CSP", "NC21": None, "VS": vd1, "CAP": f"{p}_CAP", "C": vd1,
                         "RTN": None}),
       what + ". UVLO unused: on VS (DS p.24). SLEEP unused: on EN (p.25). IMON, SLEEP_OV open (p.4, p.25). Exposed "
       "pad RTN soldered to a no-net island, never on GND, no vias (p.4, p.48 note 3)", mpn=LM749["mpn"],
       lcsc=LM749["lcsc"], ds=LM749["ds"])
    # the two FETs (DS p.26 fig. 9-1): 40 V, 2.3 mOhm max at Vgs 10 V, 3.7 at 125 C, 3.5 at 4.5 V (AON p.1-2); Vgs
    # +-20 V covers the 14-14.5 V gate drive (DS p.8-9; p.6 asks >= 15 V); 40 V with the TVS2200 on the input (DS p.33
    # asks 40 V with back-to-back TVS against reverse-battery transients; USB has no negative input: DESIGN_NOTES_revA.md, HotRod swap)
    IC("Q", f"q_{r}_dio", "cs_probe:NMOS_DFN8", "AON7140", FET33_FP,
       named("NMOS_DFN8", {"S": vin, "G": f"{p}_DG", "D": vd1}),
       "ideal-diode FET (DGATE): conducts forward, blocks reverse current within 0.95 us (DS p.9); its body diode "
       "feeds VS while off", **FET40)
    IC("Q", f"q_{r}_hs", "cs_probe:NMOS_DFN8", "AON7140", FET33_FP,
       named("NMOS_DFN8", {"S": vout, "G": f"{p}_HG", "D": vd2}),
       "load-switch FET (HGATE): off at reset, soft start, OV / breaker / short-circuit cut-off", **FET40)
    R(f"r_{r}_ef_sns", sns[0], vd1, vd2, "switch sense resistor, common drain to Q_hs drain (CS-); Kelvin taps for "
      "RSET, RISCP and CS- at its pads (DS p.26 fig. 9-1)", **sns[1])
    R(f"r_{r}_set", "49.9R", vd1, f"{p}_CSP", "RSET, VS to CS+: 50-100 Ohm (DS p.31); sets ILIM with RILIM (eq. 3, "
      "p.19)", mpn="0402WGF499JTCE", lcsc="C25120")                              # Basic, 1,470,596
    C(f"c_{r}_csp", "10nF 50V", f"{p}_CSP", vd2, "CCS+, CS+ to CS- (DS p.26 fig. 9-1): 0.5 us with RSET",
      mpn="CL05B103KB5NNNC", lcsc="C15195")                                       # Basic, 6,711,940
    R(f"r_{r}_iscp", riscp[0], vd1, f"{p}_ISCP", "RISCP, common drain to ISCP: short-circuit level "
      "(10.5 uA x RISCP + 20 mV) / RSNS (eq. 6, DS p.22)", **riscp[1])
    C(f"c_{r}_iscp", "10nF 50V", f"{p}_ISCP", vd2, "CISCP, ISCP to CS-: SCP deglitch RISCP x 10 nF (DS p.23 fig. 8-7; "
      "rides through J4 hot-plug spikes)", mpn="CL05B103KB5NNNC", lcsc="C15195")
    C(f"c_{r}_vs", "100nF 50V", vd1, GND, "CVS at the VS pin (DS p.4); 50 V 0603 for the DC bias", fp=C0603,
      mpn="CC0603KRX7R9BB104", lcsc="C14663")                                    # Basic, 42,893,771
    C(f"c_{r}_cap", "100nF 50V", f"{p}_CAP", vd1, "CCAP, CAP to VS: >= 10 x (Ciss1 + Ciss2) = 67 nF (DS p.31, AON p.2 "
      "Ciss 3.35 nF); 0.42 ms gate-drive start (eq. 1, p.17)", fp=C0603, mpn="CC0603KRX7R9BB104", lcsc="C14663")
    R(f"r_{r}_rg", "1k", f"{p}_HG", f"{p}_DVDT", "RG, gate to Cdvdt: fast turn-off (DS p.19 'R1'); <= 43 mA from "
      "Cdvdt into the 128 mA HGATE sink (p.9)", mpn="0402WGF1001TCE", lcsc="C11702")
    C(f"c_{r}_dvdt", "27nF 50V", f"{p}_DVDT", GND, "Cdvdt: output slew 55 uA / 27 nF = 2.0 V/ms (1.3-3.1 with +-10 % C; "
      "DC bias raises it near the top; eq. 2, DS p.19; I_HGATE p.9); 50 V: it sits at OUT + 14.5 V", fp=C0603, mpn="CC0603KRX7R9BB273", lcsc="C107086")
    R(f"r_{r}_ilm", rilim[0], f"{p}_ILM", GND, "RILIM: breaker level 12 x RSET / (RSNS x RILIM) (eq. 3, DS p.19)",
      **rilim[1])
    C(f"c_{r}_itimer", "120nF 25V", f"{p}_ITIMER", GND, "CTMR: breaker delay 1.2 x C / 82.3 uA = 1.75 ms (eq. 4, DS "
      "p.20), FLT warning at 0.9 x that (p.21), auto-retry 22.7e6 x C = 2.7 s (eq. 5)", mpn="TCC0402X7R124K250AT",
      lcsc="C5448880")                                                            # Extended, 121,095
    if latch:
        R(f"r_{r}_latch", "100k", f"{p}_ITIMER", GND, "breaker latch-off (DS p.21 fig. 8-5): EN low resets it",
          mpn="0402WGF1003TCE", lcsc="C25741")
    if ov:
        R(f"r_{r}_ov_t", ov[0][0], f"{p}_OV_SW", f"{p}_OVLO", "OV ladder from SW (A, switched off with EN: no drain "
          "while off, DS p.24): trips 0.6 V x 37.4 = 22.4 V, releases 0.55 x 37.4 = 20.6 V (DS p.7)", **ov[0][1])
        R(f"r_{r}_ov_b", ov[1][0], f"{p}_OVLO", GND, "OV ladder 123k, TI's ~120k guide (p.33): a 1 uA OV leak "
          "shifts it 0.6 % (200 nA max, p.7); 162 uA at 20 V", **ov[1][1])
    R(f"r_{r}_en", "1k", en_req, en_f, f"enable request from {en_src} to EN and SLEEP", mpn="0402WGF1001TCE", lcsc="C11702")
    R(f"r_{r}_en_pd", en_pd[0], en_f, GND, "switch off at power-up and reset (EN below 0.41 V, DS p.7)", **en_pd[1])
    R(f"r_{r}_flt_pu", "100k", flt, "3V3", "own FLT pull-up (FLT 70 V open drain, 10 mA max, DS p.5); the bring-up "
      "probe point for FLT with EN low", mpn="0402WGF1003TCE", lcsc="C25741")
    IC("Q", f"q_{r}_flt", "Transistor_FET:AO3400A", "AO3400A", SOT23, {"1": en_f, "2": flt, "3": "OUT_FAULT_N"},
       "FLT to the shared fault line only while this switch is enabled: gate = EN node (3.3 V on), source = FLT; off, "
       "Vgs = 0 and the body diode is reverse biased, so FLT low cannot reach OUT_FAULT_N", **NFET)
    if start_diode:
        D(f"d_{r}_start", "DNP" if start_diode == "dnp" else "BAT54WS", vd1, vin, SOD323, "VS start-up floor: A - 0.3 V "
          "instead of A - 0.6 V before Q_dio turns on (VS 3.0 V min, DS p.6)", lib="Device:D_Schottky",
          mpn="BAT54WS", lcsc="C3040452", dnp=start_diode == "dnp")               # Extended, 107,520


SHUNT_5M = ("5m 1%", dict(fp="Resistor_SMD:R_1206_3216Metric", mpn="RLM12FTCMR005", lcsc="C316225"))   # 1 W, 161,401
RILIM_6A4 = ("18.7k", dict(mpn="0402WGF1872TCE", lcsc="C11476"))      # Extended, 14,217 (0603 C22893: 62,142)
RISCP_10A9 = ("3.3k", dict(mpn="0402WGF3301TCE", lcsc="C25890"))       # Basic, 1,728,026
OV_22V = (("120k", dict(fp=R0603, mpn="0603WAF1203T5E", lcsc="C25808")),       # Basic, 1,146,785 (0402 C25750: Ext.)
          ("3.3k", dict(mpn="0402WGF3301TCE", lcsc="C25890")))



def button(role, net, label, desc):
    IC("SW", role, SW["sym"], label, SW["fp"], named("SW_TS1187A", {"A": net, "B": net, "C": GND, "D": GND}), desc,
       mpn=SW["mpn"], lcsc=SW["lcsc"])


# ======================================================================================== own USB-C (charging, S3 USB)
group("usb_own")
IC("J", "j_usb", "cs_probe:USB_C_16P", "USB-C (own)", "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
   named("USB_C_16P", {"GND": GND, "VBUS": "VBUS_OWN_IN", "CC1": "OWN_CC1", "CC2": "OWN_CC2", "DP1": "OWN_DP",
                       "DP2": "OWN_DP", "DN1": "OWN_DN", "DN2": "OWN_DN", "SBU1": None, "SBU2": None, "SHIELD": GND}),
   "The probe's own USB-C: charging and the S3's native USB (flashing, console). A sink only (5.1k Rd). VBUS goes "
   "through the over-voltage switch (u_own_ovp, q_own_ovp, at the end of this file) to VBUS_OWN",
   mpn="TYPE-C-31-M-12", lcsc="C165948")
R("r_own_cc1", "5.1k", "OWN_CC1", GND, "CC1 Rd: sink, 5 V only")
R("r_own_cc2", "5.1k", "OWN_CC2", GND, "CC2 Rd")
IC("U", "u_own_esd", "cs_probe:USBLC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
   named("USBLC6", {"IO1": "OWN_DP", "IO2": "OWN_DN", "GND": GND, "VBUS": "3V3"}),
   "ESD on the own port's data pair (its VBUS pin on 3V3: it breaks down at 6 V)", mpn="USBLC6-2SC6", lcsc="C7519")
R("r_s3_dp", "22R", "OWN_DP", "S3_USB_DP", "USB series (Espressif), at the module")
R("r_s3_dn", "22R", "OWN_DN", "S3_USB_DN", "USB series")

# ======================================================================================== charger (BQ25619, as cs_cam)
group("charger")
# BQ25619 (DS SLUSDF8F) replaces the BQ25628, a TI HotRod part (the owner 2026-10-26); the same part, land and driver as
# cs_cam. It keeps I2C 0x6A, the QON wake from ship mode and the hold-OK reset (with USB in too once firmware sets
# BATFET_RST_WVBUS, DS p25). It has no ILIM pin and no TS_BIAS pin: the input limit is PSEL (500 mA at every plug-in,
# DS p18) and then the IINDPM register, which firmware keeps at 1.4 A or less because the SW output is rated 1.8 A
# (DS p7); the TS network runs from REGN (DS p5). VBUS abs max is 22 V (DS p7), so J1 now has an over-voltage switch.
IC("U", "u_chg", "cs_probe:BQ25619", "BQ25619RTWR", "Package_DFN_QFN:Texas_RTW_WQFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm",
   named("BQ25619", {"VAC": "VBUS_OWN", "PSEL": "CHG_PSEL", "PMID_GOOD": None, "STAT": "CHG_STAT_N", "SCL": "I2C_SCL",
                     "SDA": "I2C_SDA", "INT": "PWR_INT", "NC": None, "CE": "CHG_CE_N", "BATSNS": "CHG_BATSNS",
                     "TS": "TS", "QON": "CHG_QON", "BAT": "VBAT", "SYS": "VSYS", "GND": GND, "SW": "CHG_SW",
                     "BTST": "CHG_BTST", "REGN": "REGN", "PMID": "PMID", "VBUS": "VBUS_OWN", "EP": GND}),
   "1S NVDC charger, I2C 0x6A (DS p32). VAC tied to VBUS (DS p5). Firmware: ICHG 1.02 A, SYS_MIN 3.2 V, watchdog "
   "off, VAC OVP 6.4 V, IINDPM <= 1.4 A after every plug-in and before EN_HIZ is cleared, BATFET_RST_WVBUS 1. "
   "PMID_GOOD (open drain, drives an optional external PMID PFET, DS p5) unused. BATSNS: through r_batsns (0R, at the end of this file) from R11's VBAT pad, the cell end of VBAT "
   "(DS p5, p21)",
   mpn="BQ25619RTWR", lcsc="C2864534")
C("c_chg_vbus", "1uF 50V", "VBUS_OWN", GND, "VBUS at the pin (DS p6: 1 uF, as close as possible)", fp=C0603)
C("c_pmid", "10uF 25V", "PMID", GND, "PMID, closest to the pins (DS p7: 10 uF; p5: 1 uF on VBUS, the rest on PMID)",
  fp=C0805)
C("c_pmid_hf", "100nF 50V", "PMID", GND, "PMID HF")
C("c_btst", "47nF 50V", "CHG_BTST", "CHG_SW", "bootstrap 47 nF (DS p5) (0402: it sits in the fan of 0.5 mm pins; "
  "JLC stock 2026-10-26)", mpn="0402B473K500NT", lcsc="C82219")
C("c_regn", "4.7uF 16V", "REGN", GND, "REGN 4.7 uF, 10 V or more (DS p5)", fp=C0603)
L("l_chg", "1uH FXL0420-1R0-M", "CHG_SW", "VSYS", "Inductor_SMD:L_Changjiang_FXL0420",
  "charger buck inductor 1 uH (DS p7: 1-2.2 uH; p48: 1 uH)", mpn="FXL0420-1R0-M", lcsc="C167203")
C("c_sys1", "10uF 25V", "VSYS", GND, "SYS (DS p5: 10 uF min, close to SYS)", fp=C0805)
C("c_sys2", "10uF 25V", "VSYS", GND, "SYS", fp=C0805)
C("c_bat", "10uF 25V", "VBAT", GND, "BAT (DS p5: 10 uF close to BAT)", fp=C0805)
R("r_psel", "10k", "CHG_PSEL", "REGN", "PSEL high: 500 mA input limit at every plug-in (DS p18 table 7-1); REGN is "
  "up before the input-type detection reads PSEL (DS p17). Firmware then raises IINDPM, at most 1.4 A. Takes R5, the "
  "BQ25628's ILIM resistor")
R("r_ts1", "5.23k", "REGN", "TS", "TS network for a 103AT NTC, biased from REGN (JEITA): DS p24 works out 5.3k / "
  "31.14k for 0-60 C; this pair trips at -0.2 C and 60.3 C (DS p11 thresholds)")
R("r_ts2", "30.1k", "TS", GND, "TS network")
IC("TH", "th_bat", "Device:Thermistor_NTC", "10k B3380", "Resistor_SMD:R_0603_1608Metric", {"1": "TS", "2": GND},
   "board NTC beside the battery connector (packs with a 2-wire lead have no NTC): JEITA charge window",
   mpn="NCP18XH103F03RB", lcsc="C13564")
R("r_ce", "100k", "CHG_CE_N", GND, "CE low = charging enabled (DS p5); it starts at 340 mA (DS p20) until firmware "
  "sets ICHG")
LED("d_chg", "red", "CHG_STAT_N", "CHG_LED_A", desc="charging LED (STAT open drain: low while charging, 1 Hz blink "
    "on a fault, DS p5)", mpn="KT-0603R", lcsc="C2286")
R("r_chg_led", "2.2k", "VSYS", "CHG_LED_A", "charge LED ~0.6 mA (STAT sinks up to 6 mA, DS p7)")
# QON wakes the board from ship mode: the OK button (sw_ok) sits straight between QON and GND, so a press puts 0 V on
# QON (review 2026-11-13, C12: through a Schottky it sat one diode drop up, and the datasheet gives its logic inputs a
# 0.4 V low level, with none stated for QON itself). The S3's
# OK input reaches the button through the Schottky pair (both halves in parallel, anodes on the S3's pin, cathode on
# QON): a press pulls the pin to about 0.3 V (0.33 mA from its 10k pull-up), and with the button open the diodes
# block, so the S3's 3.3 V pin never sees QON's internal pull-up (200 kOhm to BAT, clamped at 6.5 V: DS p5). Waking
# with QON sets EN_HIZ, so firmware clears it (DS p25). Holding OK for 8-12 s (tQON_RST, DS p13) resets the whole
# board, with USB plugged in too once BATFET_RST_WVBUS is set (DS p25): the hardware reset of last resort.
IC("D", "d_qon", "cs_probe:BAT54C", "BAT54C", SOT23, named("BAT54C", {"A1": "BTN_OK_N", "A2": "BTN_OK_N", "K": "CHG_QON"}),
   "S3 OK input to the OK button on QON: both anodes on the S3's pin, the cathode on QON, so the pin reads the "
   "press and never sees QON's pull-up to the battery", mpn="BAT54C,215", lcsc="C37704")
TP("tp_qon", "CHG_QON", "QON")

# ======================================================================================== battery
group("battery")
IC("J", "j_bat", "cs_probe:JST_PH_2", "LiPo 1S", "Connector_JST:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal",
   named("JST_PH_2", {"1": "BAT_CONN", "2": GND, "MP": GND}),
   "1S LiPo 1500-2000 mAh with its own protection board, 2.0 mm PH-style plug (pin 1 +). Packs come in both "
   "polarities: Q below blocks a reversed one", mpn="S2B-PH-SM4-TB(LF)(SN)", lcsc="C295747")
IC("F", "f_bat", "Device:Fuse", "3A 0451003.MRL", "Fuse:Fuse_Littelfuse-NANO2-451_453", {"1": "BAT_CONN", "2": "BAT_F"},
   "battery fuse, Nano2 3 A (1.2 A peaks)", mpn="0451003.MRL", lcsc="C13982")
IC("Q", "q_bat_rev", "Transistor_FET:AO3401A", "AO3401A", SOT23, {"1": "BAT_REV_G", "2": "VBAT_P", "3": "BAT_F"},
   "reversed-pack block: P-FET with its body diode toward the board, on (gate at GND) for a correctly fitted pack",
   **PFET)
R("r_bat_rev", "100k", "BAT_REV_G", GND, "P-FET gate to GND")
# R11 was the 0R whole-board link; it is now the 5 mOhm shunt the INA226 at 0x45 reads (u_bat_ina, at the end of this
# file). Lifting it still lets a PPK2 go in series. A 2-terminal 1206: the Kelvin legs (r_bat_snsp / r_bat_snsn) and
# the charger's BATSNS link (r_batsns) leave the inner edges of its pads (placement.py pre-links).
R("r_bat_shunt", "5m 1%", "VBAT_P", "VBAT", "battery shunt 5 mOhm 1 %, 1 W at 70 C (Vishay WSLP DS p1): 2 A = 10 mV "
  "and 20 mW, a 10 A peak 0.5 W", fp=R1206, mpn="WSLP12065L000FEA", lcsc="C844909")
IC("U", "u_gauge", "cs_probe:MAX17048", "MAX17048G+T10", "Package_DFN_QFN:TDFN-8-1EP_2x2mm_P0.5mm_EP0.8x1.2mm",
   named("MAX17048", {"CTG": GND, "CELL": "VBAT", "VDD": "VBAT", "GND": GND, "ALRT": "PWR_INT", "QSTRT": GND,
                      "SCL": "I2C_SCL", "SDA": "I2C_SDA", "EP": GND}), "fuel gauge, I2C 0x36, ALRT on PWR_INT",
   mpn="MAX17048G+T10", lcsc="C2682616")
C("c_gauge", "100nF", "VBAT", GND, "gauge VDD")

# ======================================================================================== 3V3 buck-boost (TPS63020)
group("rail_3v3")
link("lk_vsys_bb", "VSYS", "VSYS_BB", "VSYS -> 3V3 converter input current", fp=R1206, mpn="CRCW12060000Z0EAHP",
     lcsc="C844862")
IC("U", "u_3v3", "cs_probe:TPS63020", "TPS63020DSJR", "Package_DFN_QFN:DFN-14-1EP_3x4mm_P0.5mm_EP1.7x3.3mm",
   named("TPS63020", {"VINA": "VSYS_BB", "GND": GND, "FB": "FB_3V3", "VOUT": "3V3", "L2": "BB_L2", "L1": "BB_L1",
                      "VIN": "VSYS_BB", "EN": "VSYS_BB", "PS/SYNC": "BB_PS", "PG": "PG_3V3", "PGND": GND}),
   "3V3 buck-boost, 2 A in boost from 2.5 V. Forced PWM by default (review 2026-11-13, C3): PS/SYNC is pulled up to "
   "3V3 (r_bb_ps_pu, at the end of this file; high = power save off, 1.2 V min, DS 6.5), so 3V3 no longer steps by the "
   "2.5-3.5 % of power-save mode (DS 7.4.4) as the load crosses about 100 mA. Expander 0x21 P3 can pull it low for "
   "power save in sleep; the pin is never left open (DS section 5). Always on: the board is off only in the "
   "charger's ship mode. Replaces the TPS63802, a TI HotRod part (the owner 2026-10-26); KiCad's stock DFN-14 3 x 4 mm "
   "land, as every board. GND (pin 2) meets PGND at one point near pin 2 (DS p8)", mpn="TPS63020DSJR", lcsc="C15483")
L("l_3v3", "1.5uH FXL0420-1R5-M", "BB_L1", "BB_L2", "Inductor_SMD:L_Changjiang_FXL0420",
  "1.5 uH, 5 A / 6 A (TPS63020 DS p13 table 1, p16 table 4; peak 3.0 A at 2 A out from 2.5 V, DS eq 2 p14)",
  mpn="FXL0420-1R5-M", lcsc="C167205")
C("c_3v3_in1", "10uF 10V", "VSYS_BB", GND, "input (DS p13 figure 7: 2 x 10 uF)", fp=C0603)
C("c_3v3_in2", "10uF 10V", "VSYS_BB", GND, "input", fp=C0603)
C("c_3v3_o1", "22uF 6.3V", "3V3", GND, "output (DS p15: 3 x 22 uF; the third is c_3v3_o3)", fp=C0603)
C("c_3v3_o2", "22uF 6.3V", "3V3", GND, "output", fp=C0603)
C("c_3v3_hf", "100nF", "3V3", GND, "output HF")
# 0603 as before: 0.5 V x (1 + 1M / 180k) = 3.28 V (DS p15 table 3: 1M / 180k; VFB 495-505 mV, DS p6)
R("r_3v3_fbt", "1M", "3V3", "FB_3V3", "FB top: 3.28 V (DS table 3)", fp=R0603,
  mpn="0603WAF1004T5E", lcsc="C22935")       # Basic; JLC 5,584,643 live 2026-10-26 (the mirror showed no stock)
R("r_3v3_fbb", "180k", "FB_3V3", GND, "FB bottom (DS p15: about 200k; JLC stock 2026-10-26)", fp=R0603,
  mpn="0603WAF1803T5E", lcsc="C22827")
R("r_3v3_pg", "100k", "PG_3V3", "3V3", "PG pull-up (PG open drain, DS p4)")
TP("tp_pg3v3", "PG_3V3", "3V3 current limit (PG low at the inductor current limit, DS p10; not a voltage good)")

# ======================================================================================== AVDD (meter) and 1V1 (RP2350 core)
group("rails")
FB("fb_avdd", "120R@100MHz", "3V3", "AVDD_IN", "keeps the converters' ripple out of the meter",
   fp="Inductor_SMD:L_0603_1608Metric", mpn="BLM18PG121SN1D", lcsc="C14709")
C("c_avdd_in", "4.7uF 10V", "AVDD_IN", GND, "AVDD LDO input", fp=C0603)
IC("U", "u_avdd", "cs_probe:ME6211", "ME6211C30M5G-N", "Package_TO_SOT_SMD:SOT-23-5",
   named("ME6211", {"VIN": "AVDD_IN", "VSS": GND, "CE": "AVDD_IN", "NC": None, "VOUT": "AVDD"}),
   "AVDD 3.0 V low-noise LDO: meter ADCs, buffers, ohms source (0.3 V under 3V3 so the 3V3 clamps protect it)",
   mpn="ME6211C30M5G-N", lcsc="C403651")
C("c_avdd_o1", "4.7uF 10V", "AVDD", GND, "AVDD output", fp=C0603)
C("c_avdd_o2", "100nF", "AVDD", GND, "AVDD HF")
TP("tp_avdd", "AVDD", "AVDD test pad")
# The RP2350's switching core regulator is not used (RP2350 DS 6.3.7, figure 24): its polarity-marked 3.3 uH inductor
# (AOTA-B201610S3R3-101-T) has 4 in stock at JLC and its layout is the most critical on the chip. An LDO feeds DVDD,
# VREG_FB goes to GND, VREG_LX is left open; VREG_VIN and VREG_AVDD stay powered for the reset and brown-out blocks.
# Firmware writes VREG.HIZ = 1 at start-up (the regulator draws ~400 uA until then).
IC("U", "u_1v1", "cs_probe:TLV743P", "TLV74311PDBVR", "Package_TO_SOT_SMD:SOT-23-5",
   named("TLV743P", {"IN": "3V3", "GND": GND, "EN": "3V3", "NC": None, "OUT": "1V1"}),
   "RP2350 DVDD 1.1 V, 300 mA (core ~20-60 mA: <= 0.13 W)", mpn="TLV74311PDBVR", lcsc="C485147")
C("c_1v1_in", "1uF 10V", "3V3", GND, "1V1 LDO input")
C("c_1v1_o", "4.7uF 10V", "1V1", GND, "1V1 output", fp=C0603)
TP("tp_1v1", "1V1", "1V1 test pad")

# ======================================================================================== ESP32-S3 (phone link, radios, UI)
group("mcu_s3")
S3 = {"GND": GND, "EPAD": GND, "3V3": "3V3_S3", "EN": "S3_EN",
      "IO0": "BTN_BACK_N", "IO1": "RP_RUN", "IO2": "LINK_IRQ", "IO3": "RP_SWDIO", "IO4": "LORA_BUSY", "IO5": "LORA_DIO1",
      "IO6": "LORA_NRST", "IO7": "CC_GDO2", "IO8": "S3_SDA", "IO9": "S3_SCL", "IO10": "LORA_NSS",
      "IO11": "SPI_MOSI_S", "IO12": "SPI_SCK_S", "IO13": "SPI_MISO", "IO14": "LCD_CS_N", "IO15": "CC_CS_N",
      "IO16": "CC_GDO0", "IO17": "BTN_UP_N", "IO18": "BTN_OK_N", "IO19": "S3_USB_DN", "IO20": "S3_USB_DP",
      "IO21": "LCD_DC", "IO35": None, "IO36": None, "IO37": None, "IO38": "BTN_DOWN_N", "IO39": "LINK_SCK",
      "IO40": "LINK_MOSI", "IO41": "LINK_MISO", "IO42": "LINK_CS_N", "TXD0": "S3_TXD0", "RXD0": "S3_RXD0",
      "IO45": "RP_SWCLK", "IO46": "LCD_BL", "IO47": "PWR_INT", "IO48": "LED_DATA"}
IC("U", "u_s3", "cs_probe:ESP32_S3_WROOM_1", "ESP32-S3-WROOM-1-N16R8", "cs_core:ESP32-S3-WROOM-1_NoVia", named("ESP32_S3_WROOM_1", S3),
   "Phone link (BLE), Wi-Fi/BLE scans, LoRa, CC1101, screen and buttons. PCB antenna at the board edge. "
   "IO35-37 belong to the octal PSRAM", mpn="ESP32-S3-WROOM-1-N16R8", lcsc="C2913202")
link("lk_3v3_s3", "3V3", "3V3_S3", "S3 module supply current")
C("c_s3_bulk", "22uF 6.3V", "3V3_S3", GND, "module 3V3 bulk (Espressif)", fp=C0603)
C("c_s3_hf", "100nF", "3V3_S3", GND, "module 3V3 HF")
R("r_s3_en", "10k", "3V3_S3", "S3_EN", "EN pull-up (Espressif RC)")
C("c_s3_en", "1uF", "S3_EN", GND, "EN delay")
button("sw_s3_rst", "S3_EN", "RESET", "S3 reset (EN)")
button("sw_back", "BTN_BACK_N", "BACK", "BACK button; held at reset = S3 download mode (IO0)")
R("r_back", "10k", "BTN_BACK_N", "3V3_S3", "IO0 pull-up (boots from flash)")
R("r_swclk_pd", "4.7k", "RP_SWCLK", GND, "IO45 strap low = 3.3 V flash and PSRAM (a high would select 1.8 V and the "
  "module would not boot); holds SWCLK low against the RP2350's pull-up")
R("r_lcd_bl_pd", "100k", "LCD_BL", GND, "IO46 strap low; backlight off at reset")
R("r_spi_sck_s", "33R", "SPI_SCK_S", "SPI_SCK", "radio/screen bus SCK series R at the S3")
R("r_spi_mosi_s", "33R", "SPI_MOSI_S", "SPI_MOSI", "radio/screen bus MOSI series R at the S3")
R("r_spi_miso", "100k", "SPI_MISO", "3V3", "MISO keeper (all CS high)")
R("r_pwr_int", "47k", "PWR_INT", "3V3", "shared open-drain interrupt: charger, gauge, INA226s, FUSB302B, TCA6408As")
# The S3's I2C pins (IO8 / IO9, S3_SDA / S3_SCL) go to the TCA9546A switch at the end of this file; I2C_SDA / I2C_SCL
# is its channel 0, the board's own eleven chips. 1.5k here (review 2026-11-13, C13; 4.7k before the review, 2.2k in
# its first round). Rise from 30 % to 70 %, taking 160 pF for the bus (270 mm of track, 15 vias and twelve pins come
# nearer 135 pF): the S3 side's 10k helps through the switch only up to its pass voltage (1.6-2.8 V, SCPS205B 6.5),
# 1.3k up to there and the board's 1.5k alone above it, 177-194 ns against the 300 ns that 400 kHz allows (2.2k gave
# 244-279 ns, too near the limit for a guessed capacitance). Firmware starts the bus at 100 kHz and bring-up measures
# the rise before 400 kHz is used. A low bit sinks 2.5 mA with the S3 side's 10k (2.7 mA with 3V3 at +5 %); every
# chip on the bus sinks 3 mA at 0.4 V.
R("r_i2c_sda", "1.5k", "I2C_SDA", "3V3", "I2C pull-up, the board's bus (switch channel 0)")
R("r_i2c_scl", "1.5k", "I2C_SCL", "3V3", "I2C pull-up, the board's bus (switch channel 0)")
R("r_link_cs", "10k", "LINK_CS_N", "3V3", "link CS idle high (S3 in reset)")
R("r_link_irq", "4.7k", "LINK_IRQ", GND, "link IRQ idle low (RP2350 in reset or its pin released: 8.2k or less to "
  "ground, RP2350 erratum E9; 0.7 mA when driven high)")
TP("tp_s3_txd", "S3_TXD0", "S3 UART0 TX (console)")
TP("tp_s3_rxd", "S3_RXD0", "S3 UART0 RX")
R("r_s3_rxd", "10k", "S3_RXD0", "3V3_S3", "UART0 RX idle high")
TP("tp_s3_en", "S3_EN", "S3 EN")
TP("tp_s3_io0", "BTN_BACK_N", "S3 IO0")

# ======================================================================================== RP2350B (capture, buses, meter, USB host)
group("mcu_rp")
RP = {"GND": GND, "IOVDD": "3V3", "DVDD": "1V1", "QSPI_IOVDD": "3V3", "USB_OTP_VDD": "3V3", "ADC_AVDD": "RP_ADC_AVDD",
      "VREG_VIN": "3V3", "VREG_AVDD": "RP_VREG_AVDD", "VREG_PGND": GND, "VREG_LX": None, "VREG_FB": GND,
      "XIN": "RP_XIN", "XOUT": "RP_XOUT", "SWCLK": "RP_SWCLK", "SWDIO": "RP_SWDIO", "RUN": "RP_RUN",
      "USB_DM": "RP_USB_DM", "USB_DP": "RP_USB_DP",
      "QSPI_SD0": "QSPI_SD0", "QSPI_SD1": "QSPI_SD1", "QSPI_SD2": "QSPI_SD2", "QSPI_SD3": "QSPI_SD3",
      "QSPI_SCLK": "QSPI_SCLK", "QSPI_SS": "QSPI_SS"}
for n in range(8):                                  # GPIO0-7: probe IO0-7 (A side of the bidirectional translators)
    RP[f"GPIO{n}"] = f"IO{n}_A"
for n in range(8, 16):                              # GPIO8-15: logic inputs 8-15 (input-only translator)
    RP[f"GPIO{n}"] = f"LA{n}_A"
for n in range(16, 24):                             # GPIO16-23: direction of IO0-7 (high = drive the probe pin)
    RP[f"GPIO{n}"] = f"DIR{n - 16}"
RP.update({"GPIO24": "LINK_MOSI", "GPIO25": "LINK_CS_N", "GPIO26": "LINK_SCK", "GPIO27": "LINK_MISO",  # SPI1 slave
           "GPIO28": "LINK_IRQ", "GPIO29": "PEN_BTN", "GPIO30": "PT_EN", "GPIO31": "PD_TAP_EN",
           "GPIO32": "MADC_DOUT", "GPIO33": "MADC_CS_N", "GPIO34": "MADC_SCK", "GPIO35": "MADC_DIN",      # SPI0 ADS1220
           "GPIO36": "SADC_CS_N", "GPIO37": "SADC_SCK", "GPIO38": "SADC_SDO", "GPIO39": "OHM_EN",
           "GPIO40/ADC0": "RFDET_OUT", "GPIO41/ADC1": "PEN_LED", "GPIO42/ADC2": "VIO_MON", "GPIO43/ADC3": "PT_VBUS_MON",
           "GPIO44/ADC4": "PEN_AUX", "GPIO45/ADC5": "BUZZER", "GPIO46/ADC6": "OHM_SNS_EN", "GPIO47/ADC7": "OUT_FAULT_N"})
# GPIO46 was freed when the target supply's set point moved from its PWM to DAC channel C (review 2026-11-13, C4); it
# now switches the ohms sense relay (the parts at the end of this file). An ordinary digital pin with the ADC input
# as its second use (RP2350 datasheet, pin 57 of the QFN-80: reset state pull-down)
IC("U", "u_rp", "cs_probe:RP2350B", "RP2350B", "Package_DFN_QFN:QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm",
   named("RP2350B", RP), "Capture (PIO, 16 channels), bus engine, meter ADCs, target supply, USB host for the "
   "pass-through. Core regulator unused: DVDD from the 1V1 LDO", mpn="RP2350B", lcsc="C42415655")
for k in range(8):                                  # 8 IOVDD pins (5, 15, 24, 29, 41, 50, 60, 76)
    C(f"c_rp_io{k}", "100nF", "3V3", GND, "IOVDD decoupling, one per pin")
for k in range(3):                                  # 3 DVDD pins (10, 32, 51)
    C(f"c_rp_dv{k}", "100nF", "1V1", GND, "DVDD decoupling, one per pin")
C("c_rp_qspi", "100nF", "3V3", GND, "QSPI_IOVDD and USB_OTP_VDD (shared, as the RP2350 minimal design)")
C("c_rp_vin", "4.7uF 10V", "3V3", GND, "VREG_VIN", fp=C0603)
R("r_rp_vreg_avdd", "33R", "3V3", "RP_VREG_AVDD", "VREG_AVDD RC filter (minimal design: 33 R + 4.7 uF)")
C("c_rp_vreg_avdd", "4.7uF 10V", "RP_VREG_AVDD", GND, "VREG_AVDD RC filter", fp=C0603)
R("r_rp_adc_avdd", "33R", "3V3", "RP_ADC_AVDD", "ADC_AVDD filter")
C("c_rp_adc_avdd", "1uF 10V", "RP_ADC_AVDD", GND, "ADC_AVDD filter")
C("c_rp_bulk", "10uF 10V", "3V3", GND, "RP2350 3V3 bulk", fp=C0603)
# 12 MHz crystal exactly as the RP2350 hardware design guide (section 4): ABM8-272-T3, 15 pF, 1k in XOUT
IC("Y", "y_rp", "cs_probe:Crystal_4P", "12MHz ABM8-272-T3", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
   named("Crystal_4P", {"XTAL1": "RP_XIN", "XTAL2": "RP_XTAL2", "GND": GND}),
   "RP2350 12 MHz crystal, 10 pF load, 50 R ESR (the part the guide insists on)", mpn="ABM8-272-T3", lcsc="C20625731")
R("r_rp_xout", "1k", "RP_XOUT", "RP_XTAL2", "XOUT series R: limits crystal drive (guide R2)")
C("c_rp_xin", "15pF 50V", "RP_XIN", GND, "load cap (guide C3)")
C("c_rp_xout", "15pF 50V", "RP_XTAL2", GND, "load cap (guide C4)")
IC("U", "u_rp_flash", "cs_probe:W25Q128JV", "W25Q128JVSIQ", "Package_SO:SOIC-8_5.3x5.3mm_P1.27mm",
   named("W25Q128JV", {"/CS": "QSPI_SS", "DO(IO1)": "QSPI_SD1", "/WP(IO2)": "QSPI_SD2", "GND": GND,
                       "DI(IO0)": "QSPI_SD0", "CLK": "QSPI_SCLK", "/HOLD(IO3)": "QSPI_SD3", "VCC": "3V3"}),
   "RP2350 program flash 16 MB (and capture spill)", mpn="W25Q128JVSIQ", lcsc="C97521")
C("c_rp_flash", "100nF", "3V3", GND, "flash VCC")
button("sw_bootsel", "RP_BOOTSEL", "BOOTSEL", "RP2350 BOOTSEL (held at reset: USB boot on the pass-through OUT port)")
R("r_bootsel", "1k", "QSPI_SS", "RP_BOOTSEL", "BOOTSEL series R (minimal design)")
R("r_rp_run", "10k", "RP_RUN", "3V3", "RUN pull-up; the S3 holds the RP2350 in reset by driving IO1 low")
C("c_rp_run", "100nF", "RP_RUN", GND, "RUN power-on delay")
R("r_rp_dp", "22R", "RP_USB_DP", "RP_DP", "USB series R at the chip (guide: 27 R; 22 R is the JLC Basic value, fine at full speed)")
R("r_rp_dm", "22R", "RP_USB_DM", "RP_DM", "USB series R at the chip")
R("r_ohm_en_pd", "4.7k", "OHM_EN", GND, "ohms source off at reset and with the pin released (8.2k or less to ground, "
  "RP2350 erratum E9); the pin drives 0.7 mA here and 8.8 mA into the relay LED: firmware sets its 12 mA drive")
for net, what in (("RP_SWCLK", "SWCLK"), ("RP_SWDIO", "SWDIO"), ("RP_RUN", "RUN"), ("QSPI_SS", "QSPI_SS (BOOTSEL)")):
    TP(f"tp_rp_{net.lower()}", net, f"RP2350 {what}")
# the three spare pins now run the probe pen socket (2026-10-25); their pads keep their roles
for role, net, what in (("tp_rp_rp_adc4", "PEN_AUX", "ADC4: pen aux input"), ("tp_rp_rp_adc1", "PEN_LED", "GPIO41: pen LED"),
                        ("tp_rp_rp_gpio29", "PEN_BTN", "GPIO29: pen button")):
    TP(role, net, f"RP2350 {what}")

# ======================================================================================== USB-C pass-through (J3 in -> J4 out)
group("usb_pt")
# Power flows one way only, J3 -> over-voltage cut-off (PTI_VBUS -> PT_VIN, opens above about 23 V: the parts at the
# end of this file, review 2026-11-13 C2) -> LM74900 switch (off at reset, OV 22.4 V, breaker 6.4 A, reverse
# blocking) -> 10 mOhm -> J4, metered by
# an INA226. CC1/CC2 run straight J3 <-> J4 (USB 2.0 only); the FUSB302B taps them through a TPD6S300 (its CC pins are
# 6 V parts; the TPD6S300 opens at ~6 V), powered from an RP2350 pin only after firmware clears the FUSB302's power-up
# Rd. D+/D- of J4 go through a 2:1 mux to J3 (default, S pulled low) or the RP2350's USB host. Two USB-C receptacles in
# series only pass PD/CC when both plugs sit the same way round: the FUSB302 sees which CC carries the source and
# firmware asks for a plug to be flipped. Host mode powers the device from J3's source (no 5 V rail on this board).
PT_USB = dict(mpn="TYPE-C-31-M-12A", lcsc="C5337088")
for role, label, vb, dp, dn, what in (
        ("j_pt_in", "USB-C IN", "PTI_VBUS", "PTI_DP", "PTI_DN", "input (charger / PC), 6 A. Its VBUS pins are the net "
         "PTI_VBUS, which only parts rated for a 48 V charger touch (the cut-off switch at the end of this file); the "
         "board uses up to 20 V from it"),
        ("j_pt_out", "USB-C OUT", "PT_VOUT", "PT_DP", "PT_DM", "output (device under test), 6 A, 20 V")):
    IC("J", role, "cs_probe:USB_C_16P", label, "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
       named("USB_C_16P", {"GND": GND, "VBUS": vb, "CC1": "PT_CC1", "CC2": "PT_CC2", "DP1": dp, "DP2": dp,
                           "DN1": dn, "DN2": dn, "SBU1": None, "SBU2": None, "SHIELD": GND}),
       f"pass-through {what}", **PT_USB)
for role, net, where in (("d_pt_tvs_in", "PT_VIN", "behind J3's cut-off switch: the most it is held at is the 23.5 V "
                          "the cut-off lets through, 24.1 V while a source ramps past that (its breakdown starts at "
                          "24.6 V), and it takes the spike that passes in the microseconds the cut-off needs to open"),
                         ("d_pt_tvs_out", "PT_VOUT", "at J4, a connector too (ESD, a back-feeding device)")):
    IC("D", role, "cs_probe:TVS_DRV", "TVS2200DRVR", "cs_core:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm_cs",
       named("TVS_DRV", {"IN": net, "GND": GND}),
       f"{net} flat clamp: 22 V standoff, 28 V clamp at 40 A (the switch FETs are 40 V, AON7140 p.1); {where}",
       mpn="TVS2200DRVR", lcsc="C523793")
C("c_pt_in", "1uF 50V", "PT_VIN", GND, "switch input A: >= 0.1 uF (LM74900 DS p.6, p.31)", fp=C0603)
lm74900_cell("pt", "u_pt_ef", "PT_VIN", "PT_VEF", "PT_EN", "PT_EN_F", "RP2350 GPIO30", SHUNT_5M, RILIM_6A4, RISCP_10A9, OV_22V,
             "pass-through switch (J3 -> J4): off at reset, reverse blocking, OV 22.4 V (21.4-24.0), breaker 6.4 A "
             "(5.1-7.6) after 1.75 ms, short circuit 10.9 A (9.7-12.7) through a 33 us filter, auto-retry 2.7 s; "
             "its own 5 mOhm, so the 10 mOhm shunt and the INA226 at 0x41 stay as they are", en_pd=EN_PD_RP)

D("d_pt_neg", "SS34", "PT_VEF", GND, "Diode_SMD:D_SMA", "negative-spike clamp at the switch output (LM74900 OUT -1 V "
  "min, DS p.5), also guards the INA226 inputs", lib="Device:D_Schottky", mpn="SS34", lcsc="C8678")
R("r_pt_shunt", "10m 1%", "PT_VEF", "PT_VOUT", "pass-through shunt 10 mOhm 3 W (5 A = 50 mV, 0.25 W)",
  fp="Resistor_SMD:R_2512_6332Metric", mpn="HoJLR2512-3W-10mR-1%", lcsc="C2903468")
C("c_pt_out", "1uF 50V", "PT_VOUT", GND, "J4 VBUS (USB allows <= 10 uF at a source)", fp=C0603)
IC("U", "u_pt_ina", "cs_probe:INA226", "INA226AIDGSR", "Package_SO:MSOP-10_3x3mm_P0.5mm",
   named("INA226", {"A1": GND, "A0": "3V3", "ALERT": "PWR_INT", "SDA": "I2C_SDA", "SCL": "I2C_SCL", "VS": "3V3",
                    "GND": GND, "VBUS": "PT_VOUT", "IN-": "PT_SNSN", "IN+": "PT_SNSP"}),
   "pass-through volts/amps/watts, I2C 0x41 (A0 = VS). ALERT at 5.5 A (55 mV on the 10 mOhm shunt): firmware drops PT_EN, signed and logged, since the LM74900 breaker lets up to 7.6 A pass before it trips", mpn="INA226AIDGSR", lcsc="C49851")
C("c_pt_ina", "100nF", "3V3", GND, "INA226 VS")
R("r_pt_snsp", "10R", "PT_VEF", "PT_SNSP", "INA226 IN+ filter, Kelvin from the shunt pad (TI: 10 R max)")
R("r_pt_snsn", "10R", "PT_VOUT", "PT_SNSN", "INA226 IN- filter, Kelvin from the shunt pad")
C("c_pt_sns", "100nF 50V", "PT_SNSP", "PT_SNSN", "INA226 differential filter (80 kHz)", fp=C0603)
R("r_pt_mon_t", "150k", "PTI_VBUS", "PT_VBUS_MON", "J3 VBUS, ahead of the cut-off switch, to the RP2350 ADC: 1/16, so "
  "a 48 V charger at 50.4 V reads 3.15 V (the pin's limit is 3.3 V; 100k gave 4.4 V). 0603: 47 V across it (75 V "
  "part), 15 mW", fp=R0603)
R("r_pt_mon_b", "10k", "PT_VBUS_MON", GND, "J3 VBUS monitor divider (firmware: x 16)")
C("c_pt_mon", "10nF 50V", "PT_VBUS_MON", GND, "monitor filter (9.4k x 10 nF = 94 us)")
# CC tap
for n in (1, 2):
    D(f"d_pt_cc{n}", "SD24C", f"PT_CC{n}", GND, "Diode_SMD:D_SOD-323", f"CC{n} ESD, 24 V working (survives a CC-VBUS "
      "short); one per CC net (capacitance budget)", lib="Device:D_TVS", mpn="SD24C-01FTG", lcsc="C207246")
IC("U", "u_pd_prot", "cs_probe:TPD6S300", "TPD6S300RUKR",
   "Package_DFN_QFN:Texas_RUK0020B_WQFN-20-1EP_3x3mm_P0.4mm_EP1.7x1.7mm",
   named("TPD6S300", {"C_SBU1": None, "C_SBU2": None, "VBIAS": "PD_VBIAS", "C_CC1": "PT_CC1", "C_CC2": "PT_CC2",
                      "RPD_G2": GND, "RPD_G1": GND, "GND": GND, "FLT": "OUT_FAULT_N", "VPWR": "PD_TAP_EN",
                      "CC2": "PD_CC2", "CC1": "PD_CC1", "SBU2": None, "SBU1": None, "NC16": GND, "NC17": GND,
                      "D2": None, "D1": None, "EP": GND}),
   "CC tap protector: the FUSB302 sees the pass-through CC only while the RP2350 powers VPWR; opens at 5.75-6.2 V",
   mpn="TPD6S300RUKR", lcsc="C2649810")
C("c_pd_vbias", "100nF 50V", "PD_VBIAS", GND, "TPD6S300 VBIAS (ESD support, >= 35 V)", fp=C0603)
C("c_pd_vpwr", "1uF 10V", "PD_TAP_EN", GND, "TPD6S300 VPWR (135 uA max, fed from an RP2350 pin)")
R("r_pd_tap_pd", "4.7k", "PD_TAP_EN", GND, "CC tap open at reset and with the pin released (8.2k or less to ground, "
  "RP2350 erratum E9); 0.84 mA from the pin with the TPD6S300's 135 uA")
IC("U", "u_pd", "cs_probe:FUSB302B", "FUSB302BMPX", "Package_DFN_QFN:WQFN-14-1EP_2.5x2.5mm_P0.5mm_EP1.45x1.45mm",
   named("FUSB302B", {"CC1": "PD_CC1", "CC2": "PD_CC2", "VBUS": "PD_VBUS", "VDD": "3V3", "INT_N": "PWR_INT",
                      "SCL": "I2C_SCL", "SDA": "I2C_SDA", "GND": GND, "VCONN": "PD_VCONN", "EP": GND}),
   "PD sniff / request on the pass-through, I2C 0x22. VBUS pin (28 V abs max, 21 V operating) on PD_VBUS: PT_VIN "
   "through 4.7k with a 24 V Zener (r_pd_vbus, d_pd_vbus at the end of this file), so the 28.4 V clamp level of "
   "PT_VIN cannot reach it. VCONN unused (cap only, VCONN switches kept off). Its CC "
   "receiver caps are left off: the line already carries both ends' caps", mpn="FUSB302BMPX", lcsc="C132291")
C("c_pd_vdd1", "100nF", "3V3", GND, "FUSB302 VDD")
C("c_pd_vdd2", "1uF 10V", "3V3", GND, "FUSB302 VDD")
C("c_pd_vconn", "100nF", "PD_VCONN", GND, "FUSB302 VCONN decoupling (VCONN not sourced)")
# data
IC("U", "u_pt_mux", "cs_probe:TS3USB221A", "TS3USB221ARSER", "Package_DFN_QFN:Texas_UQFN-10_1.5x2mm_P0.5mm",
   named("TS3USB221A", {"1D+": "PTI_DP", "1D-": "PTI_DN", "2D+": "RP_DP", "2D-": "RP_DM", "GND": GND, "OE": GND,
                        "D-": "PT_DM", "D+": "PT_DP", "S": "USB_SEL", "VCC": "3V3"}),
   "J4 data to J3 (S low, the default) or the RP2350 USB host; open with the board off", mpn="TS3USB221ARSER",
   lcsc="C128396")
C("c_pt_mux", "100nF", "3V3", GND, "mux VCC")
for role, a, b in (("u_pt_esd_in", "PTI_DP", "PTI_DN"), ("u_pt_esd_out", "PT_DP", "PT_DM")):
    IC("U", role, "cs_probe:USBLC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
       named("USBLC6", {"IO1": a, "IO2": b, "GND": GND, "VBUS": "3V3"}),
       "pass-through data ESD (VBUS pin on 3V3, never the 20 V VBUS)", mpn="USBLC6-2SC6", lcsc="C7519")
R("r_out_fault", "10k", "OUT_FAULT_N", "3V3", "output fault line, open drain: U12 FLT and the three LM74900 "
  "switches, each through its EN-gated AO3400A")

# ======================================================================================== bench supply (0.8-20 V, set current)
group("bench")
# The owner 2026-10-25 ("Rev A now"): a set-voltage, set-current output for powering boards under test, fed from USB-C IN
# (J3, PT_VIN). The FUSB302B asks J3's charger for up to 20 V (firmware, only while J4 is empty). PT_VIN -> LM74900
# switch (off at reset, soft start: the USB sink-capacitance limit; OV 22.4 V; breaker 6.4 A) -> LM5175 four-switch
# buck-boost (HotRod swap 2026-10-26: TI controller, four AON7262E, 8 mOhm sense; 0.8-20 V, 5.3 mV and 2.5 mA set
# steps, up to 6.35 A) -> 10 mOhm shunt r_bn_shunt (an INA240 for the current loop, the INA226 at 0x44 for readings) -> uA
# range -> XT30 socket. COM / XT30 - is board ground. Set points: an MCP4728 DAC at 0x60 feeds two integrators
# (voltage on BN_OUT1, current on the INA240) that inject into the LM5175 FB divider through a diode-OR; code 0 is
# 0 V and no current. SS is never driven (HDRV2 stays off while SS < 0.8 V, SNVSA37A p.15, p.18). Off at power-up and
# at every reset of the S3 (review 2026-11-13, C6): the expanders' pins are inputs at power-up and whenever EXP_RST_N
# goes low (the S3's EN, or the watchdog within 2.24 s of the last kick), so pull-downs hold both input switches
# (0x20 P5 / P6) and the converter's EN (0x21 P1) off, and the DAC loads its set points from its EEPROM (voltage and
# current code 0); the S3 writes them low at boot as well.
C("c_bn_vin_sw", "1uF 50V", "PT_VIN", GND, "bench switch input A: >= 0.1 uF (LM74900 DS p.6, p.31)", fp=C0603)
lm74900_cell("bn", "u_bn_ef", "PT_VIN", "BENCH_VIN", "BN_EN_REQ", "BN_EN_F", "expander 0x20 P5", SHUNT_5M, RILIM_6A4, RISCP_10A9, OV_22V,
             "bench supply input switch (J3 -> BENCH_VIN): off at reset (expander P5), soft start 2 V/ms (~60 mA into "
             "the converter's 30 uF), OV 22.4 V, breaker 6.4 A, short circuit 10.9 A, reverse blocking")
# Battery feed (2026-10-25, for use with only a phone and no charger): a second switch from VSYS into BENCH_VIN, breaker
# at 1.25 A (0.94 A worst case; the battery lead is a 2 A JST PH), so the bench output and its uA range work on the
# probe's own battery. The breaker turns the feed off instead of limiting it, so firmware caps the bench output at
# 2.5 W on battery (0.9 A in at VSYS 3.3 V; DESIGN_NOTES_revA.md, HotRod swap). Both switches block reverse current (ideal diodes); firmware turns on one at a time (P6 here, P5 for
# USB-C IN). VSYS stays below ~4.6 V, so no OV ladder: OV on GND, SW open (DS p.24). It starts from VSYS 3.55-3.75 V
# worst case (VS 3.0 V min through Q_dio's body diode, DS p.6-8). The LM5175 starts at 3.29 V typical, so a start
# diode footprint (DNP) can lower that floor to about 3.3 V if the battery range below 3.6 V is wanted.
C("c_bn_bat_in", "1uF 50V", "VSYS", GND, "battery-feed switch input A: >= 0.1 uF (LM74900 DS p.6)", fp=C0603)
lm74900_cell("bn_bat", "u_bn_bat", "VSYS", "BENCH_VIN", "BN_BAT_REQ", "BN_BAT_F", "expander 0x20 P6",
             ("20m 1%", dict(fp=R0805, mpn="RLM10FTSMR020", lcsc="C163095")),     # 0.5 W, Extended, 42,930
             ("24k", dict(fp=R0603, mpn="0603WAF2402T5E", lcsc="C23352")),        # Basic, 709,504 (2026-10-26 17:26Z)
             ("1.91k", dict(mpn="0402WGF1911TCE", lcsc="C36951")), None,          # Extended, 36,365 (2k Basic C4109: 2.05 A)
             "bench battery feed (VSYS -> BENCH_VIN): off at reset (expander P6), breaker 1.25 A (0.94-1.53) after "
             "1.75 ms, short circuit 2.0 A (1.77-2.32) through a 19 us filter, reverse blocking (BENCH_VIN can sit at "
             "20 V from J3)", start_diode="dnp")

# LM5175 four-switch buck-boost (HotRod swap 2026-10-26; DESIGN_NOTES_revA.md, HotRod swap). Valley current mode in buck, peak in boost (DS
# p.14); one 8 mOhm resistor under both low-side FETs senses both. The controller's own loop holds FB at 0.8 V; with
# nothing injected that is the hardware maximum 0.8 x (1 + 249k/10k) = 20.7 V (20.4-21.0 V over VREF, DS p.6). The
# set points pull it down: each integrator lifts BN_INJ, and 15k pushes current into FB, VOUT = 0.8 + 249k x (80 uA -
# I_INJ) (16.6 V per volt on BN_INJ); 83 uA gives 0 V. MODE 49.9k: DCM (no reverse current into BENCH_VIN) and hiccup
# (128 current-limit cycles off, 4000 cycles restart, DS p.16, p.19). Off at reset: EN pulled down (0x21 P1 is an input
# at power-up and after EXP_RST_N), and QH1, the only FET that can connect BENCH_VIN to the output (through QH2's body diode), has its own
# gate pull-down. HDRV2 stays off during soft start (DS p.18): SS gets its own capacitor and is never driven.
LM5175 = dict(sym="cs_probe:LM5175", mpn="LM5175PWPR", lcsc="C113356",          # JLC 5,505 (Extended) 2026-10-26 15:52Z
              fp="Package_SO:HTSSOP-28-1EP_4.4x9.7mm_P0.65mm_EP2.85x5.4mm",     # FOOTPRINTS.md: against TI PWP0028V
              ds="https://www.ti.com/lit/ds/symlink/lm5175.pdf")                 # 2nd source LM5176PWPR C442493 (4,997)
FET60 = dict(mpn="AON7262E", lcsc="C176755",                                     # JLC 3,833 (Extended) 2026-10-26 15:52Z
             ds="https://www.aosmd.com/res/datasheets/AON7262E.pdf")
for n in (1, 2, 3):
    C(f"c_bn_in{n}", "10uF 50V", "BENCH_VIN", GND, "power-stage input, at QH1 drain / RSENSE ground (DS p.28): buck "
      "input ripple up to 3.2 A rms at 6.35 A out (Iout x sqrt(D(1-D))), so three (was two)", fp=C1206,
      mpn="CL31A106KBHNNNE", lcsc="C13585")
C("c_bn_in_hf", "100nF 50V", "BENCH_VIN", GND, "VIN pin bypass to AGND, 0.1 uF at the pin (DS p.28); VIN straight "
  "from BENCH_VIN: no 10 Ohm / diode (DS p.20 fig. 24 has them for BIAS = VOUT; here they would cost battery headroom)")
C("c_bn_bias", "100nF 50V", "BENCH_VIN", GND, "BIAS pin bypass to PGND, 0.1 uF (DS p.28)")
IC("U", "u_bn", LM5175["sym"], LM5175["mpn"], LM5175["fp"],
   named("LM5175", {"EN/UVLO": "BN_UVLO", "VIN": "BENCH_VIN", "VISNS": "BENCH_VIN", "MODE": "BN_MODE", "DITH": GND,
                    "RT/SYNC": "BN_RT", "SLOPE": "BN_SLOPE", "SS": "BN_SS", "COMP": "BN_COMP", "AGND": GND,
                    "FB": "BN_FB", "VOSNS": "BN_VOUT", "ISNS(-)": "BN_VOUT", "ISNS(+)": "BN_VOUT", "CSG": "BN_CSG_F",
                    "CS": "BN_CS_F", "PGOOD": "BN_PG", "SW2": "BN_SW2", "HDRV2": "BN_HG2", "BOOT2": "BN_BOOT2",
                    "LDRV2": "BN_LG2", "PGND": GND, "VCC": "BN_VCC", "BIAS": "BENCH_VIN", "LDRV1": "BN_LG1",
                    "BOOT1": "BN_BOOT1", "HDRV1": "BN_HG1", "SW1": "BN_SW1", "EP": GND}),
   "bench buck-boost controller: 3.5-42 V in, 0.8-55 V out, 100-600 kHz (DS p.5); here ~402 kHz, DCM + hiccup, hardware "
   "max 20.7 V, set points injected into FB. BIAS on BENCH_VIN (the brief; no gain, no harm: 40 V abs max, DS p.5, and "
   "the regulator then draws from VIN as before, p.14). VISNS on the input caps (p.4). ISNS(+) / ISNS(-) shorted on "
   "BN_VOUT: average current loop off (p.4). DITH on AGND: no dithering (p.4). PowerPAD (pad 29) to AGND (p.4)",
   mpn=LM5175["mpn"], lcsc=LM5175["lcsc"], ds=LM5175["ds"])
# the four FETs (DS p.20 fig. 24): 60 V (BENCH_VIN <= 22.4 V OV, 28.4 V TVS2200 clamp on J3), +-20 V VGS (VCC 7.5 V),
# 6.2 mOhm max at 10 V, 8.5 at 4.5 V, 10 at 125 C (AON p.1-2); VGS(th) 1.2-2.2 V (AON p.2) also suits VCC ~3.3-4 V on
# the battery feed. Losses at the corners (DESIGN_NOTES_revA.md, HotRod swap): hottest QL2 0.76 W at 5 -> 20 V 1.3 A.
for role, d, g, s, what in (("q_bn_qh1", "BENCH_VIN", "BN_HG1", "BN_SW1", "QH1, buck high side (HDRV1)"),
                            ("q_bn_ql1", "BN_SW1", "BN_LG1", "BN_CS", "QL1, buck low side (LDRV1)"),
                            ("q_bn_qh2", "BN_VOUT", "BN_HG2", "BN_SW2", "QH2, boost high side (HDRV2): on 100 % in buck "
                                                                       "mode, refreshed at BOOT2 4.45 V (DS p.8)"),
                            ("q_bn_ql2", "BN_SW2", "BN_LG2", "BN_CS", "QL2, boost low side (LDRV2)")):
    IC("Q", role, "cs_probe:NMOS_DFN8", "AON7262E", FET33_FP, named("NMOS_DFN8", {"D": d, "G": g, "S": s}), what,
       **FET60)
R("r_bn_hg1", "100k", "BN_HG1", "BN_SW1", "QH1 gate held off while the controller is unpowered: QH1 alone could feed "
  "BENCH_VIN to the output through QH2's body diode. 75 uA from BOOT1 when on (1.5 A driver, DS p.18)",
  mpn="0402WGF1003TCE", lcsc="C25741")                                            # Basic
R("r_bn_cs_sns", "8m 1%", "BN_CS", GND, "RSENSE, low-side sources to GND: eq. 22 (DS p.23) 76 mV x 70 % / 6.35 A = "
  "8.4 mOhm; buck valley limit 6.65-12.25 A, boost peak 14.9-27.6 A (p.7); 0.24 W at 20 -> 5 V 6.35 A, 1.2 W at a short "
  "on the valley limit; 2 W at a 90 C terminal (ROHM p.1). Kelvin taps for CS / CSG from the inner pad edges (DS p.28)",
  fp="Resistor_SMD:R_2512_6332Metric", mpn="PMR100HZPFU8L00", lcsc="C509729")   # JLC 1,968; 2nd SMF25M2FR008T C845313
R("r_bn_cs", "100R", "BN_CS", "BN_CS_F", "CS filter <= 100 Ohm (DS p.24, fig. 24), at the IC (RSENSE's BN_CS pad is boxed "
  "in by caps and Q12); BN_CS reaches it by a pre-linked Kelvin leg from RSENSE's inner pad edge, run beside CSG's "
  "(DS p.28; playbook 02 s6d)",
  mpn="0402WGF1000TCE", lcsc="C25076")                                            # Basic
R("r_bn_csg", "100R", GND, "BN_CSG_F", "CSG filter at RSENSE's GND end (its GND pad pre-linked to RSENSE's pad, kept "
  "off the GND pour), so BN_CSG_F is the Kelvin line's own net and runs beside BN_CS to the IC (DS p.28: lines in "
  "parallel)",
  mpn="0402WGF1000TCE", lcsc="C25076")
C("c_bn_cs", "47pF 50V", "BN_CS_F", "BN_CSG_F", "CS / CSG differential filter at the IC pins (DS p.20 fig. 24, p.28)",
  mpn="0402CG470J500NT", lcsc="C1567")                                            # Basic, 727,090
C("c_bn_vcc", "4.7uF 16V", "BN_VCC", GND, "VCC 7.5 V gate-drive LDO: >= 1 uF to PGND (DS p.14, p.28); 18-55 mA of "
  "gate drive at 402 kHz", fp=C0603, mpn="CL10A475KO8NNNC", lcsc="C19666")        # Basic
for n, sw in ((1, "BN_SW1"), (2, "BN_SW2")):
    D(f"d_bn_boot{n}", "B5819W", f"BN_BOOT{n}", "BN_VCC", "Diode_SMD:D_SOD-123", f"BOOT{n} charge diode from VCC "
      "(DS p.18: external Schottky): 40 V (BOOT - VCC <= 29 V at the 28.4 V clamp), 1 A", lib="Device:D_Schottky",
      mpn="B5819W SL", lcsc="C8598")                                              # Basic, 683,723
    C(f"c_bn_boot{n}", "100nF", f"BN_BOOT{n}", sw, f"BOOT{n} - SW{n} bootstrap, 0.1 uF (DS p.20 fig. 24, p.28)")
R("r_bn_mode", "49.9k", "BN_MODE", GND, "MODE 49.9k: DCM, hiccup on (DS p.4, p.19); 20 uA x 49.9k = 1.0 V (17-23 uA: "
  "0.85-1.15 V, inside the DCM + hiccup window 0.76 V max to 1.18 V min, p.7). With the LM5176 fit 93.1k (its only "
  "hiccup setting, SNVSAI1D p.3, p.7)", mpn="0402WGF4992TCE", lcsc="C25897")       # Extended, 2,382
R("r_bn_rt", "61.9k", "BN_RT", GND, "RT: (1/Fsw - 200 ns) / 37 pF (eq. 5, DS p.16) -> 402 kHz (+-13 %, p.6)",
  mpn="0402WGF6192TCE", lcsc="C25912")                                            # Extended, 32,790
C("c_bn_slope", "100pF 50V", "BN_SLOPE", GND, "CSLOPE: deadbeat 235 pF (eq. 25, DS p.24); 100 pF as TI's (p.24) keeps "
  "COMP 0.50-2.50 V across the corners, inside 0.3-3 V (eq. 7 / 9, p.18)", mpn="0402CG101J500NT", lcsc="C1546")
C("c_bn_ss", "1uF 50V", "BN_SS", GND, "soft start 1 uF x 0.8 V / 5 uA = 0.16 s (0.10-0.20 s; eq. 3, DS p.15; ISS p.6): "
  "slow enough that the voltage integrator follows a restart (hiccup, VCC UV, a switch retry) within 0.6 V. Never "
  "driven: HDRV2 is off until SS passes 0.8 V (p.15, p.18)", fp=C0603, mpn="CL10A105KB8NNNC", lcsc="C15849")
R("r_bn_comp", "2.2k", "BN_COMP", "BN_COMP_RC", "Rc1: inner loop ~14 kHz buck / 2.6-3.6 kHz boost (eq. 43, DS p.26, "
  "with the 1/42.5 AC divider that the 15k injection makes); DESIGN_NOTES_revA.md, HotRod swap", mpn="0402WGF2201TCE", lcsc="C25879")  # Basic
C("c_bn_comp", "220nF 16V", "BN_COMP_RC", GND, "Cc1: zero at 329 Hz (eq. 44, DS p.26); low enough for a 470 uF load on "
  "the socket (DESIGN_NOTES_revA.md, HotRod swap)", mpn="CL05B224KO5NNNC", lcsc="C16772")                 # Basic, 1,344,804
C("c_bn_comp_hf", "470pF 50V", "BN_COMP", GND, "Cc2: pole at 154 kHz, switching-noise filter (DS p.26 'Cc2')",
  mpn="CC0402KRX7R9BB471", lcsc="C106207")                                       # on the board already (passives.json)
R("r_bn_fb_t", "249k", "BN_VOUT", "BN_FB", "FB top from the output caps (DS p.28): hardware max 0.8 x 25.9 = 20.7 V "
  "(20.0-21.4 V with VREF 0.788-0.812 V, p.6, and 1 % parts; a worst-case part gives 20.0 V at light load, 19.9 V "
  "at 6.35 A after the 10 mOhm shunt); OVP 0.86 V at FB = 22.3 V (p.8)",
  mpn="0402WGF2493TCE", lcsc="C11425")                                            # Extended, 8,400
R("r_bn_fb_b", "10k", "BN_FB", GND, "FB bottom: 80 uA at 0.8 V", mpn="0402WGF1002TCE", lcsc="C25744")  # Basic
R("r_bn_inj", "15k", "BN_INJ", "BN_FB", "set-point injection at the FB pin: VOUT = 0.8 + 249k x (80 uA - I); 0 V at "
  "BN_INJ 2.05 V (83 uA); the amplifiers reach 149 uA (TLV9062 3.28 V out). Place at FB: BN_INJ is the long trace",
  mpn="0402WGF1502TCE", lcsc="C25756")                                            # Basic
R("r_bn_conv_en", "12k", "BN_EN", "BN_UVLO", "converter enable from expander 0x21 P1 through 12k / 10k: EN = 0.45 x "
  "3V3, so it switches only while 3V3 is above 2.84 V (EN 1.17-1.29 V, DS p.6) and stops on a 3V3 brownout before "
  "the set-point amplifiers lose their range", mpn="0402WGF1202TCE", lcsc="C25752")
R("r_bn_conv_en_pd", "10k", "BN_UVLO", GND, "converter off at power-up and reset: EN < 0.55 V = shutdown, VCC off "
  "(DS p.19 table)", mpn="0402WGF1002TCE", lcsc="C25744")
R("r_bn_pg", "100k", "BN_PG", "3V3", "PGOOD pull-up to 3V3 (open drain, 8.5 V abs max, 2 mA sink, DS p.5, p.8): low = "
  "FB out of +-10 % = the controller is not regulating (current limit, too little input); read on 0x21 P2",
  mpn="0402WGF1003TCE", lcsc="C25741")

L("l_bn", "4.7uH SRP1265A-4R7M", "BN_SW1", "BN_SW2", "Inductor_SMD:L_Bourns_SRP1245A",
  "4.7 uH, Isat 28 A (20 % drop), Irms 13.5 A, 8.4 mOhm max (Bourns SRP1265A p.1): above the 8 mOhm sense's buck "
  "valley limit 12.25 A and boost peak limit 27.6 A (SNVSA37A p.7), so a dead short cannot saturate it (eq. 17, p.22). "
  "Land: Bourns' 14.2 / 8.0 / 5.0 mm layout = KiCad's SRP1245A pads (3.1 x 5.0 at +-5.55)", mpn="SRP1265A-4R7M",
  lcsc="C780205")
for n in range(1, 5):
    C(f"c_bn_out{n}", "10uF 50V", "BN_VOUT", GND, "converter output (10 uF 50 V: ~4.5 uF each at 20 V)", fp=C1206,
      mpn="CL31A106KBHNNNE", lcsc="C13585")
C("c_bn_out_hf", "100nF 50V", "BN_VOUT", GND, "boost output loop HF, at QH2 drain / RSENSE ground (SNVSA37A p.28)")
R("r_bn_shunt", "10m 1%", "BN_VOUT", "BN_OUT1", "bench shunt 10 mOhm 3 W: the INA240 (current loop) and the INA226 "
  "(readings), Kelvin at its pads", fp="Resistor_SMD:R_2512_6332Metric", mpn="HoJLR2512-3W-10mR-1%", lcsc="C2903468")
IC("D", "d_bn_tvs", "cs_probe:TVS_DRV", "TVS2200DRVR", "cs_core:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm_cs",
   named("TVS_DRV", {"IN": "BENCH_OUT", "GND": GND}),
   "bench output clamp: 22 V standoff (LM5175 hardware max 20.0-21.4 V, its OVP 22.3 V; SNVSA37A p.6, p.8)", mpn="TVS2200DRVR",
   lcsc="C523793")
C("c_bn_out_conn", "1uF 50V", "BENCH_OUT", GND, "at the socket", fp=C0603)
R("r_bn_bleed", "47k", "BN_OUT1", GND, "discharges the output with everything off (0.43 mA at 20 V); on the source side "
  "of the uA range so its current is never measured as the load's. The fast discharge is q_bn_dis with its two PTCs "
  "(at the end of this file)", fp=R0603)
IC("J", "j_bench", "cs_probe:XT30_F_RA", "XT30PW-F", "cs_probe:XT30PW-F_RA",
   named("XT30_F_RA", {"+": "BENCH_OUT", "-": GND, "MP": None}),
   "bench supply output, XT30 socket (female on the source side): XT30 to crocodile or banana leads", mpn="XT30PW-F20.G.Y",
   lcsc="C2913282")
IC("U", "u_bn_ina", "cs_probe:INA226", "INA226AIDGSR", "Package_SO:MSOP-10_3x3mm_P0.5mm",
   named("INA226", {"A1": "3V3", "A0": GND, "ALERT": "PWR_INT", "SDA": "I2C_SDA", "SCL": "I2C_SCL", "VS": "3V3",
                    "GND": GND, "VBUS": "BN_OUT1", "IN-": "BN_SNSN", "IN+": "BN_SNSP"}),
   "bench output volts/amps/watts, I2C 0x44 (A1 = VS)", mpn="INA226AIDGSR", lcsc="C49851")
C("c_bn_ina", "100nF", "3V3", GND, "INA226 VS")
R("r_bn_snsp", "10R", "BN_VOUT", "BN_SNSP", "INA226 IN+ filter, Kelvin from the shunt pad")
R("r_bn_snsn", "10R", "BN_OUT1", "BN_SNSN", "INA226 IN- filter, Kelvin from the shunt pad")
C("c_bn_sns", "100nF 50V", "BN_SNSP", "BN_SNSN", "INA226 differential filter", fp=C0603)
# uA range (2026-10-25, the owner tapped "All three"): a 10 R 0.1 % shunt between the 10 mOhm shunt and the socket, read by
# an INA236 (16-bit, 0.1 nA input bias in shunt-only mode, 5 uV offset: about 0.06 uA steps up to 2 mA, 0.25 uA up to
# 8 mA), bypassed by an N-MOSFET whose gate a VOM1271 photovoltaic driver lifts 8 V above BENCH_OUT, so it works at
# any output from 0.8 to 20 V. Range up in hardware: the INA236's ALERT (shunt over limit, latched) lets R pull
# BN_RNG_ON high, which lights the driver's LED and closes the bypass within about 0.3 ms; until then the clamp diode
# carries the load. The clamp is an M7 (review 2026-11-13, C9): the SS34 it replaces leaked 0.3 % of the reading at
# 2 mA and 25 C, and a silicon junction at the range's 82 mV full scale passes a fraction of a microamp against
# 8.19 mA, under 0.01 % at 50 C (worked out from the usual 1N4007 model, Is about 10 nA and n about 1.9 at 25 C; the
# maker states no limit this low, so bring-up measures it). The price is the drop a load step sees before the bypass
# closes: up to about 0.9 V (1.1 V max at 1 A, MDD M7) where the SS34 held 0.3 V. c_bn_rng (100 uF across the shunt,
# at the end of this file) softens that for small steps: the drop grows as I x 10 Ohm x (1 - e^(-t / 1 ms)), about
# 0.1 V for a 20 mA step and 0.3 V for 100 mA by the time the bypass has closed; only steps of several hundred mA
# reach the diode. Range down in firmware (INA226 below ~2 mA). ALERT is released at power-up, so the bypass is
# closed (the normal low-resistance path) until firmware arms the range; the output itself is off at reset anyway.
R("r_bn_rng", "10R 0.1%", "BN_OUT1", "BENCH_OUT", "uA range shunt, 0.1 % 25 ppm", fp="Resistor_SMD:R_0805_2012Metric",
  mpn="RT0805BRD0710RL", lcsc="C865142")
D("d_bn_rng", "M7", "BENCH_OUT", "BN_OUT1", "Diode_SMD:D_SMA", "uA range clamp, a silicon rectifier (1 A, 30 A surge, "
  "1.1 V max at 1 A): carries the load until the bypass closes; at the range's 82 mV full scale its forward leak is "
  "under 0.01 % of the reading (the SS34 before it: 0.3 % at 2 mA)", mpn="M7", lcsc="C95872")       # Basic
IC("Q", "q_bn_byp", "cs_probe:NMOS_DFN8", "AON7410", "cs_probe:AOS_DFN-8_3x3mm_AON7410",
   named("NMOS_DFN8", {"D": "BN_OUT1", "G": "BN_BYP_G", "S": "BENCH_OUT"}),
   "uA range bypass: 30 V, ~15 mOhm at Vgs 8 V; body diode blocks forward current when open", mpn="AON7410",
   lcsc="C269266")
IC("U", "u_bn_pv", "cs_probe:VOM1271", "VOM1271T", "Package_SO:SO-4_4.4x4.3mm_P2.54mm",
   named("VOM1271", {"A1": "BN_PV_A", "C1": "BN_PV_K", "A2": "BN_BYP_G", "C2": "BENCH_OUT"}),
   "bypass gate driver: floating 8 V from its LED, fast turn-off built in", mpn="VOM1271T", lcsc="C146286")
R("r_bn_pv", "100R", "3V3", "BN_PV_A", "driver LED ~19 mA (30 uA gate charge current)")
IC("Q", "q_bn_pv", "Transistor_FET:AO3400A", "AO3400A", SOT23, {"1": "BN_RNG_ON", "2": GND, "3": "BN_PV_K"},
   "driver LED switch", **NFET)
R("r_bn_rng_pu", "10k", "3V3", "BN_RNG_ON", "ALERT pull-up: bypass closed unless the INA236 holds it low")
IC("U", "u_bn_ua", "cs_probe:INA236", "INA236AIDDFR", "Package_TO_SOT_SMD:TSOT-23-8",
   named("INA236", {"IN+": "BN_OUT1", "IN-": "BENCH_OUT", "GND": GND, "VS": "3V3", "SCL": "I2C_SCL", "SDA": "I2C_SDA",
                    "A0": "I2C_SCL", "ALERT": "BN_RNG_ON"}),
   "uA range monitor, I2C 0x43 (A0 = SCL). Shunt-only mode (bus mode loads IN- with 1 MOhm); ALERT = range switch",
   mpn="INA236AIDDFR", lcsc="C5443912")
C("c_bn_ua", "100nF", "3V3", GND, "INA236 VS")
# Set points (DESIGN_NOTES_revA.md, HotRod swap). MCP4728 at 0x60 (1100 + A2 A1 A0 = 000 from the factory, DS22187E p.29-30; LDAC on GND,
# so the address bits stay 000, p.22). Its EEPROM loads code 0, internal 2.048 V, gain 1 at power-up (table 4-2 p.24);
# firmware uses Fast / Multi-Write only (never Sequential or Single Write, which write the EEPROM, p.34), except the
# one bring-up write that stores the power-up codes below. A = VOUT set point (BN_VSET, 5.28 mV per code at the
# socket), B = current limit (BN_ISET, 2.5 mA per code), and since the review of 2026-11-13: C = the target supply's
# set point (VT_SET, C4), D = the bias under the current loop (BN_IREF, C8).
# TLV9062 A (CV): differential integrator, + on 0.0947 x BN_OUT1 + 58.4 mV (0.1 % divider and a 910k bias from AVDD:
# C9, the 3.0 V LDO does not step with the load as 3V3 can), - on BN_VSET, its cap to BN_INJ.
# TLV9062 B (CC): + on the INA240 (BN_IREF + 0.2 V/A across r_bn_shunt), - on BN_ISET, its cap to BN_INJ. Each output reaches BN_INJ
# through one half of a BAT54C: the higher wins and pulls VOUT down. The integrating caps return to BN_INJ, not to the
# amplifier output, so the amplifier that is not in control keeps its cap at the live operating point: no wind-up, and
# CV -> CC (or back) hands over without a jump. Codes 0-116 on A give 0 V: the 58.4 mV bias beats the DAC's 0-20 mV
# zero scale plus 2 mV of amplifier offset, so amplifier A sits high and the output starts at 0 V when EN rises
# (without it, A could start low and the output would follow SS toward 20.7 V before the integrator caught up:
# DESIGN_NOTES_revA.md, HotRod swap).
# Current limit down to a few mA (C8): with the INA240's reference on ground its output cannot go below 1-10 mV and
# the DAC cannot go below its 0-20 mV zero scale, so nothing under about 0.15 A could be set. D now lifts the
# INA240's reference (both REF pins on one external voltage, SBOS662C 8.4.3.1: its most accurate bias) to about 120 mV
# (code 240), and B is set to D + I x 0.2 V/A: both sit clear of ground, and both come from the DAC's one 2.048 V
# reference, so its drift and noise cancel in the difference at low currents. What is left is the offset between two
# DAC channels and the INA240 (static): bring-up finds the zero on each board (the B code where a known small load
# just trips the limit) and stores it. From there the worst-case floor is about 7 mA: one 2.5 mA DAC step, 1.9 mA of
# DAC step error (0.75 LSB, DS22187E p.4), 2.0 mA from the INA240's 120 dB common-mode rejection over 20 V of output
# (SBOS662C p.5) and under 1 mA of drift over 30 K (250 nV/K); about 4 mA typical. Before that search the limit can
# sit up to about 0.2 A off (two channels at +-20 mV, worst case).
# Power-up codes, stored in the DAC's EEPROM once at bring-up: A = 0 (0 V), B = 0 (below D: no current at all), D =
# 240, C = the code for 1.2 V on the target supply (about 3283; the factory's 0 is its 5.2 V top). Crossovers
# (DESIGN_NOTES_revA.md, HotRod swap): CV ~53 Hz, CC up to ~3.9 kHz at a short;
# the LM5175's own loop (1-14 kHz) does the fast load-step work.
IC("U", "u_bn_dac", "cs_probe:MCP4728", "MCP4728T-E/UN", "Package_SO:MSOP-10_3x3mm_P0.5mm",
   named("MCP4728", {"VDD": "3V3", "SCL": "I2C_SCL", "SDA": "I2C_SDA", "LDAC": GND, "RDY/BSY": None,
                     "VOUTA": "BN_VSET", "VOUTB": "BN_ISET", "VOUTC": "VT_SET", "VOUTD": "BN_IREF", "VSS": GND}),
   "set points, I2C 0x60: A = bench voltage (5.28 mV per code), B = bench current limit (2.5 mA per code, counted "
   "from D), C = target supply (1.22 mV per code, falling), D = the INA240's reference, about 120 mV. 2.7-5.5 V on "
   "3V3 (DS22187E p.3); internal 2.048 V reference, so no output follows 3V3. LDAC on GND: outputs follow each "
   "write, address stays 000 (p.21-22); RDY/BSY floats, unused (p.21)",
   mpn="MCP4728T-E/UN", lcsc="C478093", ds="https://ww1.microchip.com/downloads/en/DeviceDoc/22187E.pdf")  # JLC 18,383
C("c_bn_dac", "100nF", "3V3", GND, "MCP4728 VDD bypass 0.1 uF (DS22187E p.21)")
C("c_bn_dac_bulk", "10uF 10V", "3V3", GND, "MCP4728 VDD, the 10 uF that DS22187E p.21 adds in parallel (ceramic here)",
  fp=C0603, mpn="CL10A106KP8NNNC", lcsc="C19702")                                 # Basic, on the board already
IC("U", "u_bn_isns", "cs_probe:INA240_D", "INA240A1DR", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
   named("INA240_D", {"IN+": "BN_VOUT", "IN-": "BN_OUT1", "GND": GND, "REF1": "BN_IREF", "REF2": "BN_IREF", "NC": None,
                      "OUT": "BN_ISNS", "VS": "3V3"}),
   "bench current for the CC loop: 20 V/V across the 10 mOhm shunt = 0.2 V/A (SBOS662C p.1), -4 to 80 V common mode (p.5), 25 uV / "
   "0.2 % max (p.5). REF1 = REF2 = BN_IREF, DAC channel D at about 120 mV, straight from its 1 Ohm output (8.4.3.1; "
   "reference range 0 to VS, p.5): the output is BN_IREF + 0.2 V/A, clear of the 1-10 mV it cannot reach near "
   "ground (p.5), so the limit works down to a few mA. IN+ / IN- straight on the shunt's pads "
   "(90 uA bias, p.5: no series R)", mpn="INA240A1DR", lcsc="C2060769", ds="https://www.ti.com/lit/ds/symlink/ina240.pdf")
C("c_bn_isns", "100nF", "3V3", GND, "INA240 VS bypass")
IC("U", "u_bn_oa", "cs_probe:TLV9062", "TLV9062IDGKR", "Package_SO:VSSOP-8_3x3mm_P0.65mm",
   named("TLV9062", {"OUT1": "BN_CV_O", "IN1-": "BN_CV_N", "IN1+": "BN_CV_P", "V-": GND, "IN2+": "BN_CC_P",
                     "IN2-": "BN_CC_N", "OUT2": "BN_CC_O", "V+": "3V3"}),
   "A: voltage (CV) integrator; B: current (CC) integrator. Vos 1.6 mV max, 2 mV over T, 0.5 pA bias, 10 MHz, rail-to-"
   "rail (SBOS839N p.13): 20 mV at the socket and 10 mA of current error at most", mpn="TLV9062IDGKR", lcsc="C398356")
C("c_bn_oa", "100nF", "3V3", GND, "TLV9062 V+ bypass")
R("r_bn_cv_t", "187k 0.1%", "BN_OUT1", "BN_CV_P", "CV sense from BN_OUT1 (after the 10 mOhm shunt, so its drop is regulated out): "
  "0.0947 x VOUT + 58.4 mV with r_bn_cv_b and r_bn_cv_bias; 20.00 V = code 3906, and the worst-case DAC full scale "
  "(1.981 V) still reaches 20.3 V; 0.1 % 25 ppm keeps the gain within 0.2 %", mpn="RT0402BRD07187KL",
  lcsc="C852576")                                                                # Extended, 9,992 (2026-10-26 16:41Z)
R("r_bn_cv_b", "20k 0.1%", "BN_CV_P", GND, "CV sense divider bottom (100 uA at 20 V)", mpn="RT0402BRD0720KL",
  lcsc="C705630")                                                                # Extended, 310,879
R("r_bn_cv_bias", "910k", "AVDD", "BN_CV_P", "CV start-up bias: +58.4 mV on the + input (3.0 V x 18.07k / 928k) beats "
  "the DAC's 20 mV max zero scale (DS22187E p.3) and 2 mV TLV9062 offset, so code 0 holds amplifier A high and the "
  "output at 0 V when EN rises; trimmed out with the rest at calibration. From AVDD (review 2026-11-13, C9): the "
  "3.0 V LDO's output does not step with the load as 3V3 can (3 % of 58 mV is 18 mV at the socket)")
C("c_bn_cv_p", "220nF 16V", "BN_CV_P", GND, "CV + side: 17.72k (187k || 20k || 910k) x 220 nF = 3.90 ms, matching the - "
  "side 4.7 ms within 17 % (DC accuracy does not depend on the match)", mpn="CL05B224KO5NNNC", lcsc="C16772")
R("r_bn_cv_set", "100k", "BN_VSET", "BN_CV_N", "CV - side from DAC A (MCP4728 drives >= 5 kOhm, DS22187E p.5)",
  mpn="0402WGF1003TCE", lcsc="C25741")
C("c_bn_cv_i", "47nF 50V", "BN_CV_N", "BN_INJ", "CV integrator 100k x 47 nF = 4.7 ms: crossover ~53 Hz, 10x under "
  "the inner loop with 470 uF on the socket (DESIGN_NOTES_revA.md, HotRod swap)", fp=C0603, mpn="CL10B473KB8NNNC", lcsc="C1622")
R("r_bn_cc_s", "10k", "BN_ISNS", "BN_CC_P", "CC + side from the INA240", mpn="0402WGF1002TCE", lcsc="C25744")
C("c_bn_cc_p", "22nF 50V", "BN_CC_P", GND, "CC + side 10k x 22 nF, matching the - side", mpn="0402B223K500NT",
  lcsc="C1532")                                                                  # Basic, 630,328
R("r_bn_cc_set", "10k", "BN_ISET", "BN_CC_N", "CC - side from DAC B", mpn="0402WGF1002TCE", lcsc="C25744")
C("c_bn_cc_i", "22nF 50V", "BN_CC_N", "BN_INJ", "CC integrator 10k x 22 nF = 0.22 ms: crossover <= ~3.9 kHz (a short), "
  "73-90 degrees in the model (DESIGN_NOTES_revA.md, HotRod swap)", mpn="0402B223K500NT", lcsc="C1532")
IC("D", "d_bn_or", "cs_probe:BAT54C", "BAT54C", SOT23, named("BAT54C", {"A1": "BN_CV_O", "A2": "BN_CC_O", "K": "BN_INJ"}),
   "set-point OR: the higher integrator drives BN_INJ (240 mV max at 0.1 mA; 2 uA leak at 25 V, BAT54 p.3)",
   mpn="BAT54C,215", lcsc="C37704")                                              # on the board already (d_qon)
D("d_bn_vin_clamp", "DNP", "BENCH_VIN", GND, "Diode_SMD:D_SMA", "DNP: BENCH_VIN clamp for the CCM-only LM5176 "
  "second source, which can return output energy (3 mJ from the board's caps at a 20 -> 5 V step, 92 mJ with 470 uF on "
  "the socket) into BENCH_VIN behind the ideal-diode switches. 22 V standoff, 24.4-26.9 V breakdown, 35.5 V at 11.2 A, "
  "400 W (Diodes DS19005 p.3). Not needed with the LM5175 in DCM (no reverse current, DS p.16)", lib="Device:D_Zener",
  mpn="SMAJ22A-13-F", lcsc="C134971", dnp=True)                                  # Extended, 4,417
R("r_bn_vin_bleed", "DNP", "BENCH_VIN", GND, "DNP: BENCH_VIN bleed for the LM5176 second source (value set if it is "
  "fitted: returned energy has nowhere to go once both ideal-diode switches block)", fp="Resistor_SMD:R_2512_6332Metric",
  dnp=True)
TP("tp_bn_pg", "BN_PG", "bench converter power good")
TP("tp_bn_inj", "BN_INJ", "bench set-point injection (loop bring-up)")
TP("tp_bn_vin", "BENCH_VIN", "bench input")
TP("tp_bench", "BENCH_OUT", "bench output")


# ======================================================================================== probe pen socket
group("pen")
# 2026-10-25 (the owner tapped "All three"): a 3.5 mm 4-pole socket for a probe pen with a button and an LED in the handle
# (its tip lead plugs into the V/ohm socket). The button marks "measure here" so a reading lines up with the photo the
# person takes in the Claude app; the LED lights or blinks when Claude wants a point probed and when a reading is taken.
# The fourth contact is a spare 0-3.3 V analog input. Each line: series R into the RP2350, BAV99 to 3V3 and GND at the
# socket. Plug contacts short to each other while a plug goes in; the series Rs make that harmless.
IC("J", "j_pen", "cs_probe:TRRS_PJ320D", "PJ-320D", "cs_probe:Jack_3.5mm_PJ-320D",
   named("TRRS_PJ320D", {"SLEEVE": GND, "TIP": "PEN_BTN_J", "RING1": "PEN_LED_J", "RING2": "PEN_AUX_J"}),
   "probe pen socket, 3.5 mm 4-pole: sleeve GND, tip button, ring 1 LED, ring 2 aux in", mpn="PJ-320D",
   lcsc="C431535")
R("r_pen_btn", "1k", "PEN_BTN_J", "PEN_BTN", "button line series R")
R("r_pen_btn_pu", "10k", "3V3", "PEN_BTN_J", "button pull-up (the button shorts the tip to the sleeve)")
R("r_pen_led", "100R", "PEN_LED", "PEN_LED_J", "pen LED from GPIO41 (red/amber LED in the pen: ~12 mA)")
R("r_pen_aux", "10k", "PEN_AUX_J", "PEN_AUX", "aux input series R to ADC4")
R("r_pen_aux_pd", "1M", "PEN_AUX_J", GND, "aux input defined with nothing plugged in")
for net in ("PEN_BTN_J", "PEN_LED_J", "PEN_AUX_J"):
    IC("D", f"d_{net.lower()}", "cs_probe:BAV99", "BAV99", SOT23, named("BAV99", {"A": GND, "K": "3V3", "K/A": net}),
       "pen line clamp to 3V3 and GND", mpn="BAV99,215", lcsc="C2500")

# ======================================================================================== Qwiic port (thermal camera)
group("qwiic")
# 2026-10-25: a Qwiic / STEMMA QT socket for an I2C accessory, first of all an MLX90640 thermal camera (32 x 24, 0x33)
# that shows hot or shorted parts. Its 3.3 V comes through a load switch (off at reset, expander P7), and its I2C
# through a TCA9517A repeater powered from that switched rail: with the port off, a cable fault or a stuck module
# cannot hold the board's own I2C bus, and an unpowered repeater is high-Z. Since the review of 2026-11-13 (C5) the
# repeater's board side is channel 1 of the TCA9546A switch (QWA_SDA / QWA_SCL), not the board's own bus: a module
# at one of the board's eleven addresses is never on the wires together with the board's chip at that address.
IC("U", "u_qw_sw", "cs_probe:TPS22918", "TPS22918DBVR", "Package_TO_SOT_SMD:SOT-23-6",
   named("TPS22918", {"VIN": "3V3", "GND": GND, "ON": "QW_EN", "CT": "QW_CT", "QOD": "QW_3V3", "VOUT": "QW_3V3"}),
   "Qwiic 3.3 V switch, off at reset (QW_EN pulled low)", mpn="TPS22918DBVR", lcsc="C131941")
C("c_qw_sw_in", "1uF 10V", "3V3", GND, "switch input")
C("c_qw_ct", "1nF 50V", "QW_CT", GND, "slow turn-on (~0.6 ms) so a module's caps do not dip 3V3")
C("c_qw_out", "1uF 10V", "QW_3V3", GND, "port supply")
IC("U", "u_qw_i2c", "cs_probe:TCA9517A", "TCA9517ADGKR", "Package_SO:MSOP-8_3x3mm_P0.65mm",
   named("TCA9517A", {"VCCA": "3V3", "SCLA": "QWA_SCL", "SDAA": "QWA_SDA", "GND": GND, "EN": "QW_3V3",
                      "SDAB": "QW_SDA", "SCLB": "QW_SCL", "VCCB": "QW_3V3"}),
   "Qwiic I2C repeater: A side on channel 1 of the I2C switch (pull-ups r_qwa_sda_pu / r_qwa_scl_pu, at the end of "
   "this file), B side (buffered low) on the cable; off with the port",
   mpn="TCA9517ADGKR", lcsc="C201698")
C("c_qw_i2c_a", "100nF", "3V3", GND, "repeater VCCA")
C("c_qw_i2c_b", "100nF", "QW_3V3", GND, "repeater VCCB")
R("r_qw_sda_pu", "4.7k", "QW_3V3", "QW_SDA", "cable-side pull-up")
R("r_qw_scl_pu", "4.7k", "QW_3V3", "QW_SCL", "cable-side pull-up")
IC("U", "u_qw_esd", "cs_probe:USBLC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
   named("USBLC6", {"IO1": "QW_SDA", "IO2": "QW_SCL", "GND": GND, "VBUS": "QW_3V3"}),
   "ESD on the Qwiic lines", mpn="USBLC6-2SC6", lcsc="C7519")
IC("J", "j_qw", "cs_probe:QWIIC", "Qwiic", "Connector_JST:JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal",
   named("QWIIC", {"GND": GND, "3V3": "QW_3V3", "SDA": "QW_SDA", "SCL": "QW_SCL", "MP": GND}),
   "Qwiic / STEMMA QT socket (thermal camera, other I2C accessories)", mpn="SM04B-SRSS-TB(LF)(SN)", lcsc="C160404")

# ======================================================================================== FLIR Lepton port (thermal video)
group("lepton")
# 2026-10-25 (the owner): a port for a FLIR Lepton on its Breakout Board v2 (160 x 120 radiometric video, far finer than
# the MLX90640). Power and I2C (CCI, 0x2A) are the Qwiic port's: the same switched 3.3 V (the breakout takes 3-5.5 V)
# and the repeater's cable-side bus. Video is VoSPI (SPI mode 3, up to 20 MHz; SCK, MISO and CS only), read by the
# RP2350's PIO on the scope ADC's pins (GPIO37 SCK, GPIO38 data), so scope and thermal capture take turns. LEP_CS_N
# comes from a second expander (0x21) and also enables the buffers: the cable joins the ADC's bus only while the
# Lepton is selected. The buffers and the CS driver run from the port's switched rail, so an unpowered breakout is
# never fed through its pins (Ioff) and everything is off at reset. FLIR's Raspberry Pi wiring drives the breakout's
# 2.8 V I/O from 3.3 V directly; the series resistors limit that further. VSYNC, RESET_L and PW_DWN_L are not wired
# (the breakout pulls them up): firmware resynchronises with CS high for 185 ms and resets by cycling QW_EN.
IC("U", "u_exp2", "cs_probe:TCA6408A", "TCA6408APWR", "Package_SO:TSSOP-16_4.4x5mm_P0.65mm",
   named("TCA6408A", {"VCCI": "3V3", "ADDR": "3V3", "RESET": "EXP_RST_N", "P0": "LEP_CS_N", "P1": "BN_EN",
                      "P2": "BN_PG", "P3": "BB_PS", "P4": "WD_KICK", "P5": "BN_DIS", "P6": None, "P7": None,
                      "GND": GND, "INT": "PWR_INT", "SCL": "I2C_SCL", "SDA": "I2C_SDA", "VCCP": "3V3"}),
   "second expander, I2C 0x21 (ADDR high, SCPS192E 8.6.1). TCA6408A in place of the TCA9534 (review 2026-11-13, C6): "
   "the same land, registers and P-port pins, with a RESET pin where the TCA9534 has A2, so EXP_RST_N returns "
   "every pin to an input within 600 ns (tRESET, DS 6.7). P0 Lepton CS, P1 bench converter EN (output; pull-down "
   "off at reset), P2 bench converter PGOOD (input; INT on PWR_INT, so a restart is seen at once), P3 3V3 power "
   "save (low = on; the pull-up gives forced PWM), P4 the watchdog kick (toggled about every 250 ms), P5 bench "
   "discharge (pull-down = off). P6, P7 spare: firmware sets them outputs low", mpn="TCA6408APWR",
   lcsc="C206177", ds="https://www.ti.com/lit/ds/symlink/tca6408a.pdf")                     # JLC 5,655 (2026-11-13)
C("c_exp2", "100nF", "3V3", GND, "expander VCCP")
R("r_lep_cs_pu", "10k", "3V3", "LEP_CS_N", "Lepton deselected and buffers off while the expander's pins are inputs "
  "(reset)")
# U30, U31: the DCU3 is TI's tin-bismuth-lead version of the DCUR (same chip, DCU land and pins; TI lists it as
# last-time buy). JLC had 2 DCUR (C21404) and 121 DCU3 on 2026-11-15; two assembled boards need 4.
IC("U", "u_lep_buf", "cs_probe:SN74LVC2G125", "SN74LVC2G125DCU3", "Package_SO:VSSOP-8_2.3x2mm_P0.5mm",
   named("SN74LVC2G125", {"1OE": "LEP_CS_N", "1A": "SADC_SCK", "1Y": "LEP_SCK_B", "GND": GND, "2A": "LEP_MISO_B",
                          "2Y": "SADC_SDO", "2OE": "LEP_CS_N", "VCC": "QW_3V3"}),
   "Lepton SPI buffers at the scope ADC's bus: SCK out, data in, both enabled only while LEP_CS_N is low",
   mpn="SN74LVC2G125DCU3", lcsc="C2871792")                                    # JLC 121 (2026-11-15)
C("c_lep_buf", "100nF", "QW_3V3", GND, "buffer VCC")
R("r_lep_sck", "33R", "LEP_SCK_B", "LEP_SCK", "SCK source termination (20 MHz down the cable)")
R("r_lep_sck_pu", "100k", "QW_3V3", "LEP_SCK", "SCK idles high (mode 3) while the buffer is off")
R("r_lep_miso", "100R", "LEP_MISO", "LEP_MISO_B", "data in series R")
R("r_lep_miso_pd", "100k", "LEP_MISO", GND, "buffer input defined with no breakout")
IC("U", "u_lep_cs", "cs_probe:SN74LVC2G125", "SN74LVC2G125DCU3", "Package_SO:VSSOP-8_2.3x2mm_P0.5mm",
   named("SN74LVC2G125", {"1OE": GND, "1A": "LEP_CS_N", "1Y": "LEP_CS_B", "GND": GND, "2A": GND, "2Y": None,
                          "2OE": "QW_3V3", "VCC": "QW_3V3"}),
   "Lepton CS driver from the port's rail (an unpowered breakout is not fed); second buffer unused (input low, off)",
   mpn="SN74LVC2G125DCU3", lcsc="C2871792")                                    # JLC 121 (2026-11-15)
C("c_lep_cs", "100nF", "QW_3V3", GND, "CS driver VCC")
R("r_lep_cs", "100R", "LEP_CS_B", "LEP_CS", "CS series R")
C("c_lep_3v3", "1uF 10V", "QW_3V3", GND, "port supply at the socket (the shutter draws up to 650 mW)")
IC("U", "u_lep_esd1", "cs_probe:USBLC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
   named("USBLC6", {"IO1": "QW_SDA", "IO2": "QW_SCL", "GND": GND, "VBUS": "QW_3V3"}),
   "ESD on the Lepton socket's I2C lines", mpn="USBLC6-2SC6", lcsc="C7519")
IC("U", "u_lep_esd2", "cs_probe:USBLC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
   named("USBLC6", {"IO1": "LEP_SCK", "IO2": "LEP_MISO", "GND": GND, "VBUS": "QW_3V3"}),
   "ESD on SCK and MISO", mpn="USBLC6-2SC6", lcsc="C7519")
IC("U", "u_lep_esd3", "cs_probe:USBLC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
   named("USBLC6", {"IO1": "LEP_CS", "IO2": None, "GND": GND, "VBUS": "QW_3V3"}),
   "ESD on CS (second line unused)", mpn="USBLC6-2SC6", lcsc="C7519")
IC("J", "j_lep", "cs_probe:LEPTON8", "Lepton", "Connector_JST:JST_SH_SM08B-SRSS-TB_1x08-1MP_P1.00mm_Horizontal",
   named("LEPTON8", {"GND": GND, "3V3": "QW_3V3", "SDA": "QW_SDA", "SCL": "QW_SCL", "SCK": "LEP_SCK",
                     "MISO": "LEP_MISO", "CS": "LEP_CS", "MP": GND}),
   "FLIR Lepton socket (Breakout Board v2 by an 8-way SH-to-jumper lead)", mpn="SM08B-SRSS-TB(LF)(SN)", lcsc="C160407")

# ======================================================================================== meter front end
group("meter")
# COM is board ground. V/ohm input: 2 x 4.7M (each sees half the input) to MTR_TAP, 240k 0.1 % to VBIAS (AVDD/2,
# buffered): +-56 V gives +-1.40 V at the tap, inside the ADS1220's 0..3.0 V (PGA bypassed, AIN0-AIN3 differential,
# 2.048 V internal reference). Only the divider, its clamp and the buffer's input sit on the tap (review 2026-11-13,
# C1): both ADCs read it through buffer B (SCOPE_BUF), so the meter ADC's 1k + 10 nF filter no longer hangs on the
# 234k tap, where it bent the divider's compensation and the ADC's 3-5 nA of input current made 30-50 mV of offset
# at the socket (finding 13). The buffer is an OPA2328 (zero-crossover input, 50 uV max): the TLV9062 it replaces
# hands over between its two input pairs at 1.6-2.2 V on a 3.0 V supply (SBOS839 7.3.1), which is +4 to +28 V at the
# socket, and its offset moves there by up to a few mV (0.1 V at the socket), which a zero taken at 0 V cannot cover.
# Ohms: AVDD -> Schottky -> OHM_SRC -> Rref 9.98k (2 x 4.99k 0.1 %) -> OHM_REFN -> source photorelay -> V/ohm jack,
# and the jack -> sense photorelay -> OHM_SNS_IN -> 22k -> the ADS1220's AIN2 and REFN0 (the sense relay and its
# parts are at the end of this file, added 2026-11-13). The ADC reads the jack itself against the voltage across Rref
# and the source relay (REFP0 on OHM_SRC, REFN0 on the jack): R / (Rref + RON), ratiometric. The source relay's
# on-resistance (17 ohm typical, 35 ohm maximum at 25 C, about +0.5 %/K: Toshiba TLP176GA, 2019-06-17, table and
# RON-Ta curve) is no longer in the reading as an offset, which it was while the sense line left from OHM_REFN: it
# is 0.17-0.35 % of the scale now, taken out by one calibration point and moving 0.002 %/K. The sense relay carries
# only the ADC's input current (nA), so its own resistance drops microvolts. Firmware still nulls with the leads
# shorted (the leads themselves, and the nanoamps of the ADC's pins and the clamp through the 22k), but the null no
# longer follows the relay's temperature (about 0.1 ohm/K before). 100k from OHM_REFN to OHM_SNS_IN keeps
# the ADC's pins on a defined level with both relays off and gives the old reading (R + RON over Rref) with the
# sense relay off; with both on it adds RON x RON / 100k to the zero, 0.003 ohm typical and 0.012 ohm at most.
# Both relays are off at reset and keep the source off the jack in volts mode (TLP176GA: 400 V off-state); each
# off relay hangs its 70 pF (typical) on the jack, so volts and scope mode see about 140 pF there. Above 10k the
# divider itself measures ohms (VBIAS drives ~150 nA through it). Faults: 60 V on the jack with the source relay on
# drives ~5.7 mA through Rref into the OHM_SRC clamp, and with the sense relay on ~2.5 mA through r_ohm_sns into
# OHM_SNS's, both into 3V3 (never AVDD); with one relay on and the other off the 100k carries 0.5 mA between them.
BANANA = "cs_probe:Banana_Amass_24.245_RA"
IC("J", "j_com", "Connector_Generic:Conn_01x01", "COM", BANANA, {"1": GND},
   "COM 4 mm shrouded socket, black, right angle at the top edge (through hole)", mpn="24.245.2", lcsc="C7437327")
IC("J", "j_vohm", "Connector_Generic:Conn_01x01", "V/OHM", BANANA, {"1": "MTR_V"},
   "V/ohm 4 mm shrouded socket, red, 19.05 mm from COM (dual plugs fit)", mpn="24.245.1", lcsc="C7437326")
IC("J", "j_ma", "Connector_Generic:Conn_01x01", "mA", BANANA, {"1": "MTR_A"}, "mA 4 mm shrouded socket, red",
   mpn="24.245.1", lcsc="C7437326")
IC("D", "d_mtr_tvs", "Device:D_TVS", "SMAJ70CA", "Diode_SMD:D_SMA", {"1": "MTR_V", "2": GND},
   "V/ohm surge clamp, bidirectional 70 V standoff (not conducting at 60 V; 200 nA max leakage at 70 V)",
   mpn="SMAJ70CA-TR", lcsc="C132932")
R("r_div_t1", "4.7M", "MTR_V", "MTR_D1", "input divider top 1 of 2 (1206, 200 V; 30 V each at 60 V)", fp=R1206,
  mpn="1206W4F4704T5E", lcsc="C37800")
R("r_div_t2", "4.7M", "MTR_D1", "MTR_TAP", "input divider top 2 of 2", fp=R1206, mpn="1206W4F4704T5E", lcsc="C37800")
R("r_div_b", "240k 0.1%", "MTR_TAP", "VBIAS", "input divider bottom (ratio 1/40.2), thin film 25 ppm",
  mpn="RT0402BRD07240KL", lcsc="C852659")
# 0805 and 100 V: their pads sit 0.9 mm apart, over the meter's 0.6 mm input clearance (a 0402's are 0.4 mm).
# 100 V or more: each sees half of the SMAJ70CA's 113 V clamp. JLC's only 0805 one is Murata GQM C0G 250 V
# (the +-0.1 pF grade, C2357076, has no EasyEDA footprint for the placement check, so the +-0.25 pF grade)
C("c_div_t1", "5.1pF 100V", "MTR_V", "MTR_D1", "divider compensation (tune at bring-up: C_top x 4.7M = C_bot x 240k)",
  fp=C0805, mpn="GQM2195C2E5R1CB12D", lcsc="C6627258")
C("c_div_t2", "5.1pF 100V", "MTR_D1", "MTR_TAP", "divider compensation", fp=C0805, mpn="GQM2195C2E5R1CB12D",
  lcsc="C6627258")
C("c_div_b", "91pF 50V", "MTR_TAP", "VBIAS", "divider compensation (bottom): the tap needs 2.55 pF x 9.4M / 240k = "
  "99.9 pF in all, and the clamp, the buffer input and the track bring about 9 pF of it (the meter ADC's filter is "
  "off the tap now); C0G 1 %, tuned at bring-up with the top pair", mpn="CC0402FRNPO9BN910", lcsc="C541440")  # JLC 11,347
IC("D", "d_tap_clamp", "cs_probe:BAV199", "BAV199", SOT23, named("BAV199", {"A": GND, "K": "AVDD", "K/A": "MTR_TAP"}),
   "tap clamp to AVDD/GND (ESD; never conducts at +-60 V in), 5 nA leakage", mpn="BAV199LT1G", lcsc="C145516")
# VBIAS = AVDD / 2, buffered
R("r_vb_t", "10k", "AVDD", "VBIAS_SET", "VBIAS divider")
R("r_vb_b", "10k", "VBIAS_SET", GND, "VBIAS divider")
C("c_vb_set", "1uF 10V", "VBIAS_SET", GND, "VBIAS divider filter")
IC("U", "u_mtr_oa", "cs_probe:OPA2328", "OPA2328DGKR", "Package_SO:VSSOP-8_3x3mm_P0.65mm",
   named("OPA2328", {"OUT1": "VBIAS_OA", "IN1-": "VBIAS_OA", "IN1+": "VBIAS_SET", "V-": GND,
                     "IN2+": "MTR_TAP", "IN2-": "SCOPE_BUF", "OUT2": "SCOPE_BUF", "V+": "AVDD"}),
   "A: VBIAS buffer; B: tap buffer for both ADCs (the 24-bit meter ADC and the 1 MSPS scope ADC). OPA2328: 50 uV max "
   "offset (2 mV at the socket), 1 uV/C max drift, 1 pA bias at 25 C (10 pA to 85 C: 2 uV on the 234k tap), 40 MHz, "
   "one input pair over the whole range (SBOS957G 5.7). The same VSSOP-8 pins as the TLV9062 it replaces. 3.8 mA per "
   "amplifier (4.5 max). Stable into 28 pF at gain 1: its loads sit behind 100 R and 1k, the VBIAS reservoir behind "
   "49.9 R", mpn="OPA2328DGKR", lcsc="C5214797", ds="https://www.ti.com/lit/ds/symlink/opa2328.pdf")  # JLC 5,109
C("c_mtr_oa", "100nF", "AVDD", GND, "op amp supply")
R("r_vbias_iso", "49.9R", "VBIAS_OA", "VBIAS", "isolates the buffer from the VBIAS cap")
C("c_vbias", "1uF 10V", "VBIAS", GND, "VBIAS reservoir")
# current: mA jack -> 3 A fuse -> 25 mOhm shunt -> COM; antiparallel Schottkys carry a fault until the fuse opens
IC("F", "f_ma", "Device:Fuse", "3A 0451003.MRL", "Fuse:Fuse_Littelfuse-NANO2-451_453", {"1": "MTR_A", "2": "MTR_SHUNT"},
   "current input fuse, Nano2 3 A, 125 V, 50 A break", mpn="0451003.MRL", lcsc="C13982")
R("r_shunt", "25m 1%", "MTR_SHUNT", GND, "current shunt 25 mOhm 2 W (2 A = 50 mV; 0.1 W)", fp="Resistor_SMD:R_2512_6332Metric",
  mpn="RLP25FEER025", lcsc="C393084")
D("d_shunt_p", "SS34", GND, "MTR_SHUNT", "Diode_SMD:D_SMA", "shunt clamp (+): holds the shunt below 0.5 V until the fuse "
  "opens", lib="Device:D_Schottky", mpn="SS34", lcsc="C8678")
D("d_shunt_n", "SS34", "MTR_SHUNT", GND, "Diode_SMD:D_SMA", "shunt clamp (-)", lib="Device:D_Schottky", mpn="SS34",
  lcsc="C8678")
# ohms source
D("d_ohm_src", "BAT54WS", "OHM_SRC", "AVDD", SOD323, "ohms source: blocks a fault from back-feeding AVDD",
  lib="Device:D_Schottky", mpn="BAT54WS", lcsc="C3040452")
IC("D", "d_ohm_src_cl", "cs_probe:BAV199", "BAV199", SOT23, named("BAV199", {"A": GND, "K": "3V3", "K/A": "OHM_SRC"}),
   "OHM_SRC clamp to 3V3/GND (fault current into the big rail)", mpn="BAV199LT1G", lcsc="C145516")
C("c_ohm_src", "100nF", "OHM_SRC", GND, "ohms source reservoir")
R("r_ref1", "4.99k 0.1%", "OHM_SRC", "OHM_RM", "Rref 1 of 2 (1206 thin film: 0.16 W each in the 60 V fault)", fp=R1206,
  mpn="RT1206BRD074K99L", lcsc="C870775")
R("r_ref2", "4.99k 0.1%", "OHM_RM", "OHM_REFN", "Rref 2 of 2", fp=R1206, mpn="RT1206BRD074K99L", lcsc="C870775")
IC("U", "u_ohm_sw", "cs_probe:TLP176GA", "TLP176GA", "Package_SO:SO-4_4.4x3.9mm_P2.54mm",
   named("TLP176GA", {"A": "OHM_LED_A", "K": GND, "D1": "OHM_REFN", "D2": "MTR_V"}),
   "ohms source switch: photorelay 400 V, off at reset (volts mode never sees the source)", mpn="TLP176GA(TP,F)",
   lcsc="C516859")
# Relay LED: Toshiba recommends 5 mA at least (7.5 typ, 25 max; trigger 3 mA max at 25 C, about 1.3 times that at
# 65 C by its curve). 220R gives 6.7 mA worst case (3V3 -3 %, LED 1.3 V, the pin's 57 ohm at its 12 mA drive), 8.8 mA
# typical, 10.5 mA at most. It was 330R until 2026-11-13: 4.8 mA worst case, under the recommendation (review C15,
# from Toshiba's datasheet of 2019-06-17).
R("r_ohm_led", "220R", "OHM_EN", "OHM_LED_A", "relay LED 8.8 mA (6.7 mA worst case; Toshiba recommends 5 mA at least)")
R("r_ohm_sns", "22k", "OHM_SNS_IN", "OHM_SNS", "ADC sense path limit, behind the sense relay (it left from OHM_REFN "
  "until 2026-11-13). 1206: 0.14 W in the 60 V fault", fp=R1206)
IC("D", "d_ohm_sns_cl", "cs_probe:BAV199", "BAV199", SOT23, named("BAV199", {"A": GND, "K": "3V3", "K/A": "OHM_SNS"}),
   "OHM_SNS clamp to 3V3/GND", mpn="BAV199LT1G", lcsc="C145516")
# ADS1220: AIN0 the buffered tap, AIN3 VBIAS (volts and ohms-high: AIN0-AIN3), AIN1 shunt (vs AVSS), AIN2 ohms sense
# with REF0 = Rref
R("r_madc_ain0", "1k", "SCOPE_BUF", "MADC_AIN0", "anti-alias, from the buffered tap (review 2026-11-13, C1: it was "
  "on the tap itself)")
C("c_madc_ain0", "10nF 50V", "MADC_AIN0", GND, "anti-alias (16 kHz)")
R("r_madc_ain3", "1k", "VBIAS", "MADC_AIN3", "anti-alias (matched to AIN0)")
C("c_madc_ain3", "10nF 50V", "MADC_AIN3", GND, "anti-alias")
R("r_madc_ain1", "1k", "MTR_SHUNT", "MADC_AIN1", "shunt sense (Kelvin from the shunt pad)")
C("c_madc_ain1", "100nF", "MADC_AIN1", GND, "shunt sense filter (1.6 kHz)")
R("r_madc_ain2", "1k", "OHM_SNS", "MADC_AIN2", "ohms sense (AIN2 and REFN0): the jack through the sense relay and 22k")
C("c_madc_ain2", "10nF 50V", "MADC_AIN2", GND, "ohms sense filter")
R("r_madc_refp", "1k", "OHM_SRC", "MADC_REFP", "ohms reference top (REFP0)")
C("c_madc_refp", "10nF 50V", "MADC_REFP", GND, "ohms reference filter")
IC("U", "u_madc", "cs_probe:ADS1220", "ADS1220IPWR", "Package_SO:TSSOP-16_4.4x5mm_P0.65mm",
   named("ADS1220", {"SCLK": "MADC_SCK", "CS": "MADC_CS_N", "CLK": GND, "DGND": GND, "AVSS": GND,
                     "AIN3/REFN1": "MADC_AIN3", "AIN2": "MADC_AIN2", "REFN0": "MADC_AIN2", "REFP0": "MADC_REFP",
                     "AIN1": "MADC_AIN1", "AIN0/REFP1": "MADC_AIN0", "AVDD": "AVDD", "DVDD": "3V3", "DRDY": None,
                     "DOUT/DRDY": "MADC_DOUT", "DIN": "MADC_DIN"}),
   "meter ADC, 24 bit, 20 SPS-2 kSPS: volts, current, ohms (ratiometric), internal oscillator", mpn="ADS1220IPWR",
   lcsc="C48263")
C("c_madc_avdd", "1uF 10V", "AVDD", GND, "ADS1220 AVDD")
C("c_madc_avdd_hf", "100nF", "AVDD", GND, "ADS1220 AVDD HF")
C("c_madc_dvdd", "100nF", "3V3", GND, "ADS1220 DVDD")
TP("tp_mtr_tap", "SADC_IN", "the buffered divider tap, at the scope ADC's input behind 100 R (a probe here loads "
   "neither the 234k tap nor the buffer's output; C1)")
TP("tp_vbias", "VBIAS", "VBIAS")

# ======================================================================================== slow scope ADC (1 MSPS)
group("scope_adc")
R("r_sadc_in", "100R", "SCOPE_BUF", "SADC_IN", "ADC drive RC")
C("c_sadc_in", "470pF 50V", "SADC_IN", GND, "ADC drive RC (3.4 MHz)")
IC("U", "u_sadc", "cs_probe:ADS7042", "ADS7042IDCUR", "Package_SO:VSSOP-8_2.3x2mm_P0.5mm",
   named("ADS7042", {"DVDD": "3V3", "SCLK": "SADC_SCK", "SDO": "SADC_SDO", "CS": "SADC_CS_N", "AINM": GND,
                     "AINP": "SADC_IN", "AVDD": "AVDD", "GND": GND}),
   "scope ADC 12 bit 1 MSPS on the buffered tap (AVDD 3.0 V is its reference; the ADS1220 measures AVDD and VBIAS)",
   mpn="ADS7042IDCUR", lcsc="C701641")
C("c_sadc_avdd", "4.7uF 10V", "AVDD", GND, "ADS7042 AVDD = reference: bulk at the pin", fp=C0603)
C("c_sadc_avdd_hf", "100nF", "AVDD", GND, "ADS7042 AVDD HF")
C("c_sadc_dvdd", "100nF", "3V3", GND, "ADS7042 DVDD")

# ======================================================================================== CC1101 433 MHz receiver (as cs_core)
group("cc1101")
FB("fb_cc", "1k@100MHz", "3V3", "CC_VDD", "supply filter", fp="Inductor_SMD:L_0402_1005Metric", mpn="BLM15AG102SN1D",
   lcsc="C76883")
C("c_cc_bulk", "1uF 16V", "CC_VDD", GND, "after the bead", fp=C0603)
IC("U", "u_cc", "cs_probe:CC1101", "CC1101RGPR", "Package_DFN_QFN:Texas_RGP0020H_VQFN-20-1EP_4x4mm_P0.5mm_EP2.4x2.4mm",
   named("CC1101", {"SCLK": "SPI_SCK", "SO(GDO1)": "SPI_MISO", "GDO2": "CC_GDO2", "DVDD": "CC_VDD", "DCOUPL": "CC_DCOUPL",
                    "GDO0(ATEST)": "CC_GDO0", "CSn": "CC_CS_N", "XOSC_Q1": "CC_XO1", "AVDD": "CC_VDD",
                    "XOSC_Q2": "CC_XO2", "RF_P": "CC_RF_P", "RF_N": "CC_RF_N", "GND": GND, "RBIAS": "CC_RBIAS",
                    "DGUARD": "CC_VDD", "SI": "SPI_MOSI"}),
   "433 MHz receiver (TI CC1101EM 434 MHz reference match, as cs_core). Receive-only: firmware never enables TX",
   mpn="CC1101RGPR", lcsc="C29953")
C("c_cc_dcoupl", "100nF", "CC_DCOUPL", GND, "digital regulator decoupling (C51)")
C("c_cc_dvdd", "100nF", "CC_VDD", GND, "DVDD (C41)")
C("c_cc_dguard", "220pF 50V", "CC_VDD", GND, "DGUARD (C181)")
C("c_cc_avdd9", "10nF", "CC_VDD", GND, "AVDD pin 9 (C91)")
C("c_cc_avdd11", "220pF 50V", "CC_VDD", GND, "AVDD pin 11 (C111)")
C("c_cc_avdd14", "10nF", "CC_VDD", GND, "AVDD pin 14 (C141)")
C("c_cc_avdd15", "220pF 50V", "CC_VDD", GND, "AVDD pin 15 (C151)")
R("r_cc_bias", "56k 1%", "CC_RBIAS", GND, "RBIAS (R171; 0603: JLC Basic)", fp=R0603)
IC("Y", "y_cc", "cs_probe:Crystal_4P", "26MHz 10pF", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
   named("Crystal_4P", {"XTAL1": "CC_XO1", "XTAL2": "CC_XO2", "GND": GND}), "26 MHz, 10 pF, 50 Ohm",
   mpn="X322526MMB4SI", lcsc="C15192")
C("c_cc_xo1", "15pF 50V", "CC_XO1", GND, "crystal load")
C("c_cc_xo2", "15pF 50V", "CC_XO2", GND, "crystal load")
C("c_cc_121", "3.9pF 50V", "CC_RF_P", "CC_RF_JOIN", "balun (C121)")
L("l_cc_121", "27nH", "CC_RF_P", "CC_L121", "Inductor_SMD:L_0402_1005Metric", "balun (L121)", mpn="LQG15HS27NJ02D", lcsc="C12669")
C("c_cc_124", "220pF 50V", "CC_L121", GND, "balun DC block (C124)")
C("c_cc_131", "3.9pF 50V", "CC_RF_N", GND, "balun (C131)")
L("l_cc_131", "27nH", "CC_RF_N", "CC_RF_JOIN", "Inductor_SMD:L_0402_1005Metric", "balun (L131)", mpn="LQG15HS27NJ02D", lcsc="C12669")
L("l_cc_122", "22nH", "CC_RF_JOIN", "CC_RF_F1", "Inductor_SMD:L_0402_1005Metric", "low-pass (L122)", mpn="LQG15HS22NJ02D", lcsc="C12670")
C("c_cc_122", "8.2pF 50V", "CC_RF_F1", GND, "low-pass (C122)")
L("l_cc_123", "27nH", "CC_RF_F1", "CC_RF_F2", "Inductor_SMD:L_0402_1005Metric", "low-pass (L123)", mpn="LQG15HS27NJ02D", lcsc="C12669")
C("c_cc_123", "5.6pF 50V", "CC_RF_F2", GND, "low-pass (C123)")
C("c_cc_125", "220pF 50V", "CC_RF_F2", "CC_RF_UFL", "output DC block (C125)")
IC("J", "j_cc_ant", "Connector:Conn_Coaxial", "U.FL 433", "Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical",
   {"1": "CC_RF_UFL", "2": GND}, "433 MHz antenna (case pigtail)", mpn="U.FL-R-SMT-1(80)", lcsc="C88374")
R("r_cc_cs", "10k", "CC_CS_N", "3V3", "CS idle high")
R("r_cc_gdo0", "100k", "CC_GDO0", "3V3", "GDO0 idles high")

# ======================================================================================== LoRa (NiceRF LoRa1262, SX1262)
group("lora")
IC("U", "u_lora", "cs_probe:LoRa1262", "LoRa1262-915TCXO", "cs_probe:NiceRF_LoRa1262",
   named("LoRa1262", {"GND": GND, "MISO": "SPI_MISO", "MOSI": "SPI_MOSI", "SCK": "SPI_SCK", "NSS": "LORA_NSS",
                      "NRESET": "LORA_NRST", "NC7": None, "ANT": "LORA_ANT", "DIO3": None, "NC12": None, "VCC": "3V3",
                      "NC14": None, "DIO1": "LORA_DIO1", "BUSY": "LORA_BUSY"}),
   "SX1262 module 900-940 MHz (AU915), TCXO on DIO3 (firmware: SetDIO3AsTcxoCtrl, SetDIO2AsRfSwitchCtrl; the RF "
   "switch is inside). Receive by default; transmit only for tests", mpn="LoRa1262-915TCXO", lcsc="C5356643")
C("c_lora_bulk", "10uF 10V", "3V3", GND, "TX bursts 130 mA", fp=C0603)
C("c_lora_hf", "100nF", "3V3", GND, "VCC HF")
R("r_lora_cs", "10k", "LORA_NSS", "3V3", "CS idle high")
R("r_lora_busy_pd", "100k", "LORA_BUSY", GND, "BUSY defined while the module is unpowered")
# 50 ohm line to the u.FL with pi pads (series 0R, both shunts unfitted) for a matching tweak
R("r_lora_pi_s", "0R", "LORA_ANT", "LORA_UFL", "antenna line series pad (pi: 0R)")
C("c_lora_pi_1", "DNP", "LORA_ANT", GND, "pi shunt at the module (not fitted)", dnp=True)
C("c_lora_pi_2", "DNP", "LORA_UFL", GND, "pi shunt at the u.FL (not fitted)", dnp=True)
IC("J", "j_lora_ant", "Connector:Conn_Coaxial", "U.FL LoRa", "Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical",
   {"1": "LORA_UFL", "2": GND}, "LoRa antenna (case pigtail)", mpn="U.FL-R-SMT-1(80)", lcsc="C88374")

# ======================================================================================== broadband RF detector (AD8319)
group("rfdet")
# 1 MHz-10 GHz log detector: "is something sending" for anything the named scans miss. 22 mA, so it is switched (off at
# reset). Input max +12 dBm: firmware blanks it while our own LoRa/Wi-Fi transmit; pi pads allow an attenuator.
IC("U", "u_rf_sw", "cs_probe:TPS22918", "TPS22918DBVR", "Package_TO_SOT_SMD:SOT-23-6",
   named("TPS22918", {"VIN": "3V3", "GND": GND, "ON": "RFDET_EN", "CT": None, "QOD": "RFDET_VCC", "VOUT": "RFDET_VCC"}),
   "RF detector supply switch, off at reset (RFDET_EN pulled low)", mpn="TPS22918DBVR", lcsc="C131941")
C("c_rf_sw_in", "1uF 10V", "3V3", GND, "switch input")
IC("J", "j_rf_ant", "Connector:Conn_Coaxial", "U.FL wideband", "Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical",
   {"1": "RFDET_UFL", "2": GND}, "wideband antenna (case pigtail)", mpn="U.FL-R-SMT-1(80)", lcsc="C88374")
C("c_rf_att_1", "DNP", "RFDET_UFL", GND, "attenuator pi shunt (not fitted)", dnp=True)
R("r_rf_att_s", "0R", "RFDET_UFL", "RFDET_RF", "attenuator pi series (0R = no attenuation)")
C("c_rf_att_2", "DNP", "RFDET_RF", GND, "attenuator pi shunt (not fitted)", dnp=True)
R("r_rf_term", "49.9R 1%", "RFDET_RF", GND, "50 ohm input termination (AD8319 fig. 22 has 52.3R; 49.9R, a JLC Basic value, in parallel with the input still gives about 48 ohm)")
C("c_rf_inhi", "47nF", "RFDET_RF", "RFDET_INHI", "INHI coupling", mpn="CC0402JRX7R9BB473",
  lcsc="C576715")                       # 50 V X7R 5 %, JLC 75,099 (2026-11-06; the 10 V pick C1852985 had 13)
C("c_rf_inlo", "47nF", "RFDET_INLO", GND, "INLO AC ground", mpn="CC0402JRX7R9BB473", lcsc="C576715")
IC("U", "u_rfdet", "cs_probe:AD8319", "AD8319ACPZ-R7", "cs_probe:LFCSP-8-1EP_3x2mm_P0.5mm_AD8319",
   named("AD8319", {"INHI": "RFDET_INHI", "COMM": GND, "CLPF": "RFDET_CLPF", "VSET": "RFDET_VSET", "VOUT": "RFDET_VOUT",
                    "TADJ": "RFDET_TADJ", "VPOS": "RFDET_VCC", "INLO": "RFDET_INLO", "EP": GND}),
   "1 MHz-10 GHz log detector, -22 mV/dB (1.5 V no signal, 0.35 V strong)", mpn="AD8319ACPZ-R7", lcsc="C21652")
C("c_rf_vpos_hf", "100pF 50V", "RFDET_VCC", GND, "VPOS HF, at the pin")
C("c_rf_vpos", "100nF", "RFDET_VCC", GND, "VPOS")
C("c_rf_clpf", "1nF 50V", "RFDET_CLPF", GND, "video bandwidth ~210 kHz")
R("r_rf_vset", "0R", "RFDET_VOUT", "RFDET_VSET", "measurement mode: VOUT to VSET")
R("r_rf_tadj", "8.06k 1%", "RFDET_TADJ", GND, "temperature trim for 1.8-3.6 GHz (table 4)")
R("r_rf_out", "1k", "RFDET_VOUT", "RFDET_OUT", "output to the RP2350 ADC0")
C("c_rf_out", "1nF 50V", "RFDET_OUT", GND, "ADC input filter")

# ======================================================================================== screen, buttons, buzzer, LED
group("ui")
# 2.0" 240 x 320 ST7789 SPI panel (HS20HS072RX, hand-plugged): no 1.9" 170 x 320 panel is stocked at JLC
IC("J", "j_lcd", "cs_probe:FPC_12", "LCD FPC", "Connector_FFC-FPC:Hirose_FH12-12S-0.5SH_1x12-1MP_P0.50mm_Horizontal",
   named("FPC_12", {"1": GND, "2": "LCD_CS_N", "3": "LCD_DC", "4": "SPI_SCK", "5": "SPI_MOSI", "6": "LCD_RST_N",
                    "7": None, "8": "3V3", "9": "3V3", "10": "LCD_LEDA", "11": "LCD_LEDK", "12": GND, "MP": GND}),
   "screen ribbon (HS20HS072RX pin order: GND, CS, RS, SCL, SDA, RST, NC, IOVCC, VCC, LEDA, LEDK, GND)",
   mpn="FH12-12S-0.5SH(55)", lcsc="C88360")
C("c_lcd_bulk", "1uF 10V", "3V3", GND, "panel VCC/IOVCC")
C("c_lcd_hf", "100nF", "3V3", GND, "panel HF")
R("r_lcd_leda", "33R", "VSYS", "LCD_LEDA", "backlight current (<= 48 mA at VSYS 4.4 V, Vf 2.8 V; 33R is JLC Basic)", fp=R0805)
IC("Q", "q_lcd_bl", "Transistor_FET:AO3400A", "AO3400A", SOT23, {"1": "LCD_BL", "2": GND, "3": "LCD_LEDK"},
   "backlight PWM switch (dark at reset: LCD_BL pulled low)", **NFET)
R("r_lcd_cs", "10k", "LCD_CS_N", "3V3", "CS idle high")
button("sw_up", "BTN_UP_N", "UP", "UP button")
button("sw_ok", "CHG_QON", "OK", "OK button, straight on the charger's QON (0 V when pressed): wakes the board from "
       "ship mode and, held 8-12 s, resets it; the S3 reads it through d_qon")
button("sw_down", "BTN_DOWN_N", "DOWN", "DOWN button")
for net in ("BTN_UP_N", "BTN_OK_N", "BTN_DOWN_N"):
    R(f"r_{net.lower()}", "10k", net, "3V3_S3", "button pull-up")
# buzzer: continuity beeper and alerts, driven by the RP2350 (it reads the meter)
R("r_bz_g", "100R", "BUZZER", "BZ_G", "gate R")
R("r_bz_pd", "4.7k", "BZ_G", GND, "silent at reset and with the pin released (8.2k or less to ground through the "
  "100 R, RP2350 erratum E9); 0.7 mA when driven, the gate at 3.2 V")
IC("Q", "q_bz", "Transistor_FET:AO3400A", "AO3400A", SOT23, {"1": "BZ_G", "2": GND, "3": "BZ_K"}, "buzzer switch",
   **NFET)
R("r_bz", "10R", "3V3", "BZ_A", "limits the coil current (12 ohm coil, 3 V rated)", fp=R0603)
IC("BZ", "bz", "cs_probe:Buzzer_2P", "MLT-5020", "cs_probe:Buzzer_MLT-5020_5x5mm",
   named("Buzzer_2P", {"+": "BZ_A", "-": "BZ_K", "MP": None}), "4 kHz magnetic buzzer 5 x 5 mm", mpn="MLT-5020",
   lcsc="C94598")
D("d_bz", "1N4148W", "BZ_A", "BZ_K", "Diode_SMD:D_SOD-123", "coil flyback", mpn="1N4148W",
  lcsc="C81598")
IC("D", "d_led", "cs_probe:WS2812B_2020", "WS2812B-2020", "LED_SMD:LED_WS2812B-2020_PLCC4_2.0x2.0mm",
   named("WS2812B_2020", {"DO": None, "GND": GND, "DI": "LED_DI", "VDD": "3V3"}), "status RGB LED (S3 RMT)",
   mpn="WS2812B-2020-V6", lcsc="C52917434")
R("r_led_di", "33R", "LED_DATA", "LED_DI", "data series R")
C("c_led", "100nF", "3V3", GND, "LED VDD")

# ======================================================================================== target supply VIO (1.2-5.2 V)
group("vtarget")
# TPS631000 buck-boost from VSYS, set by current injection into FB from channel C of the MCP4728 (VT_SET; review
# 2026-11-13, C4: the filtered RP2350 PWM it replaces swung between 3V3 and ground, so VIO followed 3V3; the DAC's
# 2.048 V reference does not): Vout = 0.5 + 390k x (0.5 / 56k + (0.5 - VT_SET) / 160k) = 5.201 - 2.4375 x VT_SET.
# 5.2 V at code 0, 5.0 V at code 165, 3.3 V at 1560, 1.8 V at 2791, 1.2 V at 3283; 1.22 mV per code. Firmware keeps
# the code at or under the 1.2 V one, and trims against the INA226 (0x40): untrimmed, the DAC's +-20 mV offset,
# +-1.25 % gain and +-2 % reference (DS22187E p.3) and the 1 % resistors leave up to about +-0.2 V, worst case.
# The sense is falling, and the DAC's factory code 0 is the 5.2 V top. So: the converter is off in hardware at
# power-up and at every reset of the S3 (VT_EN_REQ on the reset expander, pull-down on EN); bring-up stores the 1.2 V
# code in the DAC's EEPROM, so it powers up at the bottom; firmware writes channel C and reads it back before it
# enables the converter; and with no DAC drive at all (part missing or unpowered) the 100k to 3V3 on VT_SET puts the
# set point under the converter's range, the lowest output.
# Forced PWM (MODE high), so the converter also sinks the probe clamps' fault current back into the battery.
# The INA226 (0x40) reads volts and amps; its ALERT (latched, shunt over-limit ~0.55 A) pulls EN low: a resettable fuse.
# VIO is the probe header's VOUT/VREF pin: with the converter off a target can feed VIO itself (VREF mode).
link("lk_vsys_vt", "VSYS", "VSYS_VT", "target converter input current", fp=R1206, mpn="CRCW12060000Z0EAHP",
     lcsc="C844862")
C("c_vt_in1", "22uF 10V", "VSYS_VT", GND, "converter input", fp=C0603, mpn="CL10A226MQ8NRNC", lcsc="C59461")
C("c_vt_in2", "100nF", "VSYS_VT", GND, "converter input HF")
IC("U", "u_vt", "cs_probe:TPS631000", "TPS631000DRLR", "Package_TO_SOT_SMD:SOT-583-8",
   named("TPS631000", {"VOUT": "VT_BB", "LX2": "VT_LX2", "LX1": "VT_LX1", "VIN": "VSYS_VT", "EN": "VT_EN",
                       "MODE": "3V3", "GND": GND, "FB": "VT_FB"}),
   "target supply buck-boost 1.2-5.2 V, 0.5 A limit (firmware + INA226)", mpn="TPS631000DRLR", lcsc="C5219190")
L("l_vt", "1uH FXL0420-1R0-M", "VT_LX1", "VT_LX2", "Inductor_SMD:L_Changjiang_FXL0420", "1 uH (the charger's part)",
  mpn="FXL0420-1R0-M", lcsc="C167203")
C("c_vt_o1", "47uF 6.3V", "VT_BB", GND, "output (TI: 47 uF)", fp=C0805, mpn="CL21A476MQYNNNE", lcsc="C16780")
C("c_vt_o2", "22uF 25V", "VT_BB", GND, "output", fp=C0805, mpn="CL21A226MAQNNNE", lcsc="C45783")
R("r_vt_fbt", "390k", "VT_BB", "VT_FB", "FB top", fp=R0603)
R("r_vt_fbb", "56k", "VT_FB", GND, "FB bottom (was 47k: the top of the range, 5.2 V, with the DAC at 0 V)", fp=R0603)
R("r_vt_inj", "150k", "VT_DAC", "VT_FB", "FB injection from the DAC (was 270k: the DAC's 2.048 V span is smaller "
  "than the PWM's 3.3 V); 160k with r_vt_dac: 2.4375 V of VIO per volt", fp=R0603)
R("r_vt_dac", "10k", "VT_SET", "VT_DAC", "set-point filter from DAC channel C", fp=R0603)
C("c_vt_dac", "1uF 10V", "VT_DAC", GND, "set-point filter, 9.4 ms: a new code moves VIO smoothly", fp=C0603)
R("r_vt_set_pu", "100k", "VT_SET", "3V3", "with no DAC drive (part missing or unpowered) VT_SET goes to 3V3 = the "
  "lowest output; 33 uA into the DAC's output at most (1 Ohm DC output impedance, DS22187E electrical table). 10k "
  "before, on the PWM pin")
R("r_vt_en", "10k", "VT_EN_REQ", "VT_EN", "expander drive; the INA226 alert can pull EN low against it")
R("r_vt_en_pd", "100k", "VT_EN", GND, "converter off at power-up and reset")
R("r_vt_shunt", "100m 1%", "VT_BB", "VIO", "target current shunt 0.1 ohm (0.5 A = 50 mV)", fp=R0805,
  mpn="RL10FTNR100", lcsc="C160917")
R("r_vt_snsp", "10R", "VT_BB", "VT_SNSP", "INA226 IN+ filter, Kelvin from the shunt pad")
R("r_vt_snsn", "10R", "VIO", "VT_SNSN", "INA226 IN- filter, Kelvin from the shunt pad")
C("c_vt_sns", "100nF", "VT_SNSP", "VT_SNSN", "INA226 differential filter")
IC("U", "u_vt_ina", "cs_probe:INA226", "INA226AIDGSR", "Package_SO:MSOP-10_3x3mm_P0.5mm",
   named("INA226", {"A1": GND, "A0": GND, "ALERT": "VT_EN", "SDA": "I2C_SDA", "SCL": "I2C_SCL", "VS": "3V3",
                    "GND": GND, "VBUS": "VIO", "IN-": "VT_SNSN", "IN+": "VT_SNSP"}),
   "target supply volts/amps, I2C 0x40; ALERT (latched shunt over-limit) switches the converter off",
   mpn="INA226AIDGSR", lcsc="C49851")
C("c_vt_ina", "100nF", "3V3", GND, "INA226 VS")
# VIO clamp: the probe-pin clamps dump fault current into VIO. With the converter on it sinks it; with it off this
# TL431 holds VIO at 5.66 V (sinks up to 100 mA: two pins at 25 V). Its divider also discharges VIO (0.22 mA at 5 V).
IC("D", "u_vio_clamp", "Reference_Voltage:TL431DBZ", "TL431BIDBZR", SOT23, {"1": "VIO", "2": "VIO_CLREF", "3": GND},
   "VIO shunt clamp 5.66 V (+-1.5 %), 100 mA", mpn="TL431BIDBZR", lcsc="C41283")
R("r_vio_clt", "12.7k 1%", "VIO", "VIO_CLREF", "clamp divider top")
R("r_vio_clb", "10k 1%", "VIO_CLREF", GND, "clamp divider bottom")
C("c_vio1", "1uF 10V", "VIO", GND, "VIO at the translators", fp=C0603)
C("c_vio2", "1uF 10V", "VIO", GND, "VIO at the header", fp=C0603)
R("r_vio_mon_t", "100k", "VIO", "VIO_MON", "VIO to the RP2350 ADC2 (6.6 V full scale)")
R("r_vio_mon_b", "100k", "VIO_MON", GND, "VIO monitor divider")
C("c_vio_mon", "10nF", "VIO_MON", GND, "monitor filter")
TP("tp_vio", "VIO", "VIO / target supply")

# ======================================================================================== probe pins (J12, 16 channels)
group("probe_io")
# Each pin: header -> 560R anti-surge (0805, 0.5 W; 29.6 V for 5 s) -> node; BAV99 node clamp to VIO/GND; 1M to GND
# (open inputs read low). IO0-7: 74LVC1T45 each (DIR low = input at reset, 4.7k), A side to the RP2350 through 100R;
# switched 10k pull-ups (TPS22918 from VIO, off at reset). LA8-15: one 74LVC8T245, B to A only (DIR, OE low).
# Translators are in suspend (both sides high-Z) while VIO is off. 25 V on a pin: 41 mA into VIO, node VIO + 1 V.
# Both translator types are Nexperia parts specified from 1.2 V to 5.5 V on either supply (74LVC1T45 Rev. 10 and
# 74LVC8T245 Rev. 6, recommended operating conditions): 1.2 V is the floor with nothing specified under it, and at
# 1.2 V drive and speed are typical figures only. Firmware keeps VIO at 1.20 V or more (review 2026-11-13, C15).
HDR = {"1": "VIO", "2": GND, "19": GND, "20": GND}
for n in range(8):
    HDR[str(3 + n)] = f"P_IO{n}"
for n in range(8, 16):
    HDR[str(3 + n)] = f"P_LA{n}"
IC("J", "j_probe", "Connector_Generic:Conn_02x10_Odd_Even", "PROBE", "Connector_IDC:IDC-Header_2x10_P2.54mm_Vertical",
   HDR, "probe header 2x10 shrouded: 1 VOUT/VREF, 2 GND, 3-10 IO0-7, 11-18 LA8-15, 19-20 GND", mpn="2.54-2*10P",
   lcsc="C3405")
for n in range(16):
    kind = "IO" if n < 8 else "LA"
    pin, node = f"P_{kind}{n}", f"{kind}{n}_B"
    R(f"r_p{n}", "560R", pin, node, f"probe {kind}{n} series R (anti-surge 0.5 W)", fp=R0805, mpn="ERJ-P06F5600V",
      lcsc="C441979")
    IC("D", f"d_p{n}", "cs_probe:BAV99", "BAV99", SOT23, named("BAV99", {"A": GND, "K": "VIO", "K/A": node}),
       f"probe {kind}{n} clamp to VIO/GND", mpn="BAV99,215", lcsc="C2500")
    R(f"r_p{n}_pd", "1M", node, GND, f"probe {kind}{n}: open input reads low")
for n in range(8):
    IC("U", f"u_io{n}", "cs_probe:LVC1T45", "74LVC1T45GW", "Package_TO_SOT_SMD:SOT-363_SC-70-6",
       named("LVC1T45", {"VCCA": "3V3", "GND": GND, "A": f"IO{n}_AR", "B": f"IO{n}_B", "DIR": f"DIR{n}", "VCCB": "VIO"}),
       f"probe IO{n} translator (DIR high = drive the pin)", mpn="74LVC1T45GW,125", lcsc="C478004")
    R(f"r_io{n}_a", "100R", f"IO{n}_A", f"IO{n}_AR", f"IO{n} A-side R: limits a direction clash")
    R(f"r_dir{n}", "4.7k", f"DIR{n}", GND, f"IO{n} input at reset and with the RP2350's pin released (8.2k or less to "
      "ground, erratum E9); 0.7 mA when driven")
    R(f"r_pu{n}", "10k", "PU_RAIL", f"IO{n}_B", f"IO{n} switched pull-up")
    C(f"c_io{n}_b", "100nF", "VIO", GND, f"IO{n} translator VCCB")
    if n % 2 == 0:
        C(f"c_io{n}_a", "100nF", "3V3", GND, f"IO{n}/IO{n + 1} translators VCCA")
LA = {"VCCA": "3V3", "DIR": GND, "GND": GND, "OE": GND, "VCCB": "VIO"}
for k in range(8):
    LA[f"A{k + 1}"] = f"LA{8 + k}_A"
    LA[f"B{k + 1}"] = f"LA{8 + k}_B"
IC("U", "u_la", "cs_probe:LVC8T245", "74LVC8T245PW", "Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm", named("LVC8T245", LA),
   "logic inputs LA8-15 translator, B to A only", mpn="74LVC8T245PW,118", lcsc="C458788")
C("c_la_a", "100nF", "3V3", GND, "LA translator VCCA")
C("c_la_b", "100nF", "VIO", GND, "LA translator VCCB")
IC("U", "u_pu", "cs_probe:TPS22918", "TPS22918DBVR", "Package_TO_SOT_SMD:SOT-23-6",
   named("TPS22918", {"VIN": "VIO", "GND": GND, "ON": "PU_EN", "CT": None, "QOD": "PU_RAIL", "VOUT": "PU_RAIL"}),
   "IO0-7 pull-up rail from VIO (works from 1 V), off at reset", mpn="TPS22918DBVR", lcsc="C131941")
C("c_pu", "100nF", "PU_RAIL", GND, "pull-up rail")

# ======================================================================================== I/O expander (slow controls)
group("expander")
# Hardware off when the S3 resets or hangs (review 2026-11-13, C6). Both expanders are TCA6408A now: the TCA9534's
# land, registers and port pins, with a RESET pin in place of A2 (and one supply pin more in place of A0). EXP_RST_N
# (the parts at the end of this file) goes low while the S3's EN is low and whenever the S3 stops kicking the
# STWD100 watchdog; every expander pin then becomes an input within 600 ns and the pull resistors turn off the bench
# supply, both input switches, the target supply, the socket power and the rest.
IC("U", "u_exp", "cs_probe:TCA6408A", "TCA6408APWR", "Package_SO:TSSOP-16_4.4x5mm_P0.65mm",
   named("TCA6408A", {"VCCI": "3V3", "ADDR": GND, "RESET": "EXP_RST_N", "P0": "USB_SEL", "P1": "PU_EN",
                      "P2": "RFDET_EN", "P3": "VT_EN_REQ", "P4": "LCD_RST_N", "P5": "BN_EN_REQ", "P6": "BN_BAT_REQ",
                      "P7": "QW_EN", "GND": GND, "INT": "PWR_INT", "SCL": "I2C_SCL", "SDA": "I2C_SDA", "VCCP": "3V3"}),
   "slow controls, I2C 0x20 (ADDR low, SCPS192E 8.6.1). Its pins are inputs at power-up and after every EXP_RST_N "
   "(8.3.4; within 600 ns, 6.7): the pull-downs below hold every control off until firmware writes it",
   mpn="TCA6408APWR", lcsc="C206177", ds="https://www.ti.com/lit/ds/symlink/tca6408a.pdf")  # JLC 5,655 (2026-11-13)
C("c_exp", "100nF", "3V3", GND, "expander VCCP")
for net, what in (("USB_SEL", "USB data: pass-through (low) or RP2350 host"), ("PU_EN", "probe pull-ups off"),
                  ("RFDET_EN", "RF detector off"), ("LCD_RST_N", "screen held in reset"), ("QW_EN", "Qwiic port off")):
    R(f"r_{net.lower()}_pd", "100k", net, GND, f"default: {what}")

# ======================================================================================== mechanical, test pads
group("mech")
for h in range(1, 5):
    add("H", f"h{h}", "Mechanical:MountingHole_Pad", "M3", "MountingHole:MountingHole_3.2mm_M3_Pad", {"1": GND},
        "M3 corner hole (case bosses)", no_bom=True)
for net in ("VBUS_OWN", "VSYS", "VBAT", "3V3", GND):
    TP(f"tp_{net.lower()}", net, f"{net} test pad")

# ======================================================================================== added with the HotRod swap
# (2026-10-26, the charger_3v3 cell): numbered after every other part so no earlier designator moves
group("usb_own")
# J1 over-voltage cut-off (LM74502 DS SNOSDE5A figure 9-10 p18, one FET): the charger's VBUS is now rated 22 V (BQ25619
# DS p7; the BQ25628 was 26 V), and a faulty charger, or J4 looped into J1 while the pass-through runs at 20 V, would
# put 20 V on this 5 V-only port. Drain on J1, source on VBUS_OWN: the body diode points from the board to J1, so the
# FET blocks forward over-voltage only (back-feed into J1 is already blocked by the charger's RBFET, BQ25619 DS p6).
# Above ~6.6 V on J1 the OV pin pulls GATE to SRC in 0.6-1 us (DS p6). At a 20 V hot plug the FET never turns on: OV is
# already high and VCAP is still in UVLO (DS p5-6), so it blocks the whole ring (up to about 2 x 20 V: under the FET's
# 60 V, VS's 65 V and the 50 V caps). After a valid plug-in: ~4.8 ms for VCAP (DS eq 1 p11), then a 0.8 ms ramp set
# by Cdvdt (DS eq 2 p12). No gate Zener: VGS stays at or under 13.9 V (charge pump, DS p5) against +-20 V, and VS
# falls with SRC in a short, the FET being on (DS p18). Draws 45 uA (DS p5) and 21 uA (OV divider) from J1 only,
# nothing from the battery.
IC("U", "u_own_ovp", "cs_probe:LM74502", "LM74502DDFR", "Package_TO_SOT_SMD:TSOT-23-8",
   named("LM74502", {"EN/UVLO": "VBUS_OWN_IN", "GND": GND, "NC": None, "VCAP": "OWN_OVP_CAP", "VS": "VBUS_OWN_IN",
                     "GATE": "OWN_OVP_G", "OV": "OWN_OVP_OV", "SRC": "VBUS_OWN"}),
   "J1 over-voltage switch controller: EN/UVLO tied to VS, always on (DS p12); OV divider from J1, cut-off rather "
   "than clamp (DS p13); back on without a restart, through the Cdvdt ramp", mpn="LM74502DDFR", lcsc="C3236215")
IC("Q", "q_own_ovp", "cs_probe:NMOS_DFN8", "AON7262E", FET33_FP,
   named("NMOS_DFN8", {"D": "VBUS_OWN_IN", "G": "OWN_OVP_G", "S": "VBUS_OWN"}),
   "J1 over-voltage FET, 60 V, +-20 V VGS, 6.2 mOhm at 10 V (AON7262E DS p1-2): drain on J1, source on VBUS_OWN. "
   "AOS DFN 3.3 x 3.3 land (PO-00093), as the switch and bench FETs", **FET60)
C("c_own_ovp_vs", "100nF 50V", "VBUS_OWN_IN", GND, "LM74502 VS: 100 nF across VS and GND (DS p3; at least 22 nF, p4)",
  fp=C0603)
C("c_own_ovp_cap", "220nF 50V", "OWN_OVP_CAP", "VBUS_OWN_IN", "charge pump, VCAP to VS (DS p11; p15: at least "
  "10 x Ciss, here 10 x (Ciss + Cdvdt) = 117 nF; TI uses 0.22 uF. X7R 50 V 0603: still over the 0.1 uF minimum of "
  "DS p4 at 12-14 V bias)",
  fp=C0603, mpn="CC0603KRX7R9BB224", lcsc="C107083")
R("r_own_ov_t", "200k", "VBUS_OWN_IN", "OWN_OVP_OV", "OV divider top: 200k / 47k = x5.26, cuts off at 6.57 V typ "
  "(6.02-7.12 V with 1 % parts; OV 1.165-1.333 V, DS p6), back on below 6.01 V typ (5.50 V min), so the ring of a "
  "5 V hot plug (up to ~2 x VBUS into J1's input cap) cannot latch a 5.25 V charger out; 21 uA from J1. 7.12 V is under the "
  "BQ25619's 13.5 V operating maximum, and its VAC OVP (6.4 V, firmware) stays behind it",
  mpn="0402WGF2003TCE", lcsc="C25764")       # Basic; JLC 1,942,674 live 2026-10-26 (the mirror showed no stock)
R("r_own_ov_b", "47k", "OWN_OVP_OV", GND, "OV divider bottom (OV leakage 110 nA max, DS p6: 4.5 mV, 0.4 %)",
  mpn="0402WGF4702TCE", lcsc="C25792")
R("r_own_ovp_rg", "100R", "OWN_OVP_G", "OWN_OVP_DVDT", "RG, isolates Cdvdt from the gate (DS p12 figure 8-2): 1 us "
  "with Cdvdt, against a 0.8 ms ramp")
C("c_own_ovp_dvdt", "10nF 50V", "OWN_OVP_DVDT", GND, "Cdvdt (DS eq 2 p12): 60 uA x 11.1 uF / 10 nF = 67 mA inrush "
  "into C1 and the charger's PMID, 6 V/ms. It also holds the gate under VGS(th) 1.2 V (AON7262E DS p2) against a "
  "hot-plug edge on the drain")

group("battery")
# Battery current: none of the plain-package chargers measures it, and firmware holds the pack to 2 A from it (J2 is a
# 2 A JST PH). INA226 at 0x45 on R11, the 5 mOhm shunt. Its bus input goes to VSYS, not VBAT: it is 830 kOhm to GND
# (DS p5), so on VBAT it would draw ~5 uA from the pack in ship mode too. IN+ on the cell side: positive = discharge.
IC("U", "u_bat_ina", "cs_probe:INA226", "INA226AIDGSR", "Package_SO:MSOP-10_3x3mm_P0.5mm",
   named("INA226", {"A1": "3V3", "A0": "3V3", "ALERT": "PWR_INT", "SDA": "I2C_SDA", "SCL": "I2C_SCL", "VS": "3V3",
                    "GND": GND, "VBUS": "VSYS", "IN-": "BAT_SNSN", "IN+": "BAT_SNSP"}),
   "battery current and VSYS volts, I2C 0x45 (A1 = A0 = VS, DS table 6-2 p18). 330 uA while converting (DS p6): firmware powers it "
   "down (MODE 000, DS p24) between checks", mpn="INA226AIDGSR", lcsc="C49851")
C("c_bat_ina", "100nF", "3V3", GND, "INA226 VS")
R("r_bat_snsp", "10R", "VBAT_P", "BAT_SNSP", "INA226 IN+ filter, Kelvin from R11's VBAT_P pad (TI: 10 R max, DS p14)")
R("r_bat_snsn", "10R", "VBAT", "BAT_SNSN", "INA226 IN- filter, Kelvin from R11's VBAT pad")
C("c_bat_sns", "100nF 50V", "BAT_SNSP", "BAT_SNSN", "INA226 differential filter (80 kHz)", fp=C0603)

group("charger")
# BATSNS (BQ25619 DS p5, p21) senses the cell for charge regulation, so it gets a Kelvin track from R11's VBAT pad, the
# cell end of VBAT (BAT_CONN and BAT_F are out: a reversed pack would put -4.2 V on them, against BATSNS's -0.3 V abs
# max, DS p7). It goes through a 0R so the board keeps its second source: the BQ25601RTWR fits the same land and nets,
# but its pin 10 is NC, "keep the pins float" (SLUSCK5A p5). Without the 0R, BATSNS floats and the BQ25619 regulates
# at BAT (DS p5); BATOVP always compares BAT.
R("r_batsns", "0R", "CHG_BATSNS", "VBAT", "BATSNS link: fitted for the BQ25619, left off for the BQ25601RTWR second "
  "source (pin 10 NC)")

group("rail_3v3")
C("c_3v3_vina", "100nF", "VSYS_BB", GND, "U4 VINA bypass (TPS63020 DS 8.2.2.5 p15: 0.1 uF, at most 0.22 uF)")
C("c_3v3_o3", "22uF 6.3V", "3V3", GND, "U4 output, the third 22 uF (TPS63020 DS 8.2.2.3 p15: 3 x 22 uF)", fp=C0603)

# ======================================================================================== added with the review's corrections
# (2026-11-13, rows C1 to C14 of the schematic review; DESIGN_NOTES_revA.md, "Review corrections"): numbered after
# every other part so no earlier designator moves. The parts changed in place above keep their designators.
group("usb_pt")
# J3 over-voltage cut-off (C2). CC1 / CC2 run straight from J3 to J4, so a device on J4 can negotiate 28, 36 or 48 V
# (USB PD EPR) with J3's charger through the board, and a faulty charger can put it there unasked. One switch in front
# of everything else takes that: J3's VBUS pins are the net PTI_VBUS, and only the parts below touch it, each rated for
# a 48 V charger at +5 % (50.4 V) with the hot-plug ring on top. Behind it PT_VIN keeps what it had: both LM74900
# switches with their 40 V FETs, 50 V capacitors and 22.4 V cut-offs, and D3. (Re-rating the two switches for 48 V
# instead put 60 V and 75 V nets through their QFN pins and the bench corner: 82 spacing faults on the routed board.)
# The circuit is J1's (LM74502, SNOSDE5A 9.4 figure 9-10: one FET as a high-side switch with over-voltage cut-off):
# drain on J3, source on PT_VIN, so the FET blocks J3 from the board; the LM74900 switches behind it block the board
# from J3.
# - Cut-off level: PTI_VBUS -> two LM4040C10 in series (20.00 V) -> 6.8k -> OV -> 4.7k -> GND. Under 20 V the references
#   carry no current and OV sits at 0 V; above it OV rises 1 V for every 2.447 V. It opens at 20 V + 1.25 V x 2.447 =
#   23.06 V (22.59-23.53 V over -40 to 85 C: OV 1.165-1.333 V, DS 6.5; each reference +-115 mV, LM4040 DS 6.22; 1 %
#   resistors) and closes again 0.26 V lower (OV falling 1.143 V). So 21.5 V (a 20 V contract + 5 % + 0.5 V) passes
#   with 1.09 V to spare and 22.05 V (a 21 V PPS request + 5 %) with 0.54 V, and the switch opens 1.07 V before D3
#   (TVS2200, 24.6 V minimum breakdown) would conduct, 0.47 V with the lag below.
#   A plain divider on the OV pin's +-7 % spans more than that window. 245 uA or more through the references at the
#   trip point (they need 125 uA, DS 6.22); 2.64 mA at 50.4 V (26 mW each, 47 mW in the 6.8k, 12.4 V on the OV pin
#   against its 65 V, DS 6.1).
# - How fast: the gate is pulled to SRC 0.6 us (1 us at most) after OV crosses, measured with 4.7 nF on the gate
#   (DS 6.6); the 50 nF here adds up to 0.3 us through the 2.4 A discharge switch (DS 6.5). Ahead of that the
#   references have to follow J3: TI allows them 20 us to settle from start-up (LM4040 DS 8.2.2.5; its figure 9
#   shows the 2.5 V part clamping from the first microseconds and never running up to its input). A PD source slews
#   30 mV/us at most between contracts, so PT_VIN follows it up to 0.6 V past the trip point if the references take
#   their full 20 us: 24.1 V at most, under D3's 24.6 V. A source that jumps instead leaves the rest to D3.
# - Opening under load (J3 goes past 23 V while J4 or the bench draws current): the cable's current moves into the
#   snubber, so J3 jumps by I x 6.8 Ohm for under a microsecond, to 57 V at 5 A and at 7.6 A to about 66 V, where
#   the SMBJ51A shares it. That is inside the FET's 72 V, 10 us spike rating (AON7262E p1), as the hot plug's
#   59.2 V is; the snubber resistor takes 0.4 kW for that microsecond (3 kW allowed at 10 us). Bring-up: one scope
#   shot.
# - Hot plug of a live 48 V source: the FET is off before and during it (VCAP is still in UVLO and OV is high; the
#   47 nF from gate to source holds the gate through the drain's edge: Qgd 6.5 nC into 50 nF is 0.13 V against the
#   1.2 V threshold, AON7262E p2), so PTI_VBUS rings on its own few nF. The clamp (SMBJ51A: 51 V standoff, breakdown
#   56.7-62.7 V) starts too high to hold that ring under the FET's 60 V by itself, so a 6.8 Ohm + 1 uF snubber sits
#   beside it. Model (source 50.9 V, cable 0.2-3 uH and 30-150 mOhm, 0.6-3 nF on the node, the TVS not helping at all): peak
#   53.4-54.5 V; 59.2 V with 5 nF on the node. The LM74502's VS and EN/UVLO sit behind 100 Ohm / 100 nF (the series
#   resistor of DS 9.3 figure 9-8) and see less.
# - Turn-on after a plug-in under the cut-off level: VCAP takes 75 us + 1 uF x 6.5 V / 300 uA = 22 ms (DS 8.3.2 eq. 1;
#   8-46 ms over the pump's 162-600 uA, the 5.7-7.5 V threshold and the capacitor's value under bias; the gate
#   driver is held off for that long after every plug-in), the gate's 60 uA then needs 1.4 ms to reach the
#   threshold (50 nF x 1.65 V)
#   and PT_VIN rises 57 V/ms (60 uA / (1 nF + Crss 52 pF)): 0.14 A into the 2.4 uF behind it. No gate Zener: VGS stays
#   at or under 13.9 V (DS 6.5) against +-20 V, and the 47 nF carries the gate along when PT_VIN drops (a 20 V drop
#   adds 0.4 V through the 1 nF to ground; the pin's limit is 15 V, DS 6.1).
# - Unplugged: 10k from PT_VIN to ground (r_ptin_bleed, at the end of this file) empties J3's capacitors, 3.4 uF x
#   10k = 34 ms, so a 20 V charge is under the LM74502's power-on level (2.2-3.1 V falling, DS 6.5) within 75 ms;
#   the board's own 0.2 mA took about half a second. Under that level, with EN low or with VCAP in UVLO the chip
#   ties GATE to SRC itself (DS 8.3.3), and 1 MOhm from gate to source keeps the gate empty when the chip has no
#   supply at all, so J3 never meets a charged gate after sitting empty. The 1 MOhm takes 14 uA of the driver's
#   40 uA or more.
# - What it costs and does not do: 6.2 mOhm more in J3's path (10 at 125 C: 0.58 W at 7.6 A), and 2 mA from a 20 V
#   source through the 10k. No current limit and no
#   reverse blocking of its own (the LM74900 switches behind it do both). It opens above 23 V, so the board does not
#   pass an EPR contract through: the device on J4 loses VBUS and the two ends start again. A CC pin shorted to a 48 V
#   VBUS inside a plug is not covered (the CC clamps and the TPD6S300 are 24 V parts). J3 itself is a 20 V part by its
#   maker's drawing (HRO TYPE-C-31-M-12A: voltage rating 20 V, withstand test 100 V AC for 1 minute, 100 MOhm), and
#   GCT's USB4105 datasheet says the same 20 V; 48 V on it is a fault the board survives, not a working condition.
#   One corner is not closed: a source above 23 V that makes contact while the switch is still closed. That takes
#   one of two things. A second plug within 75 ms of pulling one that fed the board (the 10k needs that long; it
#   was half a second). Or a live source above 23 V whose contact breaks and comes back: the break leaves J3's own
#   1.1 uF running down through the references, it reaches the closing level after 15-30 ms from 48 V (4-10 ms
#   from 24-28 V), the switch closes on what is left (about 7 V over all 3.5 uF) and stays closed for the 30-40 ms
#   the 10k needs, so from a 48 V source a break of roughly 20 to 70 ms meets a closed switch (a shorter one meets
#   it open). The cut-off then opens once the references have answered (a few us for a large step by figure 9,
#   20 us allowed) plus 1.3 us, and until it has, D3 clamps PT_VIN against the cable's inductance: about 30 A from
#   a 28 V source, inside its 40 A, 20 us rating; 60 to 100 A for those few microseconds from a 48 V source on a
#   short cable, past it. Opening that current is not the "opening under load" case above: the snubber takes only
#   (V - 29 V) / 6.8 Ohm and the SMBJ51A about (V - 60 V) / 3 Ohm, so J3 runs up until Q20 avalanches at PT_VIN plus
#   its breakdown, about 95 V. There the snubber carries about 10 A, the SMBJ51A 12 to 30 A and Q20 the rest: 20
#   to 80 A for 1 to 2 us, a few mJ against its 79 mJ but past its 23 A avalanche current rating (AON7262E p1).
#   From a 28 V source (30 A) Q20's share is under 10 A, inside. So after this corner on a 36 or 48 V source D3 and
#   Q20 may need replacing (D3 is hand-fitted), and a Q20 that failed short leaves the cut-off defeated with no
#   sign. Firmware checks for that: J3's monitor above 23.6 V while PT_VIN still reads a voltage means the cut-off
#   failed; it says so and keeps the pass-through and the bench input off. Nothing behind D3 sees more than its
#   clamp level while D3 holds. Bring-up measures the references' answer with the switch off (REV_B_WISHLIST.md has
#   the way to close the corner: less charge on J3 and an input under-voltage lockout; r_pti_en and r_pti_en_b at
#   the end of this file are the lands to try it on a rev A board).
IC("Q", "q_pti_ovp", "cs_probe:NMOS_DFN8", "AON7262E", FET33_FP,
   named("NMOS_DFN8", {"D": "PTI_VBUS", "G": "PTI_OVP_G", "S": "PT_VIN"}),
   "J3 over-voltage FET, 60 V, +-20 V VGS, 6.2 mOhm at 10 V, 21 A at 25 C (AON7262E p1-2): drain on J3, source on "
   "PT_VIN; off, it holds a 48 V charger (50.4 V, ring to 59.2 V at most in the model) off the board", **FET60)
IC("U", "u_pti_ovp", "cs_probe:LM74502", "LM74502DDFR", "Package_TO_SOT_SMD:TSOT-23-8",
   named("LM74502", {"EN/UVLO": "PTI_OVP_EN", "GND": GND, "NC": None, "VCAP": "PTI_OVP_CAP", "VS": "PTI_OVP_VS",
                     "GATE": "PTI_OVP_G", "OV": "PTI_OVP_OV", "SRC": "PT_VIN"}),
   "J3 over-voltage switch controller: VS and EN/UVLO (tied by the 0 Ohm r_pti_en: always on, DS 8.3.4) behind 100 "
   "Ohm from J3, 65 V pins "
   "(DS 6.1; 60 V recommended, 6.3); opens the FET above 23.06 V (22.59-23.53 V) within about 1.3 us of its OV pin "
   "crossing and closes it again by itself, through the gate ramp, once J3 is back under 22.8 V. GATE is tied to "
   "SRC inside the chip whenever VS is under its power-on level, EN is low or VCAP is in UVLO (DS 8.3.3)",
   mpn="LM74502DDFR", lcsc="C3236215")
R("r_pti_ovp_vs", "100R", "PTI_VBUS", "PTI_OVP_VS", "series resistor to VS and EN/UVLO (DS 9.3 figure 9-8 puts one "
  "here for input transients; 100 Ohm with 100 nF is 10 us): takes the edge off a hot plug, drops 60 mV at the "
  "charge pump's 600 uA. 0805 for the 0.5 A, 10 us charging pulse of a 48 V hot plug (125 uJ)", fp=R0805)
C("c_pti_ovp_vs", "100nF 100V", "PTI_OVP_VS", GND, "LM74502 VS (at least 22 nF, DS 6.3): 100 V X7R, still about "
  "65 nF at 50 V", fp=C0603, mpn="TCC0603X7R104K101CT", lcsc="C696916")              # Extended, 321,232 (2026-11-13)
C("c_pti_ovp_cap", "1uF 50V", "PTI_OVP_CAP", "PTI_OVP_VS", "charge pump, VCAP to VS: at least 10 x the gate's "
  "capacitance (DS 9.2.2.4), here 10 x (Ciss 1.65 nF + 47 nF + 1 nF) = 0.5 uF; it sees 13.9 V at most (DS 6.5)",
  fp=C0805, mpn="CL21B105KBFNNNE", lcsc="C28323")                                    # Basic
C("c_pti_ovp_gs", "47nF 50V", "PTI_OVP_G", "PT_VIN", "gate to source: holds the gate under the 1.2 V threshold "
  "through a hot plug's edge on the drain while the LM74502 has no supply yet, and sets 1.4 ms before the ramp",
  fp=C0603, mpn="CL10B473KB8NNNC", lcsc="C1622")                                     # Basic
R("r_pti_ovp_gs", "1M", "PTI_OVP_G", "PT_VIN", "gate to source: the FET is off whenever nothing drives its gate "
  "(J3 empty, the LM74502 without supply): 50 nF x 1 MOhm, under the 1.2 V threshold 0.12 s after the driver "
  "stops; 14 uA at 13.9 V from the gate driver's 40-77 uA (DS 6.5)", mpn="0402WGF1004TCE", lcsc="C26083")  # Basic
C("c_pti_ovp_dvdt", "1nF 50V", "PTI_OVP_G", GND, "Cdvdt, gate to GND (DS 8.3.3.1 eq. 2): PT_VIN rises 57 V/ms, 0.14 A "
  "into the 2.4 uF behind the switch; it sits at PT_VIN + 13.9 V = 37.4 V at most", mpn="0402B102K500NT",
  lcsc="C1523")                                                                      # Basic
for role, k, a, what in (("d_pti_ref1", "PTI_VBUS", "PTI_OVP_M", "upper"), ("d_pti_ref2", "PTI_OVP_M", "PTI_OVP_X", "lower")):
    IC("D", role, "cs_probe:LM4040_DBZ", "LM4040C10IDBZR", SOT23, named("LM4040_DBZ", {"K": k, "A": a, "SUB": a}),
       f"cut-off level, the {what} of two 10 V shunt references in series: 10 V +-50 mV at 25 C, +-115 mV over "
       "-40 to 85 C, 125 uA to 15 mA (LM4040 DS 6.22). No current below 20 V on J3. Pin 3 (substrate) on the anode, "
       "as the DS asks", mpn="LM4040C10IDBZR", lcsc="C201738",
       ds="https://www.ti.com/lit/ds/symlink/lm4040.pdf")                            # Extended, 14,439 (2026-11-13)
R("r_pti_ov_t", "6.8k", "PTI_OVP_X", "PTI_OVP_OV", "OV ladder above the pin: with 4.7k below, OV rises 1 V for "
  "every 2.447 V over the references' 20 V; 18 V and 47 mW with 50.4 V on J3", fp=R0603)
R("r_pti_ov_b", "4.7k", "PTI_OVP_OV", GND, "OV ladder below the pin: 266 uA at the trip point, so the pin's 110 nA "
  "(DS 6.5) moves it 0.04 %", fp=R0603)
D("d_pti_tvs", "SMBJ51A", "PTI_VBUS", GND, "Diode_SMD:D_SMB", "J3 clamp, one-way: 51 V standoff (a 48 V charger at "
  "+5 % is 50.4 V), breakdown 56.7-62.7 V, 600 W. For ESD and surges past the snubber; JLC fits it",
  lib="Device:D_Zener", mpn="SMBJ51A", lcsc="C1973217")                             # Extended, 7,514 (2026-11-13)
R("r_pti_snub", "6.8R", "PTI_VBUS", "PTI_SNUB", "hot-plug snubber with the 1 uF: damps the cable's ring on J3's few "
  "nF. 0.5 kW for a few us and 1.2 mJ at a 48 V hot plug (model); a surge-rated 2512 takes 3 kW at 10 us (Yageo SR "
  "figure 7-4)", fp="Resistor_SMD:R_2512_6332Metric", mpn="SR2512JK-076R8L", lcsc="C2936600")  # Extended, 3,153
C("c_pti_snub", "1uF 100V", "PTI_SNUB", GND, "hot-plug snubber: 100 V X7R, about 0.65 uF at 50 V", fp=C1206,
  mpn="CL31B105KCHNNNE", lcsc="C13832")                                              # Extended, 286,521
R("r_pd_vbus", "4.7k", "PT_VIN", "PD_VBUS", "FUSB302B VBUS sense behind a resistor and a 24 V Zener: PT_VIN can sit "
  "at D3's 28.4 V clamp level, the pin's limit is 28 V (21 V operating). The FUSB302B's datasheet gives no input "
  "current for the pin, so bring-up measures this resistor's drop at 5 V (the chip's VBUS reading is low by it)")
D("d_pd_vbus", "BZT52C24", "PD_VBUS", GND, "Diode_SMD:D_SOD-123", "holds the FUSB302B's VBUS pin at 25.2 V or less "
  "(24 V +-5 % at 25 C; about 26.6 V hot, taking the +20 mV/K usual for a 24 V Zener over 60 K and its own 10 K: "
  "MDD's sheet gives no figure); 1.2 mA with PT_VIN at 28.4 V, 100 nA at 19 V", lib="Device:D_Zener",
  mpn="BZT52C24", lcsc="C173422")                                                    # Extended, 71,211

group("rail_3v3")
R("r_bb_ps_pu", "100k", "BB_PS", "3V3", "U4 PS/SYNC high = forced PWM (C3; TPS63020 DS: 1 disables power save, the "
  "pin must not be left open, VIH 1.2 V): the default at power-up and at every expander reset. Expander 0x21 P3 "
  "pulls it low for power save (33 uA). To 3V3, not VSYS: the expander pin's limit is its supply + 0.5 V",
  mpn="0402WGF1003TCE", lcsc="C25741")

group("expander")
# The sockets' own I2C segment (C5). The S3's pins (S3_SDA / S3_SCL) reach a TCA9546A switch at 0x75; its channel 0
# is the board's bus (I2C_SDA / I2C_SCL: the eleven chips at 0x20, 0x21, 0x22, 0x36, 0x40, 0x41, 0x43, 0x44, 0x45,
# 0x60, 0x6A), channel 1 the repeater to the Qwiic and Lepton sockets (QWA_SDA / QWA_SCL). Firmware selects one
# channel at a time, so a module that answers at a board address is never on the bus together with the board's chip;
# the one address a module cannot have is the switch's own 0x75, where the switch answers on every channel (firmware
# cannot always see such a module: a read of the switch's register comes back changed only if the module's byte
# differs in the bits read; the user notes name the address, and on channel 1 firmware addresses 0x75 for nothing but
# the switch). Its
# RESET is on EXP_RST_N: after any reset no channel is selected, and a module holding the bus low is cut off within
# the watchdog's 2.24 s. Pass voltage 1.6-2.8 V at 3-3.6 V (SCPS205B 6.5), so each side has pull-ups to 3V3; switch
# 5-20 Ohm on (6.5).
IC("U", "u_i2c_mux", "cs_probe:TCA9546A", "TCA9546APWR", "Package_SO:TSSOP-16_4.4x5mm_P0.65mm",
   named("TCA9546A", {"A0": "3V3", "A1": GND, "A2": "3V3", "RESET": "EXP_RST_N", "SD0": "I2C_SDA", "SC0": "I2C_SCL",
                      "SD1": "QWA_SDA", "SC1": "QWA_SCL", "SD2": None, "SC2": None, "SD3": None, "SC3": None,
                      "SCL": "S3_SCL", "SDA": "S3_SDA", "VCC": "3V3", "GND": GND}),
   "I2C switch at 0x75 (1110 + A2 A1 A0 = 101, SCPS205B 8.6.1): channel 0 the board's chips, channel 1 the Qwiic "
   "and Lepton sockets, one at a time. No channel after power-up or EXP_RST_N (8.4.1, 8.4.2; reset pulse 6 ns or "
   "more, 6.8). Channels 2 and 3 unused, open",
   mpn="TCA9546APWR", lcsc="C201653", ds="https://www.ti.com/lit/ds/symlink/tca9546a.pdf")   # Extended, 15,223
C("c_i2c_mux", "100nF", "3V3", GND, "I2C switch VCC")
for n in ("sda", "scl"):
    R(f"r_s3_{n}_pu", "10k", f"S3_{n.upper()}", "3V3", "pull-up on the S3's side of the I2C switch (the board's 1.5k "
      "and the sockets' pull-ups are behind it)")
# Hardware off when the S3 resets or hangs (C6). EXP_RST_N resets both expanders and the I2C switch. Two things pull
# it low against its 10k: the S3's EN through a Schottky (RESET pressed: at once), and the STWD100 watchdog's
# open-drain output whenever its input has seen no edge for 1.6 s (1.12-2.24 s), for 210 ms (140-280 ms) each time
# (DocID014134 table 5). The kick is expander 0x21 P4, which firmware toggles about every 250 ms. A hung S3, a
# software or watchdog restart and USB download mode all stop the kicks, so every output is off 2.24 s after the last
# one at most; with nothing kicking, the reset repeats every 1.3-2.5 s. Flashing is not disturbed: EN is only read,
# never driven, and the expanders are not needed in download mode. Firmware: kick first, then switch outputs on;
# after a reset pulse the switch and the expanders are back at their power-up state (it reads that back and writes
# them again); a first access can fall inside a pulse, so it retries for 300 ms.
# The STWD100 ignores its input while its output is low (figure 9: the pulse lasts tPW whatever WDI does). A TPS3823
# was the first pick; its non-A version (the only one JLC stocks) can latch its reset low for good when WDI moves
# while reset is asserted (SLVS165O 7.3.4), which the expander's own reset would do to it.
IC("U", "u_wd", "cs_probe:STWD100", "STWD100NYWY3F", "Package_TO_SOT_SMD:SOT-23-5",
   named("STWD100", {"WDO": "EXP_RST_N", "GND": GND, "EN": GND, "WDI": "WD_KICK", "VCC": "3V3"}),
   "watchdog timer, open-drain output, 1.6 s (1.12-2.24 s), 210 ms pulse (140-280 ms): resets the expanders and the "
   "I2C switch when the S3 stops toggling WD_KICK. Either edge of WDI restarts it, and edges during the pulse are "
   "ignored (DocID014134 2.1, figures 7 and 9). EN on GND: always on. 13 uA", mpn="STWD100NYWY3F", lcsc="C46043",
   ds="https://www.st.com/resource/en/datasheet/stwd100.pdf")                        # Extended, 19,142 (2026-11-13)
C("c_wd", "100nF", "3V3", GND, "watchdog VCC")
R("r_wd_kick_pd", "10k", "WD_KICK", GND, "WDI must never float (DocID014134 figure 10): holds it low while expander "
  "0x21 P4 is an input, that is, after every reset, so the watchdog keeps timing out until firmware kicks")
R("r_exp_rst_pu", "10k", "EXP_RST_N", "3V3", "pull-up for the watchdog's open-drain output and the EN diode (the "
  "value the STWD100 DS suggests, 2.2)")
C("c_exp_rst", "1nF 50V", "EXP_RST_N", GND, "keeps coupled spikes off a line that resets every output on a 4 ns "
  "pulse (TCA6408A 6.7): 10 us rise, 0.3 us fall", mpn="0402B102K500NT", lcsc="C1523")
D("d_exp_rst", "BAT54WS", "S3_EN", "EXP_RST_N", SOD323, "EN low pulls EXP_RST_N low: 0.33 mA through the diode, "
  "about 0.3 V on the line (0.4 V cold) against the 0.99 V the reset inputs need (0.3 x VCC). With EN high it is "
  "reverse biased and EN never sees the watchdog's pulses", lib="Device:D_Schottky", mpn="BAT54WS", lcsc="C3040452")
for role, ref in (("c_exp_vcci", "0x20"), ("c_exp2_vcci", "0x21")):
    C(role, "100nF", "3V3", GND, f"expander {ref} VCCI (the TCA6408A has two supply pins; the first cap is on VCCP)")
TP("tp_exp_rst", "EXP_RST_N", "expander and I2C switch reset: the watchdog's pulses show here")

group("qwiic")
for n in ("sda", "scl"):
    R(f"r_qwa_{n}_pu", "10k", f"QWA_{n.upper()}", "3V3", "pull-up between the I2C switch's channel 1 and the "
      "repeater's board side (the switch passes 1.6-2.8 V at most)")

group("bench")
# Fast discharge of the bench output (C7): two 33 Ohm PTC thermistors in parallel from BN_OUT1 through an AO3400A to
# GND, on for as long as firmware holds BN_DIS high (expander 0x21 P5; it pulses it when it disables the output or
# lowers the set point, 200 ms at most). 470 uF from 20 V to 1 V in 3 x 16.5 Ohm x 470 uF = 23 ms (35 ms with both
# +20 %, 40 ms at 0 C); the 49 mJ each PTC takes warms its 4 mg by about 25 K (an estimate from its mass). Murata's
# resistance curve (page 3 of the catalogue sheet): 1.15 x the 25 C value at 0 C, 0.92 x from 40 to 60 C, 1.0 x
# again near 70 C, 2 x at 100 C, 10 x near 115 C. So two pulses in a row run on the flat part and are not slowed; a
# third straight after ends near 100 C at twice the resistance (bring-up times the discharge cold and at a second
# and third pulse). With a 20 V source or a battery left on the socket each PTC trips within tens of milliseconds
# and then passes a few tens of mA for as long as the voltage stays, up to its 24 V: the path limits itself. Before
# it trips it carries 0.82 A at most at 20 V (33 Ohm x 0.8 x 0.92 = 24.3 Ohm), under its 0.9 A, which it reaches at
# 21.9 V: firmware gives no discharge pulse while BN_OUT1 reads above 21 V. Off at reset (100k on the gate) by
# choice: a discharge that is on by default would drain a battery left on the socket through the PTCs. The 47k
# bleeder stays for the slow case.
for n in (1, 2):
    IC("TH", f"th_bn_dis{n}", "Device:Thermistor_PTC", "33R PTC", "Resistor_SMD:R_0603_1608Metric",
       {"1": "BN_OUT1", "2": "BN_DIS_D"},
       "bench discharge resistor that limits itself, one of two in parallel: 33 Ohm +-20 %, 24 V, 0.9 A at most, "
       "holds 36 mA and trips at 71 mA at 25 C (Murata PRG18BB330MB1RB)", mpn="PRG18BB330MB1RB", lcsc="C133974",
       ds="https://www.murata.com/en-global/products/productdetail?partno=PRG18BB330MB1RB")  # Extended, 10,332
IC("Q", "q_bn_dis", "Transistor_FET:AO3400A", "AO3400A", SOT23, {"1": "BN_DIS", "2": GND, "3": "BN_DIS_D"},
   "bench discharge switch: 30 V, 1.6 A at most for the first milliseconds at 20 V, gate from expander 0x21 P5", **NFET)
R("r_bn_dis_pd", "100k", "BN_DIS", GND, "discharge off at power-up and reset", mpn="0402WGF1003TCE", lcsc="C25741")
C("c_bn_rng", "100uF 6.3V", "BN_OUT1", "BENCH_OUT", "across the uA range's 10 Ohm shunt (C9): a load step charges it "
  "before the clamp diode conducts, so the socket drops I x 10 Ohm x (1 - e^(-t / 1 ms)) until the bypass closes "
  "(about 0.1 V for 20 mA, 0.3 V for 100 mA) in place of the diode's 0.9 V at once. Readings settle in 1 ms steps; "
  "its insulation (0.5 MOhm or more) is 0.002 % of the shunt. It sees -0.7 to 1.1 V", fp=C1206,
  mpn="CL31A107MQHNNNE", lcsc="C15008")                                              # Basic

# ---- added after the review thread's check of the corrected schematic (2026-11-13), numbered after everything above
group("usb_pt")
R("r_ptin_bleed", "10k", "PT_VIN", GND, "empties J3's capacitors once a plug is out: 3.4 uF x 10k = 34 ms, so a 20 V "
  "charge is under the LM74502's power-on level, and the cut-off FET off, within 75 ms (the board's own 0.2 mA took "
  "about half a second). 2 mA and 40 mW at 20 V, 81 mW at D3's 28.4 V clamp level: 0805", fp=R0805,
  mpn="0805W8F1002T5E", lcsc="C17414")                                               # Basic

group("mcu_rp")
R("r_ohm_sns_en_pd", "4.7k", "OHM_SNS_EN", GND, "ohms sense relay off at reset and with the pin released (8.2k or "
  "less to ground, RP2350 erratum E9); the pin drives 0.7 mA here and 8.8 mA into the relay LED: firmware sets its "
  "12 mA drive")

group("meter")
# Ohms sense relay: the ADC's sense line (AIN2 and REFN0) reaches the jack through a relay of its own, so the source
# relay's 17-35 Ohm and its drift are out of the low-ohm reading (the meter comment above has the sums). Same part
# and LED drive as the source relay; GPIO46 switches it, so firmware can also read the old way (sense relay off:
# R + RON through the 100k) and gets the source relay's RON as the difference, a self-test at every start.
IC("U", "u_ohm_sns_sw", "cs_probe:TLP176GA", "TLP176GA", "Package_SO:SO-4_4.4x3.9mm_P2.54mm",
   named("TLP176GA", {"A": "OHM_SNS_LED_A", "K": GND, "D1": "OHM_SNS_IN", "D2": "MTR_V"}),
   "ohms sense switch: photorelay 400 V, off at reset. On in ohms mode, it puts the ADC's sense line on the jack "
   "itself, past the source relay; it carries nanoamps, so its own 17-35 Ohm drop microvolts. Off, it adds 70 pF "
   "(typical) to the jack, as the source relay does. Toshiba recommends -20 to 65 C for the part",
   mpn="TLP176GA(TP,F)", lcsc="C516859")                                             # Extended, 2,305 (2026-11-13)
R("r_ohm_sns_led", "220R", "OHM_SNS_EN", "OHM_SNS_LED_A", "sense relay LED 8.8 mA (6.7 mA worst case; Toshiba "
  "recommends 5 mA at least), as the source relay's")
R("r_ohm_sns_hold", "100k", "OHM_REFN", "OHM_SNS_IN", "holds the ADC's sense line on OHM_REFN while the sense relay "
  "is off: a defined level in volts mode, and the old reading (R + RON) if firmware leaves that relay off. With both "
  "relays on it adds RON x RON / 100k to the zero: 0.003 Ohm typical, 0.012 Ohm at most. 0805 (0.9 mm between pads, "
  "150 V): 46-51 V and 26 mW with 60 V on the jack and one relay on, 99 V in a surge", fp=R0805,
  mpn="0805W8F1003T5E", lcsc="C149504")                                              # Basic

# ---- added after the review thread's check of 519b6cd (2026-11-13): lands only, the circuit stays as checked
group("usb_pt")
# 0603 lands (the review thread's note on 0d77118): the empty lower land has J3's full voltage across it, 50.4 V steady
# from a 48 V charger and more in a surge, and KiCad's 0402 land has 0.48 mm between its pads where IPC-2221B asks
# 0.5 mm above 50 V (an 0603 has 0.85 mm); a 20k trial resistor in the upper land takes 51 mW at 48 V
R("r_pti_en", "0R", "PTI_OVP_VS", "PTI_OVP_EN", "EN/UVLO to VS, as checked (always on, DS 8.3.4; a missing link "
  "leaves the pin open and the switch off). A land of its own, with r_pti_en_b under it, so an input under-voltage "
  "lockout can be tried on a rev A board at bring-up: a resistor here and one below make the divider "
  "(REV_B_WISHLIST.md, with a 0.22 uF snubber capacitor)", fp=R0603)
R("r_pti_en_b", "DNP", "PTI_OVP_EN", GND, "not fitted: the lower resistor of an EN/UVLO divider, for the lockout "
  "trial at bring-up. Empty, the circuit is the one the review checked; J3's full voltage sits across this land",
  fp=R0603, dnp=True)

# ======================================================================================== net metadata
POWER_NETS = {GND: "power:GND"}
for n in ("3V3", "3V3_S3"):
    POWER_NETS[n] = "power:+3V3"
for n in ("VBAT", "VSYS", "VBAT_P"):
    POWER_NETS[n] = "power:+BATT"
for n in ("VBUS_OWN", "VBUS_OWN_IN", "PTI_VBUS", "PT_VIN", "PT_VOUT", "BENCH_VIN"):
    POWER_NETS[n] = "power:VBUS"
for n in ("AVDD", "1V1", "CC_VDD", "REGN", "PMID", "VSYS_BB", "AVDD_IN", "VSYS_VT", "VT_BB", "VIO", "PU_RAIL", "RFDET_VCC",
          "BN_VCC", "BN_VOUT", "BENCH_OUT", "BN_OUT1", "QW_3V3"):
    POWER_NETS[n] = "power:VCC"
# nets fed only through passive pins (links, beads, fuses) need a PWR_FLAG for ERC
FLAGGED = [GND, "VBUS_OWN", "VBUS_OWN_IN", "PTI_VBUS", "PTI_OVP_VS", "PT_VIN", "VBAT", "VBAT_P", "3V3_S3", "CC_VDD", "VSYS_BB", "PMID",
           "AVDD_IN", "RP_VREG_AVDD",
           "RP_ADC_AVDD", "VSYS_VT", "VIO", "PT_VOUT", "PD_TAP_EN",
           "BENCH_OUT", "BN_OUT1", "BENCH_VIN", "PT_VEF", "BN_VOUT",
           "PT_VD1", "BN_VD1", "BN_BAT_VD1"]     # LM74900 common drains: VS fed through FET drains and the shunt

GROUP_TITLES = {"usb_own": "Own USB-C (over-voltage switch, charging, S3 USB)",
                "charger": "BQ25619 charger / power path",
                "battery": "Battery, reverse block, current monitor, fuel gauge",
                "rail_3v3": "3V3 buck-boost (TPS63020)",
                "rails": "AVDD 3.0 V (meter) and 1V1 (RP2350 core)", "mcu_s3": "ESP32-S3 (phone link, radios, UI)",
                "mcu_rp": "RP2350B (capture, buses, meter, USB host)", "meter": "Meter front end",
                "usb_pt": "USB-C pass-through (J3 in with its 48 V cut-off, J4 out)", "scope_adc": "1 MSPS scope ADC", "cc1101": "CC1101 433 MHz receiver", "lora": "LoRa SX1262 module", "rfdet": "Broadband RF detector",
                "ui": "Screen, buttons, buzzer, status LED", "vtarget": "Target supply VIO 1.2-5.2 V",
                "probe_io": "Probe pins (J12, 16 channels)", "expander": "I2C switch, TCA6408A slow controls, reset and watchdog",
                "mech": "Mounting holes, test pads",
                "bench": "Bench supply 0.8-20 V, set current, uA range (USB-C IN or battery, XT30 out)",
                "pen": "Probe pen socket (button, LED, aux in)", "qwiic": "Qwiic port (thermal camera)",
                "lepton": "FLIR Lepton port (thermal video, breakout v2)"}


if __name__ == "__main__":
    print(len(PARTS), "parts,", len(nets()), "nets,", len(GROUPS), "groups")
    for b in lint(POWER_NETS):
        print("LINT", b)
