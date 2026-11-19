"""demo5v: the board's settings for pipeline/pcb.py (written by new_board.py; edit freely, it is a source file).

Every key is optional: a key left out takes the default named beside it. Engine scripts read these through
engine/board_cfg.py; nothing in the engine names a board."""

NAME = "demo5v"                 # KiCad project name: demo5v.kicad_pcb / .kicad_sch / .pretty / .kicad_sym
OUTLINE = "30 x 22"           # for reports: "W x H" mm
REV = "A"
OWNER = "the owner"                   # who approves gates A and B (his words go into APPROVALS.json verbatim)

# ---- gate A
GATE_A_SET = []                   # sibling boards approved together with this one (folders relative to this one)
# SYMBOLS_MODULE = "symbols_demo5v"      # default symbols_<NAME>: scripts/symbols_demo5v.py (SYMS)
# SYMBOLS_BUILDER = "make_symbols"         # a board script that writes the symbols module from research/ (optional)
# FOOTPRINT_BUILDER = "build_footprints"   # a board script that writes demo5v.pretty (optional)
# GATE_A_EARLY / GATE_A_CHECKS / GATE_A_LATE = [(label, script, [args], kicad python?)]: the board's own steps
# CPL_CHECK_FATAL = True          # jlc_cpl check at gate A stops the stage on a mismatch
# FP_LIBS = {"other": "../other/other.pretty"}   # footprint libraries borrowed from a sibling board

# ---- gate B and routing
GATE_B_RECIPE = "routed"          # "routed": 2 / 4-layer boards (rails by Freerouting from the gate A copy);
                                  # "planes": 6+ layer island stacks (power_stage, power_links tables below)
# LAYER_STACK = "new"             # check_layer_rules.py --stack (6-layer: "new"; 4-layer: "io4"); none on 2 layers
# GATE_B_CHECKS = ("summary", "power_gate", "dangling", "keepout_boxes", "report", "copper_style")
# KEEPOUT_COUNTS = dict(boxes=0, holes=2)  # pins keepout_check's counts (a lost keep-out fails gate B)
COPPER_STYLE = dict(layers="F.Cu,B.Cu", tracks_only="", enforce=True,
                    neck=1.5)        # the USB-C VBUS pads (0.3 mm wide, 0.5 mm pitch) leave by a 1.2 mm neck
# STEP_ENV = {"gnd_pour": {"STITCH_PITCH": "4.0"}}   # extra environment for one recipe step
# SKIP_STEPS = ()                 # recipe step labels this board does not run (also GATE_B_SKIP, ROUTE_SKIP)
MAX_AMBIENT_C = 70.0              # power gate: copper temperature rise is checked at this ambient (SCOPE)

# ---- fab
FAB_SETTINGS = ["30 x 22 mm, 2 layers, 1.6 mm, JLC standard stack (engine/stackup2.py)",
                "assembly: Economic PCBA, top side only, one reflow (smallest part 0402, finest pitch 0.5 mm on J1)",
                "J2 (1x4 2.54 mm header, C124378) is through-hole: JLC hand-solders it (4 joints a board, THT fee)",
                "PCBA remark: \"Please solder the 4 USB-C shell legs on J1 (plated holes with no paste opening).\"",
                "nothing overhangs the outline (J1's mouth is flush with the left edge); nothing to source first"]
FAB_CONSIGNED = []                # parts the owner supplies to JLC
