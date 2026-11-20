"""demo5v rev B placement plan (gate A). Board frame: origin lower-left, x right, y up, mm; top side = F.

gen_pcb.py places PLACE (fixed: connectors, mounting holes, anything the case fixes) and PINNED parts, then auto-places
the rest group by group from GROUP_SEED, each part near its ANCHOR (a pad of another part, or a board-frame spot).
The owner approves the result at gate A; a change afterwards re-opens gate A."""
W, H, RCORNER = 60, 40, 1.0          # board outline (mm) and corner radius
COPPER_LAYERS = 4
STACKUP = "stackup4"                       # engine/stackup4.py: JLC's standard 4-layer 1.6 mm stack
CUTOUTS = []                               # (x0, y0, x1, y1) slots inside the outline
PLACE = {
    # "j_usb": (0.0, H / 2, 270, "F"),     # role: (x, y, rotation deg, side F / B)
}
PINNED = {}                                # auto-placed parts held where an earlier run put them
GROUP_SEED = {"power": (W / 2, H / 2)}     # where each group's auto-placement starts
DEFAULT_SIDE = {}                          # group -> "B" for bottom-side groups (default top)
SIDE = {}                                  # role -> "B"
ANCHOR = {}                                # role -> (role, pad[, max mm]) or (x, y): decoupling caps at their pins
ALLOWED_OVERLAP = set()                    # frozenset({role, role}) courtyard overlaps that are intended
FIDUCIALS = [(1.5, 1.5), (W - 1.5, H - 1.5), (W - 1.5, 1.5)]   # JLC assembly fiducials (top)
KEEPOUT_BOXES = []                         # (x0, y0, x1, y1, side, why): no auto-placed part inside
MAX_REACH = 5.0                            # mm a small part may sit from its anchor
MAX_REACH_BIG = 15.0                       # mm for ICs, connectors, switches
MAX_REACH_BOTTOM = 8.0
TOP_ONLY = set()                           # roles that never go to the bottom side
SINGLE_SIDED = True                        # every part on the top side (one reflow)


def ORDER():
    """Auto-placement order: ICs, connectors and switches first, then the passives round them."""
    import re
    from design import ROLE
    big = [r for r in ROLE if re.match(r"(U|Q|Y|K|J|SW|F)\d", ROLE[r])]
    return big + [r for r in ROLE if r not in big]


def keepouts(fps=None):
    """Rule areas: [(name, board-frame polygon, [pcbnew copper layer ids])]."""
    return []


def annotate(b, text, K):
    """Silk text: the board name and revision (JLC minimum 1.0 mm high, 0.153 mm stroke)."""
    import pcbnew
    text(b, "demo5v rev B", W / 2, 1.2, layer=pcbnew.F_SilkS, size=1.0)


NETCLASSES = {
    # every net that carries the supply or the load current (0.9 A at most, on VBUS): 0.5 mm tracks, or copper areas
    "Power": dict(rules=dict(track_width=0.5, clearance=0.2, via_diameter=0.6, via_drill=0.3),
                  nets=["GND", "VBUS", "VBUS_F", "+6V_SW", "+6V", "+3V3", "+3V3A", "PASS_S", "PASS_D", "OUT"]),
    "SwitchNode": dict(rules=dict(track_width=0.5, clearance=0.2), nets=["BOOST_SW"]),   # 1.2 MHz, kept short
    "USB90": dict(rules=dict(track_width=0.2, clearance=0.15, diff_pair_width=0.2, diff_pair_gap=0.15),
                  nets=["USB_DP", "USB_DM"]),                                            # full speed, about 20 mm
}
DRU_EXTRA = []                             # extra .kicad_dru rules (KiCad custom rule syntax)
