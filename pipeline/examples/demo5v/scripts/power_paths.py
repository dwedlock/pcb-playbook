"""demo5v: the high-current paths power_gate.py solves (drop, via current, copper temperature) at gate B, route and
finish. Currents from SCOPE_demo5v.md: 0.5 A in (default USB power), 0.5 A out of the LDO."""
from power_path_defs import S, P          # noqa: F401  path helpers (pipeline/engine)

ALL = [(0.5, 0.5), (29.5, 21.5)]           # the whole board (board frame)
PATHS = [
    P("VBUS: USB-C J1 -> LDO U1 VIN", "VBUS", [("j_usb", "*")], [("u_ldo", "3")], 0.5, 50.0, "SCOPE must-have 2", extra=ALL),
    P("VBUS: USB-C J1 -> header J2.1", "VBUS", [("j_usb", "*")], [("j_out", "1")], 0.5, 50.0, "SCOPE must-have 2", extra=ALL),
    P("+3V3: LDO U1 VOUT -> header J2.2", "+3V3", [("u_ldo", "2")], [("j_out", "2")], 0.5, 30.0, "SCOPE must-have 2",
      extra=ALL),
    P("GND: USB-C J1 -> header J2.3-4", "GND", [("j_usb", "*")], [("j_out", "3"), ("j_out", "4")], 0.5, 30.0,
      "SCOPE must-have 2", extra=ALL, h=0.1),
]
ACCEPTED_VIAS = []
