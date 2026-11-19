"""demo5v rev A placement plan (gate A). Board frame: origin lower-left, x right, y up, mm; top side = F.

gen_pcb.py places PLACE (fixed: connectors, mounting holes, anything the case fixes) and PINNED parts, then auto-places
the rest group by group from GROUP_SEED, each part near its ANCHOR (a pad of another part, or a board-frame spot).
The owner approves the result at gate A; a change afterwards re-opens gate A."""
W, H, RCORNER = 30, 22, 1.0          # board outline (mm) and corner radius
COPPER_LAYERS = 2
STACKUP = "stackup2"                       # engine/stackup2.py: JLC's standard 2-layer 1.6 mm stack
CUTOUTS = []                               # (x0, y0, x1, y1) slots inside the outline
PLACE = {
    # role: (x, y, rotation deg, side F / B)
    "j_usb": (4.2, 11.0, 270, "F"),       # mouth on the left edge (the shell 0.45 mm past it, as the HRO drawing)
    "j_out": (26.5, 14.81, 0, "F"),       # pins 1-4 down the right-hand side, 2.54 mm pitch
}
PINNED = {}                                # auto-placed parts held where an earlier run put them
GROUP_SEED = {"usb": (8.0, 11.0), "power": (16.0, 11.0), "out": (22.0, 11.0)}     # where each group's auto-placement starts
DEFAULT_SIDE = {}                          # group -> "B" for bottom-side groups (default top)
SIDE = {}                                  # role -> "B"
ANCHOR = {                                 # role -> (role, pad[, max mm]) or (x, y): decoupling caps at their pins
    "r_cc1": ("j_usb", "A5"), "r_cc2": ("j_usb", "B5"),
    "c_ldo_in": ("u_ldo", "3"), "c_ldo_out": ("u_ldo", "2"), "c_ldo_hf": ("c_ldo_out", "1"),
    "d_pwr": (21.0, 4.0), "r_led": ("d_pwr", "2"),
    "tp_vbus": (12.0, 18.5), "tp_3v3": (16.0, 18.5), "tp_gnd": (20.0, 18.5),
}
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
    text(b, "demo5v rev A", W / 2, 1.2, layer=pcbnew.F_SilkS, size=1.0)


NETCLASSES = {
    "Power": dict(rules=dict(track_width=0.5, clearance=0.2), nets=["VBUS", "+3V3", "GND"]),
}
DRU_EXTRA = []                             # extra .kicad_dru rules (KiCad custom rule syntax)
