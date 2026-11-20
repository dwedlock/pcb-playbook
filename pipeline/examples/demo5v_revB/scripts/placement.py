"""demo5v rev B placement plan (gate A). Board frame: origin lower-left, x right, y up, mm; top side = F.

gen_pcb.py places PLACE (fixed: connectors, mounting holes, anything the case fixes) and PINNED parts, then auto-places
the rest group by group from GROUP_SEED, each part near its ANCHOR (a pad of another part, or a board-frame spot).
The owner approves the result at gate A; a change afterwards re-opens gate A."""
W, H, RCORNER = 70, 45, 1.0          # board outline (mm) and corner radius
COPPER_LAYERS = 4
STACKUP = "stackup4"                       # engine/stackup4.py: JLC's standard 4-layer 1.6 mm stack
CUTOUTS = []                               # (x0, y0, x1, y1) slots inside the outline
PLACE = {
    # role: (x, y, rotation deg, side F / B)
    "j_usb": (4.2, 22.5, 270, "F"),       # mouth on the left edge (the shell 0.45 mm past it, as the HRO drawing)
    "j_out": (65.7, 25.0, 90, "F"),       # screw terminal: its wire entries face the right edge, 0.5 mm in
    "j_dbg": (25.0, 42.5, 90, "F"),
    "u_mcu": (23.0, 27.0, 180, "F"),     # turned so its analogue pins face the output stage and its USB pins face J1       # debug header (not fitted) along the top edge
    "h1": (3.5, 3.5, 0, "F"), "h2": (W - 3.5, 3.5, 0, "F"), "h3": (3.5, H - 3.5, 0, "F"), "h4": (W - 3.5, H - 3.5, 0, "F"),
}
PINNED = {}                                # auto-placed parts held where an earlier run put them
GROUP_SEED = {"usb": (11.0, 22.5), "power": (16.0, 10.0), "mcu": (24.0, 27.0), "setpoints": (38.0, 22.0),
              "output": (46.0, 14.0), "latch": (43.0, 33.0), "debug": (25.0, 38.0), "test": (34.0, 22.0)}
DEFAULT_SIDE = {}                          # group -> "B" for bottom-side groups (default top)
SIDE = {}                                  # role -> "B"
ANCHOR = {                                 # role -> (role, pad[, max mm]) or (x, y): every cap at its pin
    "r_cc1": ("j_usb", "A5"), "r_cc2": ("j_usb", "B5"), "u_esd": ("j_usb", "A6", 8.0), "u_esd_cc": ("j_usb", "B5", 8.0),
    "f_in": ("j_usb", "A4", 8.0), "d_tvs": ("f_in", "2"), "c_vbus": ("u_boost", "5", 2.5), "c_vbus_hf": ("u_esd", "5", 2.5),
    "l_boost": ("u_boost", "1"), "d_boost": ("u_boost", "1"), "c_boost1": ("d_boost", "1"), "c_boost2": ("c_boost1", "1", 2.5),
    "r_bfb1": ("u_boost", "3"), "r_bfb2": ("u_boost", "3"), "fb_6v": ("c_boost1", "1"),
    "c_6v1": ("fb_6v", "2", 2.5), "c_6v2": ("r_sense", "1", 6.0),
    "c_ldo_in": ("u_ldo", "3"), "c_ldo_out": ("u_ldo", "2", 3.0), "c_sup": ("u_sup", "3"),
    "c_vdd1": ("u_mcu", "24"), "c_vdd2": ("u_mcu", "36", 6.0), "c_vdd3": ("u_mcu", "48"), "c_vdd_bulk": ("u_mcu", "48", 3.0),
    "c_vbat": ("u_mcu", "1"), "c_vdda1": ("u_mcu", "9"), "c_vdda2": ("u_mcu", "9"), "c_nrst": ("u_mcu", "7", 3.0),
    "r_nrst": ("u_mcu", "7"), "r_boot": ("u_mcu", "44"), "c_3v3a": ("r_3v3a", "2"),
    "c_isense": ("u_isense", "5", 3.5), "c_loop": ("u_loop", "8", 4.0), "c_latch": ("u_latch", "8"), "c_trip": ("u_trip", "8"),
    "r_gs": ("q_pass", "1"), "q_drv": ("q_pass", "1", 8.0), "th_pass": (51.8, 14.0),
    "d_block": ("q_pass", "2", 10.0), "c_out1": (58.0, 22.0), "c_out2": (58.0, 19.5),
    "c_out3": ("d_block", "1"), "c_out4": ("d_block", "1"), "tl_out": (57.0, 31.0), "tl_gnd": (57.0, 35.0),
    "u_isense": ("r_sense", "2", 6.0), "d_pwr": (14.0, 41.5), "d_on": (54.0, 41.5), "d_red": (50.0, 41.5),
    # test pads in one labelled column down the middle of the board, for probing
    "tp_vbus": (33.5, 39.0), "tp_6v": (33.5, 36.4), "tp_3v3": (33.5, 33.8), "tp_3v3a": (33.5, 31.2), "tp_vset": (33.5, 28.6),
    "tp_iset": (33.5, 26.0), "tp_isense": (33.5, 23.4), "tp_drive": (33.5, 20.8), "tp_fb": (33.5, 18.2), "tp_clr": (33.5, 15.6),
    "tp_en": (33.5, 13.0), "tp_nrst": (33.5, 10.4), "tp_gnd": (33.5, 7.8),
    "d_clr_mcu": ("u_latch", "6"), "d_cv_cl": ("q_cv_cl", "3", 6.0),
    "r_red": ("d_red", "2"), "r_bl_pa15": (9.0, 31.5), "r_bl_pb6": (9.0, 30.0), "r_bl_pb7": (9.0, 28.5),
    "d_cc": (52.5, 5.5), "d_cc_cl": (56.0, 5.5), "d_gate": (60.5, 9.5),
    "sw_off": (60.0, 36.0), "sw_boot": (12.0, 36.0),
}
ALLOWED_OVERLAP = set()                    # frozenset({role, role}) courtyard overlaps that are intended
FIDUCIALS = [(8.0, 1.5), (W - 1.5, H - 8.5), (W - 8.0, 1.5)]   # JLC assembly fiducials (top), clear of the M3 pads
KEEPOUT_BOXES = []                         # (x0, y0, x1, y1, side, why): no auto-placed part inside
MAX_REACH = 8.0                            # mm a small part may sit from its anchor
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


def stack():
    """4-layer roles (pcbnew ids), as the scope: L1 parts and signals, L2 solid GND, L3 power areas (VBUS, +6V, OUT)
    and signals, L4 signals (no parts)."""
    import pcbnew
    return dict(names={pcbnew.F_Cu: "L1_Top_Signal_Parts", pcbnew.In1_Cu: "L2_GND", pcbnew.In2_Cu: "L3_Power_Signal",
                       pcbnew.B_Cu: "L4_Bottom_Signal"},
                gnd_planes=(pcbnew.In1_Cu,), rail_planes={}, power=None, power_fill=None, inner_signal=(pcbnew.In2_Cu,),
                canon={"F.Cu": pcbnew.F_Cu, "In1.Cu": pcbnew.In1_Cu, "In2.Cu": pcbnew.In2_Cu, "B.Cu": pcbnew.B_Cu},
                route_layers=("F.Cu", "In2.Cu", "B.Cu"), direction={"In2.Cu": "vertical"})


# the router's layer costs (route_fr.layer_costs): L3 vertical, the outer layers horizontal and dearer on top
# gate B pre-links (board frame, laid and checked before any router; pre_links.py). Two supply pins the rail join
# could not leave at the Power width (2026-11-21):
#   U8.2 (D, tied high): out between U8's 0.5 mm pins at 0.2 mm, a 45-degree step clear of OUT_ARM's fan-out via, and
#        down a via for the join to reach on an inner layer
#   U1.5 (USBLC6 VBUS reference, microamps): down out of the pin, a 45-degree step into the gap between U10's pad rows,
#        and a via there, 0.39 mm from U10.4's corner: closer than two pour clearances, so the L1 GND pour does not
#        run a 0.01 mm sliver between them (it did with the via 0.53 mm off)
PRE_LINKS = [
    ("+3V3", [("u_latch", "2"), (40.55, 33.25), (40.3, 33.0)], (0.2,), "F"),
    ("VBUS_F", [("u_esd", "5"), (11.56, 18.9), (11.8, 18.66)], (0.2,), "F"),
    # U8.2's side joins the L1 +3V3 trunk; pins 7-8 and C31 on the far side were left an island: an L3 run under U8
    # from U8.2's via to a via by C31 joins them (clear of the OUT_ARM, CLRn and OUT_EN fan-out vias)
    ("+3V3", [(40.3, 33.0), (44.6, 33.0), (45.1, 33.5), (46.6, 33.5)], (0.3,), "In2"),
    ("+3V3", [(46.6, 33.5), (46.6, 34.07), ("c_latch", "1")], (0.3,), "F"),
    # and U8's group to the rail itself: the router's L1 trunk reached U8.2's via in some trials and not others, so an
    # L3 run west from that via (stepping clear of C34's GND via) to a via beside TP5, the +3V3 test pad, ties it fixed
    ("+3V3", [(40.3, 33.0), (39.7, 32.4), (35.4, 32.4), (34.3, 31.3)], (0.3,), "In2"),
    ("+3V3", [(34.3, 31.3), (33.5, 32.1), (33.5, 32.4)], (0.3,), "F"),
    # and a fixed +3V3 spine on L3 under U5's body, so no router trial can leave an MCU supply pin apart: from TP5's via
    # west under U5's top pin row, down under its left row and east under its bottom row to a via by C12. On the way it
    # takes C11 (U5.24's cap, through a via beside it) and U5.36 (out of the pin to a via left of it: its own cap C12
    # sits 6 mm off by pin 48, gate A item 7); C12 then joins C13 at U5.48 on L1
    ("+3V3", [(34.3, 31.3), (19.0, 31.3), (19.0, 24.25), (19.0, 23.2), (19.6, 22.6), (24.15, 22.6), (24.75, 22.0), (24.75, 21.4)],
     (0.3,), "In2"),
    ("+3V3", [(19.0, 32.2), (19.0, 31.3)], (0.3,), "In2"),
    ("+3V3", [(19.0, 32.2), (19.56, 32.76), ("c_vdd1", "1")], (0.3,), "F"),
    ("+3V3", [("u_mcu", "36"), (17.75, 24.25)], (0.2,), "F"),
    ("+3V3", [(17.75, 24.25), (19.0, 24.25)], (0.3,), "In2"),
    ("+3V3", [(24.75, 21.4), ("c_vdd2", "1")], (0.3,), "F"),
    ("+3V3", [("c_vdd2", "1"), (26.04, 20.41), ("c_vdd3", "1")], (0.3,), "F"),
    # +3V3A: U6.5 (INA180 supply) and R34's side were two islands, and the L1 join ran under U7's body: an L3 run from
    # a via above U6.5 to a via above R34.1 joins them
    ("+3V3A", [("u_isense", "5"), (35.56, 9.85)], (0.3,), "F"),
    ("+3V3A", [(35.56, 9.85), (35.56, 10.35), (43.74, 10.35)], (0.3,), "In2"),
    ("+3V3A", [(43.74, 10.35), ("r_fb_bias", "1")], (0.3,), "F"),
]
PRE_VIAS = [("+3V3", (40.3, 33.0), (0.35, 0.2)), ("VBUS_F", (11.8, 18.66), (0.35, 0.2)),
            ("+3V3", (46.6, 33.5), (0.35, 0.2)), ("+3V3A", (35.56, 9.85), (0.35, 0.2)),
            ("+3V3A", (43.74, 10.35), (0.35, 0.2)), ("+3V3", (34.3, 31.3), (0.35, 0.2)),
            ("+3V3", (19.0, 32.2), (0.35, 0.2)), ("+3V3", (17.75, 24.25), (0.35, 0.2)), ("+3V3", (24.75, 21.4), (0.35, 0.2))]
# heat copper for Q1's tab (PASS_D, the DPAK drain; engine heat_copper.py at gate B): gate P's heat note says a DPAK
# manages 1.0 to 1.5 W "and the layout decides which", and the tab had only its own pad. L1 copper round the tab down to
# D5's anode pad and L4 copper under the tab, kept off R34 and U7 (one rectangle boxed R34.2, FB, in), joined by
# 0.6 / 0.3 mm vias in a ring just off the tab pad (none in it: no via-in-pad, the 90 % paste windows stay whole; none
# beside R35.2, DRIVE). The left side is the rails' (+6V and +3V3A vias); L4 stops at x 51.6 so R35, Q4 and TH1 keep
# their via escapes, and none under D5 (13 mm2 there left DRIVE open in the trial route: its L4 way under D5)
HEAT_COPPER = [
    ("PASS_D", (43.9, 10.25, 51.3, 17.9), ("F",),
     [(50.95, 11.4), (50.95, 12.6), (50.95, 13.8), (50.95, 16.2),
      (44.6, 17.4), (45.8, 17.4), (47.0, 17.4), (48.2, 17.4), (49.4, 17.4), (50.6, 17.4),
      (44.6, 10.6), (45.8, 10.6), (47.0, 10.6), (48.2, 10.6), (49.4, 10.6)], (0.6, 0.3), "Q1 tab, L1"),
    ("PASS_D", (48.6, 7.3, 51.3, 10.3), ("F",), [], (0.6, 0.3), "Q1 tab to D5's anode, L1"),
    ("PASS_D", (44.3, 10.25, 51.6, 20.0), ("B",), [], (0.6, 0.3), "Q1 tab, L4 under it"),
]
ROUTE_LAYER_COSTS = {"F.Cu": ("horizontal", 1.2, 2.5), "In2.Cu": ("vertical", 1.0, 3.0), "B.Cu": ("horizontal", 1.0, 3.0)}


NETCLASSES = {
    # every net that carries the supply or the load current (0.9 A at most, on VBUS): 0.5 mm tracks, or copper areas
    "Power": dict(rules=dict(track_width=0.5, clearance=0.2, via_diameter=0.6, via_drill=0.3),
                  nets=["GND", "VBUS", "VBUS_F", "+6V_SW", "+6V", "+3V3", "+3V3A", "PASS_S", "PASS_D", "OUT"]),
    "SwitchNode": dict(rules=dict(track_width=0.5, clearance=0.2), nets=["BOOST_SW"]),   # 1.2 MHz, kept short
    "USB90": dict(rules=dict(track_width=0.2, clearance=0.15, diff_pair_width=0.2, diff_pair_gap=0.15),
                  nets=["USB_DP", "USB_DM"]),                                            # full speed, about 20 mm
}
DRU_EXTRA = []                             # extra .kicad_dru rules (KiCad custom rule syntax)
