"""cs_probe rev A placement plan (gate A). Board frame: origin lower-left, x right, y up, mm; top side = F (every part).

Today: 184 x 86 mm, 8 layers (L1 signals + parts, L2 solid GND, L3 signals H, L4 signals V, L5 power islands, L6
signals H, L7 signals V, L8 signals; stackup8.py, JLC 8-layer 1.6 mm). The owner chose 8 layers on 2026-10-31, and the
board grew 8 % from 170 x 80 on his words of 2026-11-01 (the spread block below; W and H here are the 170 x 80 frame
it starts from). How it got there, oldest first:
It began at 120 x 80 mm on 6 layers (playbook rule 9): L1 signals + parts, L2 solid GND, L3 signals (H), L4 signals (V), L5 power
islands (3V3 fill), L6 signals (stackup.py, JLC06161H-3313). Gate A was first approved on 4 layers (8b8bd4db); a trial of
the power copper left 56 supply links open and a signal trial no pass finished, so the stack went to 6 at the re-open.
SCOPE Q9 asked for about 100 x 60; the 426 parts' courtyards cover about 5,170 mm2 on the board, 86 % of 100 x 60, so
the board grew to 120 x 80 (54 %, as cs_core's 52 %) to keep every part on the top side (the owner: one-sided loads).
Bench supply (the owner 2026-10-25, "Rev A now"): the board grew 20 mm on the right to 140 x 80. Everything right of
x 110 below y 44 (the two pass-through USB-C, their TVS clamps, J3's data ESD and CC2 clamp) moved 20 mm right with the
edge (BENCH_DX below); every other part keeps its approved spot. The bench block (input eFuse, TPS55289, inductor, caps,
shunt) fills the 20 mm strip beside J3 / J4, laid out as TI's example (SLVSGA9A figure 10-1), its XT30 output sits on the right edge above J4 (mouth +x) and its INA226
and I2C level shifter in the corner above that.
Troubleshooting extras (the owner 2026-10-25, "All three"): the board grew 10 mm more to 150 x 80. Everything right of x 125
(the pass-through pair and its clamps, the XT30, the corner parts) moved 10 mm right with the edge (EXTRAS_DX below),
which opens a strip at x 125-135 between the bench converter and the right-edge sockets. The bench output's uA range
(10 R shunt, INA236, AON7410 bypass and its VOM1271 driver) sits in that strip on the way from the 10 mOhm shunt to the
XT30, the battery-feed eFuse at its foot, the bench INA226 and level shifter above the XT30; the probe pen socket
(3.5 mm, mouth +y) and the Qwiic socket (mouth +y) on the top edge right of the probe header, the Qwiic switch and
repeater under them.
HotRod swap (the owner 2026-10-26: no TI HotRod parts): the charger is a BQ25619 (RTW, cs_cam's cell), 3V3 a TPS63020
(DSJ, cs_cam's cell), the three eFuses LM74900 controllers with two AON7140s and a 5 mOhm sense each, the bench
converter an LM5175 with four AON7262Es (TI's SNVSA37A figure 29 cell, turned so the power flows west to east). The
board grew 10 mm more to 160 x 80 and then 10 mm more to 170 x 80 (GROW_DX below: the set-point loop needed room by
the LM5175's FB pin): below y 44 everything right of x 125 (the pass-through pair, J3's clamps and ESD,
the Lepton socket) moved 10 mm right with the edge (SWAP_DX below). The pass-through path now runs in a column by J3 /
J4 (J3, ideal-diode FET, sense resistor, switch FET, 10 mOhm shunt, J4: about 30 mm of 5 A copper, 90 before) with
its controller west of it; the bench input switch in a row west from J3; the LM5175 stage in the middle (inductor
west, FETs, then the input / output caps and the sense resistor, controller east); its output shunt, uA range and the
set-point loop (DAC, INA240, op amp) north-east of it on the way to the XT30; the battery-feed switch and the 3V3
converter along the bottom edge; the charger above the own USB-C with its input FET (LM74502 over-voltage cut-off)
between them.
The board sits in a 3D-printed case with the battery under it; the top face carries the screen, the buttons and the
probe header's opening, and the edges carry the plugs:
  - top edge, left to right: the three 4 mm sockets (COM, V/ohm 19.05 mm from COM for dual plugs, mA), then the 2x10
    probe header (vertical, shrouded), pin 1 (VIO) at its left;
  - right edge: the pass-through USB-C pair, J IN (lower) and J OUT, mouths +x, the 5 A path between them short; above
    them the bench supply's XT30 output, mouth +x;
  - bottom edge: the S3 module's PCB antenna (its keep-out band runs 24 mm each side of the module, 6 mm deep, x 7-55),
    the LoRa module beside it, then the board's own USB-C and the battery lead;
  - left edge: the four front buttons in a column (UP, OK, DOWN, BACK) under the COM socket.
The screen (2.0", 52 x 36 mm) sits over the middle (x 40-92, y 20-56, drawn on User.Drawings); the case holds it above
the parts, and its ribbon folds under its left edge into the FH12 connector, mouth -x.
Zones for the auto-placer (GROUP_SEED, ANCHOR): the meter behind the sockets (top left), far from the switchers and the
antenna; the probe-pin protection and translators in a strip under the header (top right, placed by hand) with the
target supply right of the strip; the RF detector left of the header; the pass-through along the right edge; the
charger, battery and 3V3 converter at the bottom right by the own USB-C and the battery lead; the RP2350 under the middle
of the screen, turned so its probe pins face the strip and its QSPI and USB face right; the CC1101 left of the S3; the
screen connector, backlight and buzzer under the screen's left edge.
gen_pcb.py places PLACE and PINNED parts, then auto-places the rest group by group from GROUP_SEED, each part near its
ANCHOR. The owner approves the result at gate A; a change afterwards re-opens gate A."""
W, H, RCORNER = 170, 80, 1.0
# 8 layers (the owner 2026-10-31, after two 6-layer routes stalled at 115 and 100 open): two low-speed signal layers under
# L5, as cs_core's list 22 stack; In1-In4 and F/B keep their copper, so gate B's power copper is unchanged
COPPER_LAYERS = 8
STACKUP = "stackup8"                       # engine/stackup8.py: JLC 8-layer 1.6 mm, outer 3313 prepreg kept
CUTOUTS = []
SCREEN = (40.0, 20.0, 92.0, 56.0)          # the 2.0" panel's outline over the board (x0, y0, x1, y1), for the case

# banana sockets: contact pin 13.5 behind the front mounting face, which sits on the top edge
BANANA_Y = H - 13.5
# probe header turned 90: pins run +x from pin 1 (VIO), odd row below, even row above; courtyard to 6.2 above pin 1
PROBE_PIN1 = (76.0, H - 6.8)
PLACE = {
    "h1": (3.5, 3.5, 0, "F"), "h2": (W - 3.5, 3.5, 0, "F"), "h3": (3.5, H - 3.5, 0, "F"), "h4": (W - 3.5, H - 3.5, 0, "F"),
    "j_com": (15.0, BANANA_Y, 0, "F"),
    "j_vohm": (34.05, BANANA_Y, 0, "F"),          # 19.05 mm from COM: dual banana plugs fit
    "j_ma": (50.5, BANANA_Y, 0, "F"),
    "j_probe": (PROBE_PIN1[0], PROBE_PIN1[1], 90, "F"),
    # pass-through: mouths +x at the right edge (face 0.5 mm in), J IN lower, J OUT upper
    "j_pt_in": (W - 4.15, 20.0, 90, "F"),
    "j_pt_out": (W - 4.15, 34.0, 90, "F"),
    # own USB-C at the bottom edge, mouth -y; the battery lead beside it, mouth -y
    "j_usb": (86.0, 4.15, 0, "F"),
    "j_bat": (98.0, 5.1, 0, "F"),
    # S3 module turned 180: antenna end on the bottom edge (y 0), its keep-out band x 7-55, y 0-6
    "u_s3": (31.0, 12.75, 180, "F"),
    # LoRa module right of the S3, 3 mm clear of it (room for the S3's pins to escape), above the antenna band
    "u_lora": (53.5, 15.25, 0, "F"),
    # RP2350 under the screen, turned 270: GPIO0-23 (probe pins, directions) on the top and top-right, QSPI and USB on
    # the right, the S3 link, crystal and SWD on the left, ADS1220/ADS7042 and the ADC inputs along the bottom
    "u_rp": (70.0, 37.0, 270, "F"),
    # front buttons, a column on the left under the COM socket
    "sw_up": (9.0, 52.0, 0, "F"),
    "sw_ok": (9.0, 45.0, 0, "F"),
    "sw_down": (9.0, 38.0, 0, "F"),
    "sw_back": (9.0, 31.0, 0, "F"),
    # screen ribbon connector under the screen's left edge (mouth 1 mm inside it), mouth -x
    "j_lcd": (46.0, 33.0, 270, "F"),
    # the 8-bit logic-input translator under LA8-15, B side up (B1-B8 left to right)
    "u_la": (102.0, 50.0, 90, "F"),
    # the RP2350's bench pads (SWD, RUN, BOOTSEL, spares) in a block below it, clear of its decoupling
    "tp_rp_rp_swclk": (64.0, 25.2, 0, "F"), "tp_rp_rp_swdio": (66.2, 25.2, 0, "F"), "tp_rp_rp_run": (68.4, 25.2, 0, "F"),
    "tp_rp_qspi_ss": (70.6, 25.2, 0, "F"), "tp_rp_rp_adc4": (64.0, 23.0, 0, "F"), "tp_rp_rp_adc1": (66.2, 23.0, 0, "F"),
    "tp_rp_rp_gpio29": (68.4, 23.0, 0, "F"),
    # wideband RF detector left of the header: u.FL at the top, pad pointing down, the 0R / 52.3R / 47 nF chain straight
    # down to the AD8319's INHI (pin 1, top left); VPOS and INLO caps on its right, CLPF on its left, VSET, TADJ and
    # output parts below it, then its supply switch
    # (two-pad parts: rotation 0 puts pad 1 on the left, 90 at the bottom, 180 on the right, 270 at the top)
    "j_rf_ant": (62.0, 77.2, 90, "F"), "c_rf_att_1": (60.0, 74.0, 180, "F"), "r_rf_att_s": (62.0, 73.6, 270, "F"),
    "c_rf_att_2": (60.4, 72.4, 180, "F"), "r_rf_term": (63.6, 72.4, 0, "F"), "c_rf_inhi": (62.0, 71.3, 270, "F"),
    "u_rfdet": (62.9, 68.4, 0, "F"), "c_rf_inlo": (65.6, 69.2, 0, "F"), "c_rf_vpos_hf": (65.6, 68.2, 0, "F"),
    "c_rf_vpos": (65.6, 67.2, 0, "F"), "c_rf_clpf": (60.2, 68.15, 180, "F"), "r_rf_vset": (62.9, 65.9, 180, "F"),
    "r_rf_tadj": (65.6, 65.7, 0, "F"), "r_rf_out": (62.9, 64.6, 180, "F"), "c_rf_out": (60.2, 64.6, 180, "F"),
    "u_rf_sw": (59.8, 62.0, 0, "F"), "c_rf_sw_in": (59.8, 59.6, 0, "F"),
    # bench supply (2026-10-25): XT30 on the right edge above J4 (mouth +x, the mouth face on the edge 14.1 mm from the
    # contacts)
    "j_bench": (W - 14.1, 51.0, 270, "F"),
}
# Probe pins: a regular strip under the header, channel n left to right (IO0-7 then LA8-15): its 560R (0805, upright)
# just below the header, its BAV99 clamp below that (two staggered rows, node pin up), its 1M pull-down below, then
# the eight 74LVC1T45s (B side up, A side down toward the RP2350).
PROBE_X = [86.0 + (n - 7.5) * 2.2 for n in range(16)]
for _n, _x in enumerate(PROBE_X):
    PLACE[f"r_p{_n}"] = (_x, 67.3, 270, "F")                          # pad 1 (header pin) up, pad 2 (node) down
    PLACE[f"d_p{_n}"] = (_x, 63.45 if _n % 2 == 0 else 59.35, 90, "F")    # pin 3 (node) up
    PLACE[f"r_p{_n}_pd"] = (_x, 56.25, 270, "F")                      # pad 1 (node) up
for _n in range(8):
    PLACE[f"u_io{_n}"] = (63.0 + 4.4 * _n, 52.45, 90, "F")
# Gate A re-open (2026-10-16, found laying the gate B power copper on a copy): every auto-placed part held at its approved
# spot (pinned_revA.json, written by the engine's pin_placed.py from the approved copy 8b8bd4db) except
#   - the charger (U2), 3V3 buck-boost (U4) and CC1101 (U21) clusters, re-laid as cs_core's proven cells: their caps and
#     inductors had no pin anchors and sat 3-8 mm from their pins, and the 433 MHz match was scattered;
#   - the VIO converter's cluster, round the inductor moved beside U25's LX pins (the approved spot left VT_LX1 boxed in:
#     no route without a via, 8 mm of 0.2 mm switch-node track);
#   - four supply caps that had no pin anchor (DECAP_FIX: op amp V+, flash VCC, RP2350 VREG_VIN and QSPI_IOVDD).
import json as _json
import os as _os
PINNED = {r: tuple(v) for r, v in _json.load(open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)),
                                                                 "pinned_revA.json"))).items()}
# bench supply: the lower right (x > 110, y < 44) moved right with the new edge, and the pass-through TVS clamps with
# their connectors
BENCH_DX = 20.0
for _r, (_x, _y, _rot, _s) in list(PINNED.items()):
    if (_x > 110.0 and _y < 44.0) or _r in ("d_pt_tvs_in", "d_pt_tvs_out"):
        PINNED[_r] = (_x + BENCH_DX, _y, _rot, _s)
# troubleshooting extras: everything right of x 125 moved 10 mm right with the edge (150 x 80)
EXTRAS_DX, EXTRAS_X = 10.0, 125.0
for _r, (_x, _y, _rot, _s) in list(PINNED.items()):
    if _x > EXTRAS_X:
        PINNED[_r] = (_x + EXTRAS_DX, _y, _rot, _s)
# HotRod swap (160 x 80): below y 44, everything right of x 125 moved 10 mm right with the edge
SWAP_DX, SWAP_X, SWAP_Y = 10.0, 125.0, 44.0
for _r, (_x, _y, _rot, _s) in list(PINNED.items()):
    if _x > SWAP_X and _y < SWAP_Y:
        PINNED[_r] = (_x + SWAP_DX, _y, _rot, _s)
VIO_CLUSTER = ("l_vt", "c_vt_in1", "c_vt_in2", "c_vt_o1", "c_vt_o2", "c_vt_ina", "r_vt_en", "r_vt_en_pd", "r_vt_fbb")
# the charger and 3V3 cells (cs_cam's, below), their small parts and the own USB-C's parts the input FET displaces
CHG_CELL = ("u_chg", "c_pmid_hf", "c_pmid", "c_chg_vbus", "c_btst", "c_regn", "c_bat", "c_sys1", "c_sys2", "l_chg",
            "r_ts1", "r_ts2", "r_ce", "th_bat", "d_chg", "r_chg_led", "d_qon", "tp_qon", "tp_vbus_own", "u_own_esd",
            "r_own_cc1", "r_own_cc2")
BB_CELL = ("u_3v3", "l_3v3", "c_3v3_in1", "c_3v3_in2", "c_3v3_o1", "c_3v3_hf", "c_3v3_o2", "r_3v3_fbb", "r_3v3_fbt",
           "r_3v3_pg", "lk_vsys_bb", "tp_pg3v3", "u_exp", "c_exp")      # U37 (I2C expander) gives L2 its room
# the pass-through switch's parts round its old eFuse and shunt (the column by J3 / J4 replaces them), and the parts the
# HotRod swap removed (lk_vbat: the battery shunt R11 takes its spot; r_chg_ilim: the BQ25619 has no ILIM pin)
PT_MOVED = ("c_pt_in", "u_pt_ef", "c_pt_dvdt", "r_pt_ilm", "c_pt_itimer", "r_pt_ov_t", "r_pt_ov_b", "r_pt_en",
            "r_pt_en_pd", "d_pt_neg", "c_pt_out", "u_pt_ina", "c_pt_ina", "r_pt_snsp", "r_pt_snsn", "c_pt_sns", "c_pt_mux",
            "d_pt_tvs_out", "tp_vio", "lk_vbat", "r_chg_ilim",
            "u_pt_esd_out", "u_pt_mux", "d_pt_cc1")     # the J4 data clamp, USB mux and CC1 clamp follow J3 / J4
CC_CELL = ("u_cc", "fb_cc", "c_cc_bulk", "c_cc_dcoupl", "c_cc_dvdd", "c_cc_dguard", "c_cc_avdd9", "c_cc_avdd11",
           "c_cc_avdd14", "c_cc_avdd15", "r_cc_bias", "y_cc", "c_cc_xo1", "c_cc_xo2", "c_cc_121", "l_cc_121", "c_cc_124",
           "c_cc_131", "l_cc_131", "l_cc_122", "c_cc_122", "l_cc_123", "c_cc_123", "c_cc_125", "j_cc_ant", "r_cc_cs",
           "r_cc_gdo0", "tp_s3_txd", "tp_s3_rxd")     # the two S3 UART pads give the crystal its place
DECAP_FIX = ("c_mtr_oa", "c_rp_flash", "c_rp_vin", "c_rp_qspi")   # supply caps that had no pin anchor
for _r in CHG_CELL + BB_CELL + CC_CELL + DECAP_FIX + PT_MOVED:
    PINNED.pop(_r, None)


def _cell(x, y, rot, parts):
    """A layout cell (cs_core's): parts as (dx, dy, part rotation) in a frame turned `rot` deg CCW about (x, y)."""
    import math
    c, s_ = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    for role, (dx, dy, r) in parts.items():
        PLACE[role] = (round(x + dx * c - dy * s_, 3), round(y + dx * s_ + dy * c, 3), (rot + r) % 360, 'F')


# charger cell, BQ25619 (U2, HotRod swap 2026-10-26): cs_cam's cell (DS SLUSDF8F layout example), same parts and footprints.
# U2 turned 180: SW, BTST, REGN, PMID and VBUS along the south (VBUS at the south-east corner, toward the input FET
# Q19 over the own USB-C), BAT / SYS / GND on the west, the I2C and status pins up the east, TS / CE / QON / BATSNS
# on the north; L1 south-west under its SW pins
CHG_XY = (78.0, 17.5)
_cell(CHG_XY[0], CHG_XY[1], 0, {
    "u_chg": (0, 0, 180),
    "l_chg": (-3.4, -6.5, 180),             # pad 2 (SYS) west, pad 1 (SW) east under pins 19 / 20
    "c_btst": (-0.75, -3.45, 180),          # BTST pin 21 to SW
    "c_regn": (0.25, -6.0, 270),            # pad 1 REGN up to pin 22
    "c_pmid_hf": (0.9, -3.58, 270),         # pad 1 PMID up to pin 23
    "c_pmid": (2.4, -4.35, 270),
    "c_chg_vbus": (4.15, -4.0, 270),        # pad 1 VBUS up toward pins 24 / 1 (the south-east corner)
    "r_psel": (3.65, -0.7, 0),              # PSEL (pin 2) to REGN
    "c_sys1": (-4.35, 0, 180),              # pad 1 SYS east, by pins 15 / 16
    "c_sys2": (-4.6, -2.7, 180),
    "c_bat": (-3.9, 3.4, 90),               # pad 1 BAT south, by pins 13 / 14
    "r_ts2": (-1.0, 3.75, 90), "r_ts1": (-1.95, 3.75, 270), "r_ce": (0.55, 3.75, 90),   # over the north pins
    "th_bat": (2.5, 4.0, 0),                # board thermistor (JP1's board side) at the north-east corner
})
# the own USB-C's input FET Q19 (LM74502 over-voltage cut-off) over J1's east VBUS pad, drain (VBUS_OWN_IN) south
# toward J1, source (VBUS_OWN) north toward U2's VBUS corner; J1's D+ / D- leave west under it
PLACE["q_own_ovp"] = (86.9, 11.75, 180, "F")
# battery current shunt R11 (5 mOhm, INA226 U57) in the battery link's spot, between Q1 (VBAT_P) and the charger
PLACE["r_bat_shunt"] = (89.28, 22.67, 90, "F")
# 3V3 buck-boost TPS63802 (U4): cs_core's cell (TI Figure 12-1): VIN/L1/GND/L2/VOUT along the top, L2 above
# CC1101 433 MHz chain: cs_core's column (the owner 2026-10-11 on the core board), offsets from U21 with U21 turned as there
# (RF pins 12/13 on its top edge): series parts up the column, shunts on its left, U.FL J8 at the top (no pi pad here)
CC_XY = (13.0, 10.0)
_cell(CC_XY[0], CC_XY[1], 0, {
    "u_cc": (0, 0, 90),
    "l_cc_131": (-0.83, 3.84, 90),          # RF_N -> RF_JOIN
    "c_cc_121": (0.27, 3.84, 90),           # RF_P -> RF_JOIN
    "c_cc_131": (-2.23, 3.19, 180),         # RF_N shunt
    "l_cc_121": (1.37, 3.89, 90),           # RF_P -> L121
    "c_cc_124": (1.77, 5.74, 0),            # L121 shunt
    "l_cc_122": (-0.28, 5.84, 90),          # RF_JOIN -> RF_F1
    "c_cc_122": (-1.83, 6.32, 180),         # RF_F1 shunt
    "l_cc_123": (-0.28, 7.84, 90),          # RF_F1 -> RF_F2
    "c_cc_123": (-1.83, 8.32, 180),         # RF_F2 shunt
    "c_cc_125": (-0.28, 9.84, 90),          # RF_F2 -> RF_UFL (DC block)
    "j_cc_ant": (0.77, 13.6, 90),           # U.FL, signal pad toward C125
    "y_cc": (4.67, 0.5, 90),                # crystal right of XOSC_Q1/Q2 (pins 8/10), as TI CC1101EM
})
PLACE["u_exp"] = (86.5, 30.0, 0, "F")     # I2C expander U37 moved 6.5 mm right: L2 of the old 3V3 cell took its spot
# 3V3 buck-boost TPS63020 (U4, HotRod swap): cs_cam's cell on the bottom edge west of the
# battery-feed switch, VSYS in from the L5 band. U4 turned 180: L1 / VIN / PG down the west, L2 / VOUT / FB / VINA
# down the east; the inductor north over both L pin pairs, the input caps west, the output caps east
BB_XY = (116.0, 5.0)
_cell(BB_XY[0], BB_XY[1], 0, {
    "u_3v3": (0, 0, 180),
    "l_3v3": (0.15, 4.7, 0),                # pad 1 BB_L1 west (pins 8 / 9), pad 2 BB_L2 east (pins 6 / 7)
    "c_3v3_in1": (-2.85, -0.6, 270),        # pad 1 VIN up by pins 10-12
    "c_3v3_in2": (-5.1, 1.55, 180),
    "c_3v3_vina": (3.4, -1.55, 0),          # VINA (pin 1) filter cap
    "c_3v3_hf": (3.75, 0.9, 0),             # pad 1 VOUT by pins 4 / 5 (1.3 mm)
    "c_3v3_o1": (4.6, 2.25, 0), "c_3v3_o2": (4.6, 3.85, 0), "c_3v3_o3": (4.6, 5.45, 0),
    "r_3v3_pg": (-2.5, -2.8, 180),          # PG (pin 14) pull-up
})
for _r in VIO_CLUSTER:
    PINNED.pop(_r, None)
# VIO converter (U25 at 112, 57): inductor left of the LX pins (pad 2 LX2 level with pin 2, pad 1 LX1 below), input caps
# under VIN (pin 4), output caps over VOUT (pin 1) and beside them over the inductor
PLACE["l_vt"] = (107.63, 57.0, 90, "F")
PLACE["c_vt_in1"] = (110.95, 53.93, 270, "F")
PLACE["c_vt_in2"] = (112.45, 54.52, 270, "F")
PLACE["c_vt_o1"] = (111.65, 60.47, 90, "F")
PLACE["c_vt_o2"] = (108.7, 61.2, 180, "F")
PLACE["r_vt_fbb"] = (107.8, 63.3, 180, "F")      # feedback bottom resistor above the output caps, away from LX1

# bench supply and pass-through (HotRod swap, the owner 2026-10-26). Two-pad parts: rotation 0 puts pad 1 west, 90 south,
# 180 east, 270 north. The AOS DFN-8 FETs at rotation 0 have their source pins (1-3) and gate (4, east end) on the south
# edge and the drain tab north; at 90 the source row faces east (gate at its north end), at 180 north (gate at its west
# end), at 270 west (gate at its south end).
# Pass-through switch U10 (LM74900): a column up the gap west of J IN / J OUT, the 5 A path J3's VBUS -> Q2 (ideal
# diode, source south toward J3) -> R38 (5 mOhm, upright) -> Q3 (switch, source north) -> R48 (10 mOhm, J OUT's INA226
# shunt) -> J4's VBUS. The controller west of the column turned 90: DGATE and A on its south face toward Q2 and PT_VIN,
# HGATE and OUT on its north face toward Q3's gate and R48, the sense pins (C, VS, CS+, CS-) on its west face (Kelvin
# legs round it), 2.6 mm clear of U17's north face (its timer and fault pins) and 2.3 mm west of Q3 (the gate
# resistor and dV/dt cap between HGATE and Q3's gate). J OUT's clamp D4 west of J4's lower VBUS pad, its PT_VOUT pins south, level with the pad
PT_X = 146.0
PLACE.update({
    "q_pt_dio": (PT_X, 25.5, 0, "F"),
    "r_pt_ef_sns": (PT_X, 29.8, 90, "F"),          # pad 1 PT_VD1 south, pad 2 PT_VD2 north
    "q_pt_hs": (PT_X, 34.3, 180, "F"),
    "r_pt_shunt": (PT_X - 0.9, 38.7, 0, "F"),      # pad 1 PT_VEF west over Q3's source, pad 2 PT_VOUT east toward J4
    "d_pt_tvs_out": (149.1, 30.5, 270, "F"),       # under Q3, clear of J4 (Q3 to J4 is 2.5 mm)
    "u_pt_ef": (139.0, 33.7, 90, "F"),
})
# Bench input switch U17 (LM74900, 5.5 A): a row west from J3's VBUS (Q5 ideal diode, source east; R55 5 mOhm; Q6
# switch, source west into BENCH_VIN), the controller north of it turned 180 so every pin side meets its part: DGATE / A
# east toward Q5 and PT_VIN, the sense pins south over R55 (VD1 east, VD2 west), HGATE / OUT west toward Q6 (3 mm west of R55's centre, so its OV / EN pins have room east of it, and 1.8 mm
# above the row, so its VS and CAP caps fit under the sense pins)
PLACE.update({
    "q_bn_dio": (143.5, 19.3, 90, "F"),
    "r_bn_ef_sns": (138.9, 19.3, 180, "F"),        # pad 1 BN_VD1 east, pad 2 BN_VD2 west
    "q_bn_hs": (134.3, 19.3, 270, "F"),
    "u_bn_ef": (135.9, 25.8, 180, "F"),
})
# Battery feed U18 (LM74900, 1.25 A): a column on the bottom edge (VSYS in at Q8's source, south), the controller east
# turned 90 (sense pins west over R65, DGATE / A south, HGATE / OUT north); BENCH_VIN north from Q9's source
BF_X = 126.5
PLACE.update({
    "q_bn_bat_dio": (BF_X, 4.5, 0, "F"),
    "r_bn_bat_ef_sns": (BF_X, 8.6, 90, "F"),
    "q_bn_bat_hs": (BF_X, 12.6, 180, "F"),
    "u_bn_bat": (BF_X + 6.5, 8.6, 90, "F"),
})
# LM5175 four-switch buck-boost (U19): TI's layout (SNVSA37A figure 29) as a cell round the inductor, its frame turned 90
# so the power flows west to east: the inductor west (SW1 pad south, SW2 north), the four FETs in a column east of it
# (Q11 high-side 1 and Q12 low-side 1 by SW1, Q14 low-side 2 and Q13 high-side 2 by SW2, the low-side sources toward
# the 8 mOhm sense resistor R74), then the input caps (south) and output caps (north) in a column, R74 between them,
# and the controller east with its gate-drive pins facing the FETs and its analog pins east. Frame: inductor at the
# origin, the FET row at y -9.0, the cap row at -13.75, the controller at -25.2 (3 mm from R74: room for the VCC,
# bias and boot caps at its gate-drive pins)
BN_XY = (101.3, 30.6)
_cell(BN_XY[0], BN_XY[1], 90, {
    "l_bn": (0, 0, 0),
    "q_bn_qh1": (-6.45, -9.0, 180), "q_bn_ql1": (-2.15, -9.0, 0),
    "q_bn_ql2": (2.15, -9.0, 0), "q_bn_qh2": (6.45, -9.0, 180),
    "r_bn_cs_sns": (0, -15.25, 270),               # pad 1 BN_CS toward the low-side sources, pad 2 GND
    "c_bn_in1": (-3.4, -13.75, 270), "c_bn_in2": (-5.9, -13.75, 270), "c_bn_in3": (-8.4, -13.75, 270),
    "c_bn_out1": (3.4, -13.75, 270), "c_bn_out2": (5.9, -13.75, 270), "c_bn_out3": (8.4, -13.75, 270),
    "c_bn_out4": (10.9, -13.75, 270),
    "u_bn": (0, -25.2, 90),
})
# output: the 10 mOhm shunt R86 north of the output caps (BN_VOUT west, BN_OUT1 east), then the uA range cell on the way
# east to the XT30: the bypass MOSFET Q15 turned 90 (drain west from R86, source east), the 10 R range shunt R90 north
# and the SS34 clamp D12 south of it in parallel, the INA236 U22 north of R90 (inputs south, Kelvin to its pads), the
# VOM1271 driver U21 east of it (gate and source pins west, by Q15's gate)
PLACE["r_bn_shunt"] = (115.0, 45.7, 0, "F")
UA_XY = (126.0, 48.0)
_cell(UA_XY[0], UA_XY[1], 0, {
    "q_bn_byp": (0, 0, 90),
    "r_bn_rng": (0, 2.95, 0),                      # pad 1 BN_OUT1 west, pad 2 BENCH_OUT east
    "d_bn_rng": (0, -3.9, 180),                    # pad 1 (cathode, BENCH_OUT) east
    "u_bn_ua": (0, 6.2, 90),
    "u_bn_pv": (6.5, 5.0, 180),
})
# top edge right of the probe header: the pen socket (mouth +y: rotation 270 turns its -x mouth up; mouth line 9.4 mm
# from the origin on the edge) and the Qwiic socket (mouth +y at rotation 0, front 3.3 mm from the origin on the edge)
PLACE["j_pen"] = (125.5, H - 9.4, 270, "F")
# its line clamps in a column east of its pads 4 / 3 / 2 (x 129.0 at y 67.8 / 71.8 / 74.8), node pin 3 west; the
# series resistors in a row under the socket
PLACE.update({"d_pen_btn_j": (132.8, 68.2, 180, "F"), "d_pen_led_j": (132.8, 71.6, 180, "F"),
              "d_pen_aux_j": (132.8, 75.0, 180, "F"),
              "r_pen_btn_pu": (121.6, 63.6, 90, "F"), "r_pen_btn": (122.9, 63.6, 90, "F"),
              "r_pen_led": (124.2, 63.6, 90, "F"), "r_pen_aux": (125.5, 63.6, 90, "F"),
              "r_pen_aux_pd": (126.8, 63.6, 90, "F")})
PLACE["j_qw"] = (138.9, H - 3.3, 180, "F")
# FLIR Lepton socket at the bottom edge, right of the battery-feed switch, mouth -y (to the edge)
PLACE["j_lep"] = (146.8, 3.3, 0, "F")
GROUP_SEED = {
    "meter": (30.0, 52.0), "scope_adc": (44.0, 47.0), "rails": (20.0, 44.0),
    "probe_io": (62.0, 47.0), "vtarget": (112.0, 57.0), "expander": (80.0, 28.0),
    "usb_pt": (140.0, 36.0), "bench": (125.0, 38.0), "pen": (126.0, 62.0), "qwiic": (139.0, 68.0), "lepton": (146.0, 10.0),
    "usb_own": (84.0, 11.0), "charger": (78.0, 17.0), "battery": (90.0, 22.0), "rail_3v3": (116.0, 6.0),
    "mcu_rp": (70.0, 37.0), "mcu_s3": (31.0, 32.0),
    "lora": (64.0, 9.0), "cc1101": (13.0, 18.0), "rfdet": (63.0, 72.0),
    "ui": (52.0, 30.0), "mech": (60.0, 22.0),
}
DEFAULT_SIDE = {}
SIDE = {}
ANCHOR = {
    # charger and 3V3 cells (cs_cam's; anchored so the pin check measures them), and the parts round them
    "c_pmid_hf": ("u_chg", "23"), "c_pmid": ("u_chg", "23", 2.5), "c_chg_vbus": ("u_chg", "24", 2.5),
    "c_btst": ("u_chg", "21", 2.0), "c_regn": ("u_chg", "22", 3.0), "c_bat": ("u_chg", "13", 2.0),
    "c_sys1": ("u_chg", "15"), "c_sys2": ("u_chg", "16", 3.0),
    "r_psel": ("u_chg", "2"), "r_ts1": ("u_chg", "11"), "r_ts2": ("u_chg", "11"), "r_ce": ("u_chg", "9"),
    "r_batsns": ("u_chg", "10"), "d_chg": ("u_chg", "4", 3.0), "r_chg_led": ("d_chg", "2"),
    "d_qon": ("u_chg", "12", 3.0), "tp_qon": ("d_qon", "1"),
    "c_3v3_in1": ("u_3v3", "10"), "c_3v3_in2": ("u_3v3", "10", 2.6), "c_3v3_vina": ("u_3v3", "1"),
    "c_3v3_hf": ("u_3v3", "4"), "c_3v3_o1": ("u_3v3", "4", 2.6), "c_3v3_o2": ("u_3v3", "4", 4.0),
    "c_3v3_o3": ("u_3v3", "4", 5.5),
    "r_3v3_fbb": ("u_3v3", "3"), "r_3v3_fbt": ("u_3v3", "3"), "r_3v3_pg": ("u_3v3", "14"), "lk_vsys_bb": ("u_3v3", "12"),
    "tp_pg3v3": ("r_3v3_pg", "1"),
    # own USB-C: CC pull-downs at their pins, the data ESD by J1, the input FET's LM74502 at its gate
    "r_own_cc1": ("j_usb", "A5"), "r_own_cc2": ("j_usb", "B5"), "u_own_esd": ("j_usb", "A6"),
    "u_own_ovp": ("q_own_ovp", "4"), "c_own_ovp_vs": ("u_own_ovp", "5"), "c_own_ovp_cap": ("u_own_ovp", "4"),
    "r_own_ov_t": ("u_own_ovp", "7"), "r_own_ov_b": ("u_own_ovp", "7"), "r_own_ovp_rg": ("u_own_ovp", "6"),
    "c_own_ovp_dvdt": ("r_own_ovp_rg", "2", 2.5), "tp_vbus_own": ("q_own_ovp", "1"),
    # battery INA226 U57 west of its shunt R11, Kelvin to R11's pads
    "c_bat_ina": ("u_bat_ina", "6"), "r_bat_snsp": ("u_bat_ina", "10"),
    "r_bat_snsn": ("u_bat_ina", "9"), "c_bat_sns": ("u_bat_ina", "10"),
    # CC1101 (cs_core's anchors): each supply pin its own cap, crystal at XOSC_Q1/Q2
    # the RF column takes U21's top edge and the crystal its right edge, so the AVDD and DVDD caps sit just past the
    # corners (2.5-3.0 mm; receive-only 433 MHz, each cap with its own GND via)
    "c_cc_dvdd": ("u_cc", "4", 2.5), "c_cc_dcoupl": ("u_cc", "5"), "c_cc_avdd9": ("u_cc", "9", 2.5),
    "c_cc_dguard": ("u_cc", "18"), "c_cc_avdd11": ("u_cc", "11", 3.0), "c_cc_avdd14": ("u_cc", "14", 2.4),
    "c_cc_avdd15": ("u_cc", "15", 2.5), "c_cc_bulk": ("u_cc", "18", 3.0), "y_cc": ("u_cc", "8", 2.6),
    "r_cc_bias": ("u_cc", "17"), "fb_cc": ("c_cc_bulk", "1"),
    "c_vt_ina": ("u_vt_ina", "6", 4.0),     # INA226 VS (330 uA, slow): the nearest free spot by U42
    "c_exp": ("u_exp", "16"),
    # supply caps the approved copy left 4-20 mm from their pins: op amp V+, flash VCC, RP2350 VREG_VIN and QSPI_IOVDD
    "c_mtr_oa": ("u_mtr_oa", "8"), "c_rp_flash": ("u_rp_flash", "8"), "c_rp_qspi": ("u_rp", "69"),
    "c_rp_vin": ("u_rp", "64", 4.0),        # VREG_VIN feeds only the reset and brown-out blocks (on-chip regulator off);
                                            # C36 (VREG_AVDD) holds the spot at the pin, so the 4.7 uF sits under R30
    # ICs and parts with a spot of their own: the 1V1 LDO by the RP2350's DVDD pins, the flash and crystal 3-4 mm out
    # from their pins (the IOVDD/DVDD caps take the first ring), the LoRa u.FL at the module's antenna pin, the reset and BOOTSEL buttons out of the decoupling's way, the
    # status LED in the top-left corner, the buzzer by the screen connector, the meter's high-voltage parts behind
    # the V/ohm socket, the mA fuse and shunt behind the mA socket
    "u_1v1": (62.0, 29.0), "u_avdd": (20.0, 44.0),
    "u_rp_flash": (83.0, 37.0), "y_rp": (59.8, 37.0), "j_lora_ant": ("u_lora", "9"),
    "sw_bootsel": (89.0, 46.0), "sw_s3_rst": (18.0, 32.0),
    "d_led": (5.5, 60.5), "bz": (55.5, 44.5), "tp_gnd": (58.2, 71.0), "tp_vio": (109.5, 45.5),
    "tp_vsys": (77.5, 2.0),
    "d_mtr_tvs": (34.0, 58.2), "r_div_t1": (30.5, 54.5), "r_div_t2": (30.5, 51.5), "u_ohm_sw": (39.5, 56.0),
    "f_ma": (50.5, 57.6), "r_shunt": (50.5, 53.4), "d_shunt_p": (50.5, 49.8), "d_shunt_n": (50.5, 46.2),
    "u_madc": (22.0, 52.0), "u_mtr_oa": (30.0, 46.0),
    # pass-through: J IN's clamp, the PD tap, the USB data switch and its ESD parts under J IN (the switch's own parts
    # are anchored below, after the HotRod swap's shift)
    "d_pt_tvs_in": (128.3, 18.0), "u_pd_prot": (106.0, 42.5), "u_pd": (100.5, 42.0),
    "u_pt_esd_in": (132.0, 11.0), "u_pt_mux": (106.5, 11.0), "u_pt_esd_out": (101.5, 11.0),
    # decoupling and filter parts at their pins
    "c_s3_bulk": ("u_s3", "2"), "c_s3_hf": ("u_s3", "2"), "r_s3_en": ("u_s3", "3"),
    "c_s3_en": ("u_s3", "3", 3.0),            # the EN delay cap (RC), not decoupling
    "r_s3_dp": ("u_s3", "14"), "r_s3_dn": ("u_s3", "13"),
    "c_madc_avdd": ("u_madc", "12"), "c_madc_avdd_hf": ("u_madc", "12"), "c_madc_dvdd": ("u_madc", "13"),
    "c_sadc_avdd": ("u_sadc", "7"), "c_sadc_avdd_hf": ("u_sadc", "7"), "c_sadc_dvdd": ("u_sadc", "1"),
    "r_sadc_in": ("u_sadc", "6"), "c_sadc_in": ("u_sadc", "6"),
    "c_rp_xin": ("y_rp", "1"), "c_rp_xout": ("y_rp", "3"), "r_rp_xout": ("y_rp", "3"),
    "c_cc_xo1": ("y_cc", "1"), "c_cc_xo2": ("y_cc", "3", 3.1),   # XO2's load cap above the crystal, past C79
    # RF detector (hand-placed above; anchored here so the pin check measures them)
    "c_rf_vpos_hf": ("u_rfdet", "7"), "c_rf_vpos": ("u_rfdet", "7"), "c_rf_inhi": ("u_rfdet", "1"),
    "c_rf_inlo": ("u_rfdet", "8"), "c_rf_clpf": ("u_rfdet", "3"),
    "c_lora_bulk": ("u_lora", "13"), "c_lora_hf": ("u_lora", "13"), "r_lora_pi_s": ("u_lora", "9"),
    "c_lora_pi_1": ("u_lora", "9"), "c_lora_pi_2": ("j_lora_ant", "1"),
    "c_vt_in1": ("u_vt", "4"), "c_vt_in2": ("u_vt", "4"), "c_vt_o1": ("u_vt", "1"),
    "c_vt_o2": ("c_vt_o1", "1", 1.5),       # second output cap, in parallel with c_vt_o1 (which sits at the pin)
    "r_vt_fbt": ("u_vt", "8"), "r_vt_fbb": ("u_vt", "8"), "r_vt_inj": ("u_vt", "8"),
    "c_pd_vdd1": ("u_pd", "3"), "c_pd_vdd2": ("u_pd", "3"),
    "c_la_a": ("u_la", "1"), "c_la_b": ("u_la", "23"),
    "c_lcd_bulk": ("j_lcd", "9"), "c_lcd_hf": ("j_lcd", "8"),
    "c_led": ("d_led", "4", 2.5), "r_led_di": ("d_led", "3"),
}
# troubleshooting extras: spots right of x 125 moved with the edge, then the new parts' anchors
for _r, _v in list(ANCHOR.items()):
    if len(_v) == 2 and not isinstance(_v[0], str) and _v[0] > EXTRAS_X:
        ANCHOR[_r] = (_v[0] + EXTRAS_DX, _v[1])
ANCHOR.update({
    # Qwiic: ESD at the socket, the repeater and switch under it
    "u_qw_esd": (140.0, 70.5), "u_qw_i2c": (140.0, 66.5), "u_qw_sw": (136.0, 64.0),
    "c_qw_i2c_a": ("u_qw_i2c", "1"), "c_qw_i2c_b": ("u_qw_i2c", "8"), "r_qw_sda_pu": ("u_qw_i2c", "6", 3.0),
    "r_qw_scl_pu": ("u_qw_i2c", "7", 3.0), "c_qw_sw_in": ("u_qw_sw", "1"), "c_qw_ct": ("u_qw_sw", "4"),
    "c_qw_out": ("u_qw_sw", "6"),
    # Lepton: ESD and the CS driver at the socket, the SPI buffers at the RP2350's scope-ADC pins (GPIO37/38)
    "u_lep_esd1": ("j_lep", "3", 3.5), "u_lep_esd2": ("j_lep", "6", 3.5), "u_lep_esd3": ("j_lep", "8", 3.5),
    "u_lep_cs": ("j_lep", "8", 6.0), "c_lep_cs": ("u_lep_cs", "8"), "r_lep_cs": ("u_lep_cs", "6"),
    "c_lep_3v3": ("j_lep", "2", 2.0), "r_lep_sck_pu": ("j_lep", "6", 3.0), "r_lep_miso_pd": ("j_lep", "7", 3.0),
    "c_exp2": ("u_exp2", "16"), "r_lep_cs_pu": ("u_exp2", "4"),
    "u_lep_buf": ("u_rp", "46", 4.0), "c_lep_buf": ("u_lep_buf", "8", 2.0), "r_lep_sck": ("u_lep_buf", "6"),
    "r_lep_miso": ("u_lep_buf", "5"),
})
# HotRod swap: the older spots below y 44 right of x 125 moved with the edge; the new parts' anchors (final coordinates)
for _r, _v in list(ANCHOR.items()):
    if len(_v) == 2 and not isinstance(_v[0], str) and _v[0] > SWAP_X and _v[1] < SWAP_Y:
        ANCHOR[_r] = (_v[0] + SWAP_DX, _v[1])


def _lm74900(u, p, q_dio):
    """An LM74900 switch's small parts at their pins (design.lm74900_cell): the input cap at the ideal-diode FET's
    source row, the current-sense filters at CS+ (20) and ISCP (18) (each cap at its resistor, so the VS and CAP caps
    pick their spots first), the VS (22) and CAP (23) caps, the gate RC at HGATE
    (14; its middle node carries only the slew current, so the cap may sit a few mm from the resistor), the timer and limit at ITIMER (9) / ILIM (11), the OV divider at SW (3) / OV (5), the enable at EN (6), the
    fault pull-up and its AO3400A at FLT (12)."""
    a = {f"r_{p}_set": (u, "20"), f"c_{p}_csp": (f"r_{p}_set", "2", 4.0), f"r_{p}_iscp": (u, "18"),
         f"c_{p}_iscp": (f"r_{p}_iscp", "2", 4.0), f"c_{p}_vs": (u, "22", 3.0), f"c_{p}_cap": (u, "23", 2.5), f"r_{p}_rg": (u, "14"),
         f"c_{p}_dvdt": (f"r_{p}_rg", "2", 7.0), f"r_{p}_ilm": (u, "11"), f"c_{p}_itimer": (u, "9", 2.5),
         f"r_{p}_en": (u, "6"), f"r_{p}_en_pd": (u, "6"), f"r_{p}_flt_pu": (u, "12"), f"q_{p}_flt": (u, "12")}
    a[{"pt": "c_pt_in", "bn": "c_bn_vin_sw", "bn_bat": "c_bn_bat_in"}[p]] = (q_dio, "1", 2.5)
    if p != "bn_bat":                       # the battery feed has no OV divider (OV tied low)
        a.update({f"r_{p}_ov_t": (u, "3"), f"r_{p}_ov_b": (u, "5")})
    return a


ANCHOR.update(_lm74900("u_pt_ef", "pt", "q_pt_dio"))
ANCHOR.update(_lm74900("u_bn_ef", "bn", "q_bn_dio"))
ANCHOR.update(_lm74900("u_bn_bat", "bn_bat", "q_bn_bat_dio"))
ANCHOR.update({
    # pass-through: the SS34 negative clamp at R48's input (PT_VEF), the output cap at R48's output, J OUT's INA226 U11
    # north-west of R48, the USB data switch's cap at its pin
    "d_pt_neg": ("r_pt_shunt", "1"),          # (PLACEd after the 170 x 80 shift: no room at R48)
    "c_pt_out": ("r_pt_shunt", "2", 2.5),     # (U11 u_pt_ina is PLACEd after the shift)
    "c_pt_ina": ("u_pt_ina", "6"), "r_pt_snsp": ("u_pt_ina", "10"), "r_pt_snsn": ("u_pt_ina", "9"),
    "c_pt_sns": ("u_pt_ina", "10"), "c_pt_mux": ("u_pt_mux", "10"),
    # battery feed: its DNP start-up diode across Q8 (VD1 to VSYS)
    "d_bn_bat_start": ("q_bn_bat_dio", "5"),
    # LM5175 U19: the VIN and BIAS caps at pins 2 / 24, VCC at 23, the boot diodes and caps at BOOT1 (26) / BOOT2 (20),
    # Q11's gate pull-down at its gate, the CS filter at CS / CSG (16 / 15), the analog parts at their east-face pins
    # (EN divider at UVLO 1, MODE 4, RT 6, SLOPE 7, SS 8, COMP 9, FB 11), the PGOOD pull-up at 17
    "c_bn_in_hf": ("u_bn", "2"), "c_bn_bias": ("u_bn", "24"), "c_bn_vcc": ("u_bn", "23"),
    "d_bn_boot1": ("u_bn", "26"), "c_bn_boot1": ("u_bn", "26", 3.0), "d_bn_boot2": ("u_bn", "20"),
    "c_bn_boot2": ("u_bn", "20", 3.0), "r_bn_hg1": ("q_bn_qh1", "4"),
    "r_bn_cs": ("u_bn", "16"), "c_bn_cs": ("u_bn", "16", 2.5),     # (r_bn_csg is PLACEd at R74's GND end)
    "r_bn_conv_en": ("u_bn", "1"), "r_bn_conv_en_pd": ("u_bn", "1"), "r_bn_mode": ("u_bn", "4"),
    "r_bn_rt": ("u_bn", "6"), "c_bn_slope": ("u_bn", "7"), "c_bn_ss": ("u_bn", "8", 2.5), "r_bn_comp": ("u_bn", "9"),
    "c_bn_comp": ("r_bn_comp", "2", 2.5), "c_bn_comp_hf": ("u_bn", "9", 2.5), "r_bn_fb_t": ("u_bn", "11"),
    "r_bn_fb_b": ("u_bn", "11"), "r_bn_inj": ("u_bn", "11"), "r_bn_pg": ("u_bn", "17"),
    "c_bn_out_hf": ("c_bn_out4", "1", 2.0),      # by Q13's drain (the boost leg's output loop)
    "d_bn_vin_clamp": ("c_bn_in3", "1"), "r_bn_vin_bleed": (117.0, 14.6),          # DNP: below the input caps
    "tp_bn_vin": (110.5, 18.5), "tp_bn_pg": (128.0, 23.5), "tp_bn_inj": (119.5, 42.5),
    # set point (the ICs are PLACEd below, after the 170 x 80 shift): each loop's parts at its op amp pins, the OR
    # diode at the outputs
    "c_bn_oa": ("u_bn_oa", "8"),
    "r_bn_cv_t": ("u_bn_oa", "3"), "r_bn_cv_b": ("u_bn_oa", "3"), "r_bn_cv_bias": ("u_bn_oa", "3"),
    "c_bn_cv_p": ("u_bn_oa", "3", 3.0), "r_bn_cv_set": ("u_bn_oa", "2"), "c_bn_cv_i": ("u_bn_oa", "2", 3.0),
    "r_bn_cc_s": ("u_bn_oa", "5"), "c_bn_cc_p": ("u_bn_oa", "5", 3.0), "r_bn_cc_set": ("u_bn_oa", "6"),
    "c_bn_cc_i": ("u_bn_oa", "6", 3.0), "d_bn_or": ("u_bn_oa", "1"),
    "c_bn_dac": ("u_bn_dac", "1"), "c_bn_dac_bulk": ("u_bn_dac", "1", 3.0),
    # output: the bench INA226 U20's and INA240 U24's parts at their pins (the ICs are PLACEd below), the XT30's clamp
    # and cap at its + contact, the bleed resistor at the uA range shunt
    "c_bn_ina": ("u_bn_ina", "6"), "r_bn_snsp": ("u_bn_ina", "10"),
    "r_bn_snsn": ("u_bn_ina", "9"), "c_bn_sns": ("u_bn_ina", "10"),
    "c_bn_isns": ("u_bn_isns", "6"),
    "d_bn_tvs": ("j_bench", "1"), "c_bn_out_conn": ("j_bench", "1"), "r_bn_bleed": ("r_bn_rng", "1", 3.0),
    "tp_bench": (141.0, 52.5),
    # uA range: the INA236's cap, the driver LED parts at the VOM1271's LED pins
    "c_bn_ua": ("u_bn_ua", "4", 2.5), "r_bn_pv": ("u_bn_pv", "1"), "q_bn_pv": ("u_bn_pv", "2", 3.0),
    "r_bn_rng_pu": ("q_bn_pv", "1", 3.0),
    # the second I2C expander U29 (Lepton CS, the bench converter's EN / PGOOD) in the free band above the XT30
    "u_exp2": (151.0, 64.0),
})
for _n in range(8):
    ANCHOR[f"c_io{_n}_b"] = (f"u_io{_n}", "6")
    ANCHOR[f"r_io{_n}_a"] = (f"u_io{_n}", "3")
    ANCHOR[f"r_dir{_n}"] = (f"u_io{_n}", "5")
    ANCHOR[f"r_pu{_n}"] = (f"u_io{_n}", "4")
    if _n % 2 == 0:
        ANCHOR[f"c_io{_n}_a"] = (f"u_io{_n}", "1")
for _k in range(8):
    ANCHOR[f"c_rp_io{_k}"] = ("u_rp", ("5", "15", "24", "29", "41", "50", "60", "76")[_k])
for _k in range(3):
    ANCHOR[f"c_rp_dv{_k}"] = ("u_rp", ("10", "32", "51")[_k])
# HotRod swap, second step: at 160 x 80 the LM5175's set-point loop (the DAC, the op amp and the two current monitors)
# and some LM74900 parts found no room (gate A run of 2026-10-26), so the board grew 10 mm more to 170 x 80. Everything
# right of x 121 moved 10 mm right with the edge, except the LM5175 controller, the pen socket's parts and the
# battery-feed switch U18 along the bottom, which keep their spots. That opens a strip at x 121-131 between the
# controller's analog pins and the uA range: the loop's ICs go there (PLACE below), the INAs beside R86, the op amp and
# the DAC east of FB
GROW_DX, GROW_X = 10.0, 121.0
GROW_KEEP = {"u_bn", "j_pen", "r_pen_btn_pu", "r_pen_btn", "r_pen_led", "r_pen_aux", "r_pen_aux_pd", "d_pen_btn_j",
             "d_pen_led_j", "d_pen_aux_j", "q_bn_bat_dio", "r_bn_bat_ef_sns", "q_bn_bat_hs", "u_bn_bat", "tp_bn_pg",
             "h2", "h4", "j_pt_in", "j_pt_out", "j_bench"}         # (the last five are placed from W already)
for _d in (PLACE, PINNED):
    for _r, _v in list(_d.items()):
        if _v[0] > GROW_X and _r not in GROW_KEEP:
            _d[_r] = (_v[0] + GROW_DX,) + tuple(_v[1:])
for _r, _v in list(ANCHOR.items()):
    if not isinstance(_v[0], str) and _v[0] > GROW_X and _r not in GROW_KEEP:
        ANCHOR[_r] = (_v[0] + GROW_DX,) + tuple(_v[1:])
for _g, _v in list(GROUP_SEED.items()):
    if _v[0] > GROW_X and _g != "pen":
        GROUP_SEED[_g] = (_v[0] + GROW_DX, _v[1])
PLACE.update({
    "u_bn_isns": (125.0, 50.8, 0, "F"),     # INA240 U24, north-east of R86 (Kelvin legs to its pads)
    "u_bn_ina": (125.0, 56.6, 0, "F"),      # INA226 U20, above it
    "u_bn_oa": (138.0, 35.4, 0, "F"),       # TLV9062 U25 (CV and CC loops), east of the controller's FB pin
    "u_bn_dac": (138.0, 40.3, 0, "F"),      # MCP4728 U23 (set points), north of it, south of the uA range's D12
    "u_bat_ina": (99.25, 18.6, 90, "F"),    # battery INA226 U57, east of R230 (Kelvin legs to its pads)
    # gate A review 2026-10-26: the pass-through's data and CC clamps and its mux follow J3 / J4 to the right edge
    # (USBLC6-2 p.6 and TPD6S300 p.26: protection as close to the connector as possible); the PT_VEF clamp D5 makes
    # way for the J4 data clamp and goes west of U11, PT_VEF pad south toward U10
    "d_pt_cc1": (166.3, 27.0, 0, "F"),      # TPD6S300 D6 (CC1 / SBU clamp) between the J3 and J4 bodies, beside D7
    "u_pt_esd_out": (162.1, 41.3, 0, "F"),  # USBLC6 U16 (J4 D+ / D-) between J4 and the XT30
    "u_pt_mux": (157.0, 42.35, 0, "F"),     # TS3USB221A U14 north of R48
    "c_pt_mux": (154.7, 42.73, 180, "F"),   # its 3V3 cap C59 at pin 10
    "c_pt_out": (159.1, 42.3, 90, "F"),     # R48's output cap C50 between U14 and U16, PT_VOUT pad south on R48.2
    "d_pt_neg": (143.8, 44.05, 90, "F"),    # SS34 D5 (PT_VEF clamp) between U23 and U11, PT_VEF pad south
    "u_pt_ina": (148.79, 44.67, 0, "F"),    # INA226 U11 (pass-through readings) where gate A run 11 put it
    # LM5175 CSG filter R76 at R74's GND end (SNVSA37A p.28: Kelvin connections to RSENSE), GND pad north against
    # R74.2, so BN_CSG_F is its own net from the sense resistor to the IC; the CS filter R75 stays at pin 16 and
    # BN_CS reaches it by a pre-linked leg from R74.1's inner edge (gate B)
    "r_bn_csg": (119.4, 27.6, 270, "F"),
    # LM74502 U56 turned 180: VS (5) and VCAP (4) face the free north side, so the VS cap sits at VS and the VCAP cap
    # across VCAP and VS (SNOSDE5A 11.1 p.19); GATE (6) then takes a via pair to Q19 at gate B
    "u_own_ovp": (85.8, 19.91, 180, "F"),
    "c_own_ovp_vs": (84.25, 23.25, 90, "F"),
    "c_own_ovp_cap": (86.55, 22.55, 180, "F"),
})
ALLOWED_OVERLAP = set()
# JLC fiducials (top): left edge below the buttons, right edge below the top-right hole, bottom right
FIDUCIALS = [(1.5, 24.0), (W - 1.5, 70.0), (108.0, 2.0)]   # the right one moved with the edge
# (x0, y0, x1, y1, side, why[, roles allowed in]): no auto-placed part in these
KEEPOUT_BOXES = [
    (38.5, 27.5, 41.1, 38.5, "F", "screen ribbon in front of the FH12's mouth"),
]
# (x0, y0, x1, y1, side, tag): routing-stage keep-outs (Freerouting and the route tail's patches, joins and A* finish);
# not gate records. The bench converter's sense resistor R74.2 takes the bench output and input returns (6.35 / 5.5 A)
# through gate B's three in-pad vias AND the L1 GND pour round it: route 3 (2026-11-04) ringed the pad with BN_VCC,
# BN_SW2 and BENCH_VIN on L1, cut the pour off, and the south via ran at 1.69 / 1.50 A (0.89 at gate B)
ROUTE_KEEPOUTS = [
    (126.0, 30.5, 130.95, 35.2, "F", "r74_gnd_pour"),
    # U15.2 (the pass-through's ESD GND pin) reaches GND only through the L1 pour to C111.2's GND via west of it, between
    # pins 1 and 3: route 2026-11-14 (gate B 3b4fd0d2) ran PTI_DN up that gap and the pin's pour piece stayed apart to
    # the end; with this box the escape step takes PTI_DN east on L3 and the gap stays pour
    (172.40, 11.20, 173.55, 12.15, "F", "u15_gnd_pour"),
]
# HighSpeed / USB90 lines only on L1 and L3, the two layers beside the solid L2 GND (IPC-2141A impedance check): route 3
# (2026-11-04) put USB lines on L4 / L6 over L5's rail islands, on L7 (signal layers both sides) and on L8
FAST_LAYERS = ("F.Cu", "In2.Cu")
# (x0, y0, x1, y1, side, why): no outer GND pour here (gnd_pour.py); the copper is not needed and the fill pinches
POUR_CUTS = [
    (76.0, 19.9, 79.7, 20.45, "F", "U2's top pin row against R6-R8: a 0.19 mm GND band left six connection_width necks "
                                   "(gate B run 4, 2026-10-30)"),
]
MAX_REACH = 8.0
MAX_REACH_BIG = 20.0
MAX_REACH_BOTTOM = 8.0
TOP_ONLY = set()
SINGLE_SIDED = True
# side-entry connectors: mouth direction at rotation 0 (board frame). JST SH / PH side-entry sockets open on their nail
# (MP) side, KiCad +y, so -y here (the 3D models and the fab outline agree; "+y" had J2 and J7 facing into the board).
# The screen ribbon lies flat over the parts beside it, so its mouth needs only a short clear run.
SIDE_ENTRY = {"j_bat": "-y", "j_lcd": "-y", "j_qw": "-y", "j_pen": "-x", "j_lep": "-y"}
SIDE_ENTRY_DEPTH = {"j_lcd": (2.0, "the screen ribbon lies flat over the parts beside it")}


def stack():
    """8-layer roles (pcbnew ids), cs_core's list 22 stack: playbook rule 9's six layers with two low-speed signal layers
    added under L5. L1 sig + parts | L2 solid GND | L3 sig H | L4 sig V | L5 power islands (3V3 the fill) | L6 sig H
    (new, references L5) | L7 sig V (new, references the L8 GND pour) | L8 sig + rails L5 cannot carry (the old L6)."""
    import pcbnew
    return dict(names={pcbnew.F_Cu: "L1_Top_Signal_Parts", pcbnew.In1_Cu: "L2_GND", pcbnew.In2_Cu: "L3_Signal_H",
                       pcbnew.In3_Cu: "L4_Signal_V", pcbnew.In4_Cu: "L5_Power_Islands", pcbnew.In5_Cu: "L6_Signal_H",
                       pcbnew.In6_Cu: "L7_Signal_V", pcbnew.B_Cu: "L8_Bottom_Signal"},
                gnd_planes=(pcbnew.In1_Cu,), rail_planes={}, power=pcbnew.In4_Cu, power_fill="3V3",
                inner_signal=(pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In5_Cu, pcbnew.In6_Cu),
                canon={"F.Cu": pcbnew.F_Cu, "In1.Cu": pcbnew.In1_Cu, "In2.Cu": pcbnew.In2_Cu, "In3.Cu": pcbnew.In3_Cu,
                       "In4.Cu": pcbnew.In4_Cu, "In5.Cu": pcbnew.In5_Cu, "In6.Cu": pcbnew.In6_Cu, "B.Cu": pcbnew.B_Cu},
                route_layers=("F.Cu", "In2.Cu", "In3.Cu", "In5.Cu", "In6.Cu", "B.Cu"),
                direction={"In2.Cu": "horizontal", "In3.Cu": "vertical", "In5.Cu": "horizontal", "In6.Cu": "vertical"})


def ORDER():
    """Auto-placement order: ICs, connectors and switches first, then the caps anchored to their pins, then the power
    inductors (next to their converters), then the other pin-anchored parts, then those with a spot of their own, then
    the rest round them."""
    import re
    from design import ROLE
    big = [r for r in ROLE if re.match(r"(U|Q|Y|K|J|SW|F|BZ)\d", ROLE[r])]
    ind = [r for r in ROLE if re.match(r"L\d", ROLE[r]) and r in ("l_chg", "l_3v3", "l_vt", "l_bn")]   # power inductors
    pin = [r for r in ROLE if r not in big and isinstance(ANCHOR.get(r, (0,))[0], str)]
    # capacitors before resistors; parts anchored to a big part before those anchored to another passive
    pin.sort(key=lambda r: (ANCHOR[r][0] not in big, not ROLE[r].startswith("C")))
    caps = [r for r in pin if ROLE[r].startswith("C") and ANCHOR[r][0] in big]
    pin = [r for r in pin if r not in caps]
    spot = [r for r in ROLE if r not in big and r in ANCHOR and r not in pin and r not in caps]
    first = big + caps + ind + pin + spot
    return first + [r for r in ROLE if r not in first]


def keepouts(fps=None):
    """Rule areas: [(name, board-frame polygon, [pcbnew copper layer ids])]."""
    return []


def annotate(b, text, K):
    """Silk: the board name and revision, and the socket and header labels (JLC minimum 1.0 mm high, 0.153 mm). User
    drawings: the screen's outline, for the case."""
    import pcbnew
    text(b, "cs_probe rev A", *LABELS["name"], layer=pcbnew.F_SilkS, size=1.0)
    text(b, "COM", LABELS["com"], BANANA_Y - 6.9, layer=pcbnew.F_SilkS, size=1.2)
    text(b, "V/OHM 50V MAX", LABELS["vohm"], BANANA_Y - 6.9, layer=pcbnew.F_SilkS, size=1.0)
    text(b, "mA 2A MAX", LABELS["ma"], BANANA_Y - 6.9, layer=pcbnew.F_SilkS, size=1.0)
    text(b, "VIO 1 2 GND", PROBE_PIN1[0], PROBE_PIN1[1] - 4.5, layer=pcbnew.F_SilkS, size=1.0)
    text(b, "BENCH 0.8-20V", *LABELS["bench"], layer=pcbnew.F_SilkS, size=1.0)
    x0, y0, x1, y1 = SCREEN
    for (ax, ay), (cx, cy) in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
        (kx0, ky0), (kx1, ky1) = K(ax, ay), K(cx, cy)
        s.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(kx0), pcbnew.FromMM(ky0)))
        s.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(kx1), pcbnew.FromMM(ky1)))
        s.SetLayer(pcbnew.Dwgs_User); s.SetWidth(pcbnew.FromMM(0.1)); b.Add(s)
    text(b, "2.0in screen (held by the case)", (x0 + x1) / 2, y1 - 1.5, layer=pcbnew.Dwgs_User, size=1.0)


# 50 ohm microstrip on L1 over L2 (0.0994 mm 3313 prepreg, JLC's calculator, as cs_core): 0.16 mm. USB: 90 ohm pairs,
# 0.2 mm with a 0.15 mm gap (as cs_core). Meter inputs: 0.6 mm clearance to
# everything else (IPC-2221 B2, external uncoated, 31-100 V).
NETCLASSES = {
    # clearance 0.15 as cs_core: 0.5 mm pitch MSOP/VSSOP pads sit 0.15 mm apart (IPC-2221 B2 needs 0.1 mm up to 30 V)
    # PTI_VBUS (2026-11-13, review C2): J3's VBUS ahead of the cut-off FET Q20, the whole pass-through and bench input
    "HighCurrent": dict(rules=dict(track_width=0.8, clearance=0.15, via_diameter=0.8, via_drill=0.4),
                        nets=["PTI_VBUS", "PT_VIN", "PT_VD1", "PT_VD2", "PT_VEF", "PT_VOUT", "MTR_A", "MTR_SHUNT", "GND"]),
    "Power": dict(rules=dict(track_width=0.4, clearance=0.15, via_diameter=0.6, via_drill=0.3),
                  nets=["VBUS_OWN_IN", "VBUS_OWN", "PMID", "VSYS", "VBAT", "VBAT_P", "BAT_CONN", "BAT_F", "VSYS_BB", "3V3", "3V3_S3",
                        "VSYS_VT", "VT_BB", "VIO", "LCD_LEDA", "LCD_LEDK", "BZ_A", "BZ_K", "PTI_SNUB"]),
    "SwitchNode": dict(rules=dict(track_width=0.4, clearance=0.15), nets=["CHG_SW", "BB_L1", "BB_L2", "VT_LX1", "VT_LX2"]),
    "RF50": dict(rules=dict(track_width=0.16, clearance=0.2),          # 0.2 as cs_core: the CC1101's QFN pads
                 nets=["LORA_ANT", "LORA_UFL", "RFDET_UFL", "RFDET_RF", "RFDET_INHI", "CC_RF_P", "CC_RF_N", "CC_RF_JOIN",
                       "CC_RF_F1", "CC_RF_F2", "CC_RF_UFL", "CC_L121"]),
    "USB90": dict(rules=dict(track_width=0.2, clearance=0.15, diff_pair_width=0.2, diff_pair_gap=0.15),
                  nets=["OWN_DP", "OWN_DN", "S3_USB_DP", "S3_USB_DN", "PTI_DP", "PTI_DN", "PT_DP", "PT_DM", "RP_DP",
                        "RP_DM", "RP_USB_DP", "RP_USB_DM"]),
    # OHM_REFN / OHM_SNS_IN (2026-11-13): behind the ohms relay U36 and the sense relay U61, at MTR_V's 113 V if a relay
    # is on with the leads on a live circuit
    "MeterHV": dict(rules=dict(track_width=0.3, clearance=0.6), nets=["MTR_V", "MTR_D1", "OHM_REFN", "OHM_SNS_IN"]),
    "FinePitch": dict(rules=dict(track_width=0.1, clearance=0.1, via_diameter=0.45, via_drill=0.2),
                      nets=["CC_CS_N", "CC_DCOUPL", "CC_GDO0", "CC_GDO2", "CC_RBIAS", "CC_XO1", "CC_XO2"]),
    # the Qwiic / Lepton port supply (U24's switched 3.3 V, up to ~0.2 A at the Lepton's shutter, J8 58 mm from U24):
    # no gate B copper (not a scope rail, like 1V1), but the router lays it as a rail: 0.3 mm on L1 / L6 only
    # (OUTER_ONLY_EXTRA), 0.45 mm vias (board.POWER_CLASSES). The class lives only here, for the router: the .kicad_pro
    # classes are frozen with gate A, so KiCad shows QW_3V3 as Default and the finish stage's layer check gets it from
    # layer_rules_allow.txt ("supply QW_3V3"), which flags it on L3 / L4. Its name misses
    # the rail pattern, so in Default it would go at 0.127 mm on any layer (gate B review 2026-10-26: ~0.15 V drop)
    "Supply": dict(rules=dict(track_width=0.3, clearance=0.13, via_diameter=0.45, via_drill=0.2), nets=["QW_3V3"]),
}
OUTER_ONLY_EXTRA = ("Supply",)

# Freerouting's layer costs (route_fr.layer_costs): L1 and L6 carry the pour-first GND pours, so signals pay double there
# and take L3 (H) / L4 (V) first. The first route at the default costs (2026-10-31) laid 3,500 mm of signal on L1 and
# 2,980 mm on L6 against 915 mm on L3 and 383 mm on L4, cut the pours (39 GND opens, two bench GND returns failed the
# power gate) and left 76 signals open
ROUTE_LAYER_COSTS = {"F.Cu": ("horizontal", 2.0, 3.0), "B.Cu": ("vertical", 2.0, 3.0)}
# Freerouting's automatic neckdown narrowed USB90 lines to 0.15 mm for 1.4 to 3.9 mm in route 4 (2026-11-04: OWN_DN,
# OWN_DP, PTI_DP, RP_DP and S3_USB_DN failed the impedance check, IPC check 6); off, every line keeps its class width
# (each USB90 pin is at least as wide as its 0.2 mm line)
ROUTER_ARGS = ["--router.automatic_neckdown=false"]
DRU_EXTRA = [
    "(rule \"Meter input clearance\" (condition \"A.NetClass == 'MeterHV' && B.NetClass != 'MeterHV'\") "
    "(constraint clearance (min 0.6mm)))",
]

# ---- gate B pre-links (pre_links.py, laid by route_scripted before any router; board frame; widths per segment).
# The HotRod swap (2026-10-26) re-placed the charger, the 3V3 converter, the pass-through and bench paths and the
# battery feed, so their pre-links, fan-out skips and point vias were dropped here; gate B re-lays them for the new
# pins. What stays is the copper of the blocks that did not move: U41 / U42 (VIO), the I/O translators, the RP2350
# and the meter divider.
PRE_LINKS = [
    # R9.1 (charge LED, VSYS) straight down onto the L8 VSYS trunk's north leg under it (the owner 11-02: the patch went west
    # and doubled back 45 degrees to the trunk's east-west run)
    ("VSYS", [("r_chg_led", "1"), (89.782, 16.5)], (0.3,), "F"),
    ("VSYS", [(89.782, 16.5), (90.069, 16.5)], (0.3,), "B"),
    # U42 (VIO INA): GND pin 7 to a via under the package; its IN- node (U42.8, R135.1) to a via there. Both shunt taps
    # are Kelvin legs on R133's inner pad edges (0.15 mm, vias 0.35/0.2) run as a pair on L6 off the L5 VT_BB island, so
    # no load current and no island fan-out via shares them (gate B run 20's review: R134.1 sat on the VT_BB band, and
    # the IN- node reached the L5 VIO band 9 mm from R133: ~13-15 % high)
    ("GND", [("u_vt_ina", "7"), (125.325, 62.301)], (0.2,), "F"),
    ("VIO", [("u_vt_ina", "8"), (124.825, 62.151), (124.525, 61.851)], (0.2, 0.2), "F"),
    ("VIO", [("r_vt_snsn", "1"), (125.575, 60.801), (124.525, 61.851)], (0.2, 0.2), "F"),
    # R133 (VIO shunt) power edges, outer halves only: R133.1's west edge to a via in the L5 VT_BB island; R133.2's east
    # half north through C145.1 to a via on the L5 VIO band (in place of run 20's L6 trunk west to (105.2, 58.0))
    ("VT_BB", [("r_vt_shunt", "1"), (118.835, 68.001)], (0.4,), "F"),                    # R133.1 outer edge -> island via
    ("VIO", [(121.825, 68.001), (121.825, 70.971), (121.295, 71.501)], (0.4,), "F"),        # R133.2 outer half -> VIO band via
    # IN+ (R134.1): R133.1's inner edge up the 0.8 mm pad gap to a via in the L5 3V3 gap north of the island
    # (y 65-66.3), L6 east and south outside the island, up beside R134
    ("VT_BB", [(120.125, 68.001), (120.385, 68.001), (120.385, 70.301)], (0.15,), "F"),      # R133.1 inner edge, north
    ("VT_BB", [(120.385, 70.301), (127.325, 70.301), (127.325, 62.641)], (0.15,), "B"),        # L6 pair, outer leg
    ("VT_BB", [(127.325, 62.641), ("r_vt_snsp", "1")], (0.15,), "F"),                      # up onto R134.1
    # IN-: R133.2's inner edge to a via (antipad in the L5 VT_BB island), L6 inside the IN+ leg (0.4 / 0.35 mm pitch)
    # to the U42.8 / R135.1 sense via
    ("VIO", [(121.045, 68.001), (120.785, 68.001), (120.785, 68.951), (121.135, 69.301)], (0.15,), "F"),   # R133.2 inner edge
    ("VIO", [(121.135, 69.301), (121.735, 69.901), (126.975, 69.901), (126.975, 63.251), (124.525, 63.251), (124.525, 61.851)],
     (0.15,), "B"),                                                                     # L6 pair, inner leg
    # U42.6 (VIO INA supply) north of R134 to its cap C144.1: patched later, it ran by a via pair through the L1 VT_BB
    # pour and cut it in two
    ("3V3", [("u_vt_ina", "6"), (125.825, 65.506), (125.615, 65.716), ("c_vt_ina", "1")], (0.2,), "F"),   # C170 sits north of the pin on 184 x 86
    # U41.8 (VIO converter feedback) east, then north to R126.2 (FB top), before the power copper: gate B run 16's 3V3
    # pour from U41.6 to U42.6 wrapped the pin with no way out at the routers' clearances
    # 184 x 86 (2026-11-01): gate A put R151 (FB top) south-west and R152 (FB bottom) north-west of U43, R153
    # (injection) east past the INA: FB east to a via, north round R156 and west above C166 / C167 to R152.1 (L1)
    ("VT_FB", [("u_vt", "8"), (123.3, 62.401), (123.3, 66.95), (117.95, 66.95), ("r_vt_fbb", "1")], (0.15,), "F"),
    # U41 (VIO converter) caps on L1 before the power copper (gate B run 20's review: C140 / C141 met VOUT and C139 met
    # VIN only through vias and the L5 islands, against TI's 'as close as possible'): VOUT straight north into C140.1,
    # C141.1 diagonally into C140.1; the VIN chain C138.1 - U41.4 - C139.1 (the HF cap), ending on C139.1's pad; GND
    # pin 7 under the body to its via, as run 20's patch drew it (with the L6 VIO trunk gone, fan-out would put it east
    # at (114.2, 57.25), and route_pad finds no path there)
    ("VT_BB", [("u_vt", "1"), (120.585, 63.951)], (0.3,), "F"),                           # U41.1 -> C140.1
    ("VT_BB", [("c_vt_o2", "1"), (118.975, 64.791), (119.595, 64.171), ("c_vt_o1", "1")], (0.4,), "F"),   # C141.1 -> C140.1
    ("VSYS_VT", [("c_vt_in1", "1"), (120.275, 60.591), ("u_vt", "4"), (120.875, 60.901), (121.775, 60.001),
                 ("c_vt_in2", "1")], (0.3,), "F"),                                      # C138.1 -> U41.4 -> C139.1
    ("GND", [("u_vt", "7"), (121.615, 61.901), (121.365, 62.151), (121.365, 62.701), (121.765, 63.101)], (0.25,), "F"),  # U41.7
    # R126.2 (the VT_FB node) east along y 61.01 to R128.2 (injection), and south-west under R133 to R127.1 (FB bottom):
    # both at least 1.1 mm from VT_LX1 / VT_LX2 (the rest of the ~37 kOhm node was left to the router)
    # 184 x 86: from the via down L4 to R151.2 (FB top), clear of VT_LX1 / VT_LX2; R153 (injection, east past the INA
    # and R133's Kelvin legs) is left to the router
    ("VT_FB", [(123.3, 62.401), (123.3, 58.6), (122.413, 57.713), (119.25, 57.713)], (0.15,), "In3"),
    # 184 x 86: U53.22 (GND) is walled in by the VIO link below and C187 / the VIO vias above (gate B run 8: GND reach
    # left it unreached): a diagonal stub north-east to a via in place of pin 21's fan-out via
    ("GND", [("u_la", "22"), (108.125, 57.375), (108.6, 57.85)], (0.2,), "F"),
    ("VT_FB", [(119.25, 57.713), ("r_vt_fbt", "2")], (0.15,), "F"),
    # U41.6 (its 3V3 strap) to U42.6 before the power copper, by the path gate B run 18's join took (east, under U42 on
    # L6, back up beside pin 6): run 19's join failed, and the pour drawn in its place split round U42's pins and left a
    # piece unjoined (a 3V3 open)
    ("3V3", [("u_vt", "6"), (123.565, 61.401), (124.015, 60.951), (124.465, 60.951)], (0.15,), "F"),
    ("3V3", [(124.465, 60.951), (124.765, 60.951), (126.165, 62.351), (126.165, 62.651)], (0.2,), "B"),
    ("3V3", [(126.165, 62.651), (125.965, 62.851), (125.965, 63.551), ("u_vt_ina", "6")], (0.2,), "F"),
    # the I/O translators' 3V3 pins (y 51.6) sit over the L5 PU_RAIL island, so the power join bridges them; its pick
    # varies run to run, and gate B run 7 left U46 alone (DRC open): U46.1 east under its own pins (between them and
    # R181) to U47's decap C155.1, whose via is east of the island
    # 184 x 86 gate B run 8 (2026-11-05): that link ran east under U48's own pins (y 54.75, between them and R206) and
    # walled U48.2 (GND) in, with the IO3_B link round its west side and DIR3 between its rows: GND reach left U48.2
    # with no way to ground. Taking that channel east to R207.2 instead (run 9, gate A 649da99e's link trial) walled
    # IO3_AR in: R206.2 sits straight below U48.3. Now U48.2 drops into the channel and runs west under U48.1 to its
    # own via clear of R205 / R206, U48.1's 3V3 leaves the pad's west side to a via above it and along L8 to a via
    # beside C181.1, and R206.2 -> U48.3 stays free for the short links (straight up, 0.58 mm). Both vias sit in the
    # L5 PU_RAIL island and neck nothing (local_links.via_necks), exact check clean (2026-11-05)
    ("GND", [("u_io3", "2"), (82.475, 54.745), (81.0, 54.745)], (0.15,), "F"),
    ("3V3", [("u_io3", "1"), (81.2, 55.547)], (0.15,), "F"),
    ("3V3", [(81.2, 55.547), (82.002, 54.745), (85.772, 54.745), (85.977, 54.95)], (0.2,), "B"),
    ("3V3", [(85.977, 54.95), ("c_io4_a", "1")], (0.15,), "F"),
    # U47.1 (u_io2) to U46.1 (u_io1) by the path gate B 9c921d2c's join took (y 53.25, 0.3 mm): the IPC re-run's join
    # picked another one that the dangling step then took apart, leaving U47's 3V3 open (gate B 2026-11-03)
    ("3V3", [("u_io2", "1"), (76.9, 55.45), (76.9, 54.15), (76.0, 53.25), (70.34, 53.25), (72.04, 54.95), (72.04, 55.25),
             ("u_io1", "1")],
     (0.3,), "F"),
    # RP2350 U8 (2026-11-04, the owner: no under-body routing where possible): its hand-drawn links are gone. Every pin
    # leaves straight out on the top layer: signals and the uncapped 3V3 pins 64 / 68 by their gate A fan-out vias, the
    # capped supply pins by board.DECAP_LINKS (the decaps sit just outside the via rows, gate A's nudge), XOUT by its own
    # fan-out via (route 4 joined it to R32 under the pin ring), XIN by the scripted crystal router
    # meter divider node MTR_D1 (MeterHV: 0.3 mm track, 0.6 mm to every other class), all on L1 before the power copper.
    # The gate B review (2026-10-26) found C88.1 with one exit: a via window with 0.012 mm margin in the corridor east
    # between C87.1 (MTR_V) and C96.2 (GND), and C96.2's GND fan-out via was sitting in it. R89.1's only way to R88.2 is
    # the 1.75 mm gap between C98.2's GND via and R88.1 (MTR_V), and the fan-out could fill it. So: C88.1 runs SE on one 45
    # between C87.1 and C96.2 (0.12 mm over the margin on each side) to R88.2; R89.1 runs up the west side of R88.1
    # (x 28.05) to R88.2; C87.2 drops straight into R88.2
    ("MTR_D1", [("c_div_t2", "1"), (28.753, 61.593), (30.297, 60.05), ("r_div_t1", "2")], (0.3,), "F"),
    ("MTR_D1", [("r_div_t2", "1"), (30.544, 55.418), (30.544, 58.34), ("r_div_t1", "2")], (0.3,), "F"),
    ("MTR_D1", [("c_div_t1", "2"), (32.502, 60.3), ("r_div_t1", "2")], (0.3,), "F"),
    # ... and C96.2 (the MADC_AIN1 filter cap's GND) gets its via SE of the pad, out of that corridor and clear of R89.1's
    # link. With the links in, the engine's fan-out found no room for C96.2
    ("GND", [("c_madc_ain1", "2"), (28.884, 59.678), (29.432, 59.13)], (0.25,), "F"),
    # ---- gate B after the HotRod swap (gate A b175ebb9, 2026-10-30; the gate A review's gate B list)
    # PT_VIN sense legs (no current: the PD controller U13's VBUS pin, the cut-off controller U58's SRC pin, U17.2 and
    # U10.2), thin (the HighCurrent class's 0.8 mm would not leave those pins; rail nets stay off L3 / L4 even as sense
    # legs: rule 9, check_layer_rules, gate B run 6 had 15 such tracks). 2026-11-13 (review C2): J3's VBUS is PTI_VBUS
    # now and PT_VIN starts at the cut-off FET Q20, so the legs start at the bleed resistor R246.1 by Q5 (C60.1 runs
    # into it on L1): a via north of R246.1, L8 west along y 18.425 (U58.8's via at x 156.2 and U17.2 / U10.2's leg at
    # x 161.1 on it) between the VSYS link (x 107) and the L8 VSYS trunk's column to a via south of the trunk's y 35.7
    # run, then L1 west below L3 and north, west of C56 / C57, to R237.1 (U13's VBUS series resistor, by the PD chip).
    # R51 (the VBUS monitor divider) moved to PTI_VBUS by the cut-off controller
    ("PT_VIN", [("c_bn_vin_sw", "1"), (165.9, 17.8)], (0.2,), "F"),                  # ends inside R246.1
    ("PT_VIN", [("r_ptin_bleed", "1"), (165.6, 18.9)], (0.25,), "F"),
    ("PT_VIN", [(165.6, 18.9), (165.125, 18.425), (156.2, 18.425), (108.5, 18.425), (108.5, 33.4)],
     (0.25, 0.25, 0.15, 0.15), "B"),
    ("PT_VIN", [(108.5, 33.4), (103.9, 33.4), ("r_pd_vbus", "1")], (0.15,), "F"),
    ("PD_VBUS", [("r_pd_vbus", "2"), (103.9, 44.708), ("u_pd", "2")], (0.15,), "F"),
    ("PD_VBUS", [(103.9, 44.708), (103.9, 45.65), ("d_pd_vbus", "1")], (0.15,), "F"),     # the 24 V clamp D47
    # Q19's gate (own USB-C over-voltage switch): Q19.4 is walled in by Q19's drain pad, the VBUS_OWN link to C1 and the
    # ESD clamp U1, so it drops to L4 west of the pin, runs north to a via between U56's pin columns (U56.6) and on to
    # R228 (the gate resistor) by a via south of it (gate A review: a lane for GATE)
    ("OWN_OVP_G", [("q_own_ovp", "4"), (92.506, 14.056)], (0.2,), "F"),
    # 184 x 86 (2026-11-01): the via sits level with U56.6 between the pin columns (the L8 VSYS trunk runs under U56's
    # west side and R228), and R228.1 (now west of U56) leaves U56.6 west and diagonally south-west on L1
    ("OWN_OVP_G", [(92.506, 14.056), (92.506, 21.368), (92.866, 21.728)], (0.2,), "In3"),
    ("OWN_OVP_G", [(92.866, 21.728), ("u_own_ovp", "6")], (0.2,), "F"),
    ("OWN_OVP_G", [("u_own_ovp", "6"), (90.767, 21.728), (89.808, 22.687), ("r_own_ovp_rg", "1")], (0.2,), "F"),
    # TPS63020 U4: the FB pin (boxed in by GND, VOUT and the VINA link) by a via pair joined on L4 to the divider R13 /
    # R14 (gate A review charger-4); VINA (U4.1) east to its cap C195, which the L5 VSYS_BB corridor feeds
    ("FB_3V3", [("u_3v3", "3"), (127.832, 4.974)], (0.15,), "F"),
    ("FB_3V3", [(127.832, 4.974), (127.832, 3.074)], (0.15,), "In3"),
    ("FB_3V3", [(127.832, 3.074), (127.832, 2.339), (129.162, 2.339)], (0.15,), "F"),
    ("FB_3V3", [(127.832, 2.339), (127.032, 2.339)], (0.15,), "F"),
    ("VSYS_BB", [("u_3v3", "1"), (128.452, 3.974)], (0.25,), "F"),
    # Q6 (the bench input switch FET): its gate pin sits beside the BENCH_VIN band at its sources, so it drops to a via
    # west of the pin before the band is drawn
    ("BN_HG", [("q_bn_hs", "4"), (153.834, 19.772)], (0.2,), "F"),
    # LM5175 CSG: R76.1 (the CSG filter's GND end) to R74.2's inner corner, a Kelvin tap off the pour (gate A review
    # bench-1)
    ("GND", [("r_bn_csg", "1"), (129.233, 30.67), (128.933, 30.97), (128.933, 31.37)], (0.2,), "F"),
    # GND pins the pour cannot reach (gate B run 1's GND reach check): U11.7 (pass-through INA226) sits between its 3V3
    # and PT_VOUT pins, so it runs east along its own row into its decap's GND pad C51.2; U18.5 (the battery feed's OV,
    # tied low) is boxed in by pins 4 / 6 and R70 below it, so it drops to a via in the 0.7 mm gap above R70.2
    ("GND", [("u_pt_ina", "7"), ("c_pt_ina", "2")], (0.25,), "F"),
    ("GND", [("u_bn_bat", "5"), (144.703, 6.505)], (0.2,), "F"),
    # gate B run 2's open power pins (all sense or supply pins, no load current), joined before the power copper:
    # U11 (pass-through INA226): its VBUS pin 8 under the body to R50.1 (IN- filter, PT_VOUT side) and a via south of
    # R50, clear of the L6 BENCH_OUT trunk's band (y 46.7-48.7); from there a Kelvin leg on L6 east and north to
    # R48.2's inner (west) edge. R49.1 (IN+ filter, PT_VEF side) on L1 north of C52 and down between C52 and J5 to a via
    # above C59, then L6 south and south-west to a via by R48.1's outer (west) edge (the L6 trunk band is crossed on L1). Run 2's patch ran R49.1 to the PT_VEF link between U11's pin columns, walling pin 8 off its net
    # and reading the link's drop with the shunt's
    ("PT_VOUT", [("u_pt_ina", "8"), (161.753, 48.015), (161.163, 48.605), (161.163, 49.65), ("r_pt_snsn", "1")], (0.15,), "F"),
    ("PT_VOUT", [(161.163, 49.65), (169.253, 49.65), (169.253, 43.25)], (0.15,), "B"),
    ("PT_VOUT", [(169.253, 43.25), ("r_pt_shunt", "2")], (0.15,), "F"),
    ("PT_VEF", [("r_pt_snsp", "1"), (163.663, 52.05), (166.253, 52.05), (166.253, 47.35)], (0.15,), "F"),
    ("PT_VEF", [(166.253, 47.35), (166.253, 44.85), (163.253, 41.85)], (0.15,), "B"),
    ("PT_VEF", [(163.253, 41.85), ("r_pt_shunt", "1")], (0.15,), "F"),
    # U10.15 (OUT sense, PT_VEF) north between Q4's pins and U10.14's via, east under R41 into R48.1 (184 x 86 run 17:
    # its patch found no path)
    # voltage spacing (2026-11-03): 0.25 mm from Q4.2 (PT_FLT_N, 3.3 V) above, so 0.12 mm at y 39.246 over U10.14's
    # via, which moves 0.05 mm south (FANOUT_DROP + PRE_VIAS below)
    ("PT_VEF", [("u_pt_ef", "15"), (161.521, 39.246), (163.846, 39.246), (164.6, 40.0)], (0.12,), "F"),
    ("PT_HG", [("u_pt_ef", "14"), (162.021, 38.827)], (0.15,), "F"),
    # U4.14 (PG_3V3) west and south into its pull-up R15.1 on L1 (184 x 86 run 18: its fan-out via sat in the L5 VSYS_BB
    # corridor and necked it to 0.4 mm); the router picks the net up at R15.1. 2026-11-13 (review C3): R15 stands
    # upright under the pin column and R238 (U4.13's PS/SYNC pull-up, BB_PS: forced PWM unless firmware pulls it low)
    # beside it, 0.6 mm higher, so its pad is 1.06 mm from U4.13 (gate A's escape check: a pin with no fan-out via
    # needs a same-net pad within 1.2 mm); both pins drop straight into their pull-ups, neither takes a fan-out via
    ("PG_3V3", [("u_3v3", "14"), (123.88, 3.974), ("r_3v3_pg", "1")], (0.15,), "F"),
    # 2026-11-14: BB_PS goes on from R238.1 west under R12 (the 0R 1206 link, VSYS -> VSYS_BB; 0.38 mm from its pads) and
    # north beside it to its own via over the L5 3V3 island (PRE_VIAS below). Its pull-up sat in a pocket closed by U4,
    # C10's VSYS_BB pour, PG_3V3's pre-link and gate B's 3V3 feed to R238.2 / R15.2 / R13.1, and every via spot in the
    # pocket lay over the L5 VSYS_BB or VSYS strip, which no other net's via may cross: the router had no way out
    ("BB_PS", [("u_3v3", "13"), (123.45, 4.474), (123.45, 3.21), ("r_bb_ps_pu", "1"), (122.2, 3.21), (121.76, 3.65),
               (119.35, 3.65), (119.35, 5.8)], (0.15,), "F"),
    # 184 x 86 run 20: the scripted router left staircases copper_tidy could not straighten on CC_RF_P, so it is
    # drawn (L4.1 -> C142.1 -> U39.12, 0.16 mm microstrip); RP_XIN's drawn path (under U8's pin ring) went with the
    # RP2350's other under-body links (2026-11-04)
    ("CC_RF_P", [("l_cc_121", "1"), (14.916, 14.665), (14.671, 14.42), ("u_cc", "12")], (0.16,), "F"),
    # C155.2 sits straight above U42.1 (x 67.164): one straight RF line, not the scripted router's dog-leg (the owner 11-02)
    ("RFDET_INHI", [("c_rf_inhi", "2"), ("u_rfdet", "1")], (0.16,), "F"),
    # U10 (pass-through eFuse): VD1 pins 22 / 24 stood apart from pin 4 and C47.2 (run 2: two PT_VD1 pours unjoined);
    # 184 x 86 (2026-11-01): gate A put C46 (VS cap) and C47 beside U10's west pins, so on L1: pin 24 down to its via,
    # pins 24 and 22 each into C46.1 (no bar past pin 23: route 1 left PT_CAP walled in; its via sits between the
    # two legs), on round C47.1's west side into C47.2
    ("PT_VD1", [("u_pt_ef", "24"), (158.55, 34.977), (158.55, 33.527)], (0.2,), "F"),
    ("PT_VD1", [(158.55, 34.977), (157.622, 34.977), ("c_pt_vs", "1")], (0.2,), "F"),
    ("PT_VD1", [("u_pt_ef", "22"), (158.55, 35.977)], (0.2,), "F"),
    # U10.23 (PT_CAP) out between those legs: a via beside the pin, L4 north, a via east of C47.1 (route 1: open)
    ("PT_CAP", [("u_pt_ef", "23"), (158.45, 35.477)], (0.15,), "F"),
    ("PT_CAP", [(158.45, 35.477), (158.2, 35.727), (158.2, 37.377)], (0.15,), "In3"),
    ("PT_CAP", [(158.2, 37.377), ("c_pt_cap", "1")], (0.15,), "F"),
    # U10.5 (PT_OVLO) south-east past pin 4's via to R43.2 (route 1: its lead had no room past the via)
    ("PT_OVLO", [("u_pt_ef", "5"), (162.021, 33.85), (162.846, 33.025), ("r_pt_ov_t", "2")], (0.15,), "F"),
    ("PT_VD1", [(158.55, 35.977), (157.883, 35.977), ("c_pt_vs", "1")], (0.2,), "F"),
    ("PT_VD1", [("c_pt_vs", "1"), (157.622, 36.5), (156.7, 36.5), (156.7, 38.927), ("c_pt_cap", "2")], (0.25,), "F"),
    # R40.1 and R39.1 (the eFuse's ISCP / SET resistors' VD1 ends) onto that line as one feed (the owner 11-02: their two
    # patches ran parallel to U10's VD1 vias). 2026-11-04: the four sense parts stand in a ring (see the end of this
    # file), VD1 at its north-west corner: R40.1 down into R39.1, then west of R39 and south into the line's corner
    ("PT_VD1", [("r_pt_iscp", "1"), ("r_pt_set", "1")], (0.2,), "F"),
    ("PT_VD1", [("r_pt_set", "1"), (156.3, 41.25), (156.3, 39.327), (156.7, 38.927)], (0.25,), "F"),
    # ... and that cluster to pin 4 (with Q2 / R38 on the L1 pour) on L8 from pin 24's via to a via between pin 4
    # and R43
    ("PT_VD1", [(158.55, 33.527), (159.177, 32.9), (161.21, 32.9), (161.75, 33.44)], (0.2,), "B"),
    ("PT_VD1", [(161.75, 33.44), (161.521, 33.669), ("u_pt_ef", "4")], (0.2,), "F"),
    # U56.8 (OVP output sense, VBUS_OWN): run 2's join ringed U56 with VBUS_OWN_IN and cut it off; a via in the gap
    # south of the pin, L6 south past U1 (the OWN USB pair's ESD clamp; x 84.9 keeps the vias clear of the L6 VSYS
    # trunk at x 83.58) to a via in the VBUS_OWN link, on to C1.1
    ("VBUS_OWN", [("u_own_ovp", "8"), (91.966, 19.433)], (0.2,), "F"),
    ("VBUS_OWN", [(91.966, 19.433), (91.966, 15.494)], (0.2,), "B"),
    ("VBUS_OWN", [(91.966, 15.494), ("c_chg_vbus", "1")], (0.6,), "F"),
    # ... and the VBUS_OWN link from Q19's sources west to C1 at 0.6 mm along y 14.1, under U1's pins and north of Q19's
    # gate pin and its via (run 3: the link's hull ran over Q19.4 and the pour split in two there)
    # (the link stops at x 87.225: east of it C9.1, VBAT, sits 0.05 mm off a 0.6 mm track; pin 1 joins pin 2 along the
    # pin row instead)
    ("VBUS_OWN", [(91.966, 15.494), (92.479, 14.981), (94.381, 14.981)], (0.6,), "F"),
    ("VBUS_OWN", [(93.731, 14.981), ("q_own_ovp", "3")], (0.35,), "F"),
    ("VBUS_OWN", [(94.381, 14.981), ("q_own_ovp", "2")], (0.35,), "F"),
    ("VBUS_OWN", [("q_own_ovp", "2"), ("q_own_ovp", "1")], (0.35,), "F"),
    # U56's two VBUS_OWN_IN pins (1, 5; run 3: patches ringed the part and the pour split): pin 5 (with C190 / C191)
    # by a via north of it and L6 east, pin 1 by a via south of it, both on one L6 line at x 87.0 down to Q19's drain
    # via (the vbusin_q19b array via at (87.0, 11.4)); the L6 VSYS trunk at x 83.58 keeps vias off U56's west side
    ("VBUS_OWN_IN", [("u_own_ovp", "5"), (92.066, 23.093)], (0.2,), "F"),
    ("VBUS_OWN_IN", [(92.066, 23.093), (94.066, 23.093), (94.066, 12.371), (94.156, 12.281)], (0.2,), "B"),   # 0.2: x 87.0 passes /BAT_CONN's L6 end
    ("VBUS_OWN_IN", [("u_own_ovp", "1"), (94.066, 19.433)], (0.2,), "F"),
    # battery shunt R11 Kelvin legs to the INA226 U57's filters (run 3: R229.1's VBAT_P and R230.1's VBAT were pours
    # that split or stood apart): IN+ from R11.1's west half by a via in the gap between R11's pads, L6 east, up beside
    # C194 to R229.1; IN- from R11.2's inner edge by a via in the same gap, L6 east north of the IN+ leg and south at
    # x 95.9 to a via under F1.2, up into R230.1
    ("VBAT_P", [(96.483, 22.699), (96.483, 23.399)], (0.15,), "F"),
    ("VBAT_P", [(96.483, 23.399), (102.533, 23.399)], (0.15,), "B"),
    ("VBAT_P", [(102.533, 23.399), (102.833, 23.099), (103.803, 23.099), ("r_bat_snsp", "1")], (0.15,), "F"),
    ("VBAT", [(97.583, 24.799), (97.583, 24.149)], (0.15,), "F"),
    ("VBAT", [(97.583, 24.149), (106.175, 24.149)], (0.15,), "B"),
    ("VBAT", [(106.175, 24.149), (106.175, 24.754), ("r_bat_snsn", "1")], (0.15,), "F"),
    # U57 (battery INA226): VBUS pin 8 by a via north of the pin and L6 north into the L6 VSYS trunk (y 35.665); its GND
    # pin 7 beside it to its own via, so the pour need not squeeze between the VSYS via and pin 6's 3V3 lead
    ("VSYS", [("u_bat_ina", "8"), (106.983, 23.0)], (0.15,), "F"),
    ("VSYS", [(106.983, 23.0), (106.983, 35.665)], (0.15,), "B"),
    ("GND", [("u_bat_ina", "7"), (107.483, 22.883), (107.7, 23.1)], (0.2,), "F"),
    # D3 (J3's TVS): GND pins 1-3 tied to its GND pad 7 on L1, so pin 1's own fan-out via (run 2) no longer sits in the
    # PT_VIN link from D3 to Q5 (it necked the link to 0.5 mm and pushed Q5's island via over its current)
    ("GND", [("d_pt_tvs_in", "3"), ("d_pt_tvs_in", "1")], (0.2,), "F"),
    ("GND", [("d_pt_tvs_in", "2"), ("d_pt_tvs_in", "7")], (0.25,), "F"),
    # D3's PT_VIN pins 4 and 5 joined at the pad width (run 4: the PT_VIN link zone met pin 4 only at its corner, a
    # 0.10 mm connection_width neck)
    ("PT_VIN", [("d_pt_tvs_in", "4"), ("d_pt_tvs_in", "5")], (0.45,), "F"),
    # 184 x 86 gate B: U17.2 (the bench switch's A pin) is hemmed in by its pin row and R61, so its patch found no path;
    # it joins U10.2 (the pass-through switch's A pin, also PT_VIN) north along x 160.544, 0.18 mm between U17's pin column and R43
    # Q2's source pins 1 and 2 joined at the pad width (184 x 86 gate B run 13: the PT_VIN pour left a 0.03 mm2 sliver
    # in the gap under them that KiCad's island removal kept and its DRC counted as an unconnected piece)
    ("PT_VIN", [("q_pt_dio", "1"), ("q_pt_dio", "2")], (0.35,), "F"),
    # route 1 (2026-11-03): that L1 column walled in U17's pins 3-6, so U17.2 now drops to a via east of the pin and
    # L8 runs along x 161.1 (under R60 / R61) to U10.2's via; U10.2 keeps its L1 leg north to that via
    # voltage spacing (2026-11-03): x 160.435 keeps 0.25 mm from R43.1 (PT_OV_SW); U17.2's via west, 0.25 mm from R61.1
    ("PT_VIN", [("u_bn_ef", "2"), (160.55, 26.985)], (0.15,), "F"),
    ("PT_VIN", [(160.435, 31.6), (160.435, 33.95), ("u_pt_ef", "2")], (0.15,), "F"),
    # ... and that pair joins the rest of PT_VIN before the joins run (run 13 left it to a pour that split): L8 south
    # past U17.1's DGATE via to the R51 / U13 sense leg along y 18.425
    ("PT_VIN", [(160.435, 31.6), (161.1, 30.935), (161.1, 18.425)], (0.15,), "B"),
    ("PT_VIN", [(160.55, 26.985), (161.1, 26.435)], (0.15,), "B"),
    # U17's east pins out (route 1 left them walled in): pin 3 to R60.1 and pin 5 to R60.2 on L1, pin 4 (VD1) by a
    # via between them, under the body on L4 to a via beside pin 24's leg; R61.1 round R60's east side to R60.2
    ("BN_OV_SW", [("u_bn_ef", "3"), (160.88, 27.485), (161.5, 28.105), ("r_bn_ov_t", "1")], (0.15,), "F"),
    ("BN_OVLO", [("u_bn_ef", "5"), (160.6, 28.485), (161.576, 29.461), ("r_bn_ov_t", "2")], (0.15,), "F"),
    # voltage spacing (2026-11-03): 0.25 mm below R60.1 (BN_OV_SW, 28.4 V), class clearance above R61.2 (GND)
    ("BN_OVLO", [("r_bn_ov_b", "1"), (161.504, 27.36), (162.4, 27.36), (162.4, 29.756), ("r_bn_ov_t", "2")], (0.12,), "F"),
    ("BN_VD1", [("u_bn_ef", "4"), (160.66, 27.985)], (0.15,), "F"),
    ("BN_VD1", [(160.66, 27.985), (159.9, 27.985), (159.9, 25.15), (159.75, 25.0)], (0.15,), "In3"),
    # U17's south pins: VD1 22 and 24 each into C63.1, CAP (23) by a via between those legs, L3 to a via beside C64.1
    ("BN_VD1", [("u_bn_ef", "22"), (158.165, 24.29), ("c_bn_vs", "1")], (0.15,), "F"),
    ("BN_VD1", [("u_bn_ef", "24"), (159.165, 24.79), (158.89, 24.515), ("c_bn_vs", "1")], (0.15,), "F"),
    ("BN_VD1", [(159.75, 25.0), (159.165, 25.0)], (0.15,), "F"),
    ("BN_CAP", [("u_bn_ef", "23"), (158.665, 25.0)], (0.15,), "F"),
    ("BN_CAP", [(158.665, 25.0), (157.865, 24.2), (157.4, 24.2)], (0.15,), "In2"),
    ("BN_CAP", [(157.4, 24.2), (156.548, 24.2)], (0.15,), "F"),
    # U10.19 (CS-, PT_VD2) Kelvin to R38.2: on 184 x 86 the switch FETs sit 7.6 mm east of U10 and no join found a way;
    # a via south-west of R38.2, L6 west along y 37.5 under U10's top row, a via north-west of U10.19
    ("PT_VD2", [("r_pt_ef_sns", "2"), (168.097, 34.248), (167.3, 34.248)], (0.2,), "F"),
    # (route 1: along y 37.5 it took U10.12's only via spot, so PT_FLT_N stayed open; now along y 36.4)
    ("PT_VD2", [(167.3, 34.248), (167.3, 35.5), (166.4, 36.4), (159.94, 36.4), (158.989, 37.351), (158.989, 38.151)], (0.2,), "B"),
    ("PT_VD2", [(158.989, 38.151), (159.333, 37.807), ("u_pt_ef", "19")], (0.2,), "F"),
    # ... and CS-'s two filter caps (C45.2, C44.2: the sense ring's south-east corner, straight above that via) down
    # into it on L1 (run 16: their pour piece stood 0.64 mm off U10.19's; 2026-11-04: before the ring, by a via and L8)
    ("PT_VD2", [("c_pt_iscp", "2"), ("c_pt_csp", "2"), (158.989, 38.151)], (0.2,), "F"),
    # the screen ribbon J15 (184 x 86 gate B: the LEDA patch ringed J15 and cut LEDK off): LEDA (pin 10) east between
    # C162 and C161, then north-east to R141.2; LEDK (pin 11) by a via east of its pad, L8 east (supply class: not L3), a via east of Q17.3;
    # the two decaps' 3V3 pins, whose fan-out vias give way, from J15.9 (C161) and a via east of C162.1
    ("LCD_LEDA", [("j_lcd", "10"), (54.2, 33.725), (57.192, 36.717), ("r_lcd_leda", "2")], (0.15,), "F"),
    ("LCD_LEDK", [("j_lcd", "11"), (52.75, 33.225)], (0.2,), "F"),
    ("LCD_LEDK", [(52.75, 33.225), (57.375, 33.225), (58.35, 32.25)], (0.2,), "B"),
    ("LCD_LEDK", [(58.35, 32.25), ("q_lcd_bl", "3")], (0.2,), "F"),
    ("3V3", [("j_lcd", "9"), (53.57, 34.225)], (0.25,), "F"),
    ("3V3", [("c_lcd_hf", "1"), (54.083, 32.907), (54.24, 32.75)], (0.25,), "F"),
]
# pads whose connection is fixed above (PRE_LINKS) or by board.py's point vias: no fan-out via of their own
FANOUT_SKIP = [("u_vt", "6"),
               ("u_vt", "7"), ("r_vt_shunt", "1"), ("r_vt_shunt", "2"),  # U41.7 and R133's edges: PRE_LINKS / PRE_VIAS
               ("r_vt_snsp", "1"), ("r_vt_snsn", "1"),                    # U42's Kelvin legs: no island via on them
               ("c_madc_ain1", "2"),                                       # C96.2: its GND via is the pre-link's
               ("r_bn_csg", "1"), ("r_bn_cs", "1"),                        # the LM5175 CS / CSG Kelvin taps
               ("u_pt_ina", "7"), ("u_bn_bat", "5"),                       # GND pins joined by PRE_LINKS
               ("u_pt_ina", "8"), ("r_pt_snsp", "1"), ("r_pt_snsn", "1"),  # U11's sense legs (PRE_LINKS)
               ("u_pt_ef", "24"), ("u_own_ovp", "8"), ("u_bat_ina", "7"), ("u_bat_ina", "8"),
               ("d_pt_tvs_in", "1"), ("d_pt_tvs_in", "2"), ("d_pt_tvs_in", "3"),
               ("u_own_ovp", "1"), ("u_own_ovp", "5"), ("r_bat_snsp", "1"), ("r_bat_snsn", "1")]
# gate A fan-out vias gate B drops (board frame; pre_links.lay removes each with its stubs). U4.14's PG_3V3 via (it sat
# in the L5 VSYS_BB corridor, a 0.4 mm neck) is no longer made at all: U4.13 / U4.14 are in FANOUT_SKIP since
# 2026-11-13 and PG_3V3 leaves on L1 to R15.1 (the PG_3V3 pre-link).
# U2.11's TS via sat in R7.1 (same net, a via in a small pad: IPC check 1): since the 2026-11-04 fan-out (no via in a
# same-net pad) U2.11 gets no via at all, and gate B's local links lay TS from U2.11 to R7.1 on L1
FANOUT_DROP = [("PT_HG", (162.021, 38.877))]

PRE_VIAS = [("GND", (125.325, 62.301)), ("VIO", (124.525, 61.851)),
            ("VSYS", (89.782, 16.5)),                                # R9.1 down to the L8 VSYS trunk
            ("BB_PS", (119.35, 5.8), (0.35, 0.2)),                   # U4.13's PS/SYNC out of its pocket (PRE_LINKS)
            ("GND", (108.6, 57.85), (0.35, 0.2)),                       # U53.22 (184 x 86)
            ("VT_FB", (123.3, 62.401), (0.35, 0.2)), ("VT_FB", (119.25, 57.713), (0.35, 0.2)),   # 184 x 86: the FB node
            ("GND", (121.765, 63.101), (0.5, 0.25)),                 # U41.7's via, north-east of the body (run 20's spot)
            ("VT_BB", (118.835, 68.001), (0.5, 0.25)), ("VIO", (121.295, 71.501), (0.5, 0.25)),   # R133's power edges to L5
            ("VT_BB", (120.385, 70.301), (0.35, 0.2)), ("VT_BB", (127.325, 62.641), (0.35, 0.2)),  # IN+ leg, off the island
            ("VIO", (121.135, 69.301), (0.35, 0.2)),                 # IN- leg down to L6 (antipad in the VT_BB island)
            ("3V3", (124.465, 60.951), (0.35, 0.2)), ("3V3", (126.165, 62.651), (0.35, 0.2)),
            ("3V3", (81.2, 55.547), (0.35, 0.2)), ("3V3", (85.977, 54.95), (0.35, 0.2)),   # U48.1's 3V3 under on L8
            ("GND", (81.0, 54.745), (0.35, 0.2)),                                            # U48.2's own GND via
            ("GND", (29.432, 59.13), (0.45, 0.2)),            # C96.2's GND via, SE of the pad, out of the MTR_D1 corridor (C88.1)
            ("PT_VIN", (165.6, 18.9), (0.35, 0.2)),
            ("PT_VIN", (108.5, 33.4), (0.35, 0.2)),                                         # the PT_VIN sense legs
            ("OWN_OVP_G", (92.506, 14.056), (0.35, 0.2)), ("OWN_OVP_G", (92.866, 21.728), (0.35, 0.2)),               # Q19's gate on L4
            ("FB_3V3", (127.832, 4.974), (0.35, 0.2)), ("FB_3V3", (127.832, 3.074), (0.35, 0.2)),     # U4's FB pair
            ("BN_HG", (153.834, 19.772), (0.35, 0.2)),               # Q6's gate
            ("GND", (144.703, 6.505), (0.35, 0.2)),                   # U18.5 (OV tied low), above R70.2
            ("PT_VOUT", (161.163, 49.65), (0.35, 0.2)),
            ("PT_VOUT", (169.253, 43.25), (0.35, 0.2)),                 # U11's IN- / VBUS Kelvin leg to R48.2
            ("PT_VEF", (166.253, 47.35), (0.35, 0.2)), ("PT_VEF", (163.253, 41.85), (0.35, 0.2)),   # IN+ leg to R48.1
            ("PT_VD1", (158.55, 33.527), (0.35, 0.2)), ("PT_VD1", (161.75, 33.44), (0.35, 0.2)),  # U10.24 to C47.2
            ("VBUS_OWN", (91.966, 19.433), (0.35, 0.2)), ("VBUS_OWN", (91.966, 15.494), (0.35, 0.2)),  # U56.8 to C1.1
            ("VSYS", (106.983, 23.0), (0.35, 0.2)),     # U57.8 to the L6 trunk
            ("GND", (107.7, 23.1), (0.35, 0.2)),                    # U57.7
            ("VBUS_OWN_IN", (92.066, 23.093), (0.35, 0.2)),
            ("VBUS_OWN_IN", (94.066, 19.433), (0.35, 0.2)),             # U56.5 / U56.1 to Q19's drain on L6
            ("VBAT_P", (96.483, 23.399), (0.35, 0.2)), ("VBAT_P", (102.533, 23.399), (0.35, 0.2)),    # R11 IN+ leg
            ("VBAT", (97.583, 24.149), (0.35, 0.2)), ("VBAT", (106.175, 24.149), (0.35, 0.2)),      # R11 IN- leg
            # (the six PT_VIN island vias round Q5 and Q2 went on 2026-11-13: PT_VIN has no L5 island since review C2 and
            # C10, the 7.6 A from the cut-off FET Q20 to the two input FETs Q2 and Q5 runs on L1 only, board.POWER_LINKS)
            ("PT_VIN", (160.435, 31.6), (0.35, 0.2)), ("PT_VIN", (160.55, 26.985), (0.35, 0.2)),
            ("PT_HG", (162.021, 38.827), (0.35, 0.2)),              # U10.14's fan-out via 0.05 mm south (PT_VEF above)
            ("PT_CAP", (158.45, 35.477), (0.35, 0.2)), ("PT_CAP", (158.2, 37.377), (0.35, 0.2)),
            ("BN_VD1", (160.66, 27.985), (0.35, 0.2)), ("BN_VD1", (159.75, 25.0), (0.35, 0.2)),
            ("BN_CAP", (158.665, 25.0), (0.35, 0.2)), ("BN_CAP", (157.4, 24.2), (0.35, 0.2)),                                                 # U17.2 / U10.2 to the sense leg
            ("PT_VD2", (167.3, 34.248), (0.35, 0.2)), ("PT_VD2", (158.989, 38.151), (0.35, 0.2)),    # U10.19 Kelvin (the sense caps' via went with their ring, 2026-11-04)
            ("LCD_LEDK", (52.75, 33.225), (0.35, 0.2)), ("LCD_LEDK", (58.35, 32.25), (0.35, 0.2)),   # J15.11 to Q17.3
            ("3V3", (54.24, 32.75), (0.35, 0.2))]                                                    # C162.1


# ---------------------------------------------------------------- spread to 184 x 86 (the owner 2026-11-01)
# The 8-layer route left 110 opens, nearly all at fine-pitch IC pins with no room for a via (the inner layers were
# empty). The owner: "Please have a look at making the board slightly larger to allow you to have a better Fan out and
# vias ... start it on the slightly larger board, drop vias as the mapping identifies before the power routing
# stage". Every spot above is in the 170 x 80 frame; here each hand-placed part's spot is scaled from the lower-left
# corner (x 184/170, y 86/80), so every gap between parts grows by about 8 %, and the parts that sit on an edge (the
# sockets, plugs, holes, buttons and the S3 module's antenna edge) keep their distance to that edge. The auto-placed
# parts are placed again round them, after each fine-pitch IC's fan-out vias are reserved (board.FANOUT_AT_PLACEMENT,
# engine fanout_ic.py). Gate B's hand coordinates (PRE_LINKS, PRE_VIAS, board.py's corridors, trunks, links and via
# arrays) were rewritten once into the 184 x 86 frame with frame_map() (each point moved with its nearest hand-placed
# part); points beside parts the auto-placer moved are checked when gate B is rebuilt.
W0, H0 = W, H
W, H = 184, 86
_SX, _SY = W / W0, H / H0
EDGE_SNAP = {"h1": "LB", "h2": "RB", "h3": "LT", "h4": "RT", "j_bat": "B", "j_usb": "B", "j_lep": "B", "u_s3": "B",
             "j_bench": "R", "j_pt_in": "R", "j_pt_out": "R", "j_com": "T", "j_vohm": "T", "j_ma": "T", "j_probe": "T",
             "j_rf_ant": "T", "j_pen": "T", "j_qw": "T", "sw_up": "L", "sw_ok": "L", "sw_down": "L", "sw_back": "L"}


def _spread(x, y, edge=""):
    nx, ny = x * _SX, y * _SY
    if "L" in edge:
        nx = x
    if "R" in edge:
        nx = x + (W - W0)
    if "B" in edge:
        ny = y
    if "T" in edge:
        ny = y + (H - H0)
    return round(nx, 3), round(ny, 3)


MOVE = {}                                  # role: (dx, dy) of every hand-placed part
for _d in (PLACE, PINNED):
    for _r, _v in list(_d.items()):
        _nx, _ny = _spread(_v[0], _v[1], EDGE_SNAP.get(_r, ""))
        MOVE[_r] = (_nx - _v[0], _ny - _v[1])
# a compact functional group (at most RIGID_MM across: the CC1101 and its RF match, the RF detector, the LoRa module,
# the charger, the converters, the RP2350 and its crystal) moves as one block by its centre's move, so its layout and
# RF chains keep their shape; the large groups (bench, probe strip, pass-through, meter) spread part by part
RIGID_MM = 34.0


def _groups():
    from design import ROLE as _ROLE, PARTS as _PARTS
    g = {}
    for _r in MOVE:
        if _r in _ROLE and _ROLE[_r] in _PARTS:
            g.setdefault(_PARTS[_ROLE[_r]]["group"], []).append(_r)
    return g


RIGID_GROUPS, _RIGID_BOX = [], {}
for _g, _rs in _groups().items():
    _pts = [(PLACE.get(_r) or PINNED.get(_r))[:2] for _r in _rs]
    _xs, _ys = [p_[0] for p_ in _pts], [p_[1] for p_ in _pts]
    if max(_xs) - min(_xs) <= RIGID_MM and max(_ys) - min(_ys) <= RIGID_MM:
        RIGID_GROUPS.append(_g)
        _c = ((max(_xs) + min(_xs)) / 2, (max(_ys) + min(_ys)) / 2)
        _m = _spread(*_c)
        for _r in _rs:
            if _r not in EDGE_SNAP:
                MOVE[_r] = (_m[0] - _c[0], _m[1] - _c[1])
        _RIGID_BOX[_g] = (min(_xs) - 1.0, min(_ys) - 1.0, max(_xs) + 1.0, max(_ys) + 1.0, MOVE[_rs[0]] if _rs[0] not in EDGE_SNAP
                          else (_m[0] - _c[0], _m[1] - _c[1]))
# a part of a large group that sits inside a rigid group's block (the RP2350's 1V1 output cap) moves with that block
_grp_of = {r_: g_ for g_, rs_ in _groups().items() for r_ in rs_}
for _r in MOVE:
    if _grp_of.get(_r) in RIGID_GROUPS or _r in EDGE_SNAP:
        continue
    _v = PLACE.get(_r) or PINNED.get(_r)
    for _g, (_x0, _y0, _x1, _y1, _mv) in _RIGID_BOX.items():
        if _x0 <= _v[0] <= _x1 and _y0 <= _v[1] <= _y1:
            MOVE[_r] = _mv
            break
# a hand-placed cap or crystal anchored to another hand-placed part's pin moves with that part, so every pin-anchor
# gap stays as approved
for _ in range(4):
    for _r in MOVE:
        _a = ANCHOR.get(_r)
        if _a and isinstance(_a[0], str) and _a[0] in MOVE and _r not in EDGE_SNAP and _r.startswith(("c_", "y_")):
            MOVE[_r] = MOVE[_a[0]]
for _d in (PLACE, PINNED):
    for _r, _v in list(_d.items()):
        _d[_r] = (round(_v[0] + MOVE[_r][0], 3), round(_v[1] + MOVE[_r][1], 3)) + tuple(_v[2:])
_OLD = {r: (v[0] - MOVE[r][0], v[1] - MOVE[r][1]) for r, v in list(PLACE.items()) + list(PINNED.items())}


def frame_map(x, y):
    """A 170 x 80 point moved with the nearest hand-placed part (its old spot)."""
    r = min(_OLD, key=lambda k: (_OLD[k][0] - x) ** 2 + (_OLD[k][1] - y) ** 2)
    return round(x + MOVE[r][0], 3), round(y + MOVE[r][1], 3)


for _r, _v in list(ANCHOR.items()):
    if not isinstance(_v[0], str):
        ANCHOR[_r] = _spread(_v[0], _v[1]) + tuple(_v[2:])
for _g, _v in list(GROUP_SEED.items()):
    GROUP_SEED[_g] = _spread(_v[0], _v[1])


def _box(bx):
    cx, cy = frame_map((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2)
    hw, hh = (bx[2] - bx[0]) / 2, (bx[3] - bx[1]) / 2
    return (round(cx - hw, 3), round(cy - hh, 3), round(cx + hw, 3), round(cy + hh, 3)) + tuple(bx[4:])


KEEPOUT_BOXES = [_box(b_) for b_ in KEEPOUT_BOXES]
POUR_CUTS = [_box(b_) for b_ in POUR_CUTS]
FIDUCIALS = [_spread(1.5, 24.0, "L"), _spread(W0 - 1.5, 70.0, "R"), _spread(108.0, 2.0, "B")]
_sc = _spread((SCREEN[0] + SCREEN[2]) / 2, (SCREEN[1] + SCREEN[3]) / 2)     # the panel keeps its size
SCREEN = (_sc[0] - 26.0, _sc[1] - 18.0, _sc[0] + 26.0, _sc[1] + 18.0)
BANANA_Y = PLACE["j_com"][1]
PROBE_PIN1 = frame_map(*PROBE_PIN1)
LABELS = {"name": _spread(48.0, 1.6, "B"), "com": PLACE["j_com"][0], "vohm": PLACE["j_vohm"][0],
          "ma": PLACE["j_ma"][0], "bench": frame_map(W0 - 7.0, 59.6)}


# ---------------------------------------------------------------- U19's FB divider (2026-11-04)
# gate B's local links (local_links.py) left BN_VOUT open at R80, the FB divider's top resistor: it had its FB pad toward
# U19's VOUT pins (12-14), so FB's link from pin 11 wrapped round R80's VOUT pad and walled it in. R80 turns 180 in place
# (VOUT pad west toward pin 14, FB pad east toward FB's link). (Board frame: KiCad x - 20.0, 106.0 - KiCad y.)
PLACE["r_bn_fb_t"] = (142.032, 37.514, 0, "F")

# ---------------------------------------------------------------- U19's BOOT2 via spot (2026-11-04)
# gate A's link trial (pcb.py link-trial) left BN_BOOT2 open: pin 20's only way out is west on L1 between the HG2 and
# LG2 fan-out vias, and its boot cap C82 sits inside SW2's copper (local_links' SW2 link wraps its BOOT2 pad), so
# BOOT2 has to drop through a signal via beside pin 20. There was no spot for one: the 0.5 mm hole-to-hole rule keeps
# it 0.31 mm west of the via column, where the VCC cap C80's pad (0.25 mm voltage spacing to BOOT2) stood. C80 moves
# 0.3 mm west (VCC pad 1.62 mm from pin 23, limit 2.0 at a fanned IC), C82 0.2 mm west to keep its courtyard clear.
# (Board frame: KiCad x - 20.0, 106.0 - KiCad y; both were auto-placed there by their ANCHOR before.)
PLACE["c_bn_vcc"] = (131.504, 34.264, 90, "F")
PLACE["c_bn_boot2"] = (129.724, 35.652, 180, "F")

# ---------------------------------------------------------------- U10's current-sense parts in a ring (2026-11-04)
# gate A's link trial left both PT_CSP links open: R39 (RSET, VD1 to CS+), R40 (RISCP, VD1 to ISCP), C44 (CS+ to CS-)
# and C44's twin C45 (ISCP to CS-) stood in two rows with the VD1 feed between them, so CS+ and ISCP each had to cross
# it to reach its cap; ISCP went round R39 and walled R39's CS+ pad in, with no room for a via. In a ring the nets meet
# at its corners, each part between its two nets, and every link stays on L1: VD1 north-west (one feed down the west
# side, as before), ISCP north-east (out east and south to pin 18's via), CS- south-east (straight down into U10.19's
# via), CS+ south-west (south between C47 and that drop, to pin 20). (Board frame: KiCad x - 20.0, 106.0 - KiCad y;
# all four were auto-placed by their ANCHOR before; C44 stays 0.4 mm from R39.2, C45 0.5 mm from R40.2, limit 4.)
PLACE["r_pt_iscp"] = (157.43, 42.26, 0, "F")       # R40 north side: VD1 west, ISCP east
PLACE["c_pt_iscp"] = (158.989, 41.78, 270, "F")    # C45 east side: ISCP top, CS- bottom
PLACE["c_pt_csp"] = (158.509, 40.23, 0, "F")       # C44 south side: CS+ west, CS- east
PLACE["r_pt_set"] = (156.92, 40.74, 270, "F")      # R39 west side: VD1 top, CS+ bottom

# ---------------------------------------------------------------- the charger's BATSNS link on L1 (2026-11-04)
# gate B's local links left CHG_BATSNS open: U2's pin 10 sits between TS (pin 11) and CE (pin 9), so BATSNS and TS
# both leave north through the 0.9 mm gap between R7 and R8 (TS on its west side) and turn east above R8; TS's
# thermistor TH1 stood south of that run and BATSNS's 0R R231 north of it, so the two had to cross, and a via in the
# pocket would have necked the VBAT strip on L5 (with pin 12's and pin 7's fan-out vias beside it). R231 now stands
# upright just east of R8 (BATSNS pad on top, VBAT pad down over the VBAT strip) and TH1 upright north of it (TS pad
# at the bottom), so BATSNS takes the lower lane east and TS the upper; D2 moves 0.3 mm north to give the two lanes
# room (1.05 mm between R8 and D2's pads). Same parts, values and nets. (Board frame: KiCad x - 20.0, 106.0 - KiCad y;
# TH1 was in the charger cell at (86.905, 22.719, 0), R231 and D2 auto-placed by their ANCHOR.)
PLACE["r_batsns"] = (86.2, 22.47, 270, "F")      # R231: BATSNS pad north, VBAT pad south
PLACE["th_bat"] = (86.4, 25.1, 90, "F")          # TH1: TS pad south, GND pad north
PLACE["d_qon"] = (83.417, 25.975, 90, "F")       # D2: 0.3 mm north of its anchored spot
# the parts round them stay where gate A 2e6fdc83 had them (their ANCHOR would re-place them round the moved three):
# C192, D1, R110, R228, R9, TP1
PLACE["c_own_ovp_dvdt"] = (89.081, 24.79, 180, "F")
PLACE["d_chg"] = (89.521, 20.488, 90, "F")
PLACE["r_lep_miso"] = (84.646, 28.964, 90, "F")
PLACE["r_own_ovp_rg"] = (89.706, 23.197, 90, "F")
PLACE["r_chg_led"] = (89.782, 17.785, 90, "F")
PLACE["tp_qon"] = (80.456, 25.747, 0, "F")
# BATSNS and TS laid first, in fixed lanes (the link trial's A* put BATSNS up the middle of the 0.91 mm R7/R8 gap and
# left TS no lane): TS up the gap's west side and east at y 24.05 into TH1.1, BATSNS up its east side and east at
# y 23.6 under TH1.1 into R231.1; 0.175 mm from the GND pads R7.2 and R8.2 (GND needs 0.17 here), 0.26 mm apart.
PRE_LINKS += [
    ("CHG_BATSNS", [("u_chg", "10"), (84.155, 21.6), (84.385, 21.83), (84.385, 23.4), (84.585, 23.6), (85.95, 23.6),
                    (86.2, 23.35), ("r_batsns", "1")], (0.15,), "F"),
    ("TS", [("r_ts2", "1"), (83.975, 21.959), (83.975, 23.8), (84.225, 24.05), (86.175, 24.05), ("th_bat", "1")],
     (0.15,), "F"),
]

# ---------------------------------------------------------------- the RP2350's crystal line on L1 (2026-11-05)
# No copper under an IC's body (board.NO_UNDER_BODY; the owner 2026-11-04: "please dont route underbody where possible. All
# ICs can be routed ontop, it might just need some of the supporting components nudged outward"). XIN (U8 pin 30, west
# row) leaves west between XOUT's fan-out via (pin 31, 0.4 mm south) and pin 29's IOVDD decap link, and C26 (that
# decap, nudged out of the via rows) stood across the lane 1.5 mm out: the scripted crystal router's only way to Y1
# was 4 mm north along the inner ends of the west pins under the body and out at the corner. C26 now stands just
# north of the lane, upright with its 3V3 pad down (pad box 1.3 mm from pin 29, limit 2.0), clear of R32's courtyard
# and LINK_SCK's fan-out via, so XIN runs straight west on L1. C25 (pin 24's decap, just north) goes 0.15 mm north
# and 0.06 mm west of its nudged spot so the two courtyards clear (they overlapped 0.13 mm); its pads keep 0.21 mm
# from DIR7's and DIR5's fan-out vias (pad box 1.26 mm from pin 24). R32 (XOUT's 1k) is held at its nudged spot:
# the nudge pushed it west only to make room for C25. Same parts, values and nets.
PINNED.pop("c_rp_io3", None)
PLACE["c_rp_io3"] = (69.04, 40.97, 90, "F")       # C26: 3V3 pad south (40.49), GND pad north (41.45)
PINNED.pop("c_rp_io2", None)
PLACE["c_rp_io2"] = (69.076, 42.897, 90, "F")     # C25: 3V3 pad south (42.417), GND pad north (43.377)
PINNED.pop("r_rp_xout", None)
PLACE["r_rp_xout"] = (68.015, 42.506, 270, "F")   # R32: as gate A 44d292f7 had it (XOUT pad north, XTAL2 south)

# ---------------------------------------------------------------- C50 off the pass-through USB pair (2026-11-05)
# PT_DP and PT_DM run from U14's east pins (7, 8: the TS3USB221A mux) to U16's west pins (1, 3: the J4 data clamp),
# 2.8 mm apart, and C50 (R48's 1 uF output cap) stood between them: route 4 left both open (HAND_FINISH rows 16 and 17)
# and gate A 649da99e's link trial could not lay either on L1. C50 now stands just north of the R48.2 -> J4.A9 run,
# upright with its PT_VOUT pad down on that run (pad box 0.68 mm east of R48.2, anchor limit 2.5) and its GND pad
# up, between R48 (0.08 mm courtyard gap), J4 (1.2 mm) and U16 (0.13 mm). Same part, value and nets; board.py's
# R48-C50 power link follows it. (Board frame: KiCad x - 20.0, 106.0 - KiCad y; it was at (171.873, 45.202, 90).)
PINNED.pop("c_pt_out", None)
PLACE["c_pt_out"] = (172.6, 41.0, 90, "F")        # C50: PT_VOUT pad south (40.225), GND pad north (41.775)

# ---------------------------------------------------------------- C59 off the mux's west via rows (2026-11-05)
# U14's west pins (1-4: PTI_DP, PTI_DN, RP_DP, RP_DM) now take fan-out vias (board.FANOUT_NETS_ADD), straight out west
# in two staggered rows 0.55 and 1.15 mm past the pad centres, and C59 (U14's 3V3 decap) stood on both rows in front of
# pins 1 and 2: the route preview of gate B run 16 left PTI_DN walled in there. Only 0.9 mm lies between U14's
# courtyard and the XT30's (J5) to the north, too little for an 0402, so C59 moves to U14's north-west corner, north of
# the via rows and west of U14's courtyard, its 3V3 pad east toward pin 10 (pad box 1.45 mm from pin 10, anchor limit
# 1.5; the lead runs north off pin 10, outside the body, then west), its GND pad west. Same part, value and nets. (It was
# at (167.629, 45.906, 180).)
PLACE["c_pt_mux"] = (167.6, 47.35, 180, "F")      # C59: 3V3 pad east (168.08), GND pad west (167.12)

# ---------------------------------------------------------------- two INA226 sense pins boxed in on L1 (2026-11-05)
# With no new copper under an IC's body (board.NO_UNDER_BODY), gate A 649da99e's link trial left two sense links open:
# - U20 (bench INA226): its east row runs VBUS (pin 8, BN_OUT1), IN- (9, BN_SNSN) and IN+ (10, BN_SNSP) north to R89 /
#   R88 / C94, so 8 and 9 each have to cross the pins after them, and the IN- link's via took the only spot east of
#   pin 8. Each now leaves east to its own via: pin 8's 0.3 mm off the pin ends (0.27 mm from U20.7's GND pad and C93.2,
#   the 28.4 V pad gap is 0.25), pin 9's 0.78 mm north-east of it (hole to hole 0.7); the vias' inner-layer legs to
#   R89.1 and R89.2 / C94.2 are gate B's local links.
# - C52.2 (PT_SNSN, the pass-through INA226's IN- filter cap) sits over the L8 BENCH_OUT trunk (no via) and inside the
#   PT_VEF link that wraps C52: it now runs west between R49's two pads into R50.2, on L1, 0.12 mm wide there (0.18 mm
#   to each pad; PT_VEF and PT_SNSP sit within 50 mV of it and need 0.17 with the margin), 0.15 mm elsewhere.
PRE_LINKS += [
    ("BN_OUT1", [("u_bn_ina", "8"), (138.45, 60.845)], (0.15,), "F"),
    ("BN_SNSN", [("u_bn_ina", "9"), (138.695, 61.345), (138.9, 61.55)], (0.15,), "F"),
    ("PT_SNSN", [("c_pt_sns", "2"), (164.854, 50.952), (162.593, 50.952), ("r_pt_snsn", "2")], (0.15, 0.12, 0.15), "F"),
]
PRE_VIAS += [("BN_OUT1", (138.45, 60.845), (0.35, 0.2)), ("BN_SNSN", (138.9, 61.55), (0.35, 0.2))]

# ---------------------------------------------------------------- the bench shunt R86's Kelvin legs (2026-11-05)
# design.py: R86 "Kelvin at its pads" (the INA240 U24 for the current loop, the INA226 U20 for the readings). Gate B
# left all four sense pins on R86's two nets unjoined (U24.1 IN- and R89.1 on BN_OUT1, U24.8 IN+ and R88.1 on BN_VOUT),
# and the routing stage's power joins took the nearest copper of each net: run 16's route preview joined R89.1 (U20's
# IN- filter) to the BN_OUT1 link 9 mm east of R86.2 (about 1 mOhm of the 6.35 A output path, ~10 % high at full
# current) and left U24.1 open. Each leg now leaves its shunt pad from the inner corner (R86.2 north-west, R86.1
# north-east, outside the BN_OUT1 / BN_VOUT link outlines, so no load current shares it), 0.15 mm on L1, and the
# INA226's filter legs carry on from U24's pins (U24.1 by L8 to R89.1, U24.8 by L8 to R88.1). Paths from power_join's
# A* on gate B run 16's board (the two link zones kept as obstacles); pre_links' exact check passes on runs 16 and 17,
# with no new DRC error and every island neck at least 1.0 mm on run 17's.
PRE_LINKS += [
    ("BN_OUT1", [(126.95, 50.7), (126.95, 51.415), (132.0, 56.465), (132.7, 56.465), ("u_bn_isns", "1")], (0.15,), "F"),
    ("BN_VOUT", [(122.0, 50.7), (122.0, 51.415), (127.85, 57.265), (136.85, 57.265), (137.55, 56.565), (137.65, 56.565),
                 ("u_bn_isns", "8")], (0.15,), "F"),
    ("BN_OUT1", [("u_bn_isns", "1"), (132.819, 56.518), (132.569, 56.768), (131.519, 56.768)], (0.15,), "F"),
    ("BN_OUT1", [(131.519, 56.768), (135.069, 60.318), (135.069, 62.618)], (0.15,), "B"),
    ("BN_OUT1", [(135.069, 62.618), (135.369, 62.918), (135.369, 63.268), ("r_bn_snsn", "1")], (0.15,), "F"),
    ("BN_VOUT", [("u_bn_isns", "8"), (137.769, 58.637)], (0.15,), "F"),
    ("BN_VOUT", [(137.769, 58.637), (137.969, 58.837), (137.969, 60.737), (137.819, 60.887), (137.819, 63.387),
                 (137.269, 63.937)], (0.15,), "B"),
    ("BN_VOUT", [(137.269, 63.937), (137.569, 64.237), (137.819, 64.237), ("r_bn_snsp", "1")], (0.15,), "F"),
]
PRE_VIAS += [("BN_OUT1", (131.519, 56.768), (0.35, 0.2)), ("BN_OUT1", (135.069, 62.618), (0.35, 0.2)),
             ("BN_VOUT", (137.769, 58.637), (0.35, 0.2)), ("BN_VOUT", (137.269, 63.937), (0.35, 0.2))]

# ---------------------------------------------------------------- the RP2350's USB pair out of U8 (2026-11-05)
# With no new copper under U8's body (board.NO_UNDER_BODY), DM (pin 66) and DP (pin 67) can only leave east, and that
# lane was shut: pin 68's 3V3 fan-out via (81.62, 38.634) stood 0.125 mm from DP's line (USB90 needs 0.15), pins 64's
# and 68's vias left room for one pair via between them, and C36.2's GND via (fanout2's fine search, 83.807, 38.17)
# closed the way past C36. Gate A 649da99e's link trial left DM open; route 4 had laid both under the body. Now pin
# 68's via moves 0.18 mm east and 0.07 mm north (FANOUT_DROP + PRE_VIAS; pin 69's 3V3 lane still runs into it), DM
# drops into its own via just south of its lane (0.72 mm from pin 64's via), DP runs straight east on L1 and through
# C36's pad gap (0.225 mm to each pad) to a via just past C36, and C36.2 takes its GND via east of the pad
# (FANOUT_SKIP). The two vias' legs on L3 (the fast layer under L2) to R36 / R35 are gate B's and the router's. The
# exact clearance check and the via neck check are clean on the link trial board.
PRE_LINKS += [
    ("3V3", [("u_rp", "68"), (81.734, 38.634), (81.8, 38.7)], (0.14,), "F"),
    ("RP_USB_DM", [("u_rp", "66"), (81.536, 37.834), (81.62, 37.75)], (0.2,), "F"),
    ("RP_USB_DP", [("u_rp", "67"), (82.0, 38.234), (82.111, 38.345), (83.75, 38.345)], (0.2,), "F"),
    ("GND", [("c_rp_vreg_avdd", "2"), (83.75, 39.12)], (0.25,), "F"),
]
PRE_VIAS += [("3V3", (81.8, 38.7), (0.35, 0.2)), ("RP_USB_DM", (81.62, 37.75), (0.35, 0.2)),
             ("RP_USB_DP", (83.75, 38.345), (0.35, 0.2)), ("GND", (83.75, 39.12), (0.45, 0.2))]
FANOUT_DROP += [("3V3", (81.62, 38.634))]
FANOUT_SKIP += [("c_rp_vreg_avdd", "2")]

# ---------------------------------------------------------------- C31 (pin 10's DVDD decap) to pin 10 (2026-11-05)
# C31 stands just north of U8's north fan-out rows with its GND pad straight above pin 10's via, so on L1 the 1V1 pad
# is walled in: the corridor up from pin 10's via (between LA12_A's and LA11_A's vias, 0.45 mm) ends 0.22 mm under
# C31.2, and every other way in passes between two vias 0.37 mm apart. Gate B run 10's local links left it (the only
# one of 398). Now C31.1 leaves north on L1 to its own via 0.53 mm above C31.2, and a leg runs straight down that
# corridor into pin 10's via (0.15 mm to each via beside it) on L8, the bottom layer (it was L4 until gate B run 13's
# layer check: 1V1 is a supply rail, never on an inner signal layer, rule 9). The via sits in L5's 3V3 island and necks
# nothing (the via neck check); the exact clearance check is clean on gate B runs 10 and 13's boards.
PRE_LINKS += [
    ("1V1", [("c_rp_dv0", "1"), (77.193, 46.9), (76.693, 47.4), (76.195, 47.4)], (0.15,), "F"),
    ("1V1", [(76.195, 47.4), (76.195, 45.259)], (0.15,), "B"),
]
PRE_VIAS += [("1V1", (76.195, 47.4), (0.35, 0.2))]

# ---------------------------------------------------------------- IO2_B from R170 to U47 over L4 (2026-11-05)
# R170.1 (IO2's pull-down) is walled off from U47.4's copper on L1 by U47's DIR2 link (U47.5 north, east and down into
# R204.1), and gate B run 11's local links found the L1 way at 0.12 mm right round R204: 11 mm for a 4.3 mm pair, and
# the ring, with U47.4's own link west and south of R204, shut R204.2 (DIR2's GND pull-down pad) off from the pour, so
# gate B stopped on its ground reach check. Now R170.1 drops into its own via just west of the pad and an L4 (V) leg
# runs south and in at 45 degrees to U47.4's fan-out via (0.25 mm from C179's GND via). The via sits in L5's 3V3
# island and necks nothing (the via neck check); the exact clearance check is clean, and with the ring gone R204.2
# lies inside the L1 GND fill on gate B run 11's board.
PRE_LINKS += [
    ("IO2_B", [("r_p2_pd", "1"), (79.1, 60.979)], (0.15,), "F"),
    ("IO2_B", [(79.1, 60.979), (79.1, 58.496), (78.613, 58.009)], (0.15,), "In3"),
]
PRE_VIAS += [("IO2_B", (79.1, 60.979), (0.35, 0.2))]

# ---------------------------------------------------------------- four power pads gate B left open (2026-11-05)
# Gate B runs 11 and 12 stopped on seven unconnected power pads. Three were the engine's (C29's decap lead, laid after
# the short links had taken its lane, and the GND pins U17.13 and U18.13, which its ground check missed: playbook
# 6535b25); these four had no way in once the power pass ran ("no path" / "no target" in gate B's power patch), so
# they are laid first. Each is checked with the exact clearance check and the via neck check (clean, no necks) on gate
# B run 12's board before its short links:
# - U18.2 (VSYS, the bench LM74900's A pin): BN_BAT_VD1's short link runs across the ends of U18's pins 1 to 4 and
#   walls it in. It now runs south past U18.1's DGATE fan-out via and in at 45 degrees to D8.2 (VSYS), on L1.
# - U28.5 (QW_3V3, the Qwiic ESD clamp's VBUS): boxed in by the SDA and SCL flow-through leads. It now leaves east to
#   its own via, crosses on L8 at 45 degrees to a via just south of J7.2 and comes up into J7.2 (QW_3V3).
# - R126.1 (MTR_SHUNT, the motor ADC's Kelvin leg): the power join's only target was the nearest MTR_SHUNT copper,
#   24.5 mm east, and it found no path. It now drops into a via west of the pad, runs straight east on L8 (23.75 mm,
#   it carries only the ADC input current) to a via just west of R119.1 and comes up into the shunt pad itself.
# - C110.1 (QW_3V3 at U30, the Lepton SPI buffer's VCC, a few mA; on the switched Qwiic rail so the buffer is off with
#   the port): U30's pin and C110 were an island the power pass found no way out of. The power join's A* (L8 preferred,
#   escape boxes, island keep-outs) found this L8 path to C106.1 (U26's output cap), 89 mm with two vias, about 0.22 ohm
#   at 0.2 mm on 1 oz (1 mV at 5 mA); the way to U26.5 ran under U26's body (board.NO_UNDER_BODY).
PRE_LINKS += [
    ("VSYS", [("u_bn_bat", "2"), (143.203, 6.234), ("d_bn_bat_start", "2")], (0.25,), "F"),
    ("QW_3V3", [("u_qw_esd", "5"), (164.05, 76.696)], (0.3,), "F"),
    ("QW_3V3", [(164.05, 76.696), (161.662, 79.084)], (0.3,), "B"),
    ("QW_3V3", [(161.662, 79.084), ("j_qw", "2")], (0.3,), "F"),
    ("MTR_SHUNT", [("r_madc_ain1", "1"), (26.45, 57.429)], (0.2,), "F"),
    ("MTR_SHUNT", [(26.45, 57.429), (50.25, 57.429)], (0.2,), "B"),
    ("MTR_SHUNT", [(50.25, 57.429), (51.696, 57.429)], (0.2,), "F"),       # ends inside R119.1 (centre y 57.405)
    ("QW_3V3", [("c_lep_buf", "1"), (87.215, 32.168), (87.715, 32.668)], (0.2,), "F"),
    ("QW_3V3", [(87.715, 32.668), (112.115, 57.068), (127.315, 57.068), (141.115, 70.868), (159.515, 70.868)],
     (0.2,), "B"),
    ("QW_3V3", [(159.515, 70.868), (160.268, 70.868)], (0.2,), "F"),        # ends inside C106.1 (centre y 70.968)
]
PRE_VIAS += [("QW_3V3", (164.05, 76.696), (0.45, 0.2)), ("QW_3V3", (161.662, 79.084), (0.45, 0.2)),
             ("MTR_SHUNT", (26.45, 57.429), (0.45, 0.2)), ("MTR_SHUNT", (50.25, 57.429), (0.45, 0.2)),
             ("QW_3V3", (87.715, 32.668), (0.45, 0.2)), ("QW_3V3", (159.515, 70.868), (0.45, 0.2))]

# ---------------------------------------------------------------- two 3V3 pads gate B run 19 left open (2026-11-05)
# - U37.13 (the ADS1220's DVDD, 3V3): AVDD's L5 island round U37.12, C125.1 and C126.1 is a cluster rectangle, and
#   pin 13 sits between pin 12 and C126.1, so the rectangle covers it. The fan-out's 3V3 via under the pin landed in
#   that island and touched no 3V3 (playbook fanout2 now refuses such a spot), and the L1 way to C127.1 (its decap,
#   north-west) is shut by C126 and pins 15's and 16's fan-out vias. Now pin 13 drops into a via just north of the pin
#   row (0.34 mm from the AVDD pads), an L8 leg runs north and at 45 degrees to a via under C127.1's lead, and C127.1
#   comes up into that via on L1, which sits in L5's 3V3 fill outside the AVDD island. The ADC's digital supply is a
#   few hundred uA. The first via perforated the AVDD island and necked it to 0.45 mm (gate B run 20), so that cluster
#   has no island now (board.ISLAND_CLUSTER_SKIP) and both vias meet L5's 3V3 fill; the L8 leg is the decap's own link.
# - R34.2 (the RP2350 RUN pull-up's 3V3 end): RUN's short link from R34.1 to C42.1 (the RUN cap) cuts R34.2's L1 pour
#   piece off from the 3V3 pour, and the decap GND vias round C19, C32 and C42 left it no via room (gate B's group
#   join: 38 spots over the 3V3 fill, none clear). Now it drops straight south into its own via, laid first.
# Clearance on the gate A board: 0.31 mm or more to every other net (C42.2, C19.2 and the AVDD pads nearest).
PRE_LINKS += [
    ("3V3", [("u_madc", "13"), (23.18, 60.02)], (0.2,), "F"),
    ("3V3", [(23.18, 60.02), (23.18, 61.138), (21.498, 62.82)], (0.2,), "B"),
    ("3V3", [("c_madc_dvdd", "1"), (21.498, 62.82)], (0.25,), "F"),
    ("3V3", [("r_rp_run", "2"), (68.024, 36.55)], (0.25,), "F"),
]
PRE_VIAS += [("3V3", (23.18, 60.02), (0.35, 0.2)), ("3V3", (21.498, 62.82), (0.45, 0.2)),
             ("3V3", (68.024, 36.55), (0.45, 0.2))]
FANOUT_SKIP += [("u_madc", "13"), ("c_madc_dvdd", "1"), ("r_rp_run", "2")]
# AVDD at U37 has no L5 island since gate B run 20 (board.ISLAND_CLUSTER_SKIP), so C126.1 (the 100 nF) gets no island
# via; it joins C125.1 straight east on L1, north of pin 13's via (0.35 mm clear), ending inside C125.1 (centre y 60.69)
PRE_LINKS += [("AVDD", [("c_madc_avdd_hf", "1"), (23.739, 60.669)], (0.25,), "F")]

# ---------------------------------------------------------------- review corrections (2026-11-13)
# The schematic review's corrections (C1 to C16, the review doc's "Corrections before the order"; netlist 0d77118, 660
# parts) added 45 parts and moved four. Each new part takes a hand spot below, found on a what-if placement of the frozen
# gate A 71fe55d5 board (no courtyard overlap, every high-voltage pad 0.82 mm or more from other nets' pads); every
# part not named here keeps its 11-04 spot.
# - USB-C IN (C2): the cut-off FET Q20 sits between J3 and the two input FETs, drains facing J3's VBUS pads, so the
#   7.6 A (C10) runs on L1 only, J3 -> Q20 -> Q2 / Q5 (board.POWER_LINKS); PT_VIN has no L5 island any more. D3 (the
#   TVS2200) now clamps PT_VIN behind the cut-off, so it moves from J3 to the PT_VIN plaza by Q2 / C43. Q20's gate
#   parts (C199, R233, C200) sit by its gate pin; its controller U58 and the parts round it (the OV divider, the two
#   LM4040s, the EN lands R250 / R251, R51 the VBUS monitor divider, now on PTI_VBUS) sit west of Q5 / Q6 where the
#   bench switch's parts left room, and the clamp D46 with the snubber R236 / C201 sits in the free strip south of
#   them; J3's VBUS reaches them on L8 (1.2 mm, surge current only). R246 (the PT_VIN bleeder) sits by C60.
# - Meter (sense relay): U61 between the V/Ohm and mA jacks, its LED resistor and pull-down by its LED pins, R249 by
#   the ohms relay U36's OHM_REFN pin and R123 under it (R123 moved: it now hangs off OHM_SNS_IN). OHM_SNS_IN runs from
#   U61.3 to R249 on L4 (113 V net: MeterHV class).
# - C5 / C6: the I2C switch U59, its pull-ups, the reset parts and the watchdog U60 in the free top-right corner by the
#   Qwiic socket; each expander's second supply cap at its VCCI pin; the reset diode D48 by the S3's EN resistor.
# - C3: R238 (U4.13 PS/SYNC pull-up) and R15 (PG pull-up) upright under U4's west pin column; U4's input cap C10
#   0.4 mm north to make room for R238 within 1.2 mm of its pin (U4.13 has no fan-out via spot). 2026-11-14: BB_PS on
#   from R238.1 under R12 to its own via (PRE_LINKS), and TP2 (PG_3V3's test pad) 2.27 mm west, to leave gate B's 3V3
#   feed room to pass under R12 south of BB_PS and take its via west of BB_PS's.
# - C7 / C9: the discharge FET Q21 and the two PTCs under the BN_OUT1 band; C207 beside Q15 across the uA shunt.
# - U13's VBUS series resistor R237 and its 24 V clamp D47 at the PD chip.
for _r in ("d_pt_tvs_in", "r_pt_mon_t", "r_ohm_sns", "r_3v3_pg"):
    PINNED.pop(_r, None)
PLACE.update({
    # USB-C IN corner
    "q_pti_ovp": (172.385, 21.5, 270, "F"), "c_pti_ovp_gs": (170.2, 18.68, 180, "F"),
    "r_pti_ovp_gs": (170.2, 17.2, 180, "F"), "c_pti_ovp_dvdt": (172.4, 17.2, 0, "F"),
    "d_pt_tvs_in": (165.35, 26.3, 0, "F"), "r_ptin_bleed": (165.6, 16.9, 270, "F"),
    # the cut-off controller U58 and its parts
    "u_pti_ovp": (153.9, 16.75, 0, "F"), "r_pti_en_b": (150.98, 17.35, 270, "F"), "r_pti_en": (149.38, 17.35, 90, "F"),
    "c_pti_ovp_cap": (153.9, 13.9, 0, "F"), "c_pti_ovp_vs": (157.2, 13.9, 0, "F"),
    "r_pti_ovp_vs": (156.7, 11.35, 90, "F"), "r_pti_ov_b": (159.05, 17.075, 0, "F"),
    "r_pti_ov_t": (159.05, 15.475, 180, "F"), "d_pti_ref2": (162.6, 15.475, 180, "F"),
    "d_pti_ref1": (162.6, 11.9, 180, "F"), "r_pt_mon_t": (153.6, 10.5, 180, "F"),
    # clamp and snubber
    "d_pti_tvs": (157.75, 3.1, 180, "F"), "r_pti_snub": (157.6, 7.45, 180, "F"), "c_pti_snub": (152.4, 7.3, 270, "F"),
    # bench: uA-range cap, output discharge
    "c_bn_rng": (142.6, 51.5, 180, "F"), "th_bn_dis1": (135.2, 46.3, 270, "F"), "th_bn_dis2": (136.95, 46.3, 270, "F"),
    "q_bn_dis": (136.1, 42.75, 90, "F"), "r_bn_dis_pd": (136.1, 40.2, 0, "F"),
    # meter sense relay
    "u_ohm_sns_sw": (45.755, 66.95, 90, "F"), "r_ohm_sns_led": (42.3, 63.6, 0, "F"), "r_ohm_sns": (45.12, 56.413, 180, "F"),
    "r_ohm_sns_hold": (48.47, 58.2, 270, "F"), "r_ohm_sns_en_pd": (40.2, 64.0, 180, "F"),
    # I2C switch, reset and watchdog at the top right
    "u_i2c_mux": (171.5, 75.5, 0, "F"), "c_i2c_mux": (174.4, 79.2, 0, "F"), "r_exp_rst_pu": (168.6, 79.2, 0, "F"),
    "c_exp_rst": (168.6, 80.4, 0, "F"), "tp_exp_rst": (166.4, 80.5, 0, "F"), "r_s3_sda_pu": (177.6, 77.2, 0, "F"),
    "r_s3_scl_pu": (177.6, 76.15, 0, "F"), "c_exp2_vcci": (171.4, 72.15, 0, "F"), "r_qwa_sda_pu": (167.0, 69.6, 0, "F"),
    "r_qwa_scl_pu": (167.0, 68.4, 0, "F"), "u_wd": (181.0, 66.5, 180, "F"), "c_wd": (179.86, 64.1, 0, "F"),
    "r_wd_kick_pd": (179.86, 69.3, 90, "F"), "c_exp_vcci": (90.2, 35.75, 0, "F"), "d_exp_rst": (47.0, 9.6, 180, "F"),
    # single parts
    "r_bb_ps_pu": (122.8, 2.7, 270, "F"), "r_3v3_pg": (123.88, 2.1, 270, "F"),
    "c_3v3_in1": (122.682, 5.274, 270, "F"),       # C10 0.4 mm north (was y 4.874), out of R238's way
    "tp_pg3v3": (115.9, 4.722, 0, "F"),             # TP2 2.27 mm west (was x 118.169): room for the 3V3 feed's via
    "d_pd_vbus": (102.6, 46.0, 180, "F"), "r_pd_vbus": (103.9, 42.0, 90, "F"),
})
# Every other part holds its gate A 71fe55d5 spot exactly (held_71fe55d5.json, read from that frozen board; the 45
# new spots above were checked round them on a what-if copy). Left to the auto-placer, the parts round the new ones
# took other spots: 24 in the first trial (U29 and U31 found none; four pinned decaps of fanned ICs, C57 and C128 to
# C130, placed again round changed fan-out vias), and 9 more once those 24 were held (R12, the 3V3 link, among them)
for _r, _v in _json.load(open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "held_71fe55d5.json"))).items():
    if _r not in PLACE:
        PLACE[_r] = tuple(_v)
# gen_pcb puts the PINNED parts after the PLACE ones: a role in both would go back to its reference spot (61 of them
# are not where gate A left them: placed again round a fan-out, or nudged out of its via rows)
for _r in [r for r in PINNED if r in PLACE]:
    PINNED.pop(_r)
# pin anchors: the caps for the pin check (all 1.2 mm or less from their pins but C200, 2.9 mm from Q20's gate pin
# behind C199), and the passives for the fan-out, which gives an IC pin no via when its net's other pads are all on
# two-pad parts anchored to that IC (U58 gets none: its pins join their parts on L1 below)
ANCHOR.update({
    "c_pti_ovp_vs": ("u_pti_ovp", "5"), "c_pti_ovp_cap": ("u_pti_ovp", "4"), "c_pti_ovp_gs": ("q_pti_ovp", "4"),
    "c_pti_ovp_dvdt": ("q_pti_ovp", "4", 3.0), "c_pti_snub": ("r_pti_snub", "2"), "c_i2c_mux": ("u_i2c_mux", "16"),
    "c_wd": ("u_wd", "5"), "c_exp_vcci": ("u_exp", "1"), "c_exp2_vcci": ("u_exp2", "1"),
    "c_exp_rst": ("r_exp_rst_pu", "1"), "c_bn_rng": ("q_bn_byp", "5"),
    "r_pti_en": ("u_pti_ovp", "1"), "r_pti_en_b": ("u_pti_ovp", "1"), "r_pti_ovp_vs": ("u_pti_ovp", "5"),
    "r_pti_ov_t": ("u_pti_ovp", "7"), "r_pti_ov_b": ("u_pti_ovp", "7"), "r_bb_ps_pu": ("u_3v3", "13"),
    "r_pti_ovp_gs": ("q_pti_ovp", "4"), "d_pti_ref2": ("r_pti_ov_t", "1"), "d_pti_ref1": ("d_pti_ref2", "1"),
    "r_pti_snub": ("d_pti_tvs", "1"), "r_ptin_bleed": ("c_bn_vin_sw", "1"), "d_pt_tvs_in": ("q_pt_dio", "1"),
    "r_exp_rst_pu": ("u_i2c_mux", "3"), "r_s3_sda_pu": ("u_i2c_mux", "15"), "r_s3_scl_pu": ("u_i2c_mux", "14"),
    "r_qwa_sda_pu": ("u_qw_i2c", "3"), "r_qwa_scl_pu": ("u_qw_i2c", "2"), "r_wd_kick_pd": ("u_wd", "4"),
    "d_exp_rst": ("r_s3_en", "2"), "tp_exp_rst": ("c_exp_rst", "1"), "r_pd_vbus": ("u_pd", "2"),
    "d_pd_vbus": ("u_pd", "2"), "th_bn_dis1": ("q_bn_dis", "3"), "th_bn_dis2": ("q_bn_dis", "3"),
    "r_bn_dis_pd": ("q_bn_dis", "1"), "r_ohm_sns_led": ("u_ohm_sns_sw", "1"), "r_ohm_sns_en_pd": ("r_ohm_sns_led", "1"),
    "r_ohm_sns_hold": ("u_ohm_sw", "3"), "r_ohm_sns": ("r_ohm_sns_hold", "2"), "r_pt_mon_t": ("r_pti_ovp_vs", "1"),
})
# The hand copper of the corrections (gate B pre-links, each checked exactly and locked; board frame):
# - J3's GND pins into a column of three 0.6 / 0.3 mm vias each at x 174.55 (clear of the L8 PTI_VBUS run), C200's
#   GND end into the south column; J3's data pins tied A6-B6 west of the pad row and B7-A7 east of it (0.18 mm to the
#   pads between; the router takes each pair on from there).
# - Q20's gate: pin 4 south into C199, C199 on at 45 degrees to a via above C200, R233 into C200 on L1; the via runs on
#   L8 along y 17.855 (0.4 mm from the PTI_VBUS run, 0.35 mm from the PT_VIN sense row) to a via east of U58.6.
#   U58.8 (SRC) to a via on the PT_VIN sense row; R233.2 into C199.2 (PT_VIN).
# - PTI_VBUS on L8 from two vias at Q20's drain to two vias between D46.1 and R236.1 (1.2 mm: surge current only, no
#   DC path), the two pads joined on L1; R51, R232 and D44's VBUS pins on L1 into R236.1. The snubber's mid node on
#   L1 (1.0 mm).
# - U58's cluster on L1: EN (R250, R251, pin 1), VS (R232, C197, C198, pin 5, and R250's VS end round the south side
#   of C198 along y 12.26), CAP (pin 4 to C198), OV (pin 7, R235, R234), the reference string (R234, D45, D44).
# - Meter: U61.4 into J10's MTR_V lug, U36.3 (OHM_REFN) into R249.1, and OHM_SNS_IN from U61.3 by a via, L4 south
#   along x 47.025 (L8 there carries the MTR_SHUNT leg) and a via to R249.2 and R123.1 (0.3 mm, MeterHV).
# - Bench: the two PTCs' BN_OUT1 ends into the BN_OUT1 band, their other ends and Q21's drain together (0.4 mm: the
#   discharge pulse, 1.2 A at 20 V); C207.1 into the BN_OUT1 band; C207.2 by two vias and L8 (1.0 mm, along y 53.5
#   past Q15's gate via) to the BENCH_OUT trunk's start.
PRE_LINKS += [
    ("GND", [("j_pt_in", "A1"), (174.55, 18.25), (174.55, 16.65)], (0.6,), "F"),
    ("GND", [("j_pt_in", "A12"), (174.55, 24.75), (174.55, 26.35)], (0.6,), "F"),
    ("GND", [("c_pti_ovp_dvdt", "2"), (174.3, 17.2), (174.55, 17.45)], (0.25,), "F"),
    ("PTI_DP", [("j_pt_in", "A6"), (174.8, 21.25), (174.8, 22.25), ("j_pt_in", "B6")], (0.2,), "F"),
    ("PTI_DN", [("j_pt_in", "B7"), (176.81, 20.75), (176.81, 21.75), ("j_pt_in", "A7")], (0.2,), "F"),
    ("PTI_OVP_G", [("q_pti_ovp", "4"), (170.96, 18.9)], (0.2,), "F"),                   # ends inside C199.1
    ("PTI_OVP_G", [("c_pti_ovp_gs", "1"), (171.8, 17.855)], (0.2,), "F"),
    ("PTI_OVP_G", [(171.8, 17.855), (171.8, 17.3)], (0.2,), "F"),                       # ends inside C200.1
    ("PTI_OVP_G", [("r_pti_ovp_gs", "1"), ("c_pti_ovp_dvdt", "1")], (0.2,), "F"),
    ("PTI_OVP_G", [(171.8, 17.855), (156.6, 17.855), (156.6, 16.425)], (0.2,), "B"),
    ("PTI_OVP_G", [("u_pti_ovp", "6"), (156.6, 16.425)], (0.2,), "F"),
    ("PT_VIN", [("r_pti_ovp_gs", "2"), (169.69, 18.5)], (0.2,), "F"),                    # ends inside C199.2
    ("PT_VIN", [("u_pti_ovp", "8"), (155.5, 17.725), (156.2, 18.425)], (0.2,), "F"),
    ("PTI_VBUS", [(173.15, 19.35), (173.15, 16.75), (166.5, 16.75), (160.6, 10.85), (160.6, 5.0)], (1.2,), "B"),
    ("PTI_VBUS", [(160.6, 4.0), (160.6, 6.0)], (1.0,), "F"),                            # D46.1 to R236.1
    ("PTI_VBUS", [("r_pt_mon_t", "1"), (156.2, 10.5)], (0.2,), "F"),                     # ends inside R232.1
    ("PTI_VBUS", [("r_pti_ovp_vs", "1"), (159.25, 10.4375), (160.5625, 9.125), (160.5625, 8.5)], (0.3,), "F"),
    ("PTI_VBUS", [("d_pti_ref1", "1"), (163.5375, 10.3), (160.5625, 10.3), (160.5625, 9.125)], (0.2,), "F"),  # R232's link
    ("PTI_SNUB", [("c_pti_snub", "1"), (154.6375, 8.775)], (1.0,), "F"),                # ends inside R236.2
    ("PTI_OVP_EN", [("r_pti_en", "2"), ("r_pti_en_b", "1"), (151.43, 17.725), ("u_pti_ovp", "1")], (0.2,), "F"),
    ("PTI_OVP_VS", [("r_pti_ovp_vs", "2"), (156.7, 13.625), ("c_pti_ovp_vs", "1"), ("c_pti_ovp_cap", "2")], (0.25,),
     "F"),
    ("PTI_OVP_VS", [("u_pti_ovp", "5"), (155.0375, 14.3)], (0.25,), "F"),               # ends inside C198.2
    ("PTI_OVP_VS", [("r_pti_en", "1"), (149.38, 12.8), (149.9175, 12.2625), ("r_pti_ovp_vs", "2")], (0.2,), "F"),
    ("PTI_OVP_CAP", [("u_pti_ovp", "4"), (152.7625, 14.2)], (0.25,), "F"),              # ends inside C198.1
    ("PTI_OVP_OV", [("u_pti_ovp", "7"), ("r_pti_ov_b", "1"), ("r_pti_ov_t", "2")], (0.2,), "F"),
    ("PTI_OVP_X", [("r_pti_ov_t", "1"), ("d_pti_ref2", "3"), (162.5875, 15.475), ("d_pti_ref2", "2")], (0.2,), "F"),
    ("PTI_OVP_M", [("d_pti_ref1", "3"), (162.5875, 11.9), ("d_pti_ref1", "2"), ("d_pti_ref2", "1")], (0.2,), "F"),
    ("MTR_V", [("u_ohm_sns_sw", "4"), (43.985, 69.6), (42.6, 69.6)], (0.3,), "F"),       # ends inside J10's lug
    ("OHM_REFN", [("u_ohm_sw", "3"), (48.2, 58.93)], (0.3,), "F"),                       # ends inside R249.1
    ("OHM_SNS_IN", [("u_ohm_sns_sw", "3"), (47.025, 71.6)], (0.3,), "F"),
    ("OHM_SNS_IN", [(47.025, 71.6), (47.025, 57.345), (48.47, 55.9)], (0.3,), "In3"),
    ("OHM_SNS_IN", [(48.47, 55.9), ("r_ohm_sns_hold", "2")], (0.3,), "F"),
    ("OHM_SNS_IN", [("r_ohm_sns_hold", "2"), (47.5955, 56.413), ("r_ohm_sns", "1")], (0.3,), "F"),
    ("BN_OUT1", [("th_bn_dis1", "1"), (135.2, 48.6)], (0.4,), "F"),                      # into the BN_OUT1 band
    ("BN_OUT1", [("th_bn_dis2", "1"), (136.95, 48.6)], (0.4,), "F"),
    ("BN_DIS_D", [("th_bn_dis1", "2"), (136.1, 45.475), ("th_bn_dis2", "2")], (0.4,), "F"),
    ("BN_DIS_D", [("q_bn_dis", "3"), (136.1, 45.475)], (0.4,), "F"),
    ("BN_OUT1", [("c_bn_rng", "1"), (144.075, 49.8)], (1.0,), "F"),                      # into the BN_OUT1 band
    ("BENCH_OUT", [("c_bn_rng", "2"), (141.125, 53.5)], (1.0,), "F"),
    ("BENCH_OUT", [(140.8, 53.5), (150.8, 53.5), (150.8, 51.292)], (1.0,), "B"),         # to the BENCH_OUT trunk
]
PRE_VIAS += [("GND", (174.55, 18.25), (0.6, 0.3)), ("GND", (174.55, 17.45), (0.6, 0.3)),
             ("GND", (174.55, 16.65), (0.6, 0.3)), ("GND", (174.55, 24.75), (0.6, 0.3)),
             ("GND", (174.55, 25.55), (0.6, 0.3)), ("GND", (174.55, 26.35), (0.6, 0.3)),
             ("PTI_OVP_G", (171.8, 17.855), (0.35, 0.2)), ("PTI_OVP_G", (156.6, 16.425), (0.35, 0.2)),
             ("PT_VIN", (156.2, 18.425), (0.35, 0.2)),
             ("PTI_VBUS", (172.75, 19.35), (0.6, 0.3)), ("PTI_VBUS", (173.55, 19.35), (0.6, 0.3)),
             ("PTI_VBUS", (160.2, 5.0), (0.6, 0.3)), ("PTI_VBUS", (161.0, 5.0), (0.6, 0.3)),
             ("OHM_SNS_IN", (47.025, 71.6), (0.35, 0.2)), ("OHM_SNS_IN", (48.47, 55.9), (0.35, 0.2)),
             ("BENCH_OUT", (140.8, 53.5), (0.6, 0.3)), ("BENCH_OUT", (141.6, 53.5), (0.6, 0.3))]
# no fan-out via: Q20's and U58's gate pins and U4's PS / PG pins (their pre-links above), C200's GND end (its own
# link into J3's south column) and J3's GND pins (their columns)
FANOUT_SKIP += [("q_pti_ovp", "4"), ("u_pti_ovp", "6"), ("u_3v3", "13"), ("u_3v3", "14"), ("c_pti_ovp_dvdt", "2"),
                ("j_pt_in", "A1"), ("j_pt_in", "B12"), ("j_pt_in", "A12"), ("j_pt_in", "B1")]
