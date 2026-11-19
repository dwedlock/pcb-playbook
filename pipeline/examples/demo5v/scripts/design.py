"""demo5v rev A netlist: every part, its pins' nets, its footprint and its LCSC number (the source of the schematic,
the netlist and the BOM; generated files are never edited by hand).

Parts are wired by pin NAME (symdefs.named) on symbols from symbols_demo5v.py, so a typed pin number can never swap
nets (playbook docs/02 section 0). Resistors and capacitors take their LCSC numbers from passives.py (JLC Basic first).
Roles (r_led, u_ldo, ...) are what placement.py and the gate scripts refer to; reference designators are given in
order. Run: python pipeline/pcb.py <board dir> run design   (lint)."""
from design_lib import (PARTS, ROLE, GROUPS, group, add, R, C, L, FB, D, LED, TP, link, IC, nets, lint,  # noqa: F401
                        R0402, R0603, R0805, R1206, C0402, C0603, C0805, C1206)
from symdefs import named                                                                                # noqa: F401

BOARD = dict(name="demo5v", title="USB-C 3.3 V supply (pipeline demo)", rev="A", date="2026-10-15", comment="5 V USB-C in, AMS1117 3.3 V out, 2 layers",
             notes=["demo5v rev A (generated from scripts/design.py - do not hand-edit)."])
GND = "GND"

# ======================================================================================== USB-C 5 V in
group("usb")
IC("J", "j_usb", "demo5v:USB_C_16P", "USB-C 5V", "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
   named("USB_C_16P", {"GND": GND, "VBUS": "VBUS", "CC1": "CC1", "CC2": "CC2", "DP1": None, "DN1": None, "DP2": None,
                       "DN2": None, "SBU1": None, "SBU2": None, "SHIELD": GND}),
   "USB-C receptacle, power only (default USB power, 500 mA)", mpn="TYPE-C-31-M-12", lcsc="C165948")
R("r_cc1", "5.1k", "CC1", GND, "Rd: sink on CC1 (USB-C spec 5.1k 1%)", mpn="0402WGF5101TCE", lcsc="C25905")
R("r_cc2", "5.1k", "CC2", GND, "Rd: sink on CC2", mpn="0402WGF5101TCE", lcsc="C25905")

# ======================================================================================== 3.3 V LDO, LED
group("power")
IC("U", "u_ldo", "demo5v:AMS1117", "AMS1117-3.3", "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
   named("AMS1117", {"GND": GND, "VO": "+3V3", "VI": "VBUS"}), "3.3 V LDO, 1 A", mpn="AMS1117-3.3", lcsc="C6186")
C("c_ldo_in", "10uF 10V", "VBUS", GND, "LDO input (DS: 10 uF)", fp=C0805)
C("c_ldo_out", "22uF 10V", "+3V3", GND, "LDO output (DS: 22 uF for stability)", fp=C0805)
C("c_ldo_hf", "100nF", "+3V3", GND, "output HF decoupling")
R("r_led", "1k", "+3V3", "LED_A", "LED current ~1.3 mA", mpn="0402WGF1001TCE", lcsc="C11702")
LED("d_pwr", "green", "GND", "LED_A", desc="3.3 V power LED", mpn="19-217/GHC-YR1S2/6T", lcsc="C2986059")

# ======================================================================================== output header
group("out")
IC("J", "j_out", "demo5v:Conn_01x04", "OUT", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
   named("Conn_01x04", {"1": "VBUS", "2": "+3V3", "3": GND, "4": GND}), "5 V, 3.3 V, GND, GND",
   mpn="B-2100S04P-A110", lcsc="C124378")
for net in ("VBUS", "+3V3", GND):
    TP(f"tp_{net.strip('+').lower()}", net, f"{net} test pad")

POWER_NETS = {GND: "power:GND", "VBUS": "power:VBUS", "+3V3": "power:+3V3"}
FLAGGED = [GND, "VBUS"]
GROUP_TITLES = {"usb": "USB-C 5 V in", "power": "3.3 V LDO and LED", "out": "Output header"}

if __name__ == "__main__":
    print(len(PARTS), "parts,", len(nets()), "nets,", len(GROUPS), "groups")
    for b in lint(POWER_NETS):
        print("LINT", b)
