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
# Gate A re-open (2026-11-27, the owner's words on order day: no via hole under 0.3 mm, for the fab's free via option):
# every auto-placed part is held at its approved spot (pinned_revB_1aa824c3.json, written by the engine's pin_placed.py
# from the approved copy 1aa824c3). The wider via rows fit round them, so no part moves.
import json as _json
import os as _os
PINNED = {r: tuple(v) for r, v in _json.load(open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)),
                                                                 "pinned_revB_1aa824c3.json"))).items()}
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
# Silk labels (the scope: "silk labels on every connector pin and test point", "OUT 0-5 V 0.5 A", polarity at J2 on
# both sides; an independent review on order day found none of them drawn). J2, J3 and the two wire loops are
# through-hole, so their pin names are on the bottom, where there are no parts. The top has no room for a name, or even
# a number, beside each of the 13 test pads (tried 2026-11-27: 6 of 13 found no spot): the printed map in the arrival
# pack names them, and KNOWN_ISSUES.md lists it. (role, pad or None, text, side[, options]): gen_pcb.pin_labels finds
# each label's spot and fails gate A when a label that is not optional has none.
SILK_LABELS = (
    [("j_out", "1", "+", "F", dict(size=1.5)), ("j_out", "2", "-", "F", dict(size=1.5)),
     ("j_out", None, "OUT 0-5 V 0.5 A", "F", dict(rots=(90, 0))),
     ("sw_boot", None, "BOOT", "F", dict(rots=(0, 90))), ("sw_off", None, "OFF", "F", dict(rots=(0, 90))),
     # the LEDs' names only where one fits right beside its LED (a label further off reads as another part's)
     ("d_pwr", None, "PWR", "F", dict(optional=True, reach=0.8)), ("d_on", None, "ON", "F", dict(optional=True, reach=0.8)),
     ("d_red", None, "LIMIT", "F", dict(optional=True, reach=0.8)),
     ("j_out", "1", "+", "B", dict(size=1.5)), ("j_out", "2", "-", "B", dict(size=1.5)),
     ("j_out", None, "OUT 0-5 V 0.5 A", "B", dict(rot=90)),
     ("tl_out", "1", "OUT", "B"), ("tl_gnd", "1", "GND", "B")]
    + [("j_dbg", str(_i + 1), _t, "B", dict(rot=90)) for _i, _t in enumerate(("3V3", "SWDIO", "SWCLK", "NRST", "GND", "TX", "RX"))])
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
    # the regulator's trunk into U5's corner, laid fixed so the router adds no loops round C13 and C15 (the owner's
    # screenshot 2026-11-21, "this power can be made neater"): U3's tab up the router's own 45-degree line, straight up
    # x 29.22 (clear of R8.2 and C14.2) into the bulk cap C14; C14 on to C15 (U5.1's cap), and off it under R7.2 (NRST)
    # to R7.1
    ("+3V3", [(24.05, 13.15), (29.22, 18.32), (29.22, 22.08), (28.72, 22.58)], (0.5,), "F"),
    ("+3V3", [(28.72, 22.58), (28.72, 23.55), (28.72, 24.03), (29.17, 24.48)], (0.3,), "F"),
    ("+3V3", [(28.72, 23.55), (31.41, 23.55), (32.6, 24.74)], (0.3,), "F"),
    # the output cap C8 on to the supervisor U4 at one width: 45 degrees out of C8 past C1.2's corner, between C1.2
    # and C1.1, down into U4.3; U4's cap C10 straight off U4.3 at 45 degrees (the router looped U4.3 twice)
    ("+3V3", [(21.11, 4.28), (19.4, 5.99), (16.06, 5.99), (16.06, 4.47)], (0.4,), "F"),
    ("+3V3", [(16.06, 4.47), (17.45, 3.08), (17.45, 2.77)], (0.3,), "F"),
    # ...and the regulator's output pin to R6, R5 (the 2.2 ohm into +3V3A) and C8 at one 0.4 mm width: the router's
    # joins here stepped 0.5 / 0.375 / 0.3 with small jogs. 0.4 because the channel between R6.2 and C7.1 is 0.92 mm.
    ("+3V3", [(24.58, 6.85), (24.58, 3.09), (23.44, 1.95)], (0.4,), "F"),
    ("+3V3", [(24.58, 3.09), (24.78, 2.89), (27.2, 2.89), (28.6, 4.29), (28.6, 6.02)], (0.4,), "F"),
    ("+3V3", [(21.11, 4.28), (21.11, 2.7), (22.69, 2.7), (23.44, 1.95)], (0.4,), "F"),
    # the output stage's gate resistor R24 from R23's PASS_S end, round Q1's gate pad at one width (the router's run
    # stepped 0.5 / 0.38 mm and jogged four times); R23 to Q1's source as one 45-degree step. The R24 run starts off
    # the pad's centre, a run of its own: sharing the 0.5 mm link's node, the width-step fixer widened its first half
    # and left a step mid-run
    ("PASS_S", [(38.19, 13.62), (40.09, 11.72), (40.96, 11.72)], (0.5,), "F"),
    ("PASS_S", [(38.8, 13.62), (41.55, 13.62), (42.95, 15.02), (42.95, 17.0), (42.25, 17.7), (41.45, 17.7),
                (40.75, 18.4), (40.75, 19.4), (40.11, 20.04), (39.57, 20.04)], (0.3,), "F"),
    # +6V, FB1 to the sense resistor R23 (0.6 A): one fixed 0.5 mm trunk. The router's join wandered round the board
    # (down past TP4 and back up the middle, 105 mm), and the power gate could not follow it. FB1.2 and C5 to a via, L4
    # down and along y 10.55 under the regulator U3 (its own via) to a via right of R23, then into R23.1 from the right.
    # U6's two Kelvin taps keep the other sides: +6V from below at R23.1, PASS_S up the left side to R23.2.
    ("+6V", [("c_6v1", "1"), (16.68, 23.08), ("fb_6v", "2"), (18.9, 22.21)], (0.5,), "F"),
    ("+6V", [(18.9, 22.21), (18.9, 14.9), (23.25, 10.55), (26.35, 10.55), (40.6, 10.55)], (0.5,), "B"),
    ("+6V", [("c_ldo_in", "1"), ("u_ldo", "3"), (26.35, 10.55)], (0.5,), "F"),
    ("+6V", [(40.6, 10.55), (38.19, 10.55)], (0.5,), "F"),
    # +6V branch to the trip comparator U9, its cap C33 and TP4: up L3 from the via right of R23 (L3 runs up and down),
    # to a via between U9's rows, then along L1 (the router had joined them by a run snaking up the middle of the board)
    ("+6V", [(40.6, 10.55), (40.6, 28.33), (41.9, 29.63)], (0.5,), "In2"),
    ("+6V", [("u_trip", "8"), (43.45, 29.63), (41.9, 29.63)], (0.5,), "F"),
    ("+6V", [("u_trip", "8"), (45.73, 28.7), ("c_trip", "1")], (0.5,), "F"),
    ("+6V", [(41.9, 29.63), (39.03, 29.63), (37.66, 31.0), (37.66, 32.6), (35.36, 34.9), (34.8, 34.9), (33.61, 34.9)], (0.5,), "F"),
    # ...and on from TP4 to the read-back divider R13.1 along L3 (the L1 row between R10, R12, R13 and R19 is too
    # narrow for a 0.5 mm run, and L4 carries OUT there)
    ("+6V", [(34.8, 34.9), (28.46, 34.9)], (0.5,), "In2"),
    ("+6V", [(28.46, 34.9), (27.06, 34.9), ("r_vr1", "1")], (0.5,), "F"),
    # TP3 (VBUS_F test pad) at full width: y 39.25 keeps clear of C21.2 (at 39.02 the router necked it to 0.3 mm)
    ("VBUS_F", [(35.03, 38.16), (33.94, 39.25), (28.4, 39.25)], (0.5,), "F"),
    # ...and on to R11.1 (the VBUS read-back divider) on L4 then a short L1 hop, the router's own path laid as fixed 0.5 mm copper
    ("VBUS_F", [(28.4, 39.25), (24.2, 35.05), (23.62, 35.05)], (0.5,), "B"),
    ("VBUS_F", [(23.62, 35.05), ("r_vbus1", "1")], (0.5,), "F"),
    # +3V3A at U5.9 (VDDA): one straight link to C16, C16 to C17, and TP6's trunk between C16.2 and C17.2 (the router
    # laid three overlapping links and a loop). 0.21 mm: at 0.25 the link passes 0.2 mm under U5.10's gate A fan-out
    # via (CC1_ADC, at (28.175, 28.75)), which then gave way and left CC1 open in the trial route
    ("+3V3A", [(27.16, 28.25), (29.6, 28.25)], (0.21,), "F"),    # ends inside C16.1, off the 0.3 mm link's node
    ("+3V3A", [(29.89, 28.25), (29.89, 29.35), (29.89, 29.98), (29.42, 30.45)], (0.3,), "F"),
    ("+3V3A", [(33.39, 30.16), (32.58, 29.35), (29.89, 29.35)], (0.5,), "F"),
    # +3V3A: U6.5 (INA180 supply) and R34's side were two islands, and the L1 join ran under U7's body: an L3 run from
    # a via above U6.5 to a via above R34.1 joins them
    ("+3V3A", [("u_isense", "5"), (35.56, 9.85)], (0.3,), "F"),
    # (the L3 run passes below the +6V via right of R23: y 8.85, not 10.35)
    ("+3V3A", [(35.56, 9.85), (36.56, 8.85), (42.24, 8.85), (43.74, 10.35)], (0.3,), "In2"),
    ("+3V3A", [(43.74, 10.35), ("r_fb_bias", "1")], (0.3,), "F"),
    # U7.8 (the loop op-amp's supply) by its own via to R34's L3 via and on down L3 to a via beside its cap C28 (the
    # router dropped to L4 and back up beside R34, two vias close enough to neck the L4 GND pour to 0.11 mm, and once
    # left C28 open). F stays free for R34.2's FB link, and U7.5 to U7.7 keep their way out to the right: an L1 run
    # from U7.8 down x 48.6 to C28 boxed them in and left CC_O open in the trial route.
    ("+3V3A", [(47.16, 8.55), (47.16, 7.61)], (0.3,), "F"),
    ("+3V3A", [(43.74, 10.35), (45.54, 8.55), (47.16, 8.55), (48.6, 7.11), (48.6, 3.16)], (0.3,), "In2"),
    ("+3V3A", [(48.6, 3.16), ("c_loop", "1")], (0.3,), "F"),
    # ...and the two +3V3A groups (U5's VDDA side and the analogue parts by U6/U7) by one L3 run up from R34's via to
    # a via by R30.1 (the router's L4 join ran beside the heat copper and could not get past the +6V trunk)
    ("+3V3A", [(43.74, 10.35), (43.74, 21.42)], (0.3,), "In2"),
    ("+3V3A", [(43.74, 21.42), (42.71, 22.45)], (0.3,), "F"),
]
PRE_VIAS = [("+3V3", (40.3, 33.0), (0.45, 0.3)), ("VBUS_F", (11.8, 18.66), (0.45, 0.3)),
            ("+3V3", (46.6, 33.5), (0.45, 0.3)), ("+3V3A", (35.56, 9.85), (0.45, 0.3)),
            ("+3V3A", (43.74, 10.35), (0.45, 0.3)), ("+3V3", (34.3, 31.3), (0.45, 0.3)),
            ("+3V3", (19.0, 32.2), (0.45, 0.3)), ("+3V3", (17.75, 24.25), (0.45, 0.3)), ("+3V3", (24.75, 21.4), (0.45, 0.3)),
            ("VBUS_F", (28.4, 39.25), (0.6, 0.3)), ("VBUS_F", (23.62, 35.05), (0.6, 0.3)),
            ("+3V3A", (47.16, 8.55), (0.45, 0.3)), ("+6V", (18.9, 22.21), (0.6, 0.3)),
            ("+6V", (26.35, 10.55), (0.6, 0.3)), ("+6V", (40.6, 10.55), (0.6, 0.3)),
            ("+6V", (41.9, 29.63), (0.6, 0.3)), ("+6V", (34.8, 34.9), (0.6, 0.3)), ("+6V", (28.46, 34.9), (0.6, 0.3)),
            ("+3V3A", (43.74, 21.42), (0.45, 0.3)), ("+3V3A", (48.6, 3.16), (0.45, 0.3))]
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
