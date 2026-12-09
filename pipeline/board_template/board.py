"""__NAME__: the board's settings for pipeline/pcb.py (written by new_board.py; edit freely, it is a source file).

Every key is optional: a key left out takes the default named beside it. Engine scripts read these through
engine/board_cfg.py; nothing in the engine names a board."""

NAME = "__NAME__"                 # KiCad project name: __NAME__.kicad_pcb / .kicad_sch / .pretty / .kicad_sym
OUTLINE = "__OUTLINE__"           # for reports: "W x H" mm
REV = "A"
OWNER = "the owner"                   # who approves the gates (the owner's words go into APPROVALS.json verbatim)
GATES = "SPFABR"                  # the gates this board holds (owner's pick 2026-11-03): S scope, P parts and schematic,
                                  # F floorplan (one tap), A placement, B power, R final copper (engine/gates_spfr.py);
                                  # "AB" (the default when the key is missing) is the older two-gate process

# ---- gate P review sheet (gateP/REVIEW_SHEET.md): what the owner checks per part, rail and strap
RAILS = {}                        # {net: dict(source="J1 USB-C", v_max="5.5 V (20 V on a PD charger)", i_max="0.5 A",
                                  #  protection="TVS D2, PTC F1")}: worst case per rail, hot-plug included
STRAPS = []                       # ["U1 GPIO45 (VDD_SPI select): 10k pull-down, 3.3 V flash", ...]: boot and strap pins
PART_NOTES = {}                   # {ref: why this part}: ICs, connectors, modules (and any passive worth a line)
PART_TESTS = {}                   # {ref: its bring-up test}: what the board's test code checks for that part
                                  # (a key of these three may list several: "U1, Q1, Q2", "U15-U24", "OUT1_GND, OUT2_GND")
SHEET_ITEMS = {}                  # {"P": ["Cost: ... Recommended: ...", ...]}: the board's own items for a gate sheet
                                  # (cost against the target, the owner's picks, known limits), after the generated ones
# FLOORPLAN_TOL = 2.0             # mm a connector may move from its floorplan position at gate A (same side and edge)
# FLOORPLAN_REFS = r"^(J|P|CN|USB|X|AE|ANT|BT|SW)\d"   # references the floorplan locks (side, edge, position)
# SCHEMATIC_REVIEW_REQUIRED = True  # approve-p needs gateP/SCHEMATIC_REVIEW.md naming the parts hash
# GATE_B_TRIAL = True             # approve-b needs a trial route of the copy (default on when GATES holds R)

# ---- density (engine/density.py, docs/12-compact-boards.md)
DENSITY = "house"                 # "house": low cost, one side, easy to probe and rework. "compact": the owner's choice
                                  # at scope (smaller vias and gaps, parts packed closer and on both sides; dearer to
                                  # make, no hand assembly, hard to rework). The scope sheet's "Density:" line must agree
# COMPACT_APPROVED = ""           # the owner's words and date, after reading the warning: DENSITY = "compact" stops
#                                 # every stage without it
# DENSITY_SET = {"moat": 1.0}     # one number of the profile changed for this board, with the reason beside it

# ---- gate A
GATE_A_SET = []                   # sibling boards approved together with this one (folders relative to this one)
SCH_STYLE = "pages"               # schematic: "pages" (a page per group, parts wired at their pins; docs/02 section 71)
                                  # or "sheet" (one sheet of label stubs, the older boards' style)
# SYMBOLS_MODULE = "symbols___NAME__"      # default symbols_<NAME>: scripts/symbols___NAME__.py (SYMS)
# SYMBOLS_BUILDER = "make_symbols"         # a board script that writes the symbols module from research/ (optional)
# FOOTPRINT_BUILDER = "build_footprints"   # a board script that writes __NAME__.pretty (optional)
# GATE_A_EARLY / GATE_A_CHECKS / GATE_A_LATE = [(label, script, [args], kicad python?)]: the board's own steps
# CPL_CHECK_FATAL = True          # jlc_cpl check at gate A stops the stage on a mismatch
# FP_LIBS = {"other": "../other/other.pretty"}   # footprint libraries borrowed from a sibling board
FANOUT_AT_PLACEMENT = True        # every fine-pitch IC's signal pins get their via rows as the IC is placed, before
                                  # any other part, power via or pour takes the room (fanout_ic.py; the owner
                                  # 2026-11-01: fan out every IC at placement); gate A's escape check then fails a pin
                                  # with no way out on the top layer
# FANOUT_NUDGE = "all"            # first move small parts straight out of every fanned IC's via rows (fanout_ic.nudge)
# FANOUT_NETS_ADD = [("FAULT_N", "U*")]   # (net, ref) patterns: pins the fan-out's net rules skip whose copper still
#                                 # has to be routed (an open-drain line on FET drains, a USB mux's pins)
# GATE_A_LINK_TRIAL = True        # planes recipe (house default there): gate A also runs `pcb.py <board> link-trial`,
#                                 # gate B's first copper and the short local links on a scratch copy, so a pair the
#                                 # placement walls in shows while a part can still move (docs/02 sections 46 and 49)

# ---- gate B and routing
GATE_B_RECIPE = "routed"          # "routed": 2 / 4-layer boards (rails by Freerouting from the gate A copy);
                                  # "planes": 6+ layer island stacks (power_stage, power_links tables below)
# LAYER_STACK = "new"             # check_layer_rules.py --stack (6-layer: "new"; 4-layer: "io4"); none on 2 layers
# GATE_B_CHECKS = ("summary", "power_gate", "dangling", "keepout_boxes", "report", "copper_style")
# KEEPOUT_COUNTS = dict(boxes=0, holes=2)  # pins keepout_check's counts (a lost keep-out fails gate B)
COPPER_STYLE = dict(layers="F.Cu,B.Cu", tracks_only="", enforce=True)   # copper_style.py on the rails
GND_POUR_FIRST = True             # pour-first GND (engine/gnd_roles.py; the owner 2026-10-18): gate B joins each GND pad by
                                  # its role (via in pads over 1 x 1 mm, stubs to exposed pads, power / RF / decap vias,
                                  # the pour for the rest), draws the L1 / L6 GND pours and proves their reach (ground
                                  # map); routing never wires GND; "pcb.py <board> tidy" cleans up after hand finishing
# POWER_GND_PINS = [("u_buck", "4")]   # GND pads that keep their own via whatever their role (a power path's return)
NO_UNDER_BODY = True              # no new signal copper under an IC's body on the outer layers, for every router
                                  # (the owner 2026-11-04: "please dont route underbody where possible"; bodies.py):
                                  # an exposed pad's own net and flow-through lines are exempt; gate B and the route
                                  # list what is still there in under_body.txt (docs/02 section 47)
# LOCAL_LINKS = {"max": 6.0, "pad": 2.0}  # planes recipe (house default there): gate B lays each signal pair whose pads
#                                 # are within max mm at its parts before the power copper walls it in, with a
#                                 # neck-checked signal via where no one layer holds it (local_links.py; docs/02
#                                 # sections 46 and 49)
# PIN_ESCAPE = True               # route stage: a via for each fine-pitch pin still to route that has none, before
#                                 # Freerouting (default FANOUT_AT_PLACEMENT; docs/02 section 50)
# NET_VOLTAGE = {"VBUS_IN": (30.0, "USB-C, a 20 V source hot-plugged, with ringing")}   # every net above 15 V and why:
#                                 # gate B's voltage-spacing check writes its IPC-2221B gaps into the .kicad_dru, and
#                                 # warns while this is missing ({} = no net above 15 V; docs/02 section 44)
# VSPACE_GROUPS = [(["CP_CAP", "VS"], 15.0, "charge pump cap across VS")]   # nets that move together: the most
#                                 # voltage between two nets of one group (the smallest group wins)
# ISLAND_CLUSTER_SKIP = [("AVDD", "u_adc", "why")]   # planes recipe: a rail's cluster left without its rectangle where
#                                 # it would sit over an IC's pin row (docs/02 section 52)
# COPPER_OCTILINEAR = True        # planes recipe: L5 islands and L1 link zones drawn on the 0/45/90 grid, skewed power
#                                 leads made doglegs in copper_tidy (copper_style passes without hand edits)
# ISLAND_CORRIDOR_ONLY = ()       # planes recipe: rails whose L5 copper is only their ISLAND_CORRIDORS (no cluster
#                                 rectangles, which swallow other rails' pins and leave slivers)
# GROUND_NETS = ("ISO_GND",)    # grounds besides GND (an isolated side): never treated as another net's power zone
# STEP_ENV = {"gnd_pour": {"STITCH_PITCH": "4.0"}}   # extra environment for one recipe step (the routed gate B pours
#                                 # with GND_STITCH=0: stitching vias follow routing, docs/02 s12)
# POWER_NETS_EXTRA = ()           # supply rails outside the Power / HighCurrent net classes, routed as power at gate B
# VIPPO_PAD = ("u_mcu", "33")     # a pad given filled, capped vias (or a list of them); no via in any other pad
# VIPPO_ARRAY = (4, 1.1)          # n x n vias at a pitch (mm) in every VIPPO_PAD pad, or rows (role, pad, n, pitch):
#                                 # [("u_drv1", "29", 3, 1.0), ("u_buck", "13", 2, 1.2)]; order "via-in-pad, filled and capped"
# VIA_TWIN = {"5V": 2}           # routed gate B, power_assist: each via of the rail gets up to 2 more beside it
# RAIL_WIDEN = {"5V": (2.0, 1.5)} # routed gate B, power_assist: the rail's runs widened to the first width that fits,
#                                 # or dict(widths=..., between=((role, pad), (role, pad))) for one path's runs only
# VIA_IN_PAD = []                # [(role, pad)]: pads a via may sit in (each larger than 1 x 1 mm; the owner 2026-10-17)
# GATE_B_SCRIPTED = True        # routed recipe: lay RF / crystal / switch-node nets (route_scripted) before the rails
# FR_TRIALS = 6                   # route stage: Freerouting trials per pass (default FR_TRIALS, else cpu_count - 2)
# GATE_B_FR_TRIALS = 4            # gate B: trials per Freerouting pass, a fixed N (default none: one plain run)
# TEST_SKIP = ()                  # slow scripts/test_*.py that `test` runs only when named
# SKIP_STEPS = ()                 # recipe step labels this board does not run (also GATE_B_SKIP, ROUTE_SKIP)
# SIGNAL_VIA = (0.35, 0.2)        # signal via (pad, hole) mm; default 0.35 / 0.2 (engine/vias.py, docs/02 section 22)
# FINE_VIA_APPROVED = ""          # the owner's words and date, before SIGNAL_VIA may go down to (0.25, 0.15)
# POWER_CLASSES = ("Motor",)      # net classes that keep their own via in Freerouting, besides Power and SwitchNode
# POWER_GND_PINS = [("u_buck", "1"), ("j_out", "2", 2)]  # GND pads (role, pad[, vias]) that keep their own fan-out
#                                 # via at gate B (the power gate's GND terminals); with STEP_ENV {"power_fanout":
#                                 # {"GND_FANOUT": "pins"}} only these get one (default "cluster"), inside a pad over
#                                 # 1 x 1 mm, spread over a multi-square pad ("u_module", "49", 5): its centre + corners
# KEEP_CLASS_VIAS = False         # True: every net class with a via of its own keeps it in Freerouting
MAX_AMBIENT_C = 70.0              # power gate: copper temperature rise is checked at this ambient (SCOPE)

# ---- IPC checks (docs/11-ipc-rules.md; each fails its gate unless accepted here)
# IPC_CHECKS = "enforce"          # "report": print only (trying the checks on an old board); "off": skip
# IPC_ACCEPT = {}                 # {check: [(item, the owner's words and date)]}: via_in_pad "U2.1", tombstone "C12",
#                                 # paste "U10.89", hand_lands "J1", heating "VSYS", ref_plane "LORA_ANT"
# SMALL_CHIP_SPOKES = True        # 0402 / 0201 pads meet pours through thermal spokes (chip_spokes.py)
# STENCIL = dict(by="jlc", mm=0.12)   # by="home" when the owner prints paste: openings under 0.66 then fail
# EP_PASTE = (0.5, 0.8)           # exposed-pad paste coverage
# HEAT_WARN_C, HEAT_FAIL_C = 10.0, 20.0   # trace heating in the power gate (IPC-2221 formula)
# IMPEDANCE_CLASSES = ()          # classes held to their width over one plane, besides RF*, USB*, MIPI*, ...
# LAMINATE_TG = 135               # the order's laminate Tg (review item R1)

# ---- fab
FAB_SETTINGS = ["__OUTLINE__ mm, 2 layers, 1.6 mm, JLC standard stack (engine/stackup2.py)",
                "assembly: top side only, one reflow"]
#               + ["vias epoxy filled and capped (JLC: free on 6 layers and up)"] on 6 layers or more (IPC check 1)
FAB_CONSIGNED = []                # parts the owner supplies to JLC
# STOCK_WAIVED = {"C123456": "U7 (804 at JLC): waived for 5 boards (owner, date)"}   # the owner's stock-gate waivers
# COMPANY = ""                    # title block company on the schematic and board (blank by default)
FAB_HAND_FIT = {}                 # {ref: why}: parts the owner fits after the fab (fab/SHOPPING_LIST.md lists both)
# FAB_QTY = 5                     # boards the shopping list buys for (plus spares)
# COPPER_STYLE_ALL = dict(enforce=True)  # finish: every track on every layer H, V or 45 degrees, no staircases
