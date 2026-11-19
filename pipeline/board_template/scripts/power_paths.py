"""__NAME__: the high-current paths power_gate.py solves (drop, via current, copper temperature) at gate B, route and
finish. One entry per path from the scope's rail table: P(name, net, source pads, sink pads, amps, max drop mV, cite);
pads are (role, pad), '*' = every pad of that role on the net; h=0.1 for a path through pours (GND)."""
from power_path_defs import S, P          # noqa: F401  path helpers (pipeline/engine)

PATHS = [
    # P("VBUS: USB-C J1 -> LDO U1 VIN", "VBUS", [("j_usb", "*")], [("u_ldo", "3")], 0.5, 50.0, "SCOPE rail table"),
]
ACCEPTED_VIAS = []                        # (board, net, drill, (x, y), max A, reason): the owner's accepted exceptions
