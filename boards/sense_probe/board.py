"""cs_probe: the board's settings for pipeline/pcb.py (written by new_board.py; edit freely, it is a source file).

Every key is optional: a key left out takes the default named beside it. Engine scripts read these through
engine/board_cfg.py; nothing in the engine names a board."""

NAME = "cs_probe"                 # KiCad project name: cs_probe.kicad_pcb / .kicad_sch / .pretty / .kicad_sym
OUTLINE = "184 x 86"           # for reports: "W x H" mm
REV = "A"
OWNER = "the owner"                   # who approves gates A and B (his words go into APPROVALS.json verbatim)

# ---- gate A
GATE_A_SET = []                   # sibling boards approved together with this one (folders relative to this one)
# SYMBOLS_MODULE = "symbols_cs_probe"      # default symbols_<NAME>: scripts/symbols_cs_probe.py (SYMS)
# SYMBOLS_BUILDER = "make_symbols"         # a board script that writes the symbols module from research/ (optional)
# FOOTPRINT_BUILDER = "build_footprints"   # a board script that writes cs_probe.pretty (optional)
# GATE_A_EARLY / GATE_A_CHECKS / GATE_A_LATE = [(label, script, [args], kicad python?)]: the board's own steps
# CPL_CHECK_FATAL = True          # jlc_cpl check at gate A stops the stage on a mismatch
FP_LIBS = {"cs_core": "../core/cs_core.pretty"}   # cs_core's proven footprints (S3 module, charger, buck-boost, switch)

# ---- gate B and routing
# bench supply and troubleshooting extras (2026-10-25): the board grew 20 mm, then 10 mm more, on the right; the gate B
# points by J3 / J4 moved with them (+30 in x), the rest of these tables is re-checked at the new gate B
GATE_B_RECIPE = "planes"          # cs_core's island stacks on 6 layers: L5 islands round a 3V3 background, L1 link
                                  # zones, L6 trunks (power_stage, power_links tables below)
LAYER_STACK = "new8s"             # check_layer_rules.py --stack: rule 9 plus L6 / L7 signals, 8 layers (the owner 2026-10-31)
LAYER_RULES_ALLOW = "layer_rules_allow.txt"   # the finish stage's check_layer_rules --allow: QW_3V3 declared a supply rail
POWER_CLASSES = ("Supply",)       # route_fr: QW_3V3 keeps its class's 0.45 / 0.2 mm via in Freerouting (not the signal via)
# GATE_B_CHECKS = ("summary", "power_gate", "dangling", "keepout_boxes", "report", "copper_style")
# KEEPOUT_COUNTS = dict(boxes=0, holes=2)  # pins keepout_check's counts (a lost keep-out fails gate B)
# the gate B tables below were re-drawn for the HotRod swap's placement (gate A b175ebb9, 2026-10-30): the LM74900
# eFuse cells with their FETs, the LM5175 bench converter with four FETs, the BQ25619 charger, the TPS63020 3V3 converter
# vias the power gate found over their current on gate B's trial copper (2026-10-30): the bench input caps' in-pad vias
# (C76's first pair carried 1.73 A of 1.50 A where the L6 BENCH_VIN trunk comes up) grow to 0.8 / 0.4 mm (2.0 A; the
# pair's 0.9 mm pitch keeps JLC's 0.5 mm hole to hole). (Q5's PT_VIN fan-out vias, 0.7 / 0.35 mm from the L5 PT_VIN
# island, went with that island in the review corrections, 2026-11-13: PT_VIN is L1 copper from the cut-off FET Q20
# to Q2 and Q5 now, with no via in the 7.6 A path)
POWER_VIA_UPGRADE = [("BENCH_VIN", ("c_bn_in3", "1"), (0.8, 0.4)), ("BENCH_VIN", ("c_bn_in2", "1"), (0.8, 0.4)),
                     ("BENCH_VIN", ("c_bn_in1", "1"), (0.8, 0.4)),
                     ("BENCH_VIN", ("d_bn_vin_clamp", "1"), (0.8, 0.4)),   # D14.1's pair: 1.58 A of 1.50 (run 7)
                     # C87's in-pad GND via (the bench output cap nearest R74.2): on the route preview of gate B run 16's
                     # board it carried 1.06 A of its 1.00 (0.45 / 0.2 mm) on the bench output return J5.2 -> R74.2,
                     # once the routed L8 signals had cut the L8 GND pour beside R74 (at gate B it carried under 0.45 A)
                     ("GND", ("c_bn_out1", "2")),                         # the HighCurrent 0.6 / 0.3 mm: 1.5 A
                     # and the next three caps' (C88-C90): on the route preview of gate B run 18's board, with C87's via
                     # grown, C88's 0.45 / 0.2 mm via took 1.03 A of its 1.00 on the same return (route power gate FAIL)
                     ("GND", ("c_bn_out2", "2")), ("GND", ("c_bn_out3", "2")), ("GND", ("c_bn_out4", "2"))]
# vias in pads over 1 x 1 mm (the owner 2026-10-17): the PT and bench shunts, the bench converter's caps (BENCH_VIN in, GND
# out), the clamp D14, the charger coil's VSYS end, the battery shunt's VBAT end, the 3V3 link R12, Q19's drain pad,
# D5's GND pad and the meter shunt
VIA_IN_PAD = [("r_pt_shunt", "2"), ("d_pt_neg", "2"),
              ("c_bn_in1", "1"), ("c_bn_in2", "1"), ("c_bn_in3", "1"), ("d_bn_vin_clamp", "1"),
              ("c_bn_in1", "2"), ("c_bn_in2", "2"), ("c_bn_in3", "2"),
              ("c_bn_out1", "2"), ("c_bn_out2", "2"), ("c_bn_out3", "2"), ("c_bn_out4", "2"), ("r_bn_cs_sns", "2"),
              ("l_chg", "2"), ("r_bat_shunt", "2"), ("lk_vsys_bb", "1"), ("lk_vsys_bb", "2"), ("q_own_ovp", "9"),
              ("r_shunt", "2")]
COPPER_OCTILINEAR = True        # island and link-zone outlines and power leads on the 0/45/90 grid (copper_style)
COPPER_STYLE = dict(layers="F.Cu,In4.Cu,B.Cu", tracks_only="", enforce=True)   # copper_style.py on the rails
# every net at gate B too (copper_tidy's every-net pass, then the every-track check before the power gate): gate B's
# scripted RF / crystal lines and GND leads are frozen copper the finish stage's every-track gate also checks (run 12
# had 21 stairs and 19 skewed leads that passed every gate B check)
COPPER_TIDY_ALL = True
# GROUND_NETS = ("ISO_GND",)    # grounds besides GND (an isolated side): never treated as another net's power zone
# STEP_ENV = {"gnd_pour": {"STITCH_PITCH": "4.0"}}   # extra environment for one recipe step
# signal vias 0.35/0.2 mm from the routing stage on (the owner 2026-10-17 21:15Z: "go all signal vias as .2 / 0.35"; JLC
# charges the fine-hole tier below 0.3 mm anyway; 0.25/0.15 only with his approval per use). Power vias keep theirs.
# JLC asks 0.20 mm from a via hole to other copper (playbook docs/02 s6g), the board's 0.25 was a margin over it
SIGNAL_VIA = (0.35, 0.2)
# IC fan-out at placement (engine fanout_ic.py; the owner 2026-11-01: fan out every IC before the power stage): each
# fine-pitch IC's signal pins get a via the moment the IC is placed, so no part, power via or pour takes their room
FANOUT_AT_PLACEMENT = True
FANOUT_UNPIN = r"(C|Y|R|D|FB|L)\d"     # every part pinned at a fanned IC's pin is placed again round its vias
# the RP2350 (QFN-80, 0.4 mm) and the meter ADC keep their pinned decaps at their pins, and their fan-out goes round
# them: placed again after two via rows, the RP2350's decaps landed 2.5-4.8 mm from their pins (limit 2.0)
FANOUT_KEEP_PINNED = ("u_rp", "u_madc")
FANOUT_CAPS_FIRST = ("u_rp",)          # and its one auto-placed decap (QSPI) goes before its fan-out too
# both ICs' small neighbours move straight out of their ideal via rows before the fan-out (fanout_ic.nudge, default for
# the two lists above; the owner 2026-11-04: "All ICs can be routed ontop, it might just need some of the supporting
# components nudged outward"): route 4 left 19 RP2350 pins with no via, its pinned decaps on the second via row.
# Its capped supply pins then reach their decaps on L1 through the via rows (decap_links at gate B, before the planes).
# "all": every fanned IC gets the nudge (the standalone run moved 19 parts by 0.54 mm or less, U8, U12 and U13's, and
# left 0 pins with no way out on the top layer; gate A's escape check fails any pin that has none)
FANOUT_NUDGE = "all"
# pins the fan-out's net rules skip but whose copper is still to route (the route preview of gate B run 16's board,
# 2026-11-05: the router's last open joins were all at such pins, walled in on L1 with the inner layers beside them
# empty): OUT_FAULT_N, the open-drain fault line on three SOT-23 FETs' drains (a "power-stage" net to the fan-out), at
# the RP2350 (U8.58) and the CC clamp (U12.9); and the TS3USB221A mux's west pins (U14.1-4: PTI_DP/DN to J3, RP_DP/DM
# 86 mm west to the RP2350), USB90 lines that may only run on L1 and L3 (the via takes them to L3). A via the router
# leaves unused goes in the routing stage's dangling sweep, once its net is joined.
FANOUT_NETS_ADD = [("OUT_FAULT_N", "U*"), ("PTI_D?", "U14"), ("RP_D?", "U14")]
DECAP_LINKS = ("u_rp",)
# gate B, before the power copper (engine local_links.py, 2026-11-04): every short signal pair at its parts (route 4
# left 12 such links open at U18, U19, U10 and U2: boot caps, gate resistors, the eFuses' set and sense parts, REGN's
# bias) laid on L1 and locked, so the power fan-out and pours route round them
LOCAL_LINKS = {"max": 6.0, "pad": 2.0}
# no new copper under an IC's body (the owner 2026-11-04: "please dont route underbody where possible. All ICs can be
# routed ontop, it might just need some of the supporting components nudged outward"): engine bodies.py; local_links,
# the scripted nets, Freerouting and the route stage's A* keep out of each IC's core (its body inside its edge pads),
# except its exposed-pad net and a net on two of its pads (the USBLC6 flow-through lines). gateB/ and route/
# under_body.txt list what is under a body all the same (gate B run 8 had about 35 local links there)
NO_UNDER_BODY = True
# gate A, after the routability map (pcb.py link-trial): gate B's power stage, scripted nets and these local links on a
# scratch copy under gate B's rules, so a pair walled in by the placement shows at gate A (where a part can still move:
# R80, C80 / C82, U10's sense ring, 2026-11-04), not after the power copper is locked
GATE_A_LINK_TRIAL = True
# the small rails gate B's power tools must carry (route 4 left AVDD x4, AVDD_IN, PU_RAIL x2 and QW_3V3 open: as
# island nets outside power_patch.POWER no gate B tool joined their islands, and the routing stage's planes pass did
# not): their pads get island vias and their pieces power_join's L1 / L8 joins at gate B
POWER_NETS_EXTRA = ["AVDD", "AVDD_IN", "PU_RAIL", "QW_3V3"]
MIN_HOLE_CLEARANCE = 0.2
# routing stage: GND poured but no stitching vias until routing fully succeeds (the owner); the signal pass plateaus by
# pass ~13 at ~9 min a pass on 6 layers (16 passes took 3.5 h); on 8 layers a pass takes 26-39 min (2026-11-01).
# Route 4 (2026-11-04) ran 12 passes in 6 h for 160 unrouted after pass 1 and 144 after pass 12, so 3 passes (about
# 1.5 h, inside a 3 h limit: a run past the limit is thrown away); the A* finish takes what is left
STEP_ENV = {"gnd_pour": {"GND_STITCH": "0"},
            "route_fr": {"FR_PASSES_SIGNALS_FIRST": "3", "FR_TIMEOUT_SIGNALS_FIRST": "10800",
                         # the plane-net pass never finished here (stopped at 34 min twice, its board thrown away both
                         # times): power_fanout/patch/join do that work
                         "FR_TIMEOUT_PLANES": "300"},
            # the escape pass may drop to the inner signal layers (one via each way)
            "route_escape": {"FINISH_LAYERS": "F.Cu,In2.Cu,In3.Cu,In5.Cu,In6.Cu,B.Cu"},
            # route 2 (2026-11-03): the A* finish on the outer layers left 37 signals open, with the inner layers and
            # an 8 mm window 21. The route preview of gate B run 16's board (2026-11-05): 17 joins open after the
            # router; started on the vias at each end, with the inner layers' direction costs, a 12 mm window and 3
            # million nodes it joined 12 in its first round and 14 in all (on the vias alone, 8 mm and the default
            # 400 000 nodes: 10); each of the last 3 was a pin with no via, which the route stage's pin escapes now
            # give one before the router
            "route_finish": {"FINISH_LAYERS": "F.Cu,In2.Cu,In3.Cu,In5.Cu,In6.Cu,B.Cu", "FINISH_PAD": "12",
                             "ASTAR_MAX_NODES": "3000000"}}
# route 1 (2026-11-03): 25 of the 49 open signals were local links at the RP2350 and the two eFuses, walled in by
# Freerouting's copper; the A* joins them first (pcb.py route_escape)
ROUTE_ESCAPE_REFS = ["U8", "U17", "U10", "U15"]

# voltage spacing (playbook voltage_spacing.py, the owner 2026-11-03): each net's worst-case voltage in use, hot-plug ringing
# included; first match wins, every other net counts as 5 V. TVS2200 clamps PT_VIN (behind J3's cut-off, so BENCH_VIN
# too) and BENCH_OUT at 28.4 V (DS: 22 V standoff); LM74900 / LM74502 gate drive and charge-pump caps ride about 12 V
# above their input. J3's own VBUS is PTI_VBUS since the review corrections (C2, 2026-11-13): a 48 V charger's 50.4 V
# with its hot-plug ring, held by the SMBJ51A D46 at 82.4 V at its 7.3 A peak pulse current (VC max, the part's
# 600 W rating); only the cut-off switch Q20, its controller U58 and the parts round it touch it (design.py, group
# usb_pt). Above that, Q20 avalanches at about 95 V in the one corner left for rev B (DESIGN_NOTES "USB-C IN"), a
# fault the board survives, not a level in use
_TVS = 28.4
_GD = (40.0, "gate drive / charge pump: about 12 V above a 28.4 V input")
_IN = (_TVS, "PT_VIN / bench side: TVS2200 D3 clamps PT_VIN at 28.4 V behind J3's cut-off (Q20 opens at 23.06 V)")
_PTI = 82.4      # V: PTI_VBUS, SMBJ51A VC at 7.3 A
NET_VOLTAGE = {
    # J3's VBUS and the cut-off switch's controller (LM74502 U58, SNOSDE5A; design.py group usb_pt)
    "PTI_VBUS": (_PTI, "J3 VBUS ahead of the cut-off: SMBJ51A D46 clamp 82.4 V at 7.3 A (a 48 V charger is 50.4 V)"),
    "PTI_OVP_VS": (_PTI, "U58 VS behind R232 100R / C197: follows PTI_VBUS"),
    "PTI_OVP_EN": (_PTI, "U58 EN/UVLO: R250 0R to VS (a divider in the lockout trial sits lower)"),
    "PTI_SNUB": (_PTI, "snubber R236 / C201 mid node: C201 charges to PTI_VBUS"),
    "PTI_OVP_CAP": (96.3, "U58 VCAP: VS + the charge pump's 13.9 V at most (DS 6.5)"),
    "PTI_OVP_M": (72.4, "between the two LM4040C10s: PTI_VBUS - 10 V"),
    "PTI_OVP_X": (62.4, "below the two LM4040C10s: PTI_VBUS - 20 V"),
    "PTI_OVP_G": (42.3, "Q20 gate: SRC (PT_VIN, 28.4 V) + 13.9 V at most (DS 6.5); at SRC when off"),
    "PTI_OVP_OV": (25.5, "U58 OV: (82.4 V - 20 V) x 4.7k / 11.5k"),
    "PD_VBUS": (_TVS, "FUSB302B VBUS pin behind 4.7k from PT_VIN and the 24 V Zener D47 (25.2 V; PT_VIN's clamp at most)"),
    # the ohms circuit's high side: the jack's 113 V reaches it through either relay (both are off in volts mode)
    "OHM_REFN": (113.0, "ohms source relay U36's jack side when on: SMAJ70CA clamp 113 V at its peak current"),
    "OHM_SNS_IN": (113.0, "ohms sense relay U61's ADC side when on: the jack's 113 V"),
    "OHM_RM": (59.0, "between the two 4.99k Rref: half of OHM_REFN's 113 V over OHM_SRC's 3V3 clamp (4.4 V)"),
    "MTR_V": (113.0, "meter V/Ohm input: SMAJ70CA clamp 113 V at its peak current"),
    "MTR_D1": (57.0, "meter divider mid point: half of MTR_V"),
    "PT_DG": _GD, "PT_HG": _GD, "PT_CAP": _GD, "BN_DG": _GD, "BN_HG": _GD, "BN_CAP": _GD,
    "BN_BAT_DG": _GD, "BN_BAT_HG": _GD, "BN_BAT_CAP": _GD, "OWN_OVP_G": _GD, "OWN_OVP_CAP": _GD,
    "BN_BOOT*": (36.0, "LM5175 bootstrap: switch node + 7.5 V VCC"), "BN_HG1": (36.0, "LM5175 high-side gate: bootstrap"),
    "BN_HG2": (36.0, "LM5175 high-side gate: bootstrap"),
    "PT_VIN": _IN, "PT_VD1": _IN, "PT_VD2": _IN, "PT_VEF": _IN, "PT_VOUT": _IN, "PT_ISCP": _IN, "PT_CSP": _IN,
    "PT_OV_SW": _IN, "PT_SNSP": _IN, "PT_SNSN": _IN,
    "BENCH_VIN": _IN, "BENCH_OUT": (_TVS, "bench output, TVS2200 clamp 28.4 V"),
    "BN_VD1": _IN, "BN_VD2": _IN, "BN_ISCP": _IN, "BN_CSP": _IN, "BN_OV_SW": _IN, "BN_BAT_VD1": _IN, "BN_BAT_VD2": _IN,
"BN_BAT_CSP": _IN, "BN_BAT_ISCP": _IN,
    "BN_SW1": _IN, "BN_SW2": _IN, "BN_OUT1": _IN, "BN_VOUT": _IN, "BN_SNSP": _IN, "BN_SNSN": _IN, "BN_PV_*": _IN,
    # (not PT_VBUS_MON: the 150k / 10k divider tap from PTI_VBUS to the RP2350 ADC, 1/16: 3.15 V from a 48 V charger,
    # 5.15 V at the SMBJ51A's 82.4 V for the clamp's microseconds; at 28.4 V its gaps cut four 3V3 patch pours at U8 in
    # two, gate B 2026-11-03)
    "VBUS_OWN_IN": (30.0, "own USB-C before the OVP switch: a faulty or hot-plugged 20 V source with ringing, no TVS"),
}
# nets that move together: the most voltage that can sit between two nets of one group (smallest group wins). A gate
# drive or charge-pump cap sits within the input's 28.4 V of its own FET's pins (gate at source when off, input + 12 V
# when on); a LM5175 bootstrap and high-side gate sit within its 7.5 V VCC of their switch node
VSPACE_GROUPS = [
    # LM74900 / LM74502 charge pump: CAP sits within about 13 V of VS (the cap between them), DS
    (["PT_CAP", "PT_VD1"], 15.0, "U10 charge pump cap across VS"),
    (["BN_CAP", "BN_VD1"], 15.0, "U17 charge pump cap across VS"),
    (["BN_BAT_CAP", "BN_BAT_VD1"], 15.0, "U18 charge pump cap across VS"),
    # each LM74900 cell (design.lm74900_cell): VS, CS-, CS+ and ISCP sit within the sense resistor's drop and the
    # RSET / RISCP drops (under 1 V) of each other; each gate within its charge pump (under 15 V) of its FET's source
    (["PT_VD1", "PT_VD2", "PT_CSP", "PT_ISCP"], 5.0, "U10 sense pins: VS, CS-, CS+, ISCP"),
    (["BN_VD1", "BN_VD2", "BN_CSP", "BN_ISCP"], 5.0, "U17 sense pins: VS, CS-, CS+, ISCP"),
    (["BN_BAT_VD1", "BN_BAT_VD2", "BN_BAT_CSP", "BN_BAT_ISCP"], 5.0, "U18 sense pins: VS, CS-, CS+, ISCP"),
    (["PT_DG", "PT_VIN"], 15.0, "U10 DGATE vs Q_dio source"), (["PT_HG", "PT_VEF"], 15.0, "U10 HGATE vs Q_hs source"),
    (["BN_DG", "PT_VIN"], 15.0, "U17 DGATE vs Q_dio source"), (["BN_HG", "BENCH_VIN"], 15.0, "U17 HGATE vs Q_hs source"),
    (["BN_BAT_DG", "VSYS"], 15.0, "U18 DGATE vs Q_dio source"),
    (["BN_BAT_HG", "BENCH_VIN"], 15.0, "U18 HGATE vs Q_hs source"),
    (["PT_VEF", "PT_VOUT", "PT_SNSP", "PT_SNSN"], 5.0, "pass-through shunt and its INA226 Kelvin legs (50 mV)"),
    (["PT_*"], _TVS, "U10 eFuse path: gate drive vs its FETs"),
    (["BN_*"], _TVS, "U17 / U18 / U19 bench path: gate drive vs its FETs"),
    (["BN_BOOT1", "BN_HG1", "BN_SW1"], 7.5, "LM5175 bootstrap 1: VCC above its switch node"),
    (["BN_BOOT2", "BN_HG2", "BN_SW2"], 7.5, "LM5175 bootstrap 2: VCC above its switch node"),
    (["MTR_V", "MTR_D1"], 57.0, "meter divider: half the input across R"),
    (["OWN_OVP_*", "VBUS_OWN_IN", "VBUS_OWN"], 30.0, "own USB-C OVP switch: gate drive vs its FET"),
    (["OWN_OVP_G", "VBUS_OWN"], 15.0, "U56 GATE vs Q19 source (VGS)"),
    (["OWN_OVP_CAP", "VBUS_OWN_IN"], 15.0, "U56 VCAP vs VS (its charge pump cap)"),
    # J3's cut-off (C2): U58's charge pump cap across VCAP / VS, Q20's gate within 13.9 V of its source, and the two
    # LM4040C10 shunt references, each holding 10.0 V +-115 mV across itself (LM4040 DS 6.22) whatever PTI_VBUS is
    (["PTI_OVP_CAP", "PTI_OVP_VS"], 15.0, "U58 VCAP vs VS (its charge pump cap C198)"),
    (["PTI_OVP_G", "PT_VIN"], 15.0, "U58 GATE vs Q20 source (VGS, DS 6.5)"),
    (["PTI_VBUS", "PTI_OVP_M"], 10.2, "upper LM4040C10 D44"),
    (["PTI_OVP_M", "PTI_OVP_X"], 10.2, "lower LM4040C10 D45"),
    (["PTI_VBUS", "PTI_OVP_M", "PTI_OVP_X"], 20.3, "both LM4040C10s (D44, D45)"),
]

# routing on this 4-core cloud box: one plain Freerouting run (its optimizer on every core) beat two one-thread trials
# side by side (2026-10-18: 90 open after the signal pass against run 7's plain run)
FR_TRIALS = 1
# pour-first GND (the owner 2026-10-18, playbook docs/02 s17): gate B gives each GND pad one rule (via in pads over
# 1 x 1 mm, power / RF / decap vias, the pour for the rest), draws the L1 / L6 GND pours, proves their reach
GND_POUR_FIRST = True
# GND pads that keep a via of their own whatever their role (gnd_roles 'power'): route 21 (2026-11-06) walled in two
# pour pads the L1 pour was to join: U14.5 (with U14.6 beside it, which no track can pass) by PTI_DP on L1 and PTI_DN
# on L3, and R219.2 by LA11_B's loop on L1, with no room left after routing for a via that ties them to L2
# Q21's source (C9, 2026-11-13): the bench output's discharge pulse, 1.2 A at 20 V through the two PTCs, takes its own via
POWER_GND_PINS = [("u_pt_mux", "5"), ("r_dir7", "2"), ("q_bn_dis", "2")]
# converter hot loops for gate_b_report's table (the HF cap's + pad, the switch's input pin, the power GND, the cap's GND
# pad; then the power GND pin). The LM5175's loops run through its FETs and the current-sense resistor R74
SWITCHER_LOOPS = [
    ("U2 charger in (PMID)", [("c_pmid_hf", "1"), ("u_chg", "23"), ("u_chg", "18"), ("c_pmid_hf", "2")], ("u_chg", "18")),
    ("U4 3V3 buck-boost in", [("c_3v3_in1", "1"), ("u_3v3", "11"), ("u_3v3", "15"), ("c_3v3_in1", "2")], ("u_3v3", "15")),
    ("U4 3V3 buck-boost out", [("c_3v3_hf", "1"), ("u_3v3", "4"), ("u_3v3", "15"), ("c_3v3_hf", "2")], ("u_3v3", "15")),
    ("U19 bench in (Q11 / Q12)", [("c_bn_in1", "1"), ("q_bn_qh1", "5"), ("r_bn_cs_sns", "2"), ("c_bn_in1", "2")],
     ("r_bn_cs_sns", "2")),
    ("U19 bench out (Q13 / Q14)", [("c_bn_out1", "1"), ("q_bn_qh2", "5"), ("r_bn_cs_sns", "2"), ("c_bn_out1", "2")],
     ("r_bn_cs_sns", "2")),
    ("U43 VIO in", [("c_vt_in2", "1"), ("u_vt", "4"), ("u_vt", "7"), ("c_vt_in2", "2")], ("u_vt", "7")),
    ("U43 VIO out", [("c_vt_o1", "1"), ("u_vt", "1"), ("u_vt", "7"), ("c_vt_o1", "2")], ("u_vt", "7")),
]
# TEST_SKIP = ()                  # slow scripts/test_*.py that `test` runs only when named
# SKIP_STEPS = ()                 # recipe step labels this board does not run (also GATE_B_SKIP, ROUTE_SKIP)

# ---- fab
MAX_AMBIENT_C = 40.0              # SCOPE: indoors, 0 to 40 C
FAB_SETTINGS = ["184 x 86 mm, 8 layers, 1.6 mm (engine/stackup8.py; confirm JLC's exact 8-layer build, outer 3313 prepreg, "
                "in its impedance calculator on order day): L1 signal + parts, L2 solid GND, L3 signal (H), L4 signal (V), "
                "L5 power islands, L6 signal (H), L7 signal (V), L8 signal",
                "ENIG, green mask, white silk; IPC class 2",
                "vias epoxy filled and capped (JLC: free on 6 layers and up; IPC check 1, docs/11)",
                "assembly: Standard PCBA, top side only, one reflow, by JLC (U7, the ESP32-S3 module, and D26, the "
                "WS2812B-2020 LED, are Standard-only; tick baking for D26, MSL 5); the banana sockets J9 to J11, the XT30 "
                "J5 and the probe header J16 as through-hole, hand-soldered by JLC after reflow. The owner solders only D3, D4 "
                "and D11 (below) and plugs in the screen panel (its ribbon into J15) and the battery (J2)",
                "edge rails: 5 mm on the left and right edges only, mouse bites, no tab beside J5, J4 or J3 on the right "
                "edge (24.5-37.9, 44.9-54.0 and 60.0-69.0 mm down from the top-right corner); none on the top edge (the "
                "J9 to J11 barrels overhang it by 14 mm) or the bottom edge (U7's antenna end, J1, J2 and J8); JLC adds "
                "its fiducials on the rails (FID1 to FID3 sit 1.5 to 2.0 mm from the edge)",
                "PCBA remark: the banana sockets J9 to J11 overhang the top edge by 14 mm by design; please solder the 12 "
                "USB-C shell legs on J1, J3 and J4 (they have no paste opening); please bake D26",
                "D3, D4 and D11 (TVS2200DRVR, C523793): JLC had 4 on 2026-11-13 and 15 are needed for 5 boards, so its "
                "line is left unticked on JLC's BOM page and the owner fits the three by hand on arrival (the owner 2026-11-07, "
                "the cart of that day); if JLC has 15 or more on order day, tick the line instead"]
FAB_CONSIGNED = []                # parts the owner supplies to JLC

# ---- gate B power tables (planes recipe), re-drawn 2026-10-30 for the HotRod swap's placement (gate A b175ebb9)
ISLAND_BACKGROUND = "3V3"
# no VBUS_OWN / PMID / VSYS / REGN islands since the swap: the charger's input, PMID and SYS copper is short on L1, VSYS
# leaves on L6 trunks, and a REGN cluster rectangle would cover the whole charger. No PT_VIN island since the review
# corrections (2026-11-13): J3's VBUS is PTI_VBUS, and PT_VIN starts at the cut-off FET Q20 a few mm from Q2 and Q5,
# so it is one L1 plaza (POWER_LINKS); PT_VOUT, VBAT and VSYS_BB are corridors only (their cluster rectangles would
# cover 3V3 pins)
ISLAND_NETS = ["PT_VOUT", "VBAT", "VSYS", "VSYS_BB", "VSYS_VT", "VT_BB", "VIO", "AVDD", "AVDD_IN", "3V3_S3", "PU_RAIL"]
RF_GND_BOXES = []        # every part on top: RF lines on L1 over the L2 GND
# L5 corridors (board frame polylines, width mm)
ISLAND_CORRIDORS = [
    # PT_VOUT: R48.2's vias (in the pad) to the vias west of J4's two VBUS pads, and D4 / C50; it stops short of U14's and
    # U16's 3V3 pins
    ("PT_VOUT", [[(171.838, 33.588), (171.838, 42.902)]], 4.0),
    # VBAT (2 A): the charger's BAT pins and C8 (vias west of C8.1) east under the charger and U56 to the battery shunt
    # R11.2 (vias in the pad); the L1 between them is full of the charger's and U56's small parts
    # 2.8: 2.4 left R11-U2 at 20.4 of 20 mV (run 7); 3.4 on 184 x 86 (run 22: 21.0 mV, gate A fan-out vias notch it)
    ("VBAT", [[(79.205, 21.159), (97.013, 21.159), (97.013, 25.229)]], 3.4),
    # VIO (corridor only): the translators' VIO row (y 53.3-54.7) and the clamp diodes' rows (58.4, 62.5), joined at
    # x 99.5 and x 103, then north of the VT_BB island east to the VIO caps C114/C115 and west to the probe header J12.1
    # (the 0.5 A path); the translators' 3V3 pins (y 51.6) keep the 3V3 plane under them
    ("VIO", [[(65.688, 57.842), (107.739, 57.842), (107.739, 64.901)]], 2.6),
    ("VIO", [[(75.724, 65.055), (112.441, 65.055)]], 6.4),
    ("VIO", [[(111.441, 64.901), (111.441, 72.415), (127.324, 72.415)], [(111.441, 72.415), (82.263, 72.415), (82.263, 78.6)]], 2.4),
    # VSYS_BB (corridor only): R12.2's via (in the pad) south of U4's pin rows to C195, the VINA cap (U4.1 is walled in
    # by U4's GND / PG pins and the FB node on L1)
    # 1.4 (was 0.8): the 0.8 band filled 0.6 mm wide and failed island_necks (the owner 2026-10-31: islands keep 1 mm)
    ("VSYS_BB", [[(120.5, 4.666), (120.5, 3.555), (128.932, 3.555)]], 1.4),
    # VSYS (corridor only, 2026-10-30): an L5 band under the L1 trunk from Q8 / R87's column along the north edge to
    # R12 / U4 (the L1 trunk alone left VSYS at 47.6 mV of 40 at Q8; with the band 35.9 mV)
    # 1.8 mm on y 1.9 (was 1.4 on 1.5): the edge clearance and a GND via left the band's east end 0.8 mm wide
    # (island_necks, 2026-10-31); the via pairs at y 1.3 / 1.5 stay inside it. Past J1 it runs on y 5.0, between the
    # connector's front shield tabs (y 3.1, they necked the edge band to 0.85 mm) and its rear tabs and pegs (6.75+)
    ("VSYS", [[(79.155, 13.119), (79.155, 5.575), (105.071, 5.575), (105.071, 2.069), (137.218, 2.069)]], 1.8),
    ("VSYS", [[(79.155, 5.575), (79.155, 2.05), (85.882, 2.05)]], 1.8),    # the edge stub to the VSYS via by the south-west corner of J1
    # a wider block round C67: its GND via (decap, north of the pad: the L8 VSYS trunk runs under the pad) sits in the
    # band and necked it to 0.8 mm (island_necks, 2026-10-31); the block keeps 1 mm or more above the via
    ("VSYS", [[(130.532, 3.256), (137.218, 3.256)]], 3.5),
    # VT_BB (corridor only): U41's VOUT, C140, C141, R126.1 and R133.1 (x 108.1-116); no strip east to R134 since the
    # 2026-10-26 gate B review: R134.1 (U42's IN+) is a Kelvin leg off R133.1 (placement PRE_LINKS), and a band under it
    # would join that leg to the island; the cluster rectangle's north-east corner was a sliver past a GND via
    # (connection_width)
    ("VT_BB", [[(121.375, 65.201), (121.375, 65.701)]], 7.9),
]
ISLAND_CORRIDOR_ONLY = ("PT_VOUT", "VBAT", "VIO", "VSYS_BB", "VT_BB", "VSYS")
# no AVDD island at the meter ADC U37 (gate B run 20, 2026-11-06): its cluster rectangle round pin 12 and the decaps
# C125 / C126 covered the ADS1220's fan-out via row and pin 13 (DVDD, 3V3) beside pin 12, and pin 13's 3V3 via in the
# island necked it to 0.45 mm (island_necks, limit 1.0). The pins and caps keep their L1 copper and power_join's L8
# link from U5's island; L5's 3V3 fill runs under the pin row, where pin 13's via now meets it
ISLAND_CLUSTER_SKIP = [("AVDD", "u_madc", "ADS1220 pin row and fan-out vias; DVDD pin 13 beside AVDD pin 12")]
SCRIPTED_XTAL = {"CC_XO1", "CC_XO2", "RP_XIN", "RP_XTAL2"}
POWER_LINK_ARRAYS = {
    # ---- USB pass-through (7.6 A, C10) and the bench input share J3: only one of the two eFuse cells (U10 / U17) is on
    # at a time. J3's VBUS pads (PTI_VBUS) run on L1 into the cut-off FET Q20's drain and PT_VIN on from its sources to
    # Q2 and Q5 (POWER_LINKS), no vias: the arrays into the old L5 PT_VIN island went with the review corrections
    # R48 (the 10 mOhm PT shunt, 1.23 x 3.36 mm pads): four vias down R48.2's pad into the L5 PT_VOUT corridor, and J4's
    # VBUS pads' vias west of them (both pads: each takes two of a 5 A plug's four VBUS contacts)
    "ptout_r48a": ("PT_VOUT", (170.833, 40.502), 1, 0.3, None),
    "ptout_r48b": ("PT_VOUT", (170.833, 41.302), 1, 0.3, None),
    "ptout_r48c": ("PT_VOUT", (170.833, 42.102), 1, 0.3, None),
    "ptout_r48d": ("PT_VOUT", (170.833, 42.902), 1, 0.3, None),
    # 0.8 / 0.4 mm (2.0 A each; C10, 2026-11-13): at 7.6 A the 0.6 / 0.3 via west of J4.A4 would carry about 1.67 A
    # of its 1.5 A (11-06 gate B: 1.21 A at 5.5 A). Search radius 3.5 mm (was 1.5): within 1.5 mm only one of the
    # bigger vias fitted at each pad, 0.6 mm east of the L5 PT_VOUT corridor, so gate B (2026-11-14, run 2) dropped
    # both as dangling. place_array now takes spots over the net's inner-layer zone first and retries a lead from
    # inside the pad; the corridor's east edge is 1.2 mm west of the pads, between J4's SBU / CC pads and D4's GND
    # pins, so the third via of each pad sits 2.9 to 3.1 mm out (trial on the gate A board: 3 + 3, all over L5)
    "ptout_j4a": ("PT_VOUT", ("j_pt_out", "A4"), 3, 3.5, "W", (0.8, 0.4)),
    "ptout_j4b": ("PT_VOUT", ("j_pt_out", "A9"), 3, 3.5, "W", (0.8, 0.4)),
    # ---- bench supply (7.6 A in since C10, 6.35 A out): Q6 (U17's switch FET) sources down to an L6 trunk west along y 19 to the
    # clamp D14 and up the VIN caps' column (vias in D14.1 and in each cap's BENCH_VIN pad)
    "bvin_q6":   ("BENCH_VIN", ("q_bn_hs", "2"), 4, 1.6, "W"),
    "bvin_d14a": ("BENCH_VIN", (124.175, 20.635), 1, 0.3, None),
    "bvin_d14b": ("BENCH_VIN", (125.075, 20.635), 1, 0.3, None),
    "bvin_c76a": ("BENCH_VIN", (123.055, 23.415), 1, 0.3, None),
    "bvin_c76b": ("BENCH_VIN", (123.055, 24.315), 1, 0.3, None),
    "bvin_c75a": ("BENCH_VIN", (123.055, 26.102), 1, 0.3, None),
    "bvin_c75b": ("BENCH_VIN", (123.055, 27.002), 1, 0.3, None),
    "bvin_c74a": ("BENCH_VIN", (123.055, 28.79), 1, 0.3, None),
    "bvin_c74b": ("BENCH_VIN", (123.055, 29.69), 1, 0.3, None),
    # C10 (7.6 A, 2026-11-13): two 0.8 / 0.4 vias east of Q11's drain pins, between them and the caps, so the L8 trunk
    # feeds Q11's drain straight up and not only through the caps' in-pad vias (at 7.6 A C76's first via would carry
    # about 2.34 A of its 2.0 A: 11-06 gate B, 1.69 A at 5.5 A)
    "bvin_q11":  ("BENCH_VIN", ("q_bn_qh1", "9"), 2, 1.5, "E", (0.8, 0.4)),
    # 7.6 A power check on gate B run 2's copper (2026-11-14): the L1 band's 3.8 A went down D14.1's two vias alone
    # (2.03 A of 2.0 A at 124.18, 20.64; 2.33 A on the whole-net solve), and C76's first via carried 2.0 A of 2.0 on
    # the whole-net solve. One more 0.8 / 0.4 via on the band east of D14.1's pad, over the L8 trunk, and one between
    # Q11's drain pins and the caps' column, over the trunk's north leg, inside the C76-Q11-C75 link
    "bvin_d14c": ("BENCH_VIN", (126.4, 21.0), 1, 0.6, None, (0.8, 0.4)),
    "bvin_q11c": ("BENCH_VIN", (121.8, 26.0), 1, 0.6, None, (0.8, 0.4)),
    # bench output: Q15 (the uA bypass FET) sources and D12.1 east on an L1 band to x 147, with an L6 trunk under it to
    # the XT30's + pin (through-hole); the PT INA's sense parts (R49, R50, C52) fill L1 between the band and J5
    "bout_a":    ("BENCH_OUT", (150.8, 50.9), 1, 0.3, None),
    "bout_b":    ("BENCH_OUT", (150.8, 51.7), 1, 0.3, None),
    "bout_c":    ("BENCH_OUT", (151.6, 50.9), 1, 0.3, None),
    "bout_d":    ("BENCH_OUT", (151.6, 51.7), 1, 0.3, None),
    "bout_e":    ("BENCH_OUT", (158.053, 50.65), 1, 0.3, None),
    "bout_f":    ("BENCH_OUT", (158.053, 51.45), 1, 0.3, None),
    "bout_g":    ("BENCH_OUT", (158.853, 50.65), 1, 0.3, None),
    "bout_h":    ("BENCH_OUT", (158.853, 51.45), 1, 0.3, None),
    # ---- battery 2 A: J2 to F1 on an L6 trunk (J2, F1, Q1 unmoved by the swap)
    "bat_j2":    ("BAT_CONN", ("j_bat", "1"), 2, 1.5, "N"),
    "bat_f1":    ("BAT_CONN", ("f_bat", "1"), 2, 1.5, "S"),
    # VBAT: R11.2 (the battery shunt's charger end) into the L5 VBAT corridor, and the charger's side west of C8.1
    "vbat_r11a": ("VBAT", (96.583, 25.229), 1, 0.3, None),
    "vbat_r11b": ("VBAT", (97.433, 25.229), 1, 0.3, None),
    "vbat_c8":   ("VBAT", ("c_bat", "1"), 2, 1.2, "W"),
    # ---- own USB-C (1.67 A) through the over-voltage switch Q19: J1's A4 pad has no L1 way out (R1 and the CC / data
    # pins), so it drops by a via south of the pad, inside J1's footprint, to an L6 link into Q19's drain pad
    "vbusin_j1a": ("VBUS_OWN_IN", (91.232, 6.75), 1, 0.3, None),
    "vbusin_q19a": ("VBUS_OWN_IN", (93.356, 12.281), 1, 0.3, None),
    "vbusin_q19b": ("VBUS_OWN_IN", (94.156, 12.281), 1, 0.3, None),
    # ---- VSYS (2 A on battery): the charger coil's VSYS end (vias in L1.2) to two L6 trunks, one along the bottom edge
    # to the 3V3 link R12 (0.9 A) and the bench battery feed's C67 / Q8 (1.25 A), one north and east to the VIO link
    # R150 (1 A) as before the swap
    "vsys_l1a":  ("VSYS", (79.155, 11.519), 1, 0.3, None),
    "vsys_l1b":  ("VSYS", (79.155, 12.319), 1, 0.3, None),
    "vsys_l1c":  ("VSYS", (79.155, 13.119), 1, 0.3, None),
    "vsys_r12a": ("VSYS", (120.04, 1.736), 1, 0.3, None),
    "vsys_r12b": ("VSYS", (120.94, 1.736), 1, 0.3, None),
    "vsys_c67a": ("VSYS", (136.418, 1.637), 1, 0.3, None),
    "vsys_c67b": ("VSYS", (137.218, 1.637), 1, 0.3, None),
    "vsys_r87":  ("VSYS", ("lk_vsys_vt", "1"), 2, 1.5, None),
    # VSYS_VT out of R150 (1 A to the VIO converter): two power vias (one 0.45 / 0.2 mm fan-out via took 1.00 A of its
    # 1.00 A rule, gate B run 21)
    "vsysvt_r125": ("VSYS_VT", ("lk_vsys_vt", "2"), 2, 1.5, None),
    "vsys_r78":  ("VSYS", ("r_lcd_leda", "1"), 1, 1.5, None),
    # VSYS_BB: R12.2's via (in the pad) into the L5 corridor to U4's VINA cap C195
    "vsysbb_r12": ("VSYS_BB", (120.5, 4.666), 1, 0.3, None),
    # ---- returns: the pass-through's 7.6 A GND through J3 / J4's GND pins, the battery's through J2.2. J3's GND pins
    # drop into two columns of three 0.6 / 0.3 mm vias at x 174.55 (placement.PRE_VIAS / PRE_LINKS: the arrays'
    # spread west would sit in Q20's drain copper)
    "gnd_j4a":   ("GND", ("j_pt_out", "A1"), 3, 1.8, "SW"),
    "gnd_j4b":   ("GND", ("j_pt_out", "A12"), 3, 1.8, "NW"),
    "gnd_j2":    ("GND", ("j_bat", "2"), 2, 1.5, "N"),
    # meter current input 2 A: the shunt's GND end into the L2 plane (the return to COM J5), two 0.3 mm vias in the
    # pad (1.23 x 3.35 mm, VIA_IN_PAD) either side of its fan-out via: GND vias go straight into big pads (the owner
    # 2026-10-18), and the array's two had 0.6 mm leads east of the pad
    "gnd_r56a":  ("GND", (57.619, 56.355), 1, 0.3, None),
    "gnd_r56b":  ("GND", (57.619, 58.455), 1, 0.3, None),
    # the bench converter's sense resistor R74.2 (GND, 1.23 x 3.36 mm): the bench output and input returns (6.35 /
    # 5.5 A) left its one fan-out via at 1.24 A of 1.00 (gate B run 7); 0.3 mm vias in the pad either side of it.
    # Route 1 (2026-11-03) cut the L1 pour round the pad and two of them ran at 2.03 / 1.50 A: four now, at 0.65 mm
    "gnd_r74a":  ("GND", (129.108, 31.62), 1, 0.3, None),
    "gnd_r74b":  ("GND", (129.108, 32.25), 1, 0.3, None),
    "gnd_r74c":  ("GND", (129.108, 33.54), 1, 0.3, None),
    "gnd_r74d":  ("GND", (129.108, 34.19), 1, 0.3, None),
}
POWER_LINKS = [
    # ---- J3 (7.6 A, C10), review corrections 2026-11-13 (C2): J3's VBUS pads A4 and A9 (PTI_VBUS) on L1 into the
    # cut-off FET Q20's drain pins and pad (Q20 turned drains east, to J3), with Q20's two vias to the L8 surge run
    # (placement.PRE_LINKS) just south of its drain pad; Q20's sources west into one PT_VIN plaza: west to Q5 (bench
    # input ideal diode) and its cap C60, north to C43 and Q2 (pass-through ideal diode), with the clamp D3 on its
    # north-west corner and the gate parts' source end (C199) on its south edge. Each band keeps 0.3 mm or more
    # from Q20's, Q5's and Q2's gate pads and the DGATE vias beside them (BN_DG, PT_DG). L1 only: 7.6 A meets no via.
    # Each 0.85 mm band starts where its octagon's flat end lies on the 0.6 mm stub's (y 19.175 = 19.05 + 0.125, 23.825
    # = 23.95 - 0.125): at 19.2 / 23.8 the two octagons' corners crossed and left a 0.04 mm neck (gate B run 2, 11-14)
    ("PTI_VBUS J3.A4 stub", "PTI_VBUS", "F", [("j_pt_in", "A4"), (174.05, 19.05)], 0.6),
    ("PTI_VBUS J3.A4-Q20", "PTI_VBUS", "F", [(174.05, 19.175), ("q_pti_ovp", "5")], 0.85),
    ("PTI_VBUS J3.A9 stub", "PTI_VBUS", "F", [("j_pt_in", "A9"), (174.05, 23.95)], 0.6),
    ("PTI_VBUS J3.A9-Q20", "PTI_VBUS", "F", [(174.05, 23.825), ("q_pti_ovp", "8")], 0.85),
    ("PTI_VBUS Q20 drain", "PTI_VBUS", "F", [("q_pti_ovp", "5"), ("q_pti_ovp", "8"), ("q_pti_ovp", "9")], 0),
    ("PTI_VBUS Q20 vias", "PTI_VBUS", "F", [(173.15, 19.35), ("q_pti_ovp", "9")], 1.0),
    ("PT_VIN Q20-Q5 plaza", "PT_VIN", "F", [("q_pti_ovp", "1"), ("q_pti_ovp", "3"), (170.4, 21.825), (169.45, 21.825),
                                            (169.45, 20.425), (168.2, 20.425)], 1.65),
    ("PT_VIN plaza-C43", "PT_VIN", "F", [(169.45, 21.825), (169.45, 23.7)], 1.65),
    ("PT_VIN C43 band", "PT_VIN", "F", [(168.3, 23.7), (169.3, 23.7)], 2.3),
    ("PT_VIN band-Q2", "PT_VIN", "F", [(168.522, 25.0), ("q_pt_dio", "1"), ("q_pt_dio", "3")], 1.65),
    ("PT_VIN D3", "PT_VIN", "F", [("d_pt_tvs_in", "6"), ("d_pt_tvs_in", "4"), (167.35, 25.25), (168.3, 25.25)], 0.9),
    ("PT_VIN C199", "PT_VIN", "F", [("c_pti_ovp_gs", "2"), (169.425, 19.9)], 0.6),
    ("PT_VIN Q5-C60", "PT_VIN", "F", [("c_bn_vin_sw", "1"), ("q_bn_dio", "1"), ("q_bn_dio", "3")], 0),
    # Q2 drain -> the eFuse sense resistor R38 -> Q3 (the eFuse's switch FET); Q3's sources south of its gate (pin 4,
    # which leaves west to U10's HGATE) to R48.1
    ("PT_VD1 Q2-R38", "PT_VD1", "F", [("q_pt_dio", "9"), ("q_pt_dio", "5"), ("q_pt_dio", "8"), ("r_pt_ef_sns", "1")], 0),
    ("PT_VD2 R38-Q3", "PT_VD2", "F", [("r_pt_ef_sns", "2"), ("q_pt_hs", "5"), ("q_pt_hs", "8"), ("q_pt_hs", "9")], 0),
    ("PT_VEF Q3-R48", "PT_VEF", "F", [("q_pt_hs", "1"), ("q_pt_hs", "3"), (169.247, 39.837), (164.911, 39.837),
                                       ("r_pt_shunt", "1")], 1.0),
    # the negative-spike clamp D5 off R48.1 on L1 over L2, 1 mm, between R47 and U11's pin row (gate A review)
    ("PT_VEF R48-D5", "PT_VEF", "F", [("r_pt_shunt", "1"), (164.673, 45.403), (155.842, 45.403), ("d_pt_neg", "1")], 1.0),
    # R48.2 -> J4.A9 straight east (north of J4.B5, south of the A12 GND vias), C50 north of it; J4.A4 -> D4
    ("PT_VOUT R48-J4.A9", "PT_VOUT", "F", [("r_pt_shunt", "2"), (172.073, 39.502), ("j_pt_out", "A9")], 0.9),
    ("PT_VOUT R48 vias", "PT_VOUT", "F", [("r_pt_shunt", "2"), "ptout_r48a", "ptout_r48d"], 0),
    # R48-C50: C50 stands on the R48-J4.A9 run, PT_VOUT pad down (2026-11-05, out of the PT_DP / PT_DM path at
    # U14-U16), so the band runs east at its pad's height from a point just west of it; the hull keeps 0.3 mm off
    # C50's GND pad (before: a 0.6 mm band west of C50's east edge, gate B run 5's sliver fix)
    ("PT_VOUT R48-C50", "PT_VOUT", "F", [("r_pt_shunt", "2"), (171.8, 40.225), ("c_pt_out", "1")], 0.6),
    ("PT_VOUT J4.A9 vias", "PT_VOUT", "F", [("j_pt_out", "A9"), "ptout_j4b"], 0),
    ("PT_VOUT J4.A4-D4", "PT_VOUT", "F", [("j_pt_out", "A4"), ("d_pt_tvs_out", "6"), ("d_pt_tvs_out", "4")], 0),
    ("PT_VOUT J4.A4 vias", "PT_VOUT", "F", [("j_pt_out", "A4"), "ptout_j4a"], 0),
    # bench input cell (U17): Q5 (ideal diode) drain -> R55 (sense) -> Q6 (switch) drain, each 0.9 mm apart on L1
    ("BN_VD1 Q5-R55", "BN_VD1", "F", [("q_bn_dio", "8"), ("q_bn_dio", "5"), ("r_bn_ef_sns", "1")], 0),
    ("BN_VD2 R55-Q6", "BN_VD2", "F", [("r_bn_ef_sns", "2"), ("q_bn_hs", "5"), ("q_bn_hs", "8")], 0),
    # ---- bench supply: Q6 sources west along y 19 to the clamp D14 (an L6 trunk under it), the VIN caps fed by their
    # vias from that trunk (an L1 link from D14 would cross the HDRV1 / SW1 pair's lane south of the caps)
    ("BENCH_VIN Q6-D14", "BENCH_VIN", "F", [("q_bn_hs", "1"), ("q_bn_hs", "3"), (153.484, 21.047), (126.975, 20.615),
                                             ("d_bn_vin_clamp", "1")], 2.2),       # 2.2 mm (was 1.6) for 7.6 A (C10)
    ("BENCH_VIN Q6 vias", "BENCH_VIN", "F", [("q_bn_hs", "2"), "bvin_q6"], 0),
    ("BENCH_VIN D14 vias", "BENCH_VIN", "F", [("d_bn_vin_clamp", "1"), "bvin_d14a", "bvin_d14b", "bvin_d14c"], 0),
    # D14.1 to C76.1 on L1 (7.6 A power check, 2026-11-14): with no L1 copper across the 1.4 mm between them, the L1
    # band's share went down D14.1's vias to the L8 trunk and up again at the caps, and the via nearest the trunk's
    # turn north carried 1.99 A of its 2.0 A on the whole-net solve
    ("BENCH_VIN D14-C76", "BENCH_VIN", "F", [("d_bn_vin_clamp", "1"), ("c_bn_in3", "1")], 0),
    # the LM5175's input caps C76 / C75 / C74 to Q11's drain (the high-side FET of the buck leg)
    ("BENCH_VIN caps-Q11", "BENCH_VIN", "F", [("c_bn_in3", "1"), ("c_bn_in2", "1"), ("c_bn_in1", "1")], 0),
    ("BENCH_VIN C76-Q11-C75", "BENCH_VIN", "F", [("c_bn_in3", "1"), ("q_bn_qh1", "5"), ("q_bn_qh1", "8"),
                                                  ("c_bn_in2", "1"), "bvin_q11c"], 0),
    ("BENCH_VIN caps vias", "BENCH_VIN", "F", [("c_bn_in3", "1"), "bvin_c76a", "bvin_c76b"], 0),
    ("BENCH_VIN C75 vias", "BENCH_VIN", "F", [("c_bn_in2", "1"), "bvin_c75a", "bvin_c75b"], 0),
    ("BENCH_VIN C74 vias", "BENCH_VIN", "F", [("c_bn_in1", "1"), "bvin_c74a", "bvin_c74b"], 0),
    # the battery feed (U18's cell, 1.25 A): Q8 (ideal diode) -> R65 (sense) -> Q9 (switch) -> north onto the band
    ("BN_BAT_VD1 Q8-R65", "BN_BAT_VD1", "F", [("q_bn_bat_dio", "9"), ("q_bn_bat_dio", "8"), ("q_bn_bat_dio", "5"),
                                               ("r_bn_bat_ef_sns", "1")], 0),
    ("BN_BAT_VD2 R65-Q9", "BN_BAT_VD2", "F", [("r_bn_bat_ef_sns", "2"), ("q_bn_bat_hs", "5"), ("q_bn_bat_hs", "8"),
                                               ("q_bn_bat_hs", "9")], 0),
    ("BENCH_VIN Q9-band", "BENCH_VIN", "F", [("q_bn_bat_hs", "3"), ("q_bn_bat_hs", "1"), (137.408, 16.145),
                                              (137.408, 21.028)], 1.0),
    # LM5175 power stage (TI's four-switch layout): the coil L3 west, the FET column Q11 / Q12 / Q14 / Q13 (x 108.6-112),
    # the cap column (x 113-117) east with the current-sense resistor R74 between the two low-side FETs. Each FET's gate
    # pin keeps its way out: Q11.4 south, Q12.4 / Q14.4 east beside R74.1, Q13.4 south between Q14 and Q13
    ("BN_SW1 Q11-Q12-L3", "BN_SW1", "F", [("l_bn", "1"), ("q_bn_qh1", "3"), ("q_bn_qh1", "1"), ("q_bn_ql1", "8"),
                                           ("q_bn_ql1", "5"), ("l_bn", "1")], 0),
    ("BN_SW2 Q13-Q14-L3", "BN_SW2", "F", [("q_bn_qh2", "1"), ("q_bn_qh2", "3"), ("l_bn", "2"), ("q_bn_ql2", "5"),
                                           ("q_bn_ql2", "8")], 0),
    ("BN_CS Q12-R74", "BN_CS", "F", [("q_bn_ql1", "1"), ("q_bn_ql1", "3"), (121.834, 30.684), ("r_bn_cs_sns", "1")], 0.5),
    ("BN_CS Q14-R74", "BN_CS", "F", [("q_bn_ql2", "3"), ("q_bn_ql2", "1"), (121.684, 34.556), ("r_bn_cs_sns", "1")], 0.5),
    ("BN_VOUT Q13-caps", "BN_VOUT", "F", [("q_bn_qh2", "9"), ("q_bn_qh2", "5"), ("c_bn_out1", "1"), ("c_bn_out2", "1"),
                                          ("c_bn_out3", "1"), ("c_bn_out4", "1"), ("q_bn_qh2", "9")], 0),
    ("BN_VOUT caps-R86", "BN_VOUT", "F", [("c_bn_out4", "1"), (122.675, 46.612), ("r_bn_shunt", "1")], 1.2),
    ("BN_VOUT C91", "BN_VOUT", "F", [("c_bn_out4", "1"), ("c_bn_out_hf", "1")], 0),
    # R86 (the 10 mOhm bench shunt) east along y 45.7 to the range diode D12 and the bypass FET Q15's drain
    ("BN_OUT1 R86-D12", "BN_OUT1", "F", [("r_bn_shunt", "2"), (128.471, 49.127), (143.8, 49.127), ("d_bn_rng", "2")], 2.0),
    ("BN_OUT1 D12-Q15", "BN_OUT1", "F", [("d_bn_rng", "2"), ("q_bn_byp", "8"), ("q_bn_byp", "5")], 0),
    # Q15's sources and D12.1 east to x 147 (the L6 trunk's vias), and the clamp D11 / C92 at the XT30's + pin
    ("BENCH_OUT D12-Q15", "BENCH_OUT", "F", [("d_bn_rng", "1"), ("q_bn_byp", "1"), ("q_bn_byp", "3")], 0),
    ("BENCH_OUT Q15-band", "BENCH_OUT", "F", [("q_bn_byp", "1"), ("q_bn_byp", "3"), (150.8, 51.292), (158.853, 51.292)], 2.0),
    ("BENCH_OUT band vias", "BENCH_OUT", "F", ["bout_a", "bout_b", "bout_c", "bout_d", "bout_e", "bout_f", "bout_g",
                                               "bout_h"], 0),
    ("BENCH_OUT D11-C92-J5", "BENCH_OUT", "F", [("d_bn_tvs", "4"), ("d_bn_tvs", "6"), ("c_bn_out_conn", "1"),
                                                 ("j_bench", "1")], 0),
    # ---- battery: J2 -> F1 (L6 trunk) -> Q1 -> R11 (the 10 mOhm battery shunt) -> L5 VBAT corridor -> charger BAT
    ("BAT_CONN J2 vias", "BAT_CONN", "F", [("j_bat", "1"), "bat_j2"], 0),
    ("BAT_CONN F1 vias", "BAT_CONN", "F", [("f_bat", "1"), "bat_f1"], 0),
    ("BAT_F F1-Q1", "BAT_F", "F", [("f_bat", "2"), ("q_bat_rev", "3")], 0),
    ("VBAT_P Q1-R11", "VBAT_P", "F", [("q_bat_rev", "2"), ("r_bat_shunt", "1")], 0),
    ("VBAT R11 vias", "VBAT", "F", [("r_bat_shunt", "2"), "vbat_r11a", "vbat_r11b"], 0),
    ("VBAT charger BAT-C8", "VBAT", "F", [("u_chg", "14"), ("u_chg", "13"), ("c_bat", "1")], 0),
    ("VBAT C8 vias", "VBAT", "F", [("c_bat", "1"), "vbat_c8"], 0),
    # ---- own USB-C: J1.A9 -> Q19's drain; Q19's sources west between Q19 and the ESD clamp U1 to C1 and the charger's
    # VBUS pins (Q19's gate leaves by its own via, placement.PRE_LINKS)
    ("VBUS_OWN_IN J1.A9-Q19", "VBUS_OWN_IN", "F", [("j_usb", "A9"), ("q_own_ovp", "8")], 0),
    ("VBUS_OWN_IN J1.A4 via", "VBUS_OWN_IN", "F", [("j_usb", "A4"), "vbusin_j1a"], 0),
    ("VBUS_OWN Q19-C1-charger", "VBUS_OWN", "F", [("q_own_ovp", "1"), ("q_own_ovp", "3"), (93.056, 14.931),
                                                  ("c_chg_vbus", "1"), (87.505, 16.719), ("u_chg", "1")], 0.9),
    ("VBUS_OWN charger pin 24", "VBUS_OWN", "F", [(87.505, 16.719), ("u_chg", "24")], 0.9),
    ("PMID charger-C3-C2", "PMID", "F", [("u_chg", "23"), ("c_pmid_hf", "1"), ("c_pmid", "1")], 0),
    ("VSYS charger SYS-C6-C7-L1", "VSYS", "F", [("u_chg", "16"), ("u_chg", "15"), ("c_sys1", "1"), ("c_sys2", "1"),
                                                ("l_chg", "2")], 0),
    ("VSYS L1 vias", "VSYS", "F", [("l_chg", "2"), "vsys_l1a", "vsys_l1c"], 0),
    ("VSYS R12 vias", "VSYS", "F", [("lk_vsys_bb", "1"), "vsys_r12a", "vsys_r12b"], 0),
    ("VSYS C67-Q8", "VSYS", "F", [("c_bn_bat_in", "1"), "vsys_c67a", "vsys_c67b", ("q_bn_bat_dio", "1"),
                                  ("q_bn_bat_dio", "3"), ("c_bn_bat_in", "1")], 0),
    ("VSYS R87 via", "VSYS", "F", [("lk_vsys_vt", "1"), "vsys_r87"], 0),
    ("VSYS_VT R125 vias", "VSYS_VT", "F", [("lk_vsys_vt", "2"), "vsysvt_r125"], 0),
    # ---- 3V3 converter U4 (TPS63020): R12.2 -> C11 / C10 -> VIN pins; VOUT pins -> C14 / C12 / C13 / C196
    ("VSYS_BB R12-C10-U4", "VSYS_BB", "F", [("lk_vsys_bb", "2"), ("c_3v3_in1", "1"), ("u_3v3", "12"),
                                            ("u_3v3", "10")], 0),
    ("VSYS_BB R12-C11-C10", "VSYS_BB", "F", [("lk_vsys_bb", "2"), ("c_3v3_in2", "1"), ("c_3v3_in1", "1")], 0),
    ("VSYS_BB R12 via", "VSYS_BB", "F", [("lk_vsys_bb", "2"), "vsysbb_r12"], 0),
    ("3V3 U4 out-caps", "3V3", "F", [("u_3v3", "5"), ("u_3v3", "4"), ("c_3v3_hf", "1"), ("c_3v3_o1", "1"),
                                     ("c_3v3_o2", "1"), ("c_3v3_o3", "1")], 0),
    # ---- meter current input (2 A): J7 (centre pin and lower-left lug) -> F2 -> R56 through the free square between
    # F2.1 and R56.2 (unmoved by the swap)
    ("MTR_A J7-F2", "MTR_A", "F", [(54.659, 70.9), (52.209, 63.32)], 1.8),
    ("MTR_A J7 lug-F2", "MTR_A", "F", [(49.579, 68.0), (51.759, 63.32)], 1.5),
    ("MTR_SHUNT F2-R56", "MTR_SHUNT", "F", [("f_ma", "2"), (54.759, 58.505), ("r_shunt", "1")], 2.0),
]
POWER_TRUNKS = [
    # battery J2 to F1, 2 A, 1.5 mm on L8: straight north from J2.1's via column (x 104.071; the owner 11-02: no kink east
    # towards J2's GND vias), then 45 degrees north-west to F1.1's
    ("BAT_CONN trunk J2-F1", "BAT_CONN", "B", [(104.071, 10.5), (104.071, 12.2), (98.072, 18.199), (95.783, 18.199)], 1.5,
     dict(necks=("bat_j2", "bat_f1"))),
    # bench input (7.6 A since C10): Q6's vias west along y 19.9 (clear of Q6's gate via) beside D14's vias, north up the VIN caps' via column
    # For 7.6 A (C10, 2026-11-13: the 11-06 copper gave 29.9 mV at 5.5 A, 41.3 mV at 7.6 A against the path's 40 mV)
    # the run is 2.6 mm (was 2.0) from x 151 west, past Q6's gate via, and its south leg 0.455 mm west of the caps' via
    # column (x 122.6, was 123.055), so it covers that column and Q11's two new vias east of its drain pins (bvin_q11)
    ("BENCH_VIN trunk Q6", "BENCH_VIN", "B", [(153.684, 21.456), (150.6, 21.456)], 2.0, dict(necks=("bvin_q6",))),
    ("BENCH_VIN trunk to caps", "BENCH_VIN", "B", [(151.0, 21.456), (122.6, 21.456), (122.6, 29.69)], 2.6,
     dict(necks=("bvin_d14a", "bvin_d14b", "bvin_d14c", "bvin_q11", "bvin_q11c"))),
    # bench output (6.35 A): under the L1 band from Q15's vias to the XT30's + pin (through-hole). East of the band's
    # last vias (bout_e to bout_h) the L1 band ends and this trunk carries all 6.35 A alone for 10 mm: +29.3 degC by
    # the power gate once it read a tapped track piece by piece (playbook docs/02 section 73, 2026-11-17; one long
    # piece had averaged it under the limit). The zone widens that stretch on L8 to 3.2 mm (north to y 53.5, round
    # PT_SNSN's via); laid on the gate B and routed boards with `power_links.py zone "BENCH_OUT trunk Q15-J5"`
    ("BENCH_OUT trunk Q15-J5", "BENCH_OUT", "B", [(150.8, 51.292), (169.1, 51.292), (169.9, 52.092)], 2.0,
     dict(necks=(), zone=(158.4, 50.292, 171.0, 53.5))),
    # own USB-C: J1.A4's via to Q19's drain pad (1.67 A)
    ("VBUS_OWN_IN trunk J1-Q19", "VBUS_OWN_IN", "B", [(91.232, 6.75), (91.232, 9.7), (93.813, 12.281), (94.156, 12.281)], 0.7,
     dict(necks=("vbusin_q19a", "vbusin_q19b"))),
    # VSYS along the bottom edge (2.15 A, then 1.25 A past R12), 0.55 mm from the edge and south of J1's shell pins
    ("VSYS trunk L1-R12-Q8", "VSYS", "B", [(79.155, 13.119), (79.155, 2.75), (80.655, 1.25), (137.218, 1.25)], 1.4,
     dict(necks=("vsys_l1a", "vsys_l1b", "vsys_l1c", "vsys_r12a", "vsys_r12b", "vsys_c67a", "vsys_c67b"))),
    # VSYS to R150 (the VIO converter, 1 A), 1.5 mm on L6: east along y 11.9, north on x 83.58, then the route it took
    # before the swap (east on y 33.2, north on x 101.5, east on y 50.42)
    ("VSYS trunk L1-R87", "VSYS", "B", [(79.155, 13.119), (90.069, 13.119), (90.069, 32.343), (93.391, 35.665), (109.871, 35.665),
                                        (109.871, 50.75), (113.741, 54.62), (121.435, 54.62), (121.435, 55.068)], 1.5,
     dict(necks=("vsys_l1c", "vsys_r87"))),
    # VSYS to R78 (the screen backlight, tens of mA), 0.5 mm on L6, off the R87 trunk at y 29, ending on R78's via;
    # on 184 x 86 it turns north east of Q17 and comes into the via from the east at a right angle (the owner 11-02: no
    # overshoot and 45-degree hook), so the J15.11 -> Q17.3 LEDK link (a supply-class net, so L1 / L8 only) can cross
    # on L8 south of it
    ("VSYS trunk to R78", "VSYS", "B", [(90.153, 31.197), (59.1, 31.197), (59.1, 37.917), "vsys_r78"], 0.5,
     dict(necks=("vsys_r78",))),
]
