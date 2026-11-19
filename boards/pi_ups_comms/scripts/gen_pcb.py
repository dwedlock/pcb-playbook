"""Build mother_hat.kicad_pcb from the schematic netlist: outline, 6-layer stackup, placement, zones, keep-outs.

Run after gen_sch.py + `kicad-cli sch export netlist --format kicadsexpr -o mother_hat.net`.
Coordinates: everything in PLACE / geometry below is in the HAT frame (x right, y UP, origin = lower-left of the board,
which is also the lower-left of the Pi 5); K() converts to KiCad page coordinates (y down).
"""
import json
import math
import os

import pcbnew
import sexp
from design import ROLE, PARTS, DNP
import split_planes
import battery_path
import power_copper
import test_pads
from silk import place_refs
import paths

PRJ = paths.PRJ
KFP = paths.KFP
BX0, BY0 = 10.0, 10.0          # KiCad page position of the HAT frame origin (lower-left)
W, H = 65.0, 84.0                # board size: 65 wide (HAT+), 56.5 over the Pi + RF overhang
MM = pcbnew.FromMM


def K(x, y):
    return BX0 + x, BY0 + H - y


# ---- geometry (HAT frame)
HOLES = [(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)]
NOTCH_CAM = (45.0, 0.0, 59.0, 18.0)                       # camera / display FFC connectors stay reachable
ME_CX, ME_W, ME_L = 45.0, 15.0, 25.0                      # ME25LS03 module: centre x, width, length (top edge = board edge)
NOTCH_ME = (ME_CX - 8.5, H - 6.4, ME_CX + 8.5, H)         # no board under the PCB antenna
ME_ANT_KEEP = [(ME_CX - 11.5, H - 7.0, ME_CX - 7.5, H), (ME_CX + 7.5, H - 7.0, ME_CX + 11.5, H)]  # 4 mm side clearance
HEAT = (28.2, 16.8, 39.2, 28.8)                           # bottom heat pad over the Pi 5 SoC
HDR_CX, HDR_CY = 32.5, 52.5
# BL5340PA antenna keep-out, from Ezurio's footprint DXF (datasheet 8.2, Figure 15): 5.0 x 8.5 mm at the module's antenna end,
# relative to the module centre, x toward the antenna end (pads 76-83), y toward the pad 39-83 row. It is for the 453-00068
# (integrated PCB antenna) and the 453-00076's second, PCB-trace antenna port; no copper on any layer, the PCB itself stays
# (Ezurio tuned the antenna with ~1 mm of bare FR-4 under it: datasheet 7.3.1). Added 2026-10-02 at the owner's request.
BL_ANT_LOCAL = (5.8, -3.5, 10.8, 5.0)

# ref role -> (x, y, rot, side); everything not listed is auto-placed near its anchor pad
PLACE = {
    "j_pi": (HDR_CX, HDR_CY, 0, "F"),
    "h1": (3.5, 3.5, 0, "F"), "h2": (61.5, 3.5, 0, "F"), "h3": (3.5, 52.5, 0, "F"), "h4": (61.5, 52.5, 0, "F"),
    "h5": (61.5, 80.5, 0, "F"),           # RF-overhang support (the owner 2026-09-29: rough sea); the only free spot in the overhang
    # RF overhang
    "u_bl": (12.5, 60.6, 180, "F"),       # turned 180 deg: MHF4 receptacle toward the left board edge
    "u_gnss": (10.5, 74.8, 0, "F"),
    "u_me": (ME_CX, H - ME_L / 2, 0, "F"),
    "j_lora": (W - 2.54, 68.0, 0, "F"),   # footprint origin is 2.54 mm behind the flange: pads end at the board edge
    # LoRa pi network, fixed so finish.py's F.Cu RF line (RF_PATH) lands on them: R33 pad 2 starts the line, C68 pad 1 sits on it
    "r_lora_s": (54.234, 75.733, 90, "F"), "c_lora_a": (55.814, 75.715, 90, "F"), "c_lora_b": (59.68, 74.5, 0, "F"),   # above J7's courtyard
    "u_as": (25.0, 73.0, 0, "F"), "l_ant": (26.0, 79.5, 0, "F"),
    # power: input at the bottom-left, charger mid-left, buck top-left near the 5 V header pins
    "j_vin": (4.5, 11.5, 90, "F", "L"), "j_bat": (4.5, 29.0, 90, "F", "L"), "j_ntc": (5.0, 42.0, 270, "F", "L"),   # 270: plug mouth at the left edge
    "j_vin_tb": (5.0, 20.0, 270, "F", "L"),   # optional MKDS 1,5/2-5,08 over J1: wire entry toward the left edge (courtyard 0.3 mm in), pads clear of J1's peg
    # ---- power tree, rev B: input chain along the bottom and up over the heat pad (F.Cu-only nets) to the eFuse, which moved into
    # the free area right of the heat pad (rev A had it at x 40.45). Charger chain eFuse -> Q3 (ACFET/RBFET) -> R44 (RAC) -> SYS:
    # U3 BQ24133 rot 180 (AC pins face R44, SRP/SRN face R45, SW faces L1), L1 over the heat pad, R45 (RSR) beside the pack shunt
    # R14, Q4 (BATFET) between R14 and U3. Buck U5 + L2 above, + ORing stacked toward the 5 V header pins as on rev A
    "f1": (17.9, 12.5, 0, "F"), "q_rev": (25.3, 12.5, 0, "F"), "u_rev": (23.0, 7.4, 0, "F"), "d_tvs": (33.5, 12.3, 0, "F"),
    "c_rev_vcap": (19.3, 6.45, 180, "F"), "c_in1": (18.2, 8.8, 180, "F"),
    "u_efuse": (53.0, 25.64, 90, "F"), "c_in2": (50.95, 19.8, 0, "F"), "c_ef_out1": (48.2, 31.4, 90, "F"),
    "d_tvs2": (53.2, 32.9, 0, "F"),       # VIN_EF pad right over the eFuse OUT pins (rev A's ID EEPROM spot)
    # eFuse UVLO/OVP divider pinned: power_copper's EF_UVLO pre-route reads R1/R3 pad positions while the auto-placer still runs.
    # Same offsets from U2 as on rev A
    "r_uv1": (57.975, 22.778, 0, "F"), "r_uv2": (58.204, 24.317, 0, "F"), "r_uv3": (57.517, 20.806, 90, "F"),
    # ACFET/RBFET: VIN_EF pins (top right) beside the eFuse OUT pins, VIN_AC pins (top left) under R44's VIN_AC pad. Its gate
    # network stands in a column on its left (the VIN_D run passes under it)
    "q_ac": (46.6, 25.0, 90, "F"),
    "r_acgs": (42.6, 22.4, 0, "F"), "c_acgs": (42.6, 23.5, 0, "F"), "r_acdrv": (42.6, 24.6, 0, "F"), "r_cmsrc": (42.6, 25.7, 0, "F"),
    "c_acgd": (42.6, 27.6, 0, "F"),
    # RAC: SYS pad (pin 1) west toward U3's PVCC pins, sense pads north; PVCC caps under its SYS end, C8's SYS pad right under
    # PVCC (TI layout rule 1), the HF one in the gap
    "r_ac": (43.0, 31.0, 0, "F"),
    "c_pvcc1": (38.6, 27.2, 0, "F"), "c_pvcc2": (38.6, 24.8, 0, "F"), "c_pvcc_hf": (38.05, 29.35, 90, "F"),
    # ACP/ACN pair from R44's sense pads to pins 5/6 on one layer (TI rule 3), its filter caps on the pair next to the IC: C13
    # across it, C14 to GND from ACP. The gap between U3 and R44 stays clear for the pair and the AVCC/CMSRC/ACDRV vias
    "c_acpn": (40.0, 34.11, 270, "F"), "c_acp": (42.6, 35.4, 90, "F"),
    # charger: SW pins (bottom) over L1 pad 1, AC/PVCC pins (right) toward R44, SRP/SRN/BATDRV/BTST/REGN (left) toward R45 and Q4.
    # Left column: C15 (BTST) and C17 (REGN) at their pins, then a via column for BATDRV/OVPSET/ACSET between C17 and the pins,
    # then the SRP/SRN pair west to R45 with C16 across it and C22 from SRN to GND at the IC (TI rule 3)
    "u_chg": (35.0, 31.9, 180, "F"), "l_chg": (31.7, 24.6, 180, "F"),
    "c_bst": (31.45, 29.15, 270, "F"), "c_regn": (31.45, 31.1, 90, "F"),
    "c_srpn": (31.0, 33.6, 90, "F"), "c_srn": (29.9, 33.9, 270, "F"),
    # above the charger: VREF cap at pin 12, ISET divider at pin 13 (both pads on one row), then TTC and TS at pins 10/11; the
    # ACSET and OVPSET dividers in the row above (their nodes reach pins 17/18 through the left via column)
    "c_vref": (36.0, 36.35, 90, "F"), "r_iset1": (34.9, 36.4, 270, "F"), "r_iset2": (33.8, 36.4, 90, "F"),
    "c_ttc": (37.6, 36.4, 90, "F"), "r_ts1": (38.75, 36.4, 270, "F"), "r_ts2": (39.85, 36.4, 90, "F"),
    "r_ntc_fix": (40.95, 36.4, 90, "F"),
    "r_acset1": (32.95, 38.6, 90, "F"), "r_acset2": (34.05, 38.6, 270, "F"),
    "r_ovp1": (38.45, 38.6, 270, "F"), "r_ovp2": (39.55, 38.6, 90, "F"),
    # AVCC filter right of the dividers, VIN_EF end toward the eFuse side; STAT LED and its resistor above R44's VIN_AC end
    "c_avcc": (42.05, 38.4, 0, "F"), "r_avcc": (42.05, 39.95, 180, "F"),
    "r_stat": (48.4, 35.0, 90, "F"), "d_stat": (46.0, 35.0, 0, "F"),
    # 3.3 V buck output caps back near their rev A spots, right of L3 (D11 moved to the eFuse)
    "c_3out1": (45.6, 40.94, 90, "F"), "c_3out2": (47.75, 40.94, 90, "F"), "c_3out3": (46.6, 37.6, 0, "F"),
    # RSR: BAT pad (pin 1) west beside R14 pad 4, CHG_L pad over L1 pad 2, sense pads north toward U3
    "r_sr": (26.3, 30.75, 0, "F"),
    # BATFET under the two BAT pads (drains up), gate resistor beside it
    "q_bat": (22.9, 24.8, 90, "F"), "r_batdrv": (26.45, 22.5, 90, "F"),
    "c_bat1": (18.9, 25.3, 270, "F"), "c_bat2": (16.5, 25.3, 270, "F"),
    "c_sys1": (21.0, 19.6, 0, "F"), "c_sys2": (21.0, 17.2, 0, "F"),
    # FB33 divider in the pocket under U7 (L2 moved right over it), FB pads facing each other below pin 5: the high-impedance
    # node stays ~3 mm (L5 review RP-4)
    "r_3t": (33.3, 40.55, 180, "F"), "r_3b": (31.3, 40.55, 180, "F"),
    "c_me1": (38.05, 56.75, 0, "F"), "c_me2": (35.158, 58.778, 0, "F"),   # held at their run-20 spots
    "r_me_rst": (35.138, 63.891, 0, "F"),
    "r_shunt": (18.1, 30.95, 0, "F"), "u_ina": (12.0, 35.2, 0, "F"),
    # buck, as TI's layout example (SNVSAH5A fig 77): SW pins (top right) under L2 pad 1 with C29 between CB and SW; VCC cap,
    # RT and the FB divider beside their pins at the top left (L2 sits right so they fit); VIN/PGND (bottom) over C34 with C35
    # below it; bulk input caps on the right (on the SYS island); EN pull-up and the PG test pad at the bottom left; output caps
    # between L2 and the ORing FET Q2, along the +5V_BUCK run
    "u_buck": (23.9, 37.73, 270, "F"), "l_buck": (27.2, 45.74, 90, "F"), "c_boot": (24.4, 40.8, 0, "F"),
    "c_vcc5": (22.85, 41.7, 90, "F"),   # 0.3 mm above its gate A spot (gate B): room for the BIAS via above pin 8
    "r_rt": (21.1, 40.95, 180, "F"),
    "r_fbb": (19.1, 39.35, 180, "F"), "r_fbt": (19.1, 40.45, 0, "F"), "c_ff": (19.1, 41.55, 0, "F"),
    "r_en5": (20.3, 34.4, 0, "F"), "tp_pg5": (18.3, 36.6, 0, "F"),
    "c_bhf1": (24.4, 34.67, 0, "F"), "c_bhf2": (24.4, 33.65, 0, "F"),
    "c_bin1": (28.65, 37.2, 90, "F"), "c_bin2": (31.05, 37.2, 90, "F"),
    "c_bout1": (19.0, 48.4, 90, "F"), "c_bout2": (21.1, 48.4, 90, "F"), "c_bout3": (19.0, 44.85, 270, "F"),
    "c_bout4": (21.1, 44.85, 270, "F"),
    "q_or": (14.25, 47.2, 180, "F"), "u_orr": (12.75, 42.3, 0, "F"), "c_or_vcap": (12.9, 39.75, 0, "F"),
    "c_5v2": (15.9, 42.6, 270, "F"),
    "c_5v1": (8.2, 47.75, 180, "F"),       # below the +5V strip to header pins 2/4 (power_copper.five_volt)
    "u_3v3": (32.8, 42.5, 180, "F"), "l_3v3": (37.4, 42.5, 0, "F"), "c_3in": (32.7, 44.6, 180, "F"), "c_ina": (12.3, 37.8, 0, "F"),
    # AS3935 decoupling right at its pins (the auto-placer reached them last and found the area full)
    "c_as_acg": (22.6, 76.55, 180, "F"), "c_as_reg": (23.2, 68.7, 270, "F"),
    # LED-row decoupling kept at its previous spots (the power re-placement must not push it into the RF overhang)
    "c_led0": (41.085, 44.127, 90, "F"), "c_led1": (42.853, 44.302, 90, "F"), "c_led2": (44.525, 44.600, 90, "F"), "c_led3": (51.278, 45.081, 0, "F"),
    "c_led4": (48.572, 45.081, 0, "F"), "c_led5": (56.367, 40.691, 0, "F"), "c_led6": (54.170, 45.055, 0, "F"), "c_led7": (63.2, 45.0, 0, "F"),   # beside D10 VDD (was 10 mm away; L5 review F7)
    "c_led_buf": (60.107, 38.254, 0, "F"), "c_led_bulk1": (60.325, 35.435, 90, "F"), "c_led_bulk2": (60.063, 31.938, 0, "F"), "r_led": (62.410, 37.672, 90, "F"),
    "u_eep": (52.1, 39.2, 90, "F"), "u_led": (60.5, 41.0, 0, "F"),
    # I2S series resistors held at their run-26 spots: the bench I2S test pads (test_pads.py) hang off their BL-side pads
    "r_i2s_bclk": (28.645, 56.342, 0, "F"), "r_i2s_lrck": (51.55, 56.23, 0, "F"), "r_i2s_din": (54.351, 56.256, 0, "F"),
    "r_i2s_dout": (56.891, 56.256, 0, "F"),
    "r_id_sd": (41.39, 56.23, 0, "F"), "r_id_sc": (44.218, 56.598, 0, "F"),   # rev A's spots (auto-placed there)
    # held at their run-26 spots when the test pads went in: the auto-placer's margins round the new stubs and vias pushed
    # them (and the parts after them) elsewhere, although the copper trial showed they fit where they were
    "c_bl1": (27.05, 60.2, 90, "F"), "c_bl2": (25.992, 63.515, 0, "F"), "c_blh1": (24.3, 57.169, 90, "F"),
    "c_blh2": (26.245, 57.069, 0, "F"), "c_blh3": (25.086, 65.638, 0, "F"), "c_as_bat": (28.07, 68.099, 90, "F"),
    "fb_bl": (24.55, 60.2, 90, "F"), "j_bl_swd": (31.026, 61.199, 90, "F"), "j_me_swd": (34.448, 70.593, 90, "F"),
    "r_bl_pu": (21.25, 67.326, 90, "F"), "r_pps_pu": (29.437, 70.811, 0, "F"), "tp_3v3": (9.727, 5.868, 0, "F"),
    "fb_me": (35.605, 61.27, 90, "F"), "r_bl_rst": (31.545, 56.44, 0, "F"),
    # rev B gate B: held at their gate A spots (auto-placed there); the power copper is drawn round them, and its placer
    # boxes would otherwise push them away
    "c_sys_hf": (18.54963, 21.805221, 0, "F"), "tp_sys": (25.093427, 19.496573, 0, "F"),
    "tp_gnd2": (16.045652, 20.896073, 0, "F"),
}
PLACE.update(test_pads.hat_place())    # bench test pads (2026-09-30), spots DRC-checked on a copy of run 26


def bl_ant_keep():
    """BL5340PA antenna keep-out as a HAT rectangle (x0, y0, x1, y1). Ezurio puts the antenna end on the board edge, so a
    keep-out that stops within 3 mm of an edge is carried to it (here the module end is 1.7 mm from the left edge)."""
    x, y, rot, _ = PLACE["u_bl"]
    lx0, ly0, lx1, ly1 = BL_ANT_LOCAL
    if rot % 360 == 180:
        x0, y0, x1, y1 = x - lx1, y - ly1, x - lx0, y - ly0
    elif rot % 360 == 0:
        x0, y0, x1, y1 = x + lx0, y + ly0, x + lx1, y + ly1
    else:
        raise ValueError("bl_ant_keep: only 0 or 180 degrees")
    if x0 < 3.0:
        x0 = 0.0
    if x1 > W - 3.0:
        x1 = W
    return (x0, y0, x1, y1)


BL_ANT_KEEP = bl_ant_keep()
BL_ANT_NAME = "BL5340PA antenna keep-out"
# footprint pairs allowed to overlap (alternative parts: fit one or the other)
ALT_OVERLAP = {frozenset(('j_vin', 'j_vin_tb'))}
LED_ROW = dict(x0=38.0, y=47.4, dx=3.6)

# explicit anchors for parts whose neighbour is not obvious from the netlist: role -> (anchor role, pad)
ANCHOR = {"tp_gnd1": ("u_chg", "22"), "tp_gnd2": ("u_buck", "19")}
# decoupling / configuration parts sit at the pin they serve (otherwise the autoplacer picks an arbitrary pad of the net)
for _r, _p in (("r_acdrv", "2"), ("r_cmsrc", "1"), ("r_acgs", "2"), ("c_acgs", "2"), ("c_acgd", "4")):
    ANCHOR[_r] = ("q_ac", _p)
for _r, _p in (("c_sys1", "1"), ("c_sys2", "1"), ("c_sys_hf", "1"), ("tp_sys", "2")):
    ANCHOR[_r] = ("q_bat", _p)
ANCHOR["tp_bat"] = ("r_shunt", "4")
ANCHOR["r_pwr_irq"] = ("u_ina", "3")
ANCHOR["r_pps_pu"] = ("u_gnss", "7")
for _r in ("c_bout1", "c_bout2", "c_bout3", "c_bout4"):
    ANCHOR[_r] = ("l_buck", "2")
for _r, _a, _p in (("c_ina", "u_ina", "6"), ("c_gn1", "u_gnss", "17"), ("c_gn2", "u_gnss", "2"), ("c_gn3", "u_gnss", "3"), ("c_gn4", "u_gnss", "17"),
                   ("c_as_bat", "u_as", "5"), ("c_as_reg", "u_as", "6"), ("c_as_acg", "u_as", "1"), ("fb_me", "u_me", "17"), ("c_me1", "u_me", "17"),
                   ("c_me2", "u_me", "17"), ("fb_bl", "u_bl", "31"), ("c_bl1", "u_bl", "31"), ("c_bl2", "u_bl", "35"), ("c_blh1", "u_bl", "31"),
                   ("c_blh2", "u_bl", "35"), ("c_blh3", "u_bl", "31"), ("c_3in", "u_3v3", "3"), ("c_3out1", "l_3v3", "2"), ("c_3out2", "l_3v3", "2"),
                   ("c_3out3", "l_3v3", "2"), ("c_eep", "u_eep", "8"), ("c_led_buf", "u_led", "5"),
                   ("c_rev_vcap", "u_rev", "4"), ("c_or_vcap", "u_orr", "4"), ("r_bl_pu", "u_bl", "54"), ("r_me_pu", "u_me", "2")):
    ANCHOR[_r] = (_a, _p)
for _n in range(8):
    ANCHOR[f"c_led{_n}"] = (f"led{_n}", "6")      # pad 6 = VDD

LAYER_NAMES = {
    pcbnew.F_Cu: "L1_Top_Signal", pcbnew.In1_Cu: "L2_GND_Plane", pcbnew.In2_Cu: "L3_Signal_Power",
    pcbnew.In3_Cu: "L4_Signal_Power", pcbnew.In4_Cu: "L5_Power_Split", pcbnew.B_Cu: "L6_Bottom_GND_HeatPad",
    pcbnew.F_Paste: "Top_Paste", pcbnew.B_Paste: "Bottom_Paste",
    pcbnew.F_SilkS: "Top_Overlay", pcbnew.B_SilkS: "Bottom_Overlay",
    pcbnew.F_Mask: "Top_Solder_Mask", pcbnew.B_Mask: "Bottom_Solder_Mask",
    pcbnew.Edge_Cuts: "Board_Outline",
    pcbnew.F_CrtYd: "Top_Courtyard", pcbnew.B_CrtYd: "Bottom_Courtyard",
    pcbnew.F_Fab: "Top_Assembly", pcbnew.B_Fab: "Bottom_Assembly",
    pcbnew.Dwgs_User: "Fab_Notes", pcbnew.Cmts_User: "Comments", pcbnew.Margin: "Margin_Unused",
}


def name_layers(b):
    ls = pcbnew.LSET()
    for layer in LAYER_NAMES:
        ls.AddLayer(layer)
    b.SetEnabledLayers(ls)
    for layer, name in LAYER_NAMES.items():
        b.SetLayerName(layer, name)
    b.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)      # L2 solid GND, L5 split power: no signal routing
    b.SetLayerType(pcbnew.In4_Cu, pcbnew.LT_POWER)


def text(b, s, x, y, layer=pcbnew.F_SilkS, size=1.0, rot=0, justify_left=False):
    t = pcbnew.PCB_TEXT(b)
    if justify_left:
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    kx, ky = K(x, y)
    t.SetText(s); t.SetPosition(pcbnew.VECTOR2I(MM(kx), MM(ky)))
    t.SetLayer(layer); t.SetTextSize(pcbnew.VECTOR2I(MM(size), MM(size)))
    t.SetTextThickness(MM(0.15)); t.SetTextAngle(pcbnew.EDA_ANGLE(rot, pcbnew.DEGREES_T))
    if layer in (pcbnew.B_SilkS, pcbnew.B_Fab):
        t.SetMirrored(True)
    b.Add(t)


def layer_table(b):
    rows = [("Layer", "Name in this design", "Gerber", "Use"),
            ("1", "L1_Top_Signal", ".gtl", "Top copper: parts, signals, GND pour"),
            ("2", "L2_GND_Plane", ".g1", "Inner copper: solid GND plane"),
            ("3", "L3_Signal_Power", ".g2", "Inner copper: signals + power routes"),
            ("4", "L4_Signal_Power", ".g3", "Inner copper: signals + power routes"),
            ("5", "L5_Power_Split", ".g4", "Inner copper: split power plane (12V, VIN, SYS, BAT, 5V, 3V3), GND elsewhere"),
            ("6", "L6_Bottom_GND_HeatPad", ".gbl", "Bottom copper: GND pour + exposed heat pad over the Pi SoC"),
            ("-", "Top/Bottom_Overlay", ".gto/.gbo", "Silkscreen"),
            ("-", "Top/Bottom_Solder_Mask", ".gts/.gbs", "Solder mask (bottom opening = heat pad)"),
            ("-", "Board_Outline", ".gm1", "Outline incl. camera notch and LoRa antenna notch"),
            ("-", "Fab_Notes", "-", "This table")]
    x0, y = 70.0, 80.0
    text(b, "mother_hat rev B - 6 layer 1.6 mm, 1 oz outer / 0.5 oz inner (JLC06161H-3313)", x0, y, layer=pcbnew.Dwgs_User,
         size=1.2, justify_left=True)
    for i, row in enumerate(rows):
        for col, dx in zip(row, (0, 8, 40, 58)):
            text(b, col, x0 + dx, y - 3 - i * 2.2, layer=pcbnew.Dwgs_User, size=1.0, justify_left=True)


def load_netlist():
    n = sexp.parse(open(os.path.join(PRJ, "mother_hat.net"), encoding="utf-8").read())
    comps = {}
    for c in sexp.find(sexp.first(n, "components"), "comp"):
        comps[sexp.first(c, "ref")[1]] = dict(value=sexp.first(c, "value")[1], footprint=sexp.first(c, "footprint")[1],
                                             uuid=sexp.first(c, "tstamps")[1], desc=(sexp.first(c, "description") or [0, ""])[1])
    padnet = {}
    for net in sexp.find(sexp.first(n, "nets"), "net"):
        name = sexp.first(net, "name")[1]
        for node in sexp.find(net, "node"):
            padnet[(sexp.first(node, "ref")[1], sexp.first(node, "pin")[1])] = name
    return comps, padnet


def lib_path(lib):
    return os.path.join(PRJ, "mother_hat.pretty") if lib == "mother_hat" else os.path.join(KFP, lib + ".pretty")


def outline_points():
    """Board outline as a list of ('L', (x, y)) corners and ('A', centre, start, sweep) fillets, HAT frame, CCW."""
    r = 3.0
    nc, nm = NOTCH_CAM, NOTCH_ME
    return [("L", (r, 0)), ("L", (nc[0], 0)), ("L", (nc[0], nc[3])), ("L", (nc[2], nc[3])), ("L", (nc[2], 0)),
            ("L", (W - r, 0)), ("A", (W - r, r), (W - r, 0), 90), ("L", (W, H - r)), ("A", (W - r, H - r), (W, H - r), 90),
            ("L", (nm[2], H)), ("L", (nm[2], nm[1])), ("L", (nm[0], nm[1])), ("L", (nm[0], H)),
            ("L", (r, H)), ("A", (r, H - r), (r, H), 90), ("L", (0, r)), ("A", (r, r), (0, r), 90)]


def outline(b):
    def seg(a, c):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
        ax, ay, cx, cy = *K(*a), *K(*c)
        s.SetStart(pcbnew.VECTOR2I(MM(ax), MM(ay))); s.SetEnd(pcbnew.VECTOR2I(MM(cx), MM(cy)))
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(MM(0.1)); b.Add(s)

    def arc(centre, start, deg):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_ARC)
        (cx, cy), (sx, sy) = K(*centre), K(*start)
        s.SetCenter(pcbnew.VECTOR2I(MM(cx), MM(cy))); s.SetStart(pcbnew.VECTOR2I(MM(sx), MM(sy)))
        s.SetArcAngleAndEnd(pcbnew.EDA_ANGLE(-deg, pcbnew.DEGREES_T))   # arc(centre, end, -sweep): CW on screen from the end point
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(MM(0.1)); b.Add(s)
    pts = outline_points()
    cur = (pts[0][1])
    first = cur
    for p in pts[1:]:
        if p[0] == "L":
            seg(cur, p[1]); cur = p[1]
        else:
            centre, start, sweep = p[1], p[2], p[3]
            if math.hypot(cur[0] - start[0], cur[1] - start[1]) > 1e-6:
                seg(cur, start)
            ang = math.radians(sweep)
            v = (start[0] - centre[0], start[1] - centre[1])
            end = (centre[0] + v[0] * math.cos(ang) - v[1] * math.sin(ang), centre[1] + v[0] * math.sin(ang) + v[1] * math.cos(ang))
            arc(centre, end, -sweep); cur = end
    if math.hypot(cur[0] - first[0], cur[1] - first[1]) > 1e-6:
        seg(cur, first)


def rect_poly(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def add_zone(b, layer, netname, poly, prio=0, rule_area=False, name="", keepout=None, clearance=0.2, connect_full=False):
    z = pcbnew.ZONE(b)
    z.SetLayer(layer)
    if rule_area:
        z.SetIsRuleArea(True)
        z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowZoneFills(True)
        z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
        if keepout:
            z.SetDoNotAllowTracks(keepout.get("tracks", True)); z.SetDoNotAllowVias(keepout.get("vias", True))
            z.SetDoNotAllowZoneFills(keepout.get("fill", True))
        z.SetZoneName(name)
    else:
        z.SetNet(b.FindNet(netname))
        z.SetAssignedPriority(prio)
        z.SetLocalClearance(MM(clearance)); z.SetMinThickness(MM(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if connect_full else pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(MM(0.25)); z.SetThermalReliefSpokeWidth(MM(0.3))
    o = z.Outline(); o.NewOutline()
    for x, y in poly:
        kx, ky = K(x, y)
        o.Append(MM(kx), MM(ky))
    b.Add(z)
    return z


def add_bl_antenna_keepout(b):
    """BL5340PA antenna keep-out on all six copper layers (no tracks, vias or pours; the module's own pads stay). Idempotent.
    A board routed before the keep-out existed can hold GND stitching vias there: those (GND, no track attached) are removed;
    any other copper inside is reported, never moved. Returns (rule areas added, vias removed, problems)."""
    added = 0
    if not any(z.GetIsRuleArea() and z.GetZoneName() == BL_ANT_NAME for z in b.Zones()):
        for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.B_Cu):
            add_zone(b, layer, None, rect_poly(*BL_ANT_KEEP), rule_area=True, name=BL_ANT_NAME)
            added += 1
    x0, y0, x1, y1 = BL_ANT_KEEP
    (kx0, ky0), (kx1, ky1) = K(x0, y1), K(x1, y0)
    box = pcbnew.BOX2I(pcbnew.VECTOR2I(MM(kx0), MM(ky0)), pcbnew.VECTOR2L(MM(kx1 - kx0), MM(ky1 - ky0)))
    ends = set()
    for t in b.GetTracks():
        if t.GetClass() != "PCB_VIA":
            ends.update(((t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y)))
    removed, problems = 0, []
    for t in list(b.GetTracks()):
        if not box.Intersects(t.GetBoundingBox()):
            continue
        p = t.GetPosition() if t.GetClass() == "PCB_VIA" else None
        if p is not None and t.GetNetname() == "GND" and (p.x, p.y) not in ends:
            b.Delete(t)
            removed += 1
        else:
            problems.append(f"{t.GetClass()} {t.GetNetname()} at ({pcbnew.ToMM(t.GetBoundingBox().GetCenter().x):.2f}, "
                            f"{pcbnew.ToMM(t.GetBoundingBox().GetCenter().y):.2f})")
    return added, removed, problems


def board_poly(inset=0.0, arc_steps=8):
    """Zone outline that follows the board: notches included and the four corner arcs approximated by arc_steps segments."""
    pts = []
    for kind, *rest in outline_points():
        if kind == "L":
            pts.append(rest[0])
        else:
            centre, start, sweep = rest
            v = (start[0] - centre[0], start[1] - centre[1])
            for k in range(arc_steps + 1):
                ang = math.radians(sweep * k / arc_steps)
                pts.append((centre[0] + v[0] * math.cos(ang) - v[1] * math.sin(ang), centre[1] + v[0] * math.sin(ang) + v[1] * math.cos(ang)))
    out = []
    for p in pts:                      # drop consecutive duplicates
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > 1e-6:
            out.append(p)
    return out


class Boxes:
    """Occupied rectangles (HAT frame) for the auto-placer."""

    def __init__(self):
        self.items = []

    def add(self, x0, y0, x1, y1, tag=""):
        self.items.append((x0, y0, x1, y1, tag))

    def hit(self, x0, y0, x1, y1):
        return any(x0 < b[2] and b[0] < x1 and y0 < b[3] and b[1] < y1 for b in self.items)


def keepout_boxes():
    bx = Boxes()
    bx.add(*NOTCH_CAM, "cam")
    bx.add(-1, -1, 0.9, H + 1, "edge-l"); bx.add(W - 0.9, -1, W + 1, H + 1, "edge-r")
    bx.add(-1, -1, W + 1, 0.9, "edge-b"); bx.add(-1, H - 0.9, W + 1, H + 1, "edge-t")
    for hx, hy in HOLES:
        bx.add(hx - 3.4, hy - 3.4, hx + 3.4, hy + 3.4, "hole")
    bx.add(NOTCH_ME[0] - 0.5, NOTCH_ME[1] - 0.5, NOTCH_ME[2] + 0.5, NOTCH_ME[3] + 0.5, "menotch")
    for k in ME_ANT_KEEP:
        bx.add(*k, "meant")
    bx.add(*BL_ANT_KEEP, "blant")
    bx.add(HDR_CX - 25.9, HDR_CY - 3.0, HDR_CX + 25.9, HDR_CY + 3.0, "hdr")
    bx.add(HEAT[0] - 0.8, HEAT[1] - 0.8, HEAT[2] + 0.8, HEAT[3] + 0.8, "heat")   # no parts/vias of other nets in the bare-copper opening
    return bx


def fp_size(fp):
    cy = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
    if cy.GetWidth() == 0:
        cy = fp.GetBoundingBox(False, False)
    return pcbnew.ToMM(cy.GetWidth()), pcbnew.ToMM(cy.GetHeight()), \
        pcbnew.ToMM(cy.GetCenter().x - fp.GetPosition().x), pcbnew.ToMM(cy.GetCenter().y - fp.GetPosition().y)


HIGH_CURRENT = ["+12V_RAW", "+12V_F", "VIN_D", "VIN_EF", "SYS", "BAT", "BATP_CONN", "+5V_BUCK", "+5V", "/SW1", "/SW5", "/VIN_AC", "/AC_S", "/CHG_L"]
RF_NETS = ["/LR_ANT_IN", "/LR_ANT_M"]
POWER_CLASS = ["+3V3_H", "+3V3_PI", "+3V3_BL", "+3V3_LR", "REGN", "VCC5", "GND"]


def write_rules(hc_width=0.3):
    """Net classes for the router: Default 0.15, Power 0.4, HighCurrent (rails) - written into mother_hat.kicad_pro."""
    p = os.path.join(PRJ, "mother_hat.kicad_pro")
    j = json.load(open(p, encoding="utf-8"))
    ns = j["net_settings"]
    # JLCPCB 6-layer capability is 0.09 mm track/space; Freerouting necks tracks to 0.112 mm between fine-pitch pads
    j["board"]["design_settings"]["rules"]["min_track_width"] = 0.1
    for c in ns["classes"]:
        if c["name"] == "Default":
            c["clearance"] = 0.13
        if c["name"] == "HighCurrent":
            c.update(track_width=hc_width, clearance=0.13, via_diameter=0.6, via_drill=0.3)
        if c["name"] == "Power":
            c.update(track_width=0.25, clearance=0.13, via_diameter=0.6, via_drill=0.3)
    if not any(c["name"] == "RF50" for c in ns["classes"]):   # 50 ohm microstrip for the LoRa antenna line (L1 over L2, 0.0994 mm prepreg)
        rf = dict(next(c for c in ns["classes"] if c["name"] == "Default"))
        rf.update(name="RF50", track_width=0.16, clearance=0.15, priority=0)
        ns["classes"].append(rf)
    ns["netclass_patterns"] = ([{"netclass": "HighCurrent", "pattern": n} for n in HIGH_CURRENT]
                               + [{"netclass": "Power", "pattern": n} for n in POWER_CLASS]
                               + [{"netclass": "RF50", "pattern": n} for n in RF_NETS])
    open(p, "w", encoding="utf-8", newline="\n").write(json.dumps(j, indent=2))


def build():
    write_rules()
    comps, padnet = load_netlist()
    path = os.path.join(PRJ, "mother_hat.kicad_pcb")
    if os.path.exists(path):
        os.remove(path)
    b = pcbnew.NewBoard(path)
    b.SetCopperLayerCount(6)
    name_layers(b)
    tb = b.GetTitleBlock()
    tb.SetTitle("Raspberry Pi UPS and Communications"); tb.SetRevision("B"); tb.SetDate("2026-10-26"); tb.SetCompany("")
    for name in sorted(set(padnet.values())):
        b.Add(pcbnew.NETINFO_ITEM(b, name))

    inv = {v: k for k, v in ROLE.items()}
    fps = {}
    for ref, c in comps.items():
        lib, fpname = c["footprint"].split(":")
        fp = pcbnew.FootprintLoad(lib_path(lib), fpname)
        if fp is None:
            raise SystemExit(f"footprint not found: {c['footprint']}")
        fp.SetFPID(pcbnew.LIB_ID(lib, fpname))
        fp.SetReference(ref); fp.SetValue(c["value"])
        fp.GetField(pcbnew.FIELD_T_DESCRIPTION).SetText(c["desc"])
        fp.GetField(pcbnew.FIELD_T_DATASHEET).SetText("")
        fp.SetPath(pcbnew.KIID_PATH("/" + c["uuid"]))
        for p in fp.Pads():
            key = (ref, p.GetNumber())
            if key in padnet:
                p.SetNet(b.FindNet(padnet[key]))
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(MM(0.8), MM(0.8)))
        fp.Reference().SetTextThickness(MM(0.12))
        if ref.startswith("H") or inv[ref] in test_pads.roles():   # test pads carry a short function label instead
            fp.Reference().SetVisible(False)
        if inv[ref] in DNP:
            fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_DNP | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        if inv[ref] in ("u_chg", "u_buck", "u_efuse", "j_vin", "j_vin_tb", "j_bat", "j_pi"):
            fp.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)   # QFN GND pads solid for heat (TI); THT power pins
        if inv[ref] == "j_lora":
            fp.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)   # edge-mount SMA: solid GND connection, no spokes
        if inv[ref] == "j_pi":           # body on the BOTTOM, tails soldered from the top after reflow: keep it out of the CPL
            fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        if ref.startswith("TP") or ref.startswith("H") or "Tag-Connect" in c["footprint"]:
            fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_BOM)
        b.Add(fp)
        fps[inv[ref]] = fp

    # ---- fixed placement, then auto-placement of the rest
    bx = keepout_boxes()

    def put(role, x, y, rot, side="F", snap=None):
        fp = fps[role]
        if side == "B":
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        kx, ky = K(x, y)
        fp.SetPosition(pcbnew.VECTOR2I(MM(kx), MM(ky)))
        fp.SetOrientationDegrees(rot)
        if snap == "L":     # slide right until the courtyard clears the left board edge by 0.3 mm
            cyb = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
            dx = (BX0 + 0.3) - pcbnew.ToMM(cyb.GetLeft())
            fp.SetPosition(pcbnew.VECTOR2I(MM(kx + dx), MM(ky)))
        bb = fp.GetCourtyard(pcbnew.F_CrtYd).BBox() if fp.GetCourtyard(pcbnew.F_CrtYd).BBox().GetWidth() else fp.GetBoundingBox(False, False)
        return bb

    def note_box(fp, margin=0.25):
        cyb = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
        bb = cyb if cyb.GetWidth() else fp.GetBoundingBox(False, False)
        x0, x1 = pcbnew.ToMM(bb.GetLeft()) - BX0, pcbnew.ToMM(bb.GetRight()) - BX0
        y0, y1 = H - (pcbnew.ToMM(bb.GetBottom()) - BY0), H - (pcbnew.ToMM(bb.GetTop()) - BY0)
        bx.add(x0 - margin, y0 - margin, x1 + margin, y1 + margin, fp.GetReference())

    for role, (x, y, rot, side, *snap) in ((r, (*v, None)) if len(v) == 4 else (r, v) for r, v in PLACE.items()):
        put(role, x, y, rot, side, snap[0] if snap else None)
        if role not in ("j_pi", "h1", "h2", "h3", "h4") and side != "B":     # bottom test pads do not block top-side parts
            note_box(fps[role])
    # LED row (top edge of the Pi area, visible)
    for n in range(8):
        put(f"led{n}", LED_ROW["x0"] + n * LED_ROW["dx"], LED_ROW["y"], 0)
        note_box(fps[f"led{n}"])
    for box in battery_path.placer_boxes(b, lambda kx, ky: (kx - BX0, H - (ky - BY0))):   # keep the pre-routed battery path clear
        bx.add(*box, "batpath")
    for box in power_copper.placer_boxes(b, lambda kx, ky: (kx - BX0, H - (ky - BY0))):   # and the power trunks / via clusters
        bx.add(*box, "power")
    for box in test_pads.placer_boxes(lambda kx, ky: (kx - BX0, H - (ky - BY0))):         # and the test-pad stubs / vias
        bx.add(*box, "testpad")
    auto_place(b, fps, comps, padnet, inv, bx, put, note_box)

    outline(b)
    # ---- planes and pours
    poly = board_poly()
    add_zone(b, pcbnew.In1_Cu, "GND", poly)
    bg = add_zone(b, pcbnew.In4_Cu, "GND", poly)
    bg.SetZoneName("L5_GND_background")
    add_zone(b, pcbnew.F_Cu, "GND", poly)
    add_zone(b, pcbnew.B_Cu, "GND", poly)
    # ---- RF keep-outs: ME25LS03 antenna sides (no copper on any layer), notch already removes the board
    for i, k in enumerate(ME_ANT_KEEP):
        for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.B_Cu):
            add_zone(b, layer, None, rect_poly(*k), rule_area=True, name=f"ME25LS03 antenna keep-out {i}")
    add_bl_antenna_keepout(b)
    # ---- SMA launch: the 1.5 x 5.08 mm centre pad over L2 at 0.0994 mm would be a ~11 ohm stub (~2.4 pF at 915 MHz).
    # Void L2-L4 under it (+0.5 mm; L3/L4 carry no pours) so it references the L5 ground, roughly 60 ohm instead of 11.
    jx = W - 2.54
    for layer in (pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu):
        add_zone(b, layer, None, rect_poly(jx - 3.04, 68.0 - 1.25, W, 68.0 + 1.25), rule_area=True, name="SMA centre-pad void")
    # ---- H5 (overhang support): no tracks or vias within 3.0 mm of its centre on the outer layers, so M2.5 hardware up to 6 mm
    # across only touches the GND pad and pour (pours stay allowed). Round-3 review PC-7 asked the same around H1-H4.
    hx, hy = PLACE["h5"][0], PLACE["h5"][1]
    ring = [(hx + 3.0 * math.cos(math.radians(a)), hy + 3.0 * math.sin(math.radians(a))) for a in range(0, 360, 30)]
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        add_zone(b, layer, None, ring, rule_area=True, name="H5 hardware keep-out", keepout={"tracks": True, "vias": True, "fill": False})
    split_planes.build(b, inside_board, lambda kx, ky: (kx - BX0, H - (ky - BY0)), keepouts_hat=ME_ANT_KEEP + [BL_ANT_KEEP],
                       to_kicad=K, board_outline=lambda inset: board_poly(inset=inset))
    battery_path.add_zones(b)
    # ---- heat pad: bottom mask opening (paste/mask layers use a filled polygon on B.Mask)
    hp = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECT)
    (ax, ay), (cx, cy) = K(HEAT[0], HEAT[3]), K(HEAT[2], HEAT[1])
    hp.SetStart(pcbnew.VECTOR2I(MM(ax), MM(ay))); hp.SetEnd(pcbnew.VECTOR2I(MM(cx), MM(cy)))
    hp.SetLayer(pcbnew.B_Mask); hp.SetFilled(True); hp.SetWidth(0); b.Add(hp)
    text(b, "HEAT PAD: Pi 5 SoC gap filler", (HEAT[0] + HEAT[2]) / 2, HEAT[1] - 1.3, layer=pcbnew.B_SilkS, size=0.8)   # outside the bare opening
    text(b, "Pi UPS + Comms rev B", 25.0, 9.0, layer=pcbnew.B_SilkS, size=1.0)
    text(b, "I2C: INA 40 AS 01 GNSS 42", 25.0, 11.4, layer=pcbnew.B_SilkS, size=0.8)
    text(b, "12V in  5.1V out  2S pack", 25.0, 13.3, layer=pcbnew.B_SilkS, size=0.8)
    text(b, "12V IN", 9.255, 19.0, size=0.8, rot=90); text(b, "PACK", 3.3, 33.9, size=0.8)   # beside J1 / J2 (round-3 review FAB-6)
    text(b, "LORA 915", 61.8, 59.2, size=0.8)                   # below J7's pads, clear of the ME25LS03 test-pad labels
    text(b, "12V: FIT J1 OR J8", 8.5, 24.0, layer=pcbnew.B_SilkS, size=0.8)
    layer_table(b)
    test_pads.labels(b)                # before place_refs, so reference designators keep clear of the pad labels
    # the outline's notches are inside the board's bounding box, so they are keep-outs for the reference text
    place_refs(b, keep_out=[(BX0 + n[0] - 0.3, BY0 + H - n[3] - 0.3, BX0 + n[2] + 0.3, BY0 + H - n[1] + 0.3)
                            for n in (NOTCH_CAM, NOTCH_ME)])
    report_outside(b, fps)
    report_overlaps(fps)
    report_mating(fps)
    ps = pcbnew.SHAPE_POLY_SET()       # a malformed outline makes KiCad raise a hidden modal dialog that hangs headless exports
    ok = b.GetBoardPolygonOutlines(ps, False)
    expect = W * H - (NOTCH_CAM[2] - NOTCH_CAM[0]) * (NOTCH_CAM[3] - NOTCH_CAM[1]) - (NOTCH_ME[2] - NOTCH_ME[0]) * (NOTCH_ME[3] - NOTCH_ME[1]) \
        - 4 * (3.0 ** 2 - math.pi * 3.0 ** 2 / 4)
    area = ps.Area() / 1e12
    print(f"outline: ok={ok} outlines={ps.OutlineCount()} area={area:.1f} mm2 (expected {expect:.1f})")
    if not ok or ps.OutlineCount() != 1 or abs(area - expect) > 1.0:
        raise SystemExit("board outline is malformed - fix outline() before routing")
    pcbnew.SaveBoard(path, b)
    txt = open(path, encoding="utf-8").read()
    import re
    txt = re.sub(r'\(paper "[^"]*"[^)]*\)', f'(paper "User" {W + 2 * BX0:g} {H + 2 * BY0:g})', txt, count=1)
    import stackup                     # JLC06161H-3313 + ENIG, so gerber job / IPC-2581 / Altium carry the real stackup
    assert "(stackup" not in txt
    txt = txt.replace("\t(setup\n", "\t(setup\n" + stackup.sexpr() + "\n", 1)
    open(path, "w", encoding="utf-8", newline="\n").write(txt)
    print("saved", path, "footprints:", len(b.GetFootprints()), "nets:", b.GetNetCount())
    return b


def inside_board(x, y, margin=0.0):
    """True when (x, y) HAT-frame is on the board at least `margin` mm from the outline (rounded corners, both notches)."""
    r = 3.0
    if not (margin <= x <= W - margin and margin <= y <= H - margin):
        return False
    for cx, cy in ((r, r), (W - r, r), (r, H - r), (W - r, H - r)):
        if ((x < cx) if cx == r else (x > cx)) and ((y < cy) if cy == r else (y > cy)) and math.hypot(x - cx, y - cy) > r - margin:
            return False
    for n in (NOTCH_CAM, NOTCH_ME):
        if n[0] - margin <= x <= n[2] + margin and n[1] - margin <= y <= n[3] + margin:
            return False
    return True


# mating direction of each edge connector in FOOTPRINT coordinates (unit vector, KiCad y down), from the footprint geometry:
# Micro-Fit 43045 horizontal: body/peg toward -y; Phoenix MKDS horizontal: wire openings toward +y (Phoenix drawing: pins 4.6 mm
# from the entry face, 5.2 from the rear); JST PH side entry: body toward +y
MATING = {"j_vin": (0, -1), "j_vin_tb": (0, 1), "j_bat": (0, -1), "j_ntc": (0, 1)}


def report_mating(fps):
    """Print which board edge each connector's plug/wire faces, and how far its courtyard is from that edge."""
    for role, (vx, vy) in MATING.items():
        fp = fps[role]
        t = math.radians(fp.GetOrientationDegrees())
        sx, sy = vx * math.cos(t) + vy * math.sin(t), -vx * math.sin(t) + vy * math.cos(t)     # screen (y down)
        hx, hy = sx, -sy                                                                       # HAT frame (y up)
        edge = {(-1, 0): "LEFT", (1, 0): "RIGHT", (0, 1): "TOP", (0, -1): "BOTTOM"}.get((round(hx), round(hy)), "diagonal")
        bb = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
        gap = {"LEFT": pcbnew.ToMM(bb.GetLeft()) - BX0, "RIGHT": BX0 + W - pcbnew.ToMM(bb.GetRight()),
               "TOP": pcbnew.ToMM(bb.GetTop()) - BY0, "BOTTOM": BY0 + H - pcbnew.ToMM(bb.GetBottom())}.get(edge, float("nan"))
        print(f"  mating: {fp.GetReference():4s} ({role}) mouth faces the {edge} edge, courtyard {gap:.1f} mm from it")


def report_overlaps(fps):
    boxes = []
    for role, fp in fps.items():
        bb = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
        if bb.GetWidth() == 0:
            continue
        boxes.append((role, pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())))
    bad = []
    for i, (ra, ax0, ay0, ax1, ay1) in enumerate(boxes):
        for rb, bx0, by0, bx1, by1 in boxes[i + 1:]:
            if ax0 + 0.05 < bx1 and bx0 + 0.05 < ax1 and ay0 + 0.05 < by1 and by0 + 0.05 < ay1:
                if frozenset((ra, rb)) not in ALT_OVERLAP:
                    bad.append((ra, rb))
    print("courtyard overlaps:", len(bad), bad)


def report_outside(b, fps):
    bad = []
    for role, fp in fps.items():
        p = fp.GetPosition()
        x, y = pcbnew.ToMM(p.x) - BX0, H - (pcbnew.ToMM(p.y) - BY0)
        if not inside_board(x, y):
            bad.append((role, fp.GetReference(), round(x, 1), round(y, 1)))
    print("footprints outside the board:", bad if bad else "none")


def auto_place(b, fps, comps, padnet, inv, bx, put, note_box):
    """Place every unplaced footprint near an anchor pad on its most specific net (spiral search, rotation 0/90)."""
    placed = set(PLACE) | {f"led{n}" for n in range(8)}
    todo = [r for r in ROLE if r not in placed]
    pad_at = {}
    by_net = {}
    for (ref, pin), net in padnet.items():
        by_net.setdefault(net, []).append((ref, pin))

    def pad_xy(ref, pin):
        for p in fps[inv[ref]].Pads():
            if p.GetNumber() == pin:
                pos = p.GetPosition()
                return pcbnew.ToMM(pos.x) - BX0, H - (pcbnew.ToMM(pos.y) - BY0)
        return None

    def anchor_for(role):
        if role in ANCHOR:
            a, pin = ANCHOR[role]
            return pad_xy(ROLE[a], pin)
        ref = ROLE[role]
        cands = []
        for pin, net in ((p, padnet.get((ref, p))) for p in (pp.GetNumber() for pp in fps[role].Pads())):
            if net is None or net == "GND":
                continue
            for oref, opin in by_net[net]:
                if oref == ref or inv[oref] not in placed:
                    continue
                if oref.startswith(("C", "R", "TP", "FB")) and not net.startswith("+"):
                    continue
                xy = pad_xy(oref, opin)
                if xy:
                    cands.append((len(by_net[net]), xy))
        if not cands:
            return None
        cands.sort(key=lambda c: c[0])
        return cands[0][1]

    left = list(todo)
    for _ in range(4):        # a few sweeps so chains of passives find their placed neighbours
        progress = False
        for role in list(left):
            a = anchor_for(role)
            if a is None:
                continue
            w, h, ox, oy = fp_size(fps[role])
            best = None
            for ring in range(0, 90):
                r = ring * 0.5
                for k in range(max(1, int(ring * 6))):
                    ang = 2 * math.pi * k / max(1, int(ring * 6))
                    x, y = a[0] + r * math.cos(ang), a[1] + r * math.sin(ang)
                    for rot in (0, 90):
                        ww, hh = (w, h) if rot == 0 else (h, w)
                        bx0_, by0_, bx1_, by1_ = x - ww / 2 - 0.2, y - hh / 2 - 0.2, x + ww / 2 + 0.2, y + hh / 2 + 0.2
                        if not all(inside_board(px_, py_) and 0.8 < px_ < W - 0.8 and 0.8 < py_ < H - 0.8
                                   for px_, py_ in ((bx0_, by0_), (bx1_, by0_), (bx0_, by1_), (bx1_, by1_))):
                            continue
                        if not bx.hit(bx0_, by0_, bx1_, by1_):
                            best = (x, y, rot)
                            break
                    if best:
                        break
                if best:
                    break
            if best:
                put(role, *best)
                note_box(fps[role])
                placed.add(role); left.remove(role); progress = True
        if not progress:
            break
    for role in left:
        print("  not auto-placed (no anchor):", role, ROLE[role])
    print("auto-placed:", len(todo) - len(left), "of", len(todo))


if __name__ == "__main__":
    build()



