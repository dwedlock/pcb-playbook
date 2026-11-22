"""demo5v rev B netlist: a USB bench supply, 0 to 5.0 V with a settable current limit and a latched trip.
Every part, its pins' nets, its footprint and its LCSC number (the source of the schematic, the netlist and the BOM;
generated files are never edited by hand).

    USB-C 5 V -> F1 -> boost to +6V -> Rs 0.1R -> Q1 pass FET -> D5 -> OUT -> J2
    +6V -> U3 3.3 V -> U5 microcontroller (USB serial; two DAC set points VSET, ISET; read-back)
    U7A holds OUT x 0.4 = VSET; U7B takes over when the sense voltage reaches ISET (2 V per amp)
    U8 flip-flop: the output is on only while OUT_EN is high; anything that pulls CLRn low switches it off

Parts are wired by pin NAME (symdefs.named) on symbols from symbols_demo5v.py, so a typed pin number can never swap
nets (playbook docs/02 section 0). Resistors and capacitors take their LCSC numbers from passives.py (JLC Basic first).
Roles (r_led, u_ldo, ...) are what placement.py and the gate scripts refer to; reference designators are given in
order. The loop values (group "output") come from the simulation in research/sim/. Run:
python pipeline/pcb.py <board dir> run design   (lint)."""
from design_lib import (PARTS, ROLE, GROUPS, group, add, R, C, L, FB, D, LED, TP, link, IC, nets, lint,  # noqa: F401
                        R0402, R0603, R0805, R1206, C0402, C0603, C0805, C1206)
from symdefs import named                                                                                # noqa: F401

BOARD = dict(name="demo5v", title="USB bench supply, 0-5 V 0.5 A (pipeline demo)", rev="B", date="2026-11-20",
             comment="USB-C in, boost to 6 V, linear output with current limit and a latched trip, 4 layers",
             notes=["demo5v rev B (generated from scripts/design.py - do not hand-edit).",
                    "A learning example, not a certified power supply (DISCLAIMER.md)."])
GND = "GND"
SOT23 = "Package_TO_SOT_SMD:SOT-23"
SMA, SOD123 = "Diode_SMD:D_SMA", "Diode_SMD:D_SOD-123"


def r(role, val, a, b, desc, **kw):          # 0603 is the smallest part on this board (scope: a beginner can rework it)
    return R(role, val, a, b, desc, fp=kw.pop("fp", R0603), **kw)


def c(role, val, a, b, desc, **kw):
    return C(role, val, a, b, desc, fp=kw.pop("fp", C0603), **kw)


def npn(role, b, e, col, desc):
    return IC("Q", role, "demo5v:NPN_SOT23", "MMBT3904", SOT23, named("NPN_SOT23", {"B": b, "E": e, "C": col}), desc,
              mpn="MMBT3904", lcsc="C20526")


def pnp(role, b, e, col, desc):
    return IC("Q", role, "demo5v:PNP_SOT23", "SS8550", SOT23, named("PNP_SOT23", {"B": b, "E": e, "C": col}), desc,
              mpn="SS8550 Y2", lcsc="C8542")


def bat54a(role, anode, k1, k2, desc):
    return IC("D", role, "demo5v:BAT54A", "BAT54A", SOT23, named("BAT54A", {"A": anode, "K1": k1, "K2": k2}), desc,
              mpn="BAT54ALT1G", lcsc="C92068")


def ss14(role, k, a, desc):
    return D(role, "SS14", k, a, SMA, desc, lib="Device:D_Schottky", mpn="SS14", lcsc="C2480")


def d4148(role, k, a, desc):
    return D(role, "1N4148W", k, a, SOD123, desc, mpn="1N4148W", lcsc="C81598")


# ======================================================================================== USB-C in: fuse, clamp, ESD
group("usb")
IC("J", "j_usb", "demo5v:USB_C_16P", "USB-C", "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
   named("USB_C_16P", {"GND": GND, "VBUS": "VBUS", "CC1": "CC1", "CC2": "CC2", "DP1": "USB_DP", "DN1": "USB_DM",
                       "DP2": "USB_DP", "DN2": "USB_DM", "SBU1": None, "SBU2": None, "SHIELD": GND}),
   "USB-C receptacle: 5 V in and USB 2.0 data", mpn="TYPE-C-31-M-12", lcsc="C165948")
r("r_cc1", "5.1k", "CC1", GND, "Rd: sink on CC1 (USB-C: 5.1k 1%)")
r("r_cc2", "5.1k", "CC2", GND, "Rd: sink on CC2")
IC("F", "f_in", "Device:Fuse", "PTC 1.5A 24V", "Fuse:Fuse_1812_4532Metric", {"1": "VBUS", "2": "VBUS_F"},
   "resettable fuse: holds 1.5 A, trips at 3 A, 24 V (a shorted boost stage or a faulty 20 V charger)",
   mpn="SMD1812P150TF/24", lcsc="C32404")
D("d_tvs", "SMF6.0A", "VBUS_F", GND, "Diode_SMD:D_SOD-123F",
  "VBUS clamp: stands off 6 V, clamps a hot-plug ring to 10.3 V (every part on VBUS_F is rated 15 V or more)",
  lib="Device:D_TVS", mpn="SMF6.0A", lcsc="C123790")
IC("U", "u_esd", "demo5v:USBLC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
   named("USBLC6", {"IO1_A": "USB_DM", "IO1_B": "USB_DM", "IO2_A": "USB_DP", "IO2_B": "USB_DP", "GND": GND,
                    "VBUS": "VBUS_F"}),
   "ESD array on D+ and D- (8 kV contact), 3.5 pF a line", mpn="USBLC6-2SC6", lcsc="C7519")
c("c_vbus", "10uF 25V", "VBUS_F", GND, "VBUS bulk at the boost input (USB allows about 10 uF at plug-in)", fp=C1206)
c("c_vbus_hf", "100nF 50V", "VBUS_F", GND, "VBUS HF, at the ESD array")

# ======================================================================================== boost 5 V -> 6 V, 3.3 V rails
group("power")
IC("U", "u_boost", "demo5v:MT3608", "MT3608", "Package_TO_SOT_SMD:SOT-23-6",
   named("MT3608", {"SW": "BOOST_SW", "GND": GND, "FB": "BOOST_FB", "EN": "VBUS_F", "IN": "VBUS_F", "NC": None}),
   "step-up converter, 1.2 MHz, 4 A switch: lifts USB 5 V to 6.0 V so the linear stage can reach a true 5.0 V",
   mpn="MT3608", lcsc="C84817")
L("l_boost", "10uH 2.35A", "VBUS_F", "BOOST_SW", "Inductor_SMD:L_Changjiang_FNR5040S",
  "boost inductor, shielded, saturates at 2.7 A (peak here about 1.2 A)", mpn="FNR5040S100MT", lcsc="C167967")
ss14("d_boost", "+6V_SW", "BOOST_SW", "boost rectifier, 40 V 1 A")
r("r_bfb1", "200k", "+6V_SW", "BOOST_FB", "boost feedback top: 0.6 V x (1 + 200k / 22k) = 6.05 V")
r("r_bfb2", "22k", "BOOST_FB", GND, "boost feedback bottom")
c("c_boost1", "22uF 25V", "+6V_SW", GND, "boost output", fp=C1206)
c("c_boost2", "22uF 25V", "+6V_SW", GND, "boost output", fp=C1206)
FB("fb_6v", "100R 0.8A", "+6V_SW", "+6V", "keeps the 1.2 MHz ripple out of the linear stage; rated 0.8 A against "
   "0.62 A at the trip, 0.15 ohm", fp="Inductor_SMD:L_0805_2012Metric", mpn="GZ2012D101TF", lcsc="C1015")
c("c_6v1", "22uF 25V", "+6V", GND, "+6V bulk after the bead", fp=C1206)
c("c_6v2", "22uF 25V", "+6V", GND, "+6V bulk after the bead", fp=C1206)
IC("U", "u_ldo", "demo5v:AMS1117", "AMS1117-3.3", "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
   named("AMS1117", {"GND": GND, "VO": "+3V3", "VI": "+6V"}),
   "3.3 V regulator, fed from +6V (it needs 1.3 V of headroom, which USB at 4.4 V cannot give)",
   mpn="AMS1117-3.3", lcsc="C6186")
c("c_ldo_in", "10uF 25V", "+6V", GND, "regulator input", fp=C1206)
c("c_ldo_out", "22uF 25V", "+3V3", GND, "regulator output (DS: 22 uF for stability)", fp=C1206)
r("r_3v3a", "2.2R", "+3V3", "+3V3A", "filter into the analogue 3.3 V (the reference for both set points)")
c("c_3v3a", "4.7uF 16V", "+3V3A", GND, "analogue 3.3 V bulk")
IC("U", "u_sup", "demo5v:MAX809", "MAX809S", SOT23,
   named("MAX809", {"GND": GND, "RESETn": "SUP_RSTn", "VCC": "+3V3"}),
   "supply supervisor: holds the output stage off until 3.3 V is above 2.93 V, with no firmware involved",
   mpn="MAX809STRG", lcsc="C9965")
c("c_sup", "100nF 50V", "+3V3", GND, "supervisor decoupling")
r("r_pwr", "1k", "+3V3", "LED_PWR", "power LED, about 1.3 mA")
LED("d_pwr", "green", GND, "LED_PWR", desc="power (3.3 V present)", mpn="19-217/GHC-YR1S2/6T", lcsc="C2986059")

# ======================================================================================== microcontroller
group("mcu")
IC("U", "u_mcu", "demo5v:STM32F072CB", "STM32F072CBT6", "Package_QFP:LQFP-48_7x7mm_P0.5mm",
   named("STM32F072CB", {
       "VBAT": "+3V3", "VDD_24": "+3V3", "VDD_48": "+3V3", "VDDIO2": "+3V3", "VDDA": "+3V3A",
       "VSS_23": GND, "VSS_35": GND, "VSS_47": GND, "VSSA": GND, "NRST": "NRST", "BOOT0": "BOOT0",
       "PA0": "CC1_ADC", "PA1": "CC2_ADC", "PA2": "VBUS_ADC", "PA3": "VRAIL_ADC", "PA4": "VSET_DAC", "PA5": "ISET_DAC",
       "PA6": "VOUT_ADC", "PA7": "ISENSE", "PB0": "NTC_V", "PB1": "DRIVE_MON", "PA8": "LED_RED_DRV",
       "PA9": "UART_TX", "PA10": "UART_RX", "PA11": "USB_DM", "PA12": "USB_DP", "PA13": "SWDIO", "PA14": "SWCLK",
       "PB3": "CLR_DRV", "PB4": "OUT_EN_SNS", "PB5": "OUT_ARM",
       "PA15": "BL_PA15", "PB6": "BL_PB6", "PB7": "BL_PB7"},
       defaults={n: None for n in ("PC13", "PC14", "PC15", "PF0", "PF1", "PB2", "PB10", "PB11", "PB12", "PB13", "PB14",
                                   "PB15", "PB8", "PB9")}),
   "microcontroller: USB serial port with no crystal, a USB bootloader in ROM, two DACs for the set points",
   mpn="STM32F072CBT6", lcsc="C81720")
for i, pin in enumerate(("24", "36", "48"), 1):
    c(f"c_vdd{i}", "100nF 50V", "+3V3", GND, f"U5 pin {pin} decoupling")
c("c_vdd_bulk", "4.7uF 16V", "+3V3", GND, "U5 VDD bulk")
c("c_vbat", "100nF 50V", "+3V3", GND, "U5 pin 1 (VBAT) decoupling")
c("c_vdda1", "100nF 50V", "+3V3A", GND, "U5 pin 9 (VDDA) decoupling")
c("c_vdda2", "1uF 25V", "+3V3A", GND, "U5 VDDA bulk")
c("c_nrst", "100nF 50V", "NRST", GND, "reset pin filter (DS: 100 nF)")
r("r_nrst", "10k", "+3V3", "NRST", "stiff reset pull-up: leakage through D11 while CLRn is low cannot reset the chip")
IC("SW", "sw_boot", "demo5v:SW_PUSH", "BOOT", "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A",
   named("SW_PUSH", {"A": "+3V3", "B": "BOOT0"}), "hold while plugging in: the chip starts its USB bootloader",
   mpn="TS-1187A-B-A-B", lcsc="C318884")
r("r_boot", "10k", "BOOT0", GND, "BOOT0 low unless the button is held: normal start")
r("r_cc1s", "10k", "CC1", "CC1_ADC", "CC1 to the ADC (reads how much current the port offers)")
r("r_cc2s", "10k", "CC2", "CC2_ADC", "CC2 to the ADC")
r("r_vbus1", "10k", "VBUS_F", "VBUS_ADC", "VBUS read-back, half scale")
r("r_vbus2", "10k", "VBUS_ADC", GND, "VBUS read-back")
r("r_vr1", "22k", "+6V", "VRAIL_ADC", "+6V read-back, x 0.3125")
r("r_vr2", "10k", "VRAIL_ADC", GND, "+6V read-back")
r("r_vo1", "100k", "OUT", "VOUT_ADC", "output read-back, x 0.32; 100k keeps the pin current under 0.2 mA with 12 V either way on J2")
r("r_vo2", "47k", "VOUT_ADC", GND, "output read-back")
c("c_vo", "100nF 50V", "VOUT_ADC", GND, "output read-back filter and ADC charge")
r("r_dmon", "100k", "DRIVE", "DRIVE_MON", "loop drive read-back (shows which loop is in control); 100k so the pin cannot load DRIVE")
c("c_dmon", "10nF 50V", "DRIVE_MON", GND, "drive read-back filter")
r("r_red", "1k", "LED_RED_DRV", "LED_RED", "red LED, about 1.3 mA")
LED("d_red", "red", GND, "LED_RED", desc="limiting (blinks) or tripped (steady), by firmware", mpn="KT-0603R", lcsc="C2286")

# ======================================================================================== set points
group("setpoints")
r("r_vdac_pd", "2M", "VSET_DAC", GND, "voltage set point near 0 V while the pin floats (reset, bootloader); 2M (a Basic part): above the DAC's 1.5M minimum load with its buffer off")
r("r_vset", "10k", "VSET_DAC", "VSET", "set-point filter, 10 ms: the output ramps, it does not step")
c("c_vset", "1uF 25V", "VSET", GND, "set-point filter")
r("r_idac_pd", "2M", "ISET_DAC", GND, "current set point 0 A while the pin floats")
r("r_iset", "10k", "ISET_DAC", "ISET", "set-point filter, 1 ms")
c("c_iset", "100nF 50V", "ISET", GND, "set-point filter")

# ======================================================================================== linear output stage
group("output")
r("r_sense", "0.1R 1%", "+6V", "PASS_S", "current sense, 0.1 ohm 1 % 0.25 W: 50 mV and 25 mW at 0.5 A (Kelvin tracks to U6)", fp=R1206,
  mpn="1206W4F100LT5E", lcsc="C25334")
IC("U", "u_isense", "demo5v:INA180", "INA180A1", "Package_TO_SOT_SMD:SOT-23-5",
   named("INA180", {"OUT": "ISENSE", "GND": GND, "IN+": "+6V", "IN-": "PASS_S", "VS": "+3V3A"}),
   "current-sense amplifier, gain 20: ISENSE = 2.0 V per amp", mpn="INA180A1IDBVR", lcsc="C122228")
c("c_isense", "100nF 50V", "+3V3A", GND, "U6 decoupling")
IC("Q", "q_pass", "demo5v:PFET_DPAK", "AOD409", "Package_TO_SOT_SMD:TO-252-2",
   named("PFET_DPAK", {"G": "PASS_G", "D": "PASS_D", "S": "PASS_S"}),
   "pass transistor, P-channel -60 V, logic-level gate; its tab is the heat path (copper on four layers)",
   mpn="AOD409", lcsc="C36220")
r("r_gs", "1k", "PASS_S", "PASS_G", "gate pull-up: the pass transistor is off unless Q2 pulls its gate down")
npn("q_drv", "DRV_B", "DRV_E", "PASS_G", "gate driver: turns the 0 to 3.3 V DRIVE signal into gate current")
r("r_drv_b1", "10k", "DRIVE", "DRV_B", "driver base divider")
r("r_drv_b2", "22k", "DRV_B", GND, "driver base divider; holds Q2 off when DRIVE is low")
r("r_drv_e", "150R", "DRV_E", GND, "sets the driver gain (gate volts per DRIVE volt)")
ss14("d_block", "OUT", "PASS_D", "blocks a voltage fed back into J2 (a battery, a charged load); inside the loop, so its drop is corrected")
for i in range(1, 5):
    c(f"c_out{i}", "22uF 25V", "OUT", GND, "output capacitor (4 x 22 uF: about 60 uF at 5 V)", fp=C1206)
r("r_bleed", "10k", "OUT", GND, "bleeds the output to 0 V when off")
bat54a("d_sink", "OUT", "SINK_C", "SINK_C", "stops the sink transistor's base feeding the output")
npn("q_sink", "SINK_B", "SINK_E", "SINK_C", "standing load, about 9 mA: lets the output move down and keeps the loop steady with nothing connected")
r("r_sink_e", "33R", "SINK_E", GND, "sets the sink current")
r("r_sink_b1", "2.2k", "+3V3A", "SINK_B", "sink bias, 1.03 V")
r("r_sink_b2", "1k", "SINK_B", GND, "sink bias")
r("r_fb1", "15k", "OUT", "FB", "output feedback: FB = OUT x 0.4")
r("r_fb2", "10k", "FB", GND, "output feedback")
r("r_fb_bias", "1M", "+3V3A", "FB", "20 mV of bias, so a set point of 0 really is off")
IC("U", "u_loop", "demo5v:MCP6002", "MCP6002", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
   named("MCP6002", {"OUTA": "CV_O", "INA-": "FB", "INA+": "VSET", "VSS": GND, "INB+": "ISET", "INB-": "CC_N",
                     "OUTB": "CC_O", "VDD": "+3V3A"}),
   "the two loop amplifiers: A holds the voltage, B takes over at the current limit", mpn="MCP6002T-I/SN", lcsc="C7377")
c("c_loop", "100nF 50V", "+3V3A", GND, "U7 decoupling")
# voltage loop
r("r_cv_o", "2.2k", "CV_O", "DRIVE", "the voltage amplifier drives DRIVE through this, so the current amplifier can overrule it")
r("r_cv_f", "3.3k", "DRIVE", "CV_F", "voltage loop compensation (simulated: 9.5 kHz, 69 degrees)")
c("c_cv_f", "1uF 25V", "CV_F", "FB", "voltage loop compensation")
pnp("q_cv_cl", "CVCL_B", "CV_O", "CVCL_C", "anti-wind-up: stops amplifier A running to the rail while B is in control (no overshoot when a short clears)")
r("r_cv_cl", "10k", "CVCL_B", "DRIVE", "anti-wind-up base")
d4148("d_cv_cl", "FB", "CVCL_C", "anti-wind-up: one way only")
# current loop
r("r_cc_in", "4.7k", "ISENSE", "CC_N", "current loop input")
bat54a("d_cc", "DRIVE", "CC_O", "CC_O", "amplifier B can only pull DRIVE down")
r("r_cc_f", "100R", "DRIVE", "CC_F", "current loop compensation (simulated: 14 kHz, over 90 degrees)")
c("c_cc_f", "100nF 50V", "CC_F", "CC_N", "current loop compensation")
pnp("q_cc_cl", "CCCL_B", "CC_O", "CCCL_C", "anti-wind-up for amplifier B, so the limit acts within microseconds")
r("r_cc_cl", "10k", "CCCL_B", "DRIVE", "anti-wind-up base")
d4148("d_cc_cl", "CC_N", "CCCL_C", "anti-wind-up: one way only")
bat54a("d_gate", "DRIVE", "OUT_EN", "SUP_RSTn", "DRIVE is held low, so the output is off, unless the latch is set and 3.3 V is good")
IC("J", "j_out", "demo5v:TERM_2", "OUT 0-5V", "TerminalBlock:TerminalBlock_MaiXu_MX126-5.0-02P_1x02_P5.00mm",
   named("TERM_2", {"1": "OUT", "2": GND}), "output screw terminal: 1 OUT+, 2 GND", mpn="MX126-5.0-02P-GN01-Cu-S-A",
   lcsc="C5188434")
for role, net in (("tl_out", "OUT"), ("tl_gnd", GND)):
    add("TP", role, "Connector:TestPoint", net, "TestPoint:TestPoint_Loop_D2.50mm_Drill1.0mm", {"1": net},
        f"plated hole for a meter clip or a soldered wire loop ({net}); no part fitted", no_bom=True)

# ======================================================================================== debug header
group("debug")
IC("J", "j_dbg", "demo5v:Conn_01x07", "DEBUG", "Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical",
   named("Conn_01x07", {"1": "+3V3", "2": "SWDIO", "3": "SWCLK", "4": "NRST", "5": GND, "6": "DBG_TX", "7": "DBG_RX"}),
   "debug header, not fitted: SWD with reset, and a UART (3.3 V levels)", dnp=True)
r("r_tx", "1k", "UART_TX", "DBG_TX", "protects the pin from a mis-wired header")
r("r_rx", "1k", "DBG_RX", "UART_RX", "protects the pin from a mis-wired header")
r("r_rxpu", "100k", "+3V3", "UART_RX", "keeps the receive pin idle-high with nothing plugged in")

# ======================================================================================== trip latch
group("latch")
IC("U", "u_latch", "demo5v:LVC1G74", "SN74LVC1G74", "demo5v:VSSOP-8_2.3x2mm_P0.5mm_TI_DCU0008A",
   named("LVC1G74", {"CP": "OUT_ARM", "D": "+3V3", "Qn": None, "GND": GND, "Q": "OUT_EN", "RDn": "CLRn",
                     "SDn": "+3V3", "VCC": "+3V3"}),
   "the output latch: set only by a clock edge from the microcontroller, cleared by anything that pulls CLRn low, "
   "and it stays cleared", mpn="SN74LVC1G74DCUR", lcsc="C70285")
c("c_latch", "100nF 50V", "+3V3", GND, "U8 decoupling")
r("r_arm", "100k", "OUT_ARM", GND, "no clock edge while the microcontroller pin floats")
r("r_clr", "10k", "+3V3", "CLRn", "CLRn pull-up (every trip source is open-collector or a diode)")
c("c_clr", "1nF 50V", "CLRn", GND, "keeps noise from clearing the latch")
bat54a("d_rst", "CLRn", "NRST", "SUP_RSTn", "a microcontroller reset or a low 3.3 V clears the latch")
IC("SW", "sw_off", "demo5v:SW_PUSH", "OFF", "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A",
   named("SW_PUSH", {"A": "CLRn", "B": GND}), "output off, straight into the latch (works with the firmware stopped)",
   mpn="TS-1187A-B-A-B", lcsc="C318884")
r("r_on", "1k", "OUT_EN", "LED_ON", "output-on LED, about 1.2 mA, driven by the latch itself")
LED("d_on", "yellow", GND, "LED_ON", desc="output on", mpn="KT-0603Y", lcsc="C2287")
IC("U", "u_trip", "demo5v:LM393", "LM393", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
   named("LM393", {"OUTA": "CLRn", "INA-": "ISENSE_F", "INA+": "OC_REF", "GND": GND, "INB+": "NTC_V", "INB-": "OT_REF",
                   "OUTB": "CLRn", "VCC": "+6V"}),
   "the two hardware trips: A over-current (0.62 A, 1 ms), B over-temperature (about 88 C at the pass transistor)",
   mpn="LM393DR2G", lcsc="C7955")
c("c_trip", "100nF 50V", "+6V", GND, "U9 decoupling")
r("r_oc_f", "10k", "ISENSE", "ISENSE_F", "over-current filter, 1 ms: a load plugged in does not trip it")
c("c_oc_f", "100nF 50V", "ISENSE_F", GND, "over-current filter")
r("r_oc1", "33k", "+3V3A", "OC_REF", "over-current threshold 1.25 V = 0.62 A, above the largest limit a user can set")
r("r_oc2", "20k", "OC_REF", GND, "over-current threshold")
r("r_ntc", "10k", "+3V3A", "NTC_V", "thermistor pull-up")
IC("TH", "th_pass", "Device:Thermistor_NTC", "10k B3950", R0603, {"1": "NTC_V", "2": GND},
   "temperature of the pass transistor's copper (placed against its tab)", mpn="KNTC0603/10KF3950", lcsc="C2892547")
r("r_ot1", "100k", "+3V3A", "OT_REF", "over-temperature threshold 0.30 V (the thermistor is 1.0k at about 88 C)")
r("r_ot2", "10k", "OT_REF", GND, "over-temperature threshold")
npn("q_rev", GND, "REV_E", "REV_C", "reverse-voltage trip: conducts when J2 is pulled below about -1.2 V and clears the latch")
c("c_rev", "100nF 50V", "REV_E", GND, "0.5 ms filter: a short ring below ground on a long lead does not trip it")
d4148("d_rev", "REV_K", "REV_E", "blocks the detector while the output is positive (up to 12 V fed back)")
r("r_rev", "4.7k", "REV_K", "OUT", "limits the detector current (2.3 mA at -12 V)")

# ======================================================================================== test points, feet
group("test")
for role, net in (("tp_vbus", "VBUS_F"), ("tp_6v", "+6V"), ("tp_3v3", "+3V3"), ("tp_3v3a", "+3V3A"), ("tp_vset", "VSET"),
                  ("tp_iset", "ISET"), ("tp_isense", "ISENSE"), ("tp_drive", "DRIVE"), ("tp_fb", "FB"),
                  ("tp_clr", "CLRn"), ("tp_en", "OUT_EN"), ("tp_nrst", "NRST"), ("tp_gnd", GND)):
    TP(role, net, f"{net} test pad")
for i in range(1, 5):
    add("H", f"h{i}", "Mechanical:MountingHole_Pad", "M3", "MountingHole:MountingHole_3.2mm_M3_Pad", {"1": GND},
        "M3 foot, grounded", no_bom=True)

# ======================================================================================== added after the schematic review
# (gateP/SCHEMATIC_REVIEW.md): kept last so every earlier part keeps its reference (docs/02 section 78)
group("usb")
IC("U", "u_esd_cc", "demo5v:USBLC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
   named("USBLC6", {"IO1_A": "CC1", "IO1_B": "CC1", "IO2_A": "CC2", "IO2_B": "CC2", "GND": GND, "VBUS": None}),
   "ESD array on CC1 and CC2 (the scope puts the CC pins under ESD too); same part as U1. Its VBUS pin is left open: "
   "on VBUS_F its diodes would feed the source's CC current into an unpowered VBUS, and a 3 A charger could hold off", mpn="USBLC6-2SC6",
   lcsc="C7519")
group("mcu")
for pin in ("PA15", "PB6", "PB7"):
    r(f"r_bl_{pin.lower()}", "100k", "+3V3", f"BL_{pin}", f"{pin} idle-high: a ROM bootloader pin (USART2 RX, I2C1), "
      "so noise cannot pick the wrong bootloader interface (ST AN2606)")
group("latch")
D("d_clr_mcu", "B5819W", "CLR_DRV", "CLRn", "Diode_SMD:D_SOD-123",
  "the microcontroller can only pull CLRn low (switch the output off), never hold it high against a trip or SW2",
  lib="Device:D_Schottky", mpn="B5819W SL", lcsc="C8598")
r("r_en_sns", "10k", "OUT_EN", "OUT_EN_SNS", "the microcontroller reads the latch; 10k so a pin set to output cannot fight it")
r("r_rev_c", "470R", "REV_C", "CLRn", "keeps CLRn from being dragged below ground (0.15 V low level against 0.8 V)")

POWER_NETS = {GND: "power:GND", "VBUS": "power:VBUS", "+6V": "power:+6V", "+3V3": "power:+3V3", "+3V3A": "power:+3.3VA"}
FLAGGED = [GND, "VBUS", "VBUS_F", "+6V", "+3V3A"]
GROUP_TITLES = {"usb": "USB-C in: fuse, clamp, ESD", "power": "Boost to 6 V, 3.3 V rails", "mcu": "Microcontroller",
                "setpoints": "Set points (voltage, current)", "output": "Linear output stage",
                "debug": "Debug header (not fitted)", "latch": "Output latch and hardware trips", "test": "Test points and feet"}

if __name__ == "__main__":
    print(len(PARTS), "parts,", len(nets()), "nets,", len(GROUPS), "groups")
    for b in lint(POWER_NETS):
        print("LINT", b)
