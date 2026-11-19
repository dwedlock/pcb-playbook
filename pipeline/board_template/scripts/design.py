"""__NAME__ rev A netlist: every part, its pins' nets, its footprint and its LCSC number (the source of the schematic,
the netlist and the BOM; generated files are never edited by hand).

Parts are wired by pin NAME (symdefs.named) on symbols from symbols___NAME__.py, so a typed pin number can never swap
nets (playbook docs/02 section 0). Resistors and capacitors take their LCSC numbers from passives.py (JLC Basic first).
Roles (r_led, u_ldo, ...) are what placement.py and the gate scripts refer to; reference designators are given in
order. Run: python pipeline/pcb.py <board dir> run design   (lint)."""
from design_lib import (PARTS, ROLE, GROUPS, group, add, R, C, L, FB, D, LED, TP, link, IC, nets, lint,  # noqa: F401
                        R0402, R0603, R0805, R1206, C0402, C0603, C0805, C1206)
from symdefs import named                                                                                # noqa: F401

BOARD = dict(name="__NAME__", title="__NAME__", rev="A", date="__DATE__", comment="",
             notes=["__NAME__ rev A (generated from scripts/design.py - do not hand-edit)."])
GND = "GND"

# ======================================================================================== one group per block
group("power")
# IC("U", "u_ldo", "__NAME__:AMS1117", "AMS1117-3.3", "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
#    named("AMS1117", {"GND": GND, "VO": "+3V3", "VI": "VBUS"}), "3.3 V LDO", mpn="AMS1117-3.3", lcsc="C6186")
# C("c_ldo_in", "10uF 10V", "VBUS", GND, "LDO input", fp=C0805)

POWER_NETS = {GND: "power:GND"}          # net -> KiCad power symbol on the schematic
FLAGGED = [GND]                           # nets given a PWR_FLAG (driven from off-board)
GROUP_TITLES = {"power": "Power"}

if __name__ == "__main__":
    print(len(PARTS), "parts,", len(nets()), "nets,", len(GROUPS), "groups")
    for b in lint(POWER_NETS):
        print("LINT", b)
