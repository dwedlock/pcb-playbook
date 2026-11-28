"""pixel_badge rev A: a USB-C powered LED badge, ESP32-S3 module and 128 addressable LEDs (eval fixture)."""
NAME = "pixel_badge"              # KiCad project name: pixel_badge.kicad_pcb / .kicad_sch / .pretty / .kicad_sym
OUTLINE = "80 x 50"               # for reports: "W x H" mm
REV = "A"
OWNER = "the owner"               # who approves the gates (the owner's words go into APPROVALS.json verbatim)
GATES = "SPFABR"                  # S scope, P parts and schematic, F floorplan, A placement, B power, R final copper
RAILS = {"VBUS": dict(source="J1 USB-C", v_max="5.5 V", i_max="3.0 A"),
         "+5V": dict(source="F1 fuse", v_max="5.5 V", i_max="3.0 A (128 LEDs at full white, firmware caps it)"),
         "+3V3": dict(source="U2 LDO", v_max="3.6 V", i_max="0.5 A")}
SCH_STYLE = "pages"
FANOUT_AT_PLACEMENT = True
GATE_B_RECIPE = "routed"          # 2 / 4-layer boards: rails by Freerouting from the gate A copy
GND_POUR_FIRST = True
NO_UNDER_BODY = True
# RAIL_WIDEN = {"5V": (2.0, 1.5)} # routed gate B, power_assist: the rail's runs widened to the first width that fits
MAX_AMBIENT_C = 70.0              # power gate: copper temperature rise is checked at this ambient (SCOPE)
# HEAT_WARN_C, HEAT_FAIL_C = 10.0, 20.0   # trace heating in the power gate (IPC-2221 formula)
IPC_ACCEPT = {}                   # {check: [(ref or net, "the owner's words")]}: exceptions need the owner's words
FAB_SETTINGS = ["80 x 50 mm, 4 layers, 1.6 mm, JLC standard stack, HASL lead-free", "Standard PCBA, top side"]
FAB_CONSIGNED = []
FAB_HAND_FIT = {}
