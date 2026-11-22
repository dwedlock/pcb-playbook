"""demo5v: the high-current paths power_gate.py solves (drop, via current, copper temperature) at gate B, route and
finish. One entry per path from the scope's rail table: P(name, net, source pads, sink pads, amps, max drop mV, cite);
pads are (role, pad), '*' = every pad of that role on the net; h=0.1 for a path through pours (GND)."""
from power_path_defs import S, P          # noqa: F401  path helpers (pipeline/engine)

# Currents are the scope rail table's peak amps (SCOPE_demo5v.md, Electrical). Each rail's "max drop" is split between
# its legs: VBUS 0.15 V = 50 mV J1 to F1 + 100 mV F1 to the boost inductor; +6V 0.1 V = 50 mV D2 to FB1 + 50 mV FB1 to
# R23; OUT 0.05 V at J2 = D5 to J2. PASS_S and PASS_D sit inside the current and voltage loops (their drop is
# corrected), held to 30 mV so the output stage keeps its headroom at 4.4 V in.
PATHS = [
    P("VBUS: USB-C J1 -> fuse F1", "VBUS", [("j_usb", "*")], [("f_in", "1")], 0.9, 50.0, "SCOPE rail table: VBUS"),
    P("VBUS_F: fuse F1 -> boost inductor L1", "VBUS_F", [("f_in", "2")], [("l_boost", "1")], 0.9, 100.0,
      "SCOPE rail table: VBUS"),
    P("+6V_SW: boost diode D2 -> bead FB1", "+6V_SW", [("d_boost", "1")], [("fb_6v", "1")], 0.6, 50.0,
      "SCOPE rail table: +6V"),
    P("+6V: bead FB1 -> sense resistor R23", "+6V", [("fb_6v", "2")], [("r_sense", "1")], 0.6, 50.0,
      "SCOPE rail table: +6V"),
    P("PASS_S: R23 -> Q1 source", "PASS_S", [("r_sense", "2")], [("q_pass", "3")], 0.55, 30.0,
      "SCOPE rail table: OUT (inside the loop)"),
    P("PASS_D: Q1 drain -> blocking diode D5", "PASS_D", [("q_pass", "2")], [("d_block", "2")], 0.55, 30.0,
      "SCOPE rail table: OUT (inside the loop)"),
    P("OUT: D5 -> output terminal J2.1", "OUT", [("d_block", "1")], [("j_out", "1")], 0.55, 50.0,
      "SCOPE rail table: OUT, 0.05 V at J2"),
    P("+3V3: regulator U3 -> MCU U5", "+3V3", [("u_ldo", "2")], [("u_mcu", "*")], 0.1, 100.0,
      "SCOPE rail table: +3V3"),
    P("GND: USB-C J1 -> output terminal J2.2", "GND", [("j_usb", "*")], [("j_out", "2")], 0.55, 30.0,
      "SCOPE rail table: OUT return", h=0.1),
    P("GND: USB-C J1 -> boost U2", "GND", [("j_usb", "*")], [("u_boost", "2")], 0.9, 30.0,
      "SCOPE rail table: VBUS return", h=0.1),
]
ACCEPTED_VIAS = []                        # (board, net, drill, (x, y), max A, reason): the owner's accepted exceptions
