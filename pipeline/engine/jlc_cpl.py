"""JLCPCB pick-and-place (CPL) corrections, written as the Fabrication Toolkit plugin's per-footprint fields.

JLC places every part with ITS library footprint (the EasyEDA footprint of the LCSC number): their rotation 0 and
their origin. Where our footprint (KiCad stock or the board's own .pretty) is rotated or offset against it, the CPL row must
carry that difference. TABLE below holds it per LCSC number, fitted from the EasyEDA footprint's pads onto ours by
pad number (`fit` mode): rot = the CCW angle (deg) that turns the EasyEDA footprint into ours, (dx, dy) = where the
EasyEDA origin sits in our footprint (mm, footprint frame, +y = up as seen from the top, i.e. KiCad y negated).

Fabrication Toolkit (bennymeg, KiCad PCM, process.py) reads, per footprint:
    "FT Rotation Offset"  degrees, added to the CPL rotation after the bottom-side inversion
                          (top: r + off, bottom: 180 - r + off)                    -> we write rot
    "FT Position Offset"  "dx,dy" mm in the footprint frame (+y up), rotated with the footprint (and mirrored for
                          bottom parts) and added to Mid X / Mid Y                   -> we write dx,dy
    "FT Origin"           "Anchor" | "Center"; default Anchor for SMD, pad-bbox centre for through-hole parts.
                          Our dx,dy are anchor-relative, so through-hole parts get "Anchor".
With "Apply automatic translations" ticked (the plugin's default) it ALSO adds its own regex database
(transformations.csv: e.g. ^SOT-23 180, ^SOIC- 270, ^JST_PH_S 180). apply() subtracts the database entry that the
plugin would add, so the CPL is right with the box ticked (default, AUTO_TRANSLATE = True). If the owner unticks it,
re-run apply with --no-auto-translate (the fields then carry the plain correction).

Modes (fetch/fit/report run under any python; apply/check need KiCad's python, bin\\python.exe):
    python jlc_cpl.py fetch <board.kicad_pcb>...        download EasyEDA footprints+symbols of every assembled LCSC
                                                         number into <board>/<name>.3dshapes/easyeda_fp
                                                         (gitignored cache, 403 rate limit -> back off and retry)
    python jlc_cpl.py fit <board>... [--write]           fit every part, print it; --write regenerates TABLE below
                         [--only C1,C2]                  fit only these LCSC numbers (a new order code from the
                                                         part-numbers stage); --write then merges only their rows
    python jlc_cpl.py report [<board>...]                print TABLE (and, with boards, every assembled part)
    <kicad python> jlc_cpl.py apply <board> [--out f]    set the FT fields (and a missing LCSC field from
                                                         passives.json) on every footprint, save (in place unless --out)
    <kicad python> jlc_cpl.py check <board> --csv f      run the plugin's own generate_tables() on the board and check
                                                         each CPL row against the EasyEDA pads (writes the CSV)
gen_pcb.py calls apply() next to models3d.apply(), so regenerated boards carry the fields.
"""
import argparse
import csv
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CORE = os.environ.get("PCB_PROJECT") or os.getcwd()      # the board folder (pipeline/engine/run.py sets it)


def _cache():
    """EasyEDA footprint cache: board.py JLC_CACHE (relative to the board), else <board>/<name>.3dshapes/easyeda_fp."""
    import board_cfg
    c = board_cfg.load(CORE)
    return c.path(c.get("JLC_CACHE", os.path.join(f"{c.name}.3dshapes", "easyeda_fp")))


CACHE = _cache()
import toolpaths                              # noqa: E402  (list 9 item 22: tool paths from the environment)
EASYEDA = toolpaths.easyeda2kicad()
KICAD_FP = toolpaths.kicad_footprints()
# the Fabrication Toolkit plugin folder: toolpaths.ft_plugin_dir() when it is used (list 10 item 15: no guessed path)
AUTO_TRANSLATE = True          # the plugin's GUI default for "Apply automatic translations"

F_ROT, F_POS, F_ORIGIN = "FT Rotation Offset", "FT Position Offset", "FT Origin"

# Hand-checked pad maps (EasyEDA pad number -> ours) where the numbers differ; used by `fit`.
PADMAP = {
    "C2865523": {str(i): str(i) for i in range(1, 8)},      # CSD25404Q3: EasyEDA numbers the drain tab "8" too
    "C318884": {"1": "A", "2": "B", "3": "C", "4": "D"},     # TS-1187A: ours lettered A/B (one side), C/D (other)
    # XL-1615RGBC: EasyEDA 1 R-, 2 COM+, 3 B-, 4 G-; ours 1 R, 2 A(common), 3 G, 4 B -> map by function
    "C965840": {"1": "1", "2": "2", "3": "4", "4": "3"},
    "C88374": {"1": "1", "2": "2", "3": "2"},                # U.FL: EasyEDA GND pads 2 and 3, ours both "2"
    "C88373": {"2": "1", "1": "2", "3": "2"},
    # 2512 shunts on the playbook's 4-pad Kelvin land: EasyEDA 1 / 2 are the terminals, ours 1 / 4 (2 / 3 the sense pads)
    **{c: {"1": "1", "2": "4"} for c in ("C2904240", "C2904242", "C2903470")},                # U.FL-R-SMT-1: EasyEDA SIG is pad 2 (centre), GND 1 and 3
    # KT-0603R red LED: EasyEDA pad 1 = A (right), 2 = K (left); KiCad LED_0603 pad 1 = K (left), 2 = A (right).
    # Matching by number turned D6 by 180 deg = fitted backwards (the owner's list 2, 2026-10-11).
    "C2286": {"1": "2", "2": "1"},
    "C112537": {"1": "1", "3": "3"},                         # LM317L SOT-89: EasyEDA's tab pad 2 is anchored off its copper
    "C2297": {"1": "2", "2": "1"},                           # KT-0805G green LED: same EasyEDA 1 = A as C2286 (cs_ptz)
    "C2287": {"1": "2", "2": "1"},                           # KT-0603Y yellow LED: same EasyEDA 1 = A as C2286 (demo5v)
    "C2758662": {str(i): str(i) for i in range(1, 8)},      # AON7140: EasyEDA numbers the exposed pad and its tabs "8" too
    # SMBJ51A (cs_probe D46, 2026-11-13): EasyEDA pad 1 = A on the right, pad 2 = K on the left under its cathode bar;
    # KiCad D_SMB pad 1 = K on the left. By number it fitted at 180 deg, the clamp backwards across PTI_VBUS.
    "C1973217": {"1": "2", "2": "1"},
}

# pin-name synonyms for the polarity check (EasyEDA symbol names vs ours); names in SKIP_NAMES say nothing
DIODE_SYN = {"C": "K", "CATHODE": "K", "KATHODE": "K", "ANODE": "A", "+": "A", "-": "K", "COM+": "A", "COM": "A"}
NAME_SYN = {"SIG": "IN", "RF": "IN", "ANT": "IN", "OSC1": "XTAL1", "XIN": "XTAL1", "OSC2": "XTAL2", "XOUT": "XTAL2",
            "CAT": "K",          # optocouplers (TLP176GA C516859): EasyEDA AN/CAT, ours A/K
            "PMD": "PMID",       # BQ25628E C6055599: EasyEDA misspells pin 17
            "VCC": "VDD", "VO": "OUT", "VI": "IN", "OCS_AUX": "OSC_AUX", "CD_B": "SW_B", "USB_D-": "IO19", "USB_D+": "IO20"}
# EasyEDA spellings of the same pins (cs_cam 2026-10-16): BQ25628E PMD, DRV8837 nSPLEEP, TF-01A card detect, SG2002's
# audio supplies, its pin 27 JTAG clock and its SD1 command pin
NAME_SYN.update({"PMD": "PMID", "NSPLEEP": "NSLEEP", "CD": "DET", "VSS18A_AUD": "VSS18_AUD", "VDD18_AUD": "VDD18A_AUD",
                 "JTAG_VPU_TCK": "JTAG_CPU_TCK", "SD1_SMD": "SD1_CMD", "VDD18_MIPI": "VDD18A_MIPI"})
NAME_SYN.update({"FASTOUT": "FOUT"})   # onsemi MicroFC SiPM C603293 (cs_rad 2026-10-20): EasyEDA FASTOUT, ours FOUT
NAME_SYN.update({"K1A2": "AK"})     # BAV99-style dual diode C47546 (cs_satpower 2026-11-09): pin 3 is K1 and A2 joined
# one part's own spellings, where a global synonym would be too broad (cs_satpower 2026-11-09)
LCSC_SYN = {"C95063": {"IN": "G"}}   # ZXMS6004FF IntelliFET: EasyEDA IN, our symbol G (the gate input)
# demo5v 2026-11-20: MCP6002 C7377 (EasyEDA -INA, ours INA-); SN74LVC1G74 DCU C70285 (EasyEDA CLK, ~CLR, ~PRE; ours
# CP, RDn, SDn after the Nexperia names): the same pins by the datasheet pin tables
LCSC_SYN.update({"C7377": {"-INA": "INA-", "+INA": "INA+", "-INB": "INB-", "+INB": "INB+"},
                 "C70285": {"CLK": "CP", "~{CLR}": "RDN", "~{PRE}": "SDN"}})
# TI dual op amps name the channels A / B and the supply V+ (OPA2328 C5214797, cs_probe U35 2026-11-13); our symbols 1 / 2
NAME_SYN.update({"OUTA": "OUT1", "OUTB": "OUT2", "-INA": "IN1-", "+INA": "IN1+", "-INB": "IN2-", "+INB": "IN2+",
                 "V+": "VDD"})
SKIP_NAMES = {"NC", "TP", "EP", "PAD", "EPAD", "GND", "MP", "SH", "SHIELD", "A1", "A2", "UNUSED"}   # A1/A2: bidirectional TVS

# ---- TABLE (generated by `jlc_cpl.py fit <boards> --write`; edit by hand only with a note) ------------------------
# LCSC: (footprint lib id, rot deg CCW, dx mm, dy mm (+y up), polarised, how fitted / note)
TABLE = {
    'C110293': ('Button_Switch_SMD:SW_Push_1P1T-MP_NO_Horizontal_Alps_SKRTLAE010', 0, 0.0, -0.08, True, 'HAND: EasyEDA pads 1/2/3 at x -1.23/0/1.22, y -0.98 (KiCad y), MP 4/5 at +-1.85, 0.97, pegs +-2.12, -0.08; ours 1,2,1 at y -0.9, MP at 1.05, pegs at 0: same orientation, EasyEDA origin 0.08 mm below ours (cs_obd SW1, 2026-10-16)'),
    'C221726': ('Button_Switch_SMD:SW_Push_1P1T_NO_CK_KSC6xxJ', 0, 0.0, 0.0, True, 'HAND: geometry fit (EasyEDA pads 1-4, ours 1,1,2,2); 5.8 x 4 mm land, so only 0/180 fit and both keep the switched pairs - either is right'),
    'C431540': ('Button_Switch_SMD:SW_SPDT_Shouhan_MSK12C02', 0, 0, 0.25, True, 'HAND: 2026-10-16 (cs_cam SW1) Shou Han MSK12C02 slide switch: pads 1-3 on ours of the same number, the four shell tabs within 0.36 mm of our SH pads and the two peg holes 0.30 mm from ours (the land sizes differ a little, the part sits the same way); residual 0.00'),
    'C46550413': ('Capacitor_SMD:CP_Elec_10x10.5', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.00, pin names 0 agree/0 differ'),
    'C970686': ('Capacitor_SMD:CP_Elec_6.3x7.7', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.03, pin names 0 agree/0 differ'),
    'C46550475': ('Capacitor_SMD:CP_Elec_8x11.9', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.25, pin names 0 agree/0 differ'),
    'C185624': ('Capacitor_SMD:C_0201_0603Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C1864231': ('Capacitor_SMD:C_0201_0603Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C335103': ('Capacitor_SMD:C_0201_0603Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C335106': ('Capacitor_SMD:C_0201_0603Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C435397': ('Capacitor_SMD:C_0201_0603Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C106207': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C106861': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C107028': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C114405': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C12530': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C13533': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C15195': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1523': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1525': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1530': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1531': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1532': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1537': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1546': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1548': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1549': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C15525': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1554': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1555': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1559': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1562': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1566': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1567': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C16772': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C1852985': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C23733': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C26404': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C2997286': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C307331': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C327205': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C32949': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C3907811': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C464953': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C505468': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C52923': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C53547': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C541404': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C541440': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C5448880': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C576715': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C82219': ('Capacitor_SMD:C_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C107083': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C107086': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C14663': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C14858': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C15849': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C1588': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C1604': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C1622': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C19666': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C19702': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C21120': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C21122': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C344195': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C57112': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C59461': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C696916': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C88219': ('Capacitor_SMD:C_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C15850': ('Capacitor_SMD:C_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C16780': ('Capacitor_SMD:C_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C28233': ('Capacitor_SMD:C_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C28323': ('Capacitor_SMD:C_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C377773': ('Capacitor_SMD:C_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C440198': ('Capacitor_SMD:C_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C45783': ('Capacitor_SMD:C_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C6627258': ('Capacitor_SMD:C_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C12891': ('Capacitor_SMD:C_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.11, pin names 0 agree/0 differ'),
    'C13585': ('Capacitor_SMD:C_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.11, pin names 0 agree/0 differ'),
    'C13832': ('Capacitor_SMD:C_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.11, pin names 0 agree/0 differ'),
    'C15008': ('Capacitor_SMD:C_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.11, pin names 0 agree/0 differ'),
    'C50254': ('Capacitor_SMD:C_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.11, pin names 0 agree/0 differ'),
    'C577211': ('Capacitor_SMD:C_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.11, pin names 0 agree/0 differ'),
    'C138687': ('Capacitor_SMD:C_1210_3225Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.04, pin names 0 agree/0 differ'),
    'C114218': ('Connector_Card:microSD_HC_Hirose_DM3AT-SF-PEJM5', 0, -0.075, 0.175, True, 'GEOMETRY (pad numbers do not match) - pin 1 not checked, residual 0.00, pin names 9 agree/0 differ'),
    'C164170': ('Connector_Card:microSD_HC_Molex_47219-2001', 180, -0.005, 0.55, True, 'pad numbers (8 matched), residual 0.00, pin names 8 agree/0 differ'),
    'C88373': ('Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical', 0, -0.762, 0, True, 'GEOMETRY (pad numbers do not match) - pin 1 not checked, residual 0.14, pin names 1 agree/0 differ'),
    'C88374': ('Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical', 270, -0.765, 0.0, True, 'HAND: EasyEDA SIG pad 1 below centre, GND 2/3 left/right; ours SIG left, GND top/bottom -> 270, origin 0.765 mm right of SIG'),
    'C88360': ('Connector_FFC-FPC:Hirose_FH12-12S-0.5SH_1x12-1MP_P0.50mm_Horizontal', 0, 0, 0.32, True, 'HAND: cs_probe 2026-10-16: EasyEDA numbers the contacts 1-12 like Hirose (13/14 the mounting tabs); all 12 land on our pads of the same number with no error'),
    'C262567': ('Connector_FFC-FPC:Jushuo_AFC07-S24FCA-00_1x24-1MP_P0.50_Horizontal', 0, -0.01, 0.65, True, 'HAND: 2026-10-12 EasyEDA marks pad 1 (and its mounting tab, numbered 25); the pad-number fit puts pad 1 on our pad 1 (KiCad: maker numbering) -> rot 0; pad numbers (24 matched), residual 0.00'),
    'C3405': ('Connector_IDC:IDC-Header_2x10_P2.54mm_Vertical', 270, 1.27, -11.43, True, 'HAND: cs_probe 2026-10-16: 2x10 box header; all 20 EasyEDA pads land on ours of the same number with no error, so pin 1 and the key notch match'),
    'C514175': ('Connector_JST:JST_GH_SM03B-GHS-TB_1x03-1MP_P1.25mm_Horizontal', 0, 0, 0, True, "HAND: 2026-10-16 (cs_cam J10) JST SM03B-GHS-TB side entry: pads 1-3 land on ours of the same number (JST circuit 1 = KiCad pad 1) and EasyEDA's two fitting nails on our MP pads (0.50 mm, nail centres only), so the mouth faces the same way; residual 0.00"),
    'C54582898': ('Connector_JST:JST_GH_SM03B-GHS-TB_1x03-1MP_P1.25mm_Horizontal', 0, 0, 3.52, True, 'pad numbers (3 matched), residual 0.00, pin names 0 agree/0 differ'),
    'C133065': ('Connector_JST:JST_GH_SM06B-GHS-TB_1x06-1MP_P1.25mm_Horizontal', 0, 0.005, 0.1, True, 'HAND: JST GH 6-pin side entry; EasyEDA pads 1-6 and the two MP pads land on ours by number (residual 0.00), pin 1 the same end (cs_obd, 2026-10-16)'),
    'C42376901': ('Connector_JST:JST_GH_SM08B-GHS-TB_1x08-1MP_P1.25mm_Horizontal', 0, 0.002, 0.27, True, 'HAND: 2026-10-16 (cs_ptz) JST SM08B-GHS-TB side entry (camera port): EasyEDA numbers the 8 contacts 1-8 left to right like JST and KiCad, the pad-number fit puts its pad 1 on ours; residual 0.01'),
    'C265003': ('Connector_JST:JST_PH_B2B-PH-SM4-TB_1x02-1MP_P2.00mm_Vertical', 0, 0, 0.62, True, "HAND: 2026-10-12 JST B2B-PH 2-pin top entry: EasyEDA's pin-1 dot sits at its pad 1 and the fit puts that on our pad 1 (KiCad pad 1 = JST circuit 1 per ePH drawing); residual 0.00"),
    'C225233': ('Connector_JST:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal', 0, 0, -0.06, True, 'HAND: 2026-10-16 (cs_cam J2, J3) CJT A2001WR-S-2P, the JST PH S2B-PH-SM4-TB side entry: pads 1-2 on ours of the same number (pin 1 = + on both cs_cam plugs) and both nails on our MP pads (0.07 mm), mouth the same way; residual 0.00'),
    'C295747': ('Connector_JST:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal', 0, 0, -0.08, True, 'HAND: 2026-10-26 (cs_cam J3, J4) JST S2B-PH-SM4-TB-LF-SN, the fab-time merge for C225233: the same EasyEDA land as C225233 (pads 1-2 on ours of the same number, pin 1 = + on both plugs; both nails on our MP pads), mouth the same way; residual 0.00'),
    'C265101': ('Connector_JST:JST_PH_S3B-PH-SM4-TB_1x03-1MP_P2.00mm_Horizontal', 180, 0, 0.08, True, 'HAND: cs_rad 2026-10-20: EasyEDA draws the contacts at the bottom (pad 1 at +2.00, +2.77, tabs "0" at the top); turned 180 its pads 1-3 land on ours 1-3 with no error and its tabs on our MP pads'),
    'C265102': ('Connector_JST:JST_PH_S4B-PH-SM4-TB_1x04-1MP_P2.00mm_Horizontal', 180, 0, -0.14, True, "HAND: 2026-10-12 JST S4B-PH 4-pin side entry (I/O board): EasyEDA's pin-1 mark is at its pad 1, fitted onto our pad 1 (JST circuit 1); mouth side matches at rot 180; residual 0.00"),
    'C160388': ('Connector_JST:JST_SH_BM02B-SRSS-TB_1x02-1MP_P1.00mm_Vertical', 180, 0, -0.075, True, "HAND: 2026-10-12 JST BM02B-SRSS top entry: EasyEDA's pin-1 dot at its pad 1 lands on our pad 1 (JST SH circuit 1); the 180 deg turn is the libraries' different 0 deg; residual 0.00"),
    'C160390': ('Connector_JST:JST_SH_BM04B-SRSS-TB_1x04-1MP_P1.00mm_Vertical', 0, 0, -0.065, True, "HAND: 2026-10-12 JST BM04B-SRSS top entry (Qwiic): EasyEDA's pin-1 dot at its pad 1 lands on our pad 1 = Qwiic GND per the JST SH drawing; residual 0.00"),
    'C160402': ('Connector_JST:JST_SH_SM02B-SRSS-TB_1x02-1MP_P1.00mm_Horizontal', 0, 0, 0.06, True, 'HAND: 2026-10-16 (cs_cam J6, J8) JST SM02B-SRSS-TB side entry: pads 1-2 on ours of the same number and both nails on our MP pads (0.005 mm), mouth the same way; residual 0.00'),
    'C2845362': ('Connector_JST:JST_SH_SM03B-SRSS-TB_1x03-1MP_P1.00mm_Horizontal', 0, 0, 0.18, True, "HAND: 2026-10-16 (cs_ptz) JST SM03B-SRSS-TB side entry: EasyEDA's pin-1 dot sits at its pad 1 and the pad-number fit puts it on our pad 1 (KiCad numbers JST circuits); residual 0.00"),
    'C160404': ('Connector_JST:JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal', 0, 0, 0.06, True, 'HAND: 2026-10-16 (cs_cam J7, J11) JST SM04B-SRSS-TB side entry: pads 1-4 on ours of the same number (circuit 1 = pad 1, Qwiic GND on J11) and both nails on our MP pads (0.005 mm), mouth the same way; residual 0.00'),
    'C2845363': ('Connector_JST:JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal', 0, 0, 0.11, True, "HAND: 2026-10-16 (cs_ptz) JST SM04B-SRSS-TB side entry (Qwiic): EasyEDA's pin-1 dot at its pad 1 lands on our pad 1 = Qwiic GND per the JST SH drawing; residual 0.00"),
    'C160407': ('Connector_JST:JST_SH_SM08B-SRSS-TB_1x08-1MP_P1.00mm_Horizontal', 0, 0, 0.06, True, 'HAND: cs_probe 2026-10-25 (J8 Lepton socket) JST SM08B-SRSS-TB side entry: pads 1-8 on ours of the same number and both nails on our MP pads, as C160404; EasyEDA pin names are bare numbers; residual 0.00'),
    'C2845369': ('Connector_JST:JST_SH_SM10B-SRSS-TB_1x10-1MP_P1.00mm_Horizontal', 0, 0, 0.14, True, "HAND: 2026-10-16 (cs_ptz) JST SM10B-SRSS-TB side entry (lens ports): EasyEDA's pin-1 dot at the pad-1 end lands on our pad 1 (JST circuit 1); residual 0.00"),
    'C161861': ('Connector_JST:JST_XH_S4B-XH-SM4-TB_1x04-1MP_P2.50mm_Horizontal', 0, 0, -0.25, True, "HAND: 2026-10-16 (cs_ptz) JST S4B-XH-SM4-TB side entry (steppers): EasyEDA's pin-1 mark at its pad 1 lands on our pad 1 (JST circuit 1); residual 0.00"),
    'C122431': ('Connector_Molex:Molex_Micro-Fit_3.0_43045-0200_2x01_P3.00mm_Horizontal', 180, 0, -1.5, True, "HAND: 2026-10-12 Molex Micro-Fit 43045-0200: EasyEDA marks pin 1 (the latch-side row) and the fit puts it on our pad 1 = BAT+ per Molex's drawing; residual 0.00"),
    'C124378': ('Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical', 270, 0, -3.81, True, 'HAND: 2026-10-15 (pipeline demo board) 1x4 2.54 mm header: all 4 EasyEDA pads land on our pads of the same number (max err 0.000 mm), pin 1 the square pad on both'),
    'C27438': ('Connector_PinSocket_2.54mm:PinSocket_1x08_P2.54mm_Vertical', 270, 0, -8.89, True, 'HAND: 2026-10-12 unkeyed 1x8 socket: symmetric body, pins in one row; EasyEDA pad 1 (marked) lands on our pad 1, any fitting turn is electrically the same; residual 0.00'),
    'C2977589': ('Connector_PinSocket_2.54mm:PinSocket_2x20_P2.54mm_Vertical', 90, -1.27, -24.13, True, 'HAND: 2026-10-12 unkeyed 2x20 socket: EasyEDA numbers the two rows mirrored against KiCad PinSocket, so no turn matches all numbers; geometry fit at 90 deg puts every pad on a pad and the body has no key, so it fits either way; residual 0.00'),
    'C35165': ('Connector_PinSocket_2.54mm:PinSocket_2x20_P2.54mm_Vertical', 90, -1.27, -24.13, True, 'HAND: geometry fit; EasyEDA numbers the socket like a header (rows mirrored vs KiCad PinSocket), body is symmetric so 90/270 are both right; offset = array centre (KiCad anchor is pin 1)'),
    'C165948': ('Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12', 0, 0, 1.575, True, 'pad numbers (8 matched), residual 0.00, pin names 8 agree/0 differ'),
    'C5337088': ('Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12', 0, 0, 1.665, True, 'pad numbers (8 matched), residual 0.00, pin names 8 agree/0 differ'),
    'C96341': ('Crystal:Crystal_SMD_2012-2Pin_2.0x1.2mm', 0, 0, 0, True, 'HAND: 2026-10-12 2012 2-pad 32.768 kHz crystal: no polarity (either pad can be XL1); EasyEDA marks pad 1, fitted onto our pad 1; residual 0.05'),
    'C3008209': ('Crystal:Crystal_SMD_2016-4Pin_2.0x1.6mm', 0, 0, 0, True, "HAND: 2026-10-12 2016 4-pad crystal: EasyEDA's pin-1 mark at its pad 1 lands on our pad 1 (crystal pads 1/3, GND 2/4 in both); residual 0.00"),
    'C5189005': ('Crystal:Crystal_SMD_2016-4Pin_2.0x1.6mm', 0, 0, 0, True, "HAND: 2026-10-12 2016 4-pad 32 MHz crystal: EasyEDA's pin-1 mark at its pad 1 lands on our pad 1 (crystal pads 1/3, GND 2/4 in both); residual 0.08"),
    'C32346': ('Crystal:Crystal_SMD_3215-2Pin_3.2x1.5mm', 180, 0, 0, True, 'HAND: 2026-10-12 3215 2-pad 32.768 kHz crystal: no polarity; EasyEDA marks pad 1, fitted onto our pad 1; residual 0.00'),
    'C15192': ('Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm', 0, 0, 0, True, 'pad numbers (4 matched), residual 0.00, pin names 2 agree/0 differ'),
    'C20625731': ('Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm', 0, 0, 0, True, 'HAND: cs_probe 2026-10-16: EasyEDA 1, 3 crystal and 2, 4 GND as ours; the 4 pads land on the same numbers with no error'),
    'C2885591': ('Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm', 0, 0.0, 0.0, True, 'HAND: EasyEDA API refused this part (fetch again); assumed like C15192 (same 3225 4-pad crystal land, pads 1/3 crystal, 2/4 GND, rot 0) - CHECK in JLC preview'),
    'C9006': ('Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm', 0, 0, 0, True, 'pad numbers (4 matched), residual 0.00, pin names 2 agree/0 differ'),
    'C9010': ('Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm', 0, 0, 0, True, 'pad numbers (4 matched), residual 0.10, pin names 2 agree/0 differ'),
    'C113958': ('Diode_SMD:D_SMA', 0, 0, 0, True, "HAND: 2026-10-12 D_SMA diode (I/O board): EasyEDA's cathode bar is at its pad 1, fitted onto our pad 1 = K (KiCad diode pad 1 = cathode); residual 0.19"),
    'C132932': ('Diode_SMD:D_SMA', 0, 0, 0, True, 'HAND: cs_probe 2026-10-16: SMAJ70CA is bidirectional, so either way round is right; pads land on the same numbers'),
    'C14332': ('Diode_SMD:D_SMA', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.57, pin names 2 agree/0 differ'),
    'C2480': ('Diode_SMD:D_SMA', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.04, pin names 2 agree/0 differ'),
    'C2482': ('Diode_SMD:D_SMA', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.20, pin names 2 agree/0 differ'),
    'C364284': ('Diode_SMD:D_SMA', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.20, pin names 2 agree/0 differ'),
    'C840755': ('Diode_SMD:D_SMA', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.20, pin names 2 agree/0 differ'),
    'C8678': ('Diode_SMD:D_SMA', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.20, pin names 2 agree/0 differ'),
    'C95872': ('Diode_SMD:D_SMA', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.20, pin names 2 agree/0 differ'),
    'C114007': ('Diode_SMD:D_SMB', 0, 0, 0, True, 'HAND: SMBJ58CA is bidirectional (CA): either way round is right; pads land by number, residual 0.44 (EasyEDA lands are wider apart) (cs_obd, 2026-10-16)'),
    'C123820': ('Diode_SMD:D_SMB', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.21, pin names 2 agree/0 differ'),
    'C152104': ('Diode_SMD:D_SMB', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.21, pin names 2 agree/0 differ'),
    'C1973217': ('Diode_SMD:D_SMB', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.23, pin names 2 agree/0 differ'),
    'C83325': ('Diode_SMD:D_SMB', 0, 0, 0, False, 'HAND: 2026-10-16 (cs_ptz) SMBJ33CA is a bidirectional TVS (CA suffix): no cathode, either turn is right; EasyEDA pad 1 fitted on our pad 1; residual 0.24'),
    'C151905': ('Diode_SMD:D_SMC', 180, 0, 0, True, 'HAND: cs_satpower 2026-11-09 D1 SMCJ18CA is bidirectional, so either end is right; EasyEDA pad 1 at +x, ours at -x: 180; residual 0.05'),
    'C151906': ('Diode_SMD:D_SMC', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.03, pin names 2 agree/0 differ'),
    'C173417': ('Diode_SMD:D_SOD-123', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.01, pin names 2 agree/0 differ'),
    'C173422': ('Diode_SMD:D_SOD-123', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.01, pin names 2 agree/0 differ'),
    'C173427': ('Diode_SMD:D_SOD-123', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.01, pin names 2 agree/0 differ'),
    'C173429': ('Diode_SMD:D_SOD-123', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.01, pin names 2 agree/0 differ'),
    'C2110': ('Diode_SMD:D_SOD-123', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.04, pin names 2 agree/0 differ'),
    'C81598': ('Diode_SMD:D_SOD-123', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.08, pin names 2 agree/0 differ'),
    'C8598': ('Diode_SMD:D_SOD-123', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.05, pin names 2 agree/0 differ'),
    'C123790': ('Diode_SMD:D_SOD-123F', 0, 0, 0, True, 'HAND: demo5v D1 2026-11-20: EasyEDA silk bar and arrow point at pad 1 on the left = cathode, ours pad 1 = K on the left; pad numbers matched at rot 0, residual 0.25'),
    'C123800': ('Diode_SMD:D_SOD-123F', 0, 0, 0, True, "HAND: 2026-10-16 (cs_cam D4) SMF12A unidirectional TVS, SOD-123F: EasyEDA's cathode bar and triangle point at its pad 1 (left), our pad 1 = K on CHG_VIN; pin names C/A against our K/A; residual 0.25"),
    'C523840': ('Diode_SMD:D_SOD-123F', 0, 0, 0, True, 'HAND: SMF33A unidirectional TVS; EasyEDA pad 1 carries the silk cathode bar, KiCad pad 1 = K: pads land by number, residual 0.23 (cs_obd, 2026-10-16)'),
    'C74210': ('Diode_SMD:D_SOD-123F', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.25, pin names 2 agree/0 differ'),
    'C124205': ('Diode_SMD:D_SOD-323', 0, 0.0, 0.0, True, 'HAND: 2026-10-12, EasyEDA symbol pins are only "1"/"2": its footprint marks the cathode (silk bar at x -0.45 and the two marks) on pad 1, left; KiCad D_SOD-323 pad 1 = K, left; BAT54WS data sheet pin 1 = cathode -> rot 0; residual 0.12'),
    'C173434': ('Diode_SMD:D_SOD-323', 0, 0, 0, True, 'HAND: cs_satpower 2026-11-09 BZT52C6V2S SOD-323: EasyEDA cathode bar beside its pad 1, our pad 1 is K: rot 0; residual 0.12'),
    'C173436': ('Diode_SMD:D_SOD-323', 0, 0, 0, True, 'HAND: cs_satpower 2026-11-09 BZT52C5V1S SOD-323: EasyEDA cathode bar beside its pad 1, our pad 1 is K: rot 0; residual 0.12'),
    'C207246': ('Diode_SMD:D_SOD-323', 0, 0, 0, True, "HAND: 2026-10-12 SOD-323 diode (I/O board): EasyEDA's cathode bar is at its pad 1, fitted onto our pad 1 = K; residual 0.06"),
    'C2128': ('Diode_SMD:D_SOD-323', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.12, pin names 2 agree/0 differ'),
    'C3040452': ('Diode_SMD:D_SOD-323', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.09, pin names 2 agree/0 differ'),
    'C402232': ('Diode_SMD:D_SOD-323', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.15, pin names 2 agree/0 differ'),
    'C51450': ('Diode_SMD:D_SOD-323', 0, 0, 0, True, 'HAND: 2026-10-20 (NAV54L) Nexperia PESD3V3L1BA is a bidirectional ESD diode (EasyEDA footprint SOD-323 ..._BI): either way round is right; pad numbers fit at rot 0, residual 0.15'),
    'C20974': ('Fuse:Fuse_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.04, pin names 0 agree/0 differ'),
    'C20981': ('Fuse:Fuse_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C3105': ('Fuse:Fuse_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C315892': ('Fuse:Fuse_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C32404': ('Fuse:Fuse_1812_4532Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.29, pin names 0 agree/0 differ'),
    'C13982': ('Fuse:Fuse_Littelfuse-NANO2-451_453', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.12, pin names 0 agree/0 differ'),
    'C27515': ('Fuse:Fuse_Littelfuse-NANO2-451_453', 0, 0.0, 0.0, False, 'HAND: 2026-10-14 (list 12) Littelfuse 0451004.MRL, the 4 A part of the same 451 series, package and land as C99547 / C13982 (fitted rot 0, centred; the fuse is not polarised): EasyEDA footprint not fetched'),
    'C99547': ('Fuse:Fuse_Littelfuse-NANO2-451_453', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.00, pin names 0 agree/0 differ'),
    'C99548': ('Fuse:Fuse_Littelfuse-NANO2-451_453', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.12, pin names 0 agree/0 differ'),
    'C237380': ('Inductor_SMD:L_0201_0603Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C237443': ('Inductor_SMD:L_0201_0603Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C237447': ('Inductor_SMD:L_0201_0603Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C97850': ('Inductor_SMD:L_0201_0603Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C98039': ('Inductor_SMD:L_0201_0603Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C12669': ('Inductor_SMD:L_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C12670': ('Inductor_SMD:L_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C76883': ('Inductor_SMD:L_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C14709': ('Inductor_SMD:L_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.09, pin names 0 agree/0 differ'),
    'C76799': ('Inductor_SMD:L_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.09, pin names 0 agree/0 differ'),
    'C1015': ('Inductor_SMD:L_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.09, pin names 0 agree/0 differ'),
    'C2044788': ('Inductor_SMD:L_0805_2012Metric', 0, 0.0, 0.0, False, 'HAND: EasyEDA API refused this part (fetch again); non-polarised 0805 chip, standard EasyEDA L0805 footprint is centred, rot 0'),
    'C92925': ('Inductor_SMD:L_1008_2520Metric', 180, 0, 0, False, 'pad numbers (2 matched), residual 0.04, pin names 0 agree/0 differ'),
    'C250235': ('Inductor_SMD:L_1210_3225Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.20, pin names 0 agree/0 differ'),
    'C780205': ('Inductor_SMD:L_Bourns_SRP1245A', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.20, pin names 0 agree/0 differ'),
    'C97002': ('Inductor_SMD:L_Cenker_CKCS201610', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.00, pin names 0 agree/0 differ'),
    'C98350': ('Inductor_SMD:L_Cenker_CKCS252012', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.05, pin names 0 agree/0 differ'),
    'C167967': ('Inductor_SMD:L_Changjiang_FNR5040S', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.30, pin names 0 agree/0 differ'),
    'C168133': ('Inductor_SMD:L_Changjiang_FNR8040S', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.00, pin names 0 agree/0 differ'),
    'C167200': ('Inductor_SMD:L_Changjiang_FXL0420', 180, 0, 0, False, 'pad numbers (2 matched), residual 0.18, pin names 0 agree/0 differ'),
    'C167203': ('Inductor_SMD:L_Changjiang_FXL0420', 180, 0, 0, False, 'pad numbers (2 matched), residual 0.18, pin names 0 agree/0 differ'),
    'C167205': ('Inductor_SMD:L_Changjiang_FXL0420', 180, 0, 0, False, 'pad numbers (2 matched), residual 0.18, pin names 0 agree/0 differ'),
    'C167206': ('Inductor_SMD:L_Changjiang_FXL0420', 180, 0, 0, False, 'pad numbers (2 matched), residual 0.18, pin names 0 agree/0 differ'),
    'C167208': ('Inductor_SMD:L_Changjiang_FXL0420', 180, 0, 0, False, 'pad numbers (2 matched), residual 0.18, pin names 0 agree/0 differ'),
    'C408467': ('Inductor_SMD:L_Sunlord_MWSA0605S', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.02, pin names 0 agree/0 differ'),
    'C36402': ('Inductor_SMD:L_Sunlord_SWPA3012S', 180, 0, 0, False, 'pad numbers (2 matched), residual 0.00, pin names 0 agree/0 differ'),
    'C45403': ('Inductor_SMD:L_Sunlord_SWPA3015S', 180, 0, 0, False, 'pad numbers (2 matched), residual 0.00, pin names 0 agree/0 differ'),
    'C15857': ('Inductor_SMD:L_Sunlord_SWPA8040S', 180, 0, 0, False, 'pad numbers (2 matched), residual 0.33, pin names 0 agree/0 differ'),
    'C404503': ('Inductor_SMD:L_TDK_VLS6045EX_VLS6045AF', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.10, pin names 0 agree/0 differ'),
    'C12624': ('LED_SMD:LED_0603_1608Metric', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.04, pin names 2 agree/0 differ'),
    'C2286': ('LED_SMD:LED_0603_1608Metric', 0, 0.0, 0.0, True, 'HAND: by pin name (PADMAP: EasyEDA 1=A right, 2=K left; ours 1=K left, 2=A right), so rot 0; the pad-number fit gave 180 = LED backwards (the owner 2026-10-11)'),
    'C2287': ('LED_SMD:LED_0603_1608Metric', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.04, pin names 2 agree/0 differ'),
    'C2986059': ('LED_SMD:LED_0603_1608Metric', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.01, pin names 2 agree/0 differ'),
    'C72043': ('LED_SMD:LED_0603_1608Metric', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.04, pin names 2 agree/0 differ'),
    'C2297': ('LED_SMD:LED_0805_2012Metric', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.11, pin names 2 agree/0 differ'),
    'C52917434': ('LED_SMD:LED_WS2812B-2020_PLCC4_2.0x2.0mm', 0, 0, 0, True, 'pad numbers (4 matched), residual 0.05, pin names 3 agree/0 differ'),
    'C621395': ('Package_DFN_QFN:DFN-14-1EP_3x4.5mm_P0.65mm_EP1.65x4.25mm', 270, 0, 0, True, 'pad numbers (15 matched), residual 0.00, pin names 14 agree/0 differ'),
    'C15483': ('Package_DFN_QFN:DFN-14-1EP_3x4mm_P0.5mm_EP1.7x3.3mm', 270, 0, 0, True, 'pad numbers (15 matched), residual 0.00, pin names 14 agree/0 differ'),
    'C702907': ('Package_DFN_QFN:HVQFN-40-1EP_6x6mm_P0.5mm_EP4.1x4.1mm', 0, 0, 0, True, 'pad numbers (41 matched), residual 0.03, pin names 34 agree/0 differ'),
    'C5181768': ('Package_DFN_QFN:QFN-20-1EP_3x3mm_P0.4mm_EP1.65x1.65mm', 270, 0, 0, True, 'pad numbers (21 matched), residual 0.04, pin names 19 agree/0 differ'),
    'C42415655': ('Package_DFN_QFN:QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm', 0, 0, 0, True, 'pad numbers (81 matched), residual 0.04, pin names 80 agree/0 differ'),
    'C2682616': ('Package_DFN_QFN:TDFN-8-1EP_2x2mm_P0.5mm_EP0.8x1.2mm', 270, 0, 0, True, 'pad numbers (9 matched), residual 0.05, pin names 7 agree/0 differ'),
    'C20345498': ('Package_DFN_QFN:Texas_RGE0024C_VQFN-24-1EP_4x4mm_P0.5mm_EP2.1x2.1mm', 0, 0, 0, True, 'pad numbers (25 matched), residual 0.04, pin names 20 agree/1 differ'),
    'C29953': ('Package_DFN_QFN:Texas_RGP0020H_VQFN-20-1EP_4x4mm_P0.5mm_EP2.4x2.4mm', 0, 0, 0, True, 'pad numbers (21 matched), residual 0.11, pin names 18 agree/0 differ'),
    'C129354': ('Package_DFN_QFN:Texas_RTW_WQFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm', 270, 0, 0, True, 'pad numbers (25 matched), residual 0.05, pin names 21 agree/0 differ'),
    'C182336': ('Package_DFN_QFN:Texas_RTW_WQFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm', 0, 0, 0, True, 'pad numbers (25 matched), residual 0.06, pin names 23 agree/0 differ'),
    'C2864534': ('Package_DFN_QFN:Texas_RTW_WQFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm', 0, 0, 0, True, 'pad numbers (25 matched), residual 0.07, pin names 21 agree/0 differ'),
    'C2649810': ('Package_DFN_QFN:Texas_RUK0020B_WQFN-20-1EP_3x3mm_P0.4mm_EP1.7x1.7mm', 270, 0, 0, True, 'pad numbers (21 matched), residual 0.10, pin names 15 agree/0 differ'),
    'C128396': ('Package_DFN_QFN:Texas_UQFN-10_1.5x2mm_P0.5mm', 270, 0, 0, True, 'pad numbers (10 matched), residual 0.04, pin names 9 agree/0 differ'),
    'C2150710': ('Package_DFN_QFN:VQFN-28-1EP_5x5mm_P0.5mm_EP3.7x3.7mm', 270, 0, 0, True, 'pad numbers (29 matched), residual 0.05, pin names 25 agree/1 differ'),
    'C132291': ('Package_DFN_QFN:WQFN-14-1EP_2.5x2.5mm_P0.5mm_EP1.45x1.45mm', 270, 0, 0, True, 'pad numbers (15 matched), residual 0.08, pin names 12 agree/0 differ'),
    'C2836813': ('Package_LGA:Bosch_LGA-14_3x2.5mm_P0.5mm', 180, 0, 0, True, 'pad numbers (14 matched), residual 0.09, pin names 13 agree/0 differ'),
    'C92489': ('Package_LGA:Bosch_LGA-8_2.5x2.5mm_P0.65mm_ClockwisePinNumbering', 90, 0, 0, True, 'pad numbers (8 matched), residual 0.24, pin names 6 agree/0 differ'),
    'C3664478': ('Package_LGA:Bosch_LGA-8_3x3mm_P0.8mm_ClockwisePinNumbering', 90, 0, 0, True, 'pad numbers (8 matched), residual 0.01, pin names 6 agree/0 differ'),
    'C481766': ('Package_LGA:LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y', 0, 0, 0, True, 'pad numbers (14 matched), residual 0.02, pin names 12 agree/0 differ'),
    'C967633': ('Package_LGA:LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y', 0, 0, 0, True, 'pad numbers (14 matched), residual 0.10, pin names 10 agree/0 differ'),
    'C81720': ('Package_QFP:LQFP-48_7x7mm_P0.5mm', 270, 0, 0, True, 'pad numbers (48 matched), residual 0.09, pin names 48 agree/0 differ'),
    'C507866': ('Package_SO:Diodes_SO-8EP', 270, 0, 0, True, 'pad numbers (9 matched), residual 0.50, pin names 5 agree/0 differ'),
    'C841384': ('Package_SO:HSOP-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.1mm', 0, 0, 0, True, 'pad numbers (9 matched), residual 0.05, pin names 8 agree/0 differ'),
    'C113356': ('Package_SO:HTSSOP-28-1EP_4.4x9.7mm_P0.65mm_EP2.85x5.4mm', 270, 0, 0, True, 'pad numbers (29 matched), residual 0.01, pin names 28 agree/0 differ'),
    'C442493': ('Package_SO:HTSSOP-28-1EP_4.4x9.7mm_P0.65mm_EP2.85x5.4mm', 270, 0, 0, True, 'pad numbers (29 matched), residual 0.01, pin names 28 agree/0 differ'),
    'C37593': ('Package_SO:MSOP-10_3x3mm_P0.5mm', 270, 0, 0, True, 'pad numbers (10 matched), residual 0.01, pin names 9 agree/0 differ'),
    'C478093': ('Package_SO:MSOP-10_3x3mm_P0.5mm', 270, 0, 0, True, 'pad numbers (10 matched), residual 0.07, pin names 10 agree/0 differ'),
    'C49851': ('Package_SO:MSOP-10_3x3mm_P0.5mm', 270, 0, 0, True, 'pad numbers (10 matched), residual 0.01, pin names 8 agree/0 differ'),
    'C189961': ('Package_SO:MSOP-8_3x3mm_P0.65mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.04, pin names 7 agree/0 differ'),
    'C201698': ('Package_SO:MSOP-8_3x3mm_P0.65mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.02, pin names 7 agree/0 differ'),
    'C880333': ('Package_SO:MSOP-8_3x3mm_P0.65mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.09, pin names 7 agree/0 differ'),
    'C516859': ('Package_SO:SO-4_4.4x3.9mm_P2.54mm', 270, 0, 0, True, 'HAND: cs_probe 2026-10-16: EasyEDA CAT (pin 2) is our K, AN (1) our A, D (3, 4) the switch; pads land on the same numbers (residual 0.10)'),
    'C146286': ('Package_SO:SO-4_4.4x4.3mm_P2.54mm', 270, 0, 0, True, "HAND: cs_probe 2026-10-25 VOM1271T: our symbol uses EasyEDA's pin names (1 A1, 2 C1 LED; 3 C2 output -, 4 A2 output +), which match Vishay's drawing, and the pad-number fit lands all 4 on ours; residual 0.12"),
    'C431178': ('Package_SO:SO-8_3.9x4.9mm_P1.27mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.03, pin names 8 agree/0 differ'),
    'C155176': ('Package_SO:SOIC-14_3.9x8.7mm_P1.27mm', 270, 0, 0, True, 'pad numbers (14 matched), residual 0.15, pin names 13 agree/0 differ'),
    'C153038': ('Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.13, pin names 7 agree/0 differ'),
    'C2060769': ('Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.24, pin names 6 agree/0 differ'),
    'C235992': ('Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.13, pin names 7 agree/0 differ'),
    'C2860648': ('Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.13, pin names 7 agree/0 differ'),
    'C3235215': ('Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.13, pin names 7 agree/0 differ'),
    'C366164': ('Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.24, pin names 8 agree/0 differ'),
    'C7377': ('Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 270, 0, 0, True, 'HAND: demo5v U7 2026-11-20: the 4 differing names are spellings of the same pins (EasyEDA -INA/+INA/+INB/-INB, ours INA-/INA+/INB+/INB- on pads 2/3/5/6, MCP6002 SOIC-8 table); 8 pads matched at 270, residual 0.13'),
    'C7955': ('Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.24, pin names 5 agree/0 differ'),
    'C97521': ('Package_SO:SOIC-8_5.3x5.3mm_P1.27mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.06, pin names 7 agree/0 differ'),
    'C42459160': ('Package_SO:SSOP-10-1EP_3.9x4.9mm_P1mm_EP2.1x3.3mm', 270, 0, 0, True, 'pad numbers (11 matched), residual 0.36, pin names 10 agree/0 differ'),
    'C123752': ('Package_SO:SSOP-8_2.95x2.8mm_P0.65mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.12, pin names 7 agree/0 differ'),
    'C477928': ('Package_SO:TI_SO-PowerPAD-8', 270, 0, 0, True, "HAND: cs_satpower 2026-11-09 LM5164DDA: pads 1-8 land on ours by number (pin names agree); the 0.98 mm error is EasyEDA's one exposed pad against KiCad's four EP sub-pads; residual 0.99"),
    'C6059': ('Package_SO:TSSOP-14_4.4x5mm_P0.65mm', 270, 0, 0, True, 'pad numbers (14 matched), residual 0.06, pin names 13 agree/0 differ'),
    'C7663': ('Package_SO:TSSOP-14_4.4x5mm_P0.65mm', 270, 0, 0, True, 'pad numbers (14 matched), residual 0.06, pin names 13 agree/0 differ'),
    'C201653': ('Package_SO:TSSOP-16_4.4x5mm_P0.65mm', 270, 0, 0, True, 'pad numbers (16 matched), residual 0.01, pin names 13 agree/0 differ'),
    'C206177': ('Package_SO:TSSOP-16_4.4x5mm_P0.65mm', 270, 0, 0, True, 'pad numbers (16 matched), residual 0.01, pin names 15 agree/0 differ'),
    'C48263': ('Package_SO:TSSOP-16_4.4x5mm_P0.65mm', 270, 0, 0, True, 'pad numbers (16 matched), residual 0.01, pin names 16 agree/0 differ'),
    'C783615': ('Package_SO:TSSOP-16_4.4x5mm_P0.65mm', 270, 0, 0, True, 'pad numbers (16 matched), residual 0.01, pin names 13 agree/0 differ'),
    'C130203': ('Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm', 270, 0, 0, True, 'pad numbers (24 matched), residual 0.16, pin names 23 agree/0 differ'),
    'C130204': ('Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm', 270, 0, 0, True, 'pad numbers (24 matched), residual 0.16, pin names 21 agree/0 differ'),
    'C458788': ('Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm', 270, 0, 0, True, 'pad numbers (24 matched), residual 0.16, pin names 19 agree/0 differ'),
    'C57156': ('Package_SO:TSSOP-28_4.4x9.7mm_P0.65mm', 270, 0, 0, True, 'pad numbers (28 matched), residual 0.01, pin names 27 agree/0 differ'),
    'C130024': ('Package_SO:VSSOP-8_2.3x2mm_P0.5mm', 180, 0, 0, True, 'pad numbers (8 matched), residual 0.15, pin names 7 agree/0 differ'),
    'C21404': ('Package_SO:VSSOP-8_2.3x2mm_P0.5mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.15, pin names 7 agree/0 differ'),
    'C2871792': ('Package_SO:VSSOP-8_2.3x2mm_P0.5mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.00, pin names 7 agree/0 differ'),
    'C33196': ('Package_SO:VSSOP-8_2.3x2mm_P0.5mm', 180, 0, 0, True, 'pad numbers (8 matched), residual 0.05, pin names 7 agree/0 differ'),
    'C53434': ('Package_SO:VSSOP-8_2.3x2mm_P0.5mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.15, pin names 5 agree/0 differ'),
    'C701641': ('Package_SO:VSSOP-8_2.3x2mm_P0.5mm', 180, 0, 0, True, 'pad numbers (8 matched), residual 0.00, pin names 7 agree/0 differ'),
    'C110543': ('Package_SO:VSSOP-8_3x3mm_P0.65mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.02, pin names 1 agree/0 differ'),
    'C398356': ('Package_SO:VSSOP-8_3x3mm_P0.65mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.09, pin names 8 agree/0 differ'),
    'C5214797': ('Package_SO:VSSOP-8_3x3mm_P0.65mm', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.09, pin names 8 agree/0 differ'),
    'C39159': ('Package_SON:Texas_DSG0008A_WSON-8-1EP_2x2mm_P0.5mm_EP0.9x1.6mm', 0, 0, 0, True, "HAND: 2026-10-16 (cs_cam U16) DRV8837DSGR: all 9 pads on ours of the same number; the one pin-name difference, 7 nSLEEP (ours) / nSPLEEP (EasyEDA), is a typo in EasyEDA's symbol; residual 0.00"),
    'C3234119': ('Package_SON:VSON-8-1EP_3x3mm_P0.65mm_EP1.65x2.4mm', 270, 0, 0, True, 'pad numbers (9 matched), residual 0.05, pin names 6 agree/0 differ'),
    'C3034939': ('Package_SON:WSON-12-1EP_3x2mm_P0.5mm_EP1x2.65', 270, 0, 0, True, 'pad numbers (13 matched), residual 0.00, pin names 12 agree/0 differ'),
    'C15163': ('Package_SON:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm', 0, 0, 0, True, 'pad numbers (7 matched), residual 0.14, pin names 5 agree/0 differ'),
    'C22412867': ('Package_SON:WSON-8-1EP_8x6mm_P1.27mm_EP3.4x4.3mm', 0, 0, 0, True, 'pad numbers (9 matched), residual 0.25, pin names 8 agree/0 differ'),
    'C6186': ('Package_TO_SOT_SMD:SOT-223-3_TabPin2', 180, 0, 0, True, 'GEOMETRY (pad numbers do not match) - pin 1 not checked, residual 0.18, pin names 2 agree/0 differ'),
    'C12067': ('Package_TO_SOT_SMD:SOT-23', 180, 0.054, 0, True, "HAND: 2026-10-12 SOT-23 (3-pin): EasyEDA's pin-1 dot at its pad 1 lands on our pad 1; JEDEC SOT-23 numbering in both libraries; residual 0.22"),
    'C133092': ('Package_TO_SOT_SMD:SOT-23', 180, 0.101, 0, True, 'HAND: cs_satpower 2026-11-09 NUP3105L: EasyEDA pads 1-3 land on ours of the same number (SOT-23 numbering, pin 3 the common); lines 1 and 2 are alike; residual 0.41'),
    'C145516': ('Package_TO_SOT_SMD:SOT-23', 180, 0.071, 0, True, 'pad numbers (3 matched), residual 0.28, pin names 3 agree/0 differ'),
    'C15127': ('Package_TO_SOT_SMD:SOT-23', 180, 0.071, 0, True, 'pad numbers (3 matched), residual 0.28, pin names 3 agree/0 differ'),
    'C201738': ('Package_TO_SOT_SMD:SOT-23', 180, 0.054, 0, True, 'pad numbers (3 matched), residual 0.22, pin names 2 agree/0 differ'),
    'C20526': ('Package_TO_SOT_SMD:SOT-23', 180, 0, 0, True, 'pad numbers (3 matched), residual 0.08, pin names 3 agree/0 differ'),
    'C20917': ('Package_TO_SOT_SMD:SOT-23', 180, 0, 0, True, 'pad numbers (3 matched), residual 0.08, pin names 3 agree/0 differ'),
    'C2145': ('Package_TO_SOT_SMD:SOT-23', 180, 0, 0, True, 'pad numbers (3 matched), residual 0.08, pin names 3 agree/0 differ'),
    'C2500': ('Package_TO_SOT_SMD:SOT-23', 180, 0.101, 0, True, "HAND: cs_probe 2026-10-16: EasyEDA names its pins 1-3 only; our BAV99 symbol A=1, K=2, K/A=3 is Nexperia's (1 a1, 2 k2, 3 k1/a2) and the 3 pads land on the same numbers (pad length differences: residual 0.40)"),
    'C37704': ('Package_TO_SOT_SMD:SOT-23', 180, 0.101, 0, True, 'pad numbers (3 matched), residual 0.40, pin names 1 agree/0 differ'),
    'C38423': ('Package_TO_SOT_SMD:SOT-23', 180, 0.101, 0, True, 'pad numbers (3 matched), residual 0.40, pin names 2 agree/0 differ'),
    'C40752': ('Package_TO_SOT_SMD:SOT-23', 180, 0, 0, True, 'pad numbers (3 matched), residual 0.08, pin names 3 agree/0 differ'),
    'C40919': ('Package_TO_SOT_SMD:SOT-23', 180, 0.054, 0, True, 'HAND: BAV199 (Nexperia: 1 anode, 2 cathode, 3 common); EasyEDA pads 1/2 on one side, 3 alone, as KiCad SOT-23; pads land by number, residual 0.22 (EasyEDA lands are longer) (cs_obd, 2026-10-16)'),
    'C41283': ('Package_TO_SOT_SMD:SOT-23', 180, 0, 0, True, 'pad numbers (3 matched), residual 0.08, pin names 3 agree/0 differ'),
    'C47546': ('Package_TO_SOT_SMD:SOT-23', 180, 0.054, 0, True, 'HAND: cs_satpower 2026-11-09 dual diode: EasyEDA pin 3 K1A2 is our pin 3 AK (the same junction); pads 1-3 land by number; residual 0.22'),
    'C50185': ('Package_TO_SOT_SMD:SOT-23', 180, 0.101, 0, True, 'pad numbers (3 matched), residual 0.40, pin names 3 agree/0 differ'),
    'C53444': ('Package_TO_SOT_SMD:SOT-23', 180, 0, 0, True, 'pad numbers (3 matched), residual 0.08, pin names 3 agree/0 differ'),
    'C7327370': ('Package_TO_SOT_SMD:SOT-23', 180, 0, 0, True, 'HAND: PESD2CANFD36 dual CAN TVS; EasyEDA and KiCad both number SOT-23 the standard way (3 alone on one side, 1/2 on the other), pads land by number (residual 0.15); 1 and 2 are the two lines, so the part is symmetric about them (cs_obd, 2026-10-16)'),
    'C8542': ('Package_TO_SOT_SMD:SOT-23', 180, 0, 0, True, 'pad numbers (3 matched), residual 0.08, pin names 3 agree/0 differ'),
    'C8545': ('Package_TO_SOT_SMD:SOT-23', 180, 0, 0, True, 'pad numbers (3 matched), residual 0.08, pin names 3 agree/0 differ'),
    'C916425': ('Package_TO_SOT_SMD:SOT-23', 180, 0, 0, True, 'pad numbers (3 matched), residual 0.08, pin names 2 agree/0 differ'),
    'C92068': ('Package_TO_SOT_SMD:SOT-23', 180, 0.101, 0, True, 'pad numbers (3 matched), residual 0.40, pin names 3 agree/0 differ'),
    'C9965': ('Package_TO_SOT_SMD:SOT-23', 180, 0.101, 0, True, 'pad numbers (3 matched), residual 0.40, pin names 2 agree/0 differ'),
    'C105188': ('Package_TO_SOT_SMD:SOT-23-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.20, pin names 4 agree/0 differ'),
    'C122228': ('Package_TO_SOT_SMD:SOT-23-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.20, pin names 4 agree/0 differ'),
    'C20032': ('Package_TO_SOT_SMD:SOT-23-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.20, pin names 4 agree/0 differ'),
    'C23654': ('Package_TO_SOT_SMD:SOT-23-5', 270, 0, 0, True, 'pad numbers (5 matched), residual 0.02, pin names 4 agree/0 differ'),
    'C2877863': ('Package_TO_SOT_SMD:SOT-23-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.05, pin names 3 agree/0 differ'),
    'C398363': ('Package_TO_SOT_SMD:SOT-23-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.20, pin names 5 agree/0 differ'),
    'C403651': ('Package_TO_SOT_SMD:SOT-23-5', 270, 0, 0, True, 'pad numbers (5 matched), residual 0.05, pin names 4 agree/0 differ'),
    'C46043': ('Package_TO_SOT_SMD:SOT-23-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.20, pin names 4 agree/0 differ'),
    'C485147': ('Package_TO_SOT_SMD:SOT-23-5', 270, 0, 0, True, 'pad numbers (5 matched), residual 0.02, pin names 3 agree/0 differ'),
    'C53099': ('Package_TO_SOT_SMD:SOT-23-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.20, pin names 4 agree/0 differ'),
    'C53100': ('Package_TO_SOT_SMD:SOT-23-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.20, pin names 4 agree/0 differ'),
    'C7666': ('Package_TO_SOT_SMD:SOT-23-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.20, pin names 4 agree/0 differ'),
    'C7826': ('Package_TO_SOT_SMD:SOT-23-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.20, pin names 4 agree/0 differ'),
    'C7829': ('Package_TO_SOT_SMD:SOT-23-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.20, pin names 3 agree/0 differ'),
    'C7835': ('Package_TO_SOT_SMD:SOT-23-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.20, pin names 3 agree/0 differ'),
    'C7836': ('Package_TO_SOT_SMD:SOT-23-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.20, pin names 3 agree/0 differ'),
    'C78988': ('Package_TO_SOT_SMD:SOT-23-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.20, pin names 4 agree/0 differ'),
    'C79313': ('Package_TO_SOT_SMD:SOT-23-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.20, pin names 4 agree/0 differ'),
    'C10428': ('Package_TO_SOT_SMD:SOT-23-6', 180, 0, 0, True, 'pad numbers (6 matched), residual 0.21, pin names 5 agree/0 differ'),
    'C111589': ('Package_TO_SOT_SMD:SOT-23-6', 270, 0, 0, True, 'pad numbers (6 matched), residual 0.01, pin names 6 agree/0 differ'),
    'C124886': ('Package_TO_SOT_SMD:SOT-23-6', 270, 0, 0, True, 'pad numbers (6 matched), residual 0.01, pin names 5 agree/0 differ'),
    'C131941': ('Package_TO_SOT_SMD:SOT-23-6', 180, 0, 0, True, 'pad numbers (6 matched), residual 0.21, pin names 5 agree/0 differ'),
    'C13612': ('Package_TO_SOT_SMD:SOT-23-6', 180, 0, 0, True, "HAND: 2026-10-16 (cs_ptz) SRV05-4 SOT-23-6 TVS array: EasyEDA's pin-1 dot at its pad 1 lands on our pad 1; SOT-23-6 numbering as the data sheet in both; residual 0.21"),
    'C20345924': ('Package_TO_SOT_SMD:SOT-23-6', 270, 0, 0, True, 'pad numbers (6 matched), residual 0.01, pin names 6 agree/0 differ'),
    'C22046': ('Package_TO_SOT_SMD:SOT-23-6', 180, 0, 0, True, 'pad numbers (6 matched), residual 0.21, pin names 5 agree/0 differ'),
    'C2868382': ('Package_TO_SOT_SMD:SOT-23-6', 180, 0, 0, True, 'pad numbers (6 matched), residual 0.06, pin names 5 agree/0 differ'),
    'C521201': ('Package_TO_SOT_SMD:SOT-23-6', 270, 0, 0, True, 'pad numbers (6 matched), residual 0.01, pin names 5 agree/0 differ'),
    'C55266': ('Package_TO_SOT_SMD:SOT-23-6', 180, 0, 0, True, 'pad numbers (6 matched), residual 0.21, pin names 5 agree/0 differ'),
    'C7519': ('Package_TO_SOT_SMD:SOT-23-6', 270, 0, 0, True, "HAND: 2026-10-12 SOT-23-6 (I/O board): EasyEDA's pin-1 dot at its pad 1 lands on our pad 1; same 1-6 numbering as the data sheet; residual 0.01"),
    'C84817': ('Package_TO_SOT_SMD:SOT-23-6', 270, 0, 0, True, 'pad numbers (6 matched), residual 0.01, pin names 4 agree/0 differ'),
    'C85364': ('Package_TO_SOT_SMD:SOT-23-6', 180, 0, 0, True, "HAND: 2026-10-16 (cs_cam D10) SRV05-4 SOT-23-6: EasyEDA's pin-1 dot sits at its pad 1 and the 180 deg turn puts it on our pad 1; both number 1-6 counter-clockwise as the data sheet (1 IO1, 2 GND, 3 IO2, 4 IO3, 5 VCC, 6 IO4); its pin names are bare numbers; residual 0.21"),
    'C12516': ('Package_TO_SOT_SMD:SOT-353_SC-70-5', 180, 0, 0, True, 'pad numbers (5 matched), residual 0.26, pin names 4 agree/0 differ'),
    'C71045': ('Package_TO_SOT_SMD:SOT-353_SC-70-5', 180, 0.053, 0, True, 'pad numbers (5 matched), residual 0.32, pin names 4 agree/0 differ'),
    'C478004': ('Package_TO_SOT_SMD:SOT-363_SC-70-6', 270, 0, 0, True, 'pad numbers (6 matched), residual 0.08, pin names 5 agree/0 differ'),
    'C5157937': ('Package_TO_SOT_SMD:SOT-563', 0, 0, 0, True, 'pad numbers (6 matched), residual 0.08, pin names 5 agree/0 differ'),
    'C919459': ('Package_TO_SOT_SMD:SOT-563', 180, 0, 0, True, 'pad numbers (6 matched), residual 0.04, pin names 5 agree/0 differ'),
    'C5219190': ('Package_TO_SOT_SMD:SOT-583-8', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.10, pin names 7 agree/0 differ'),
    'C5219301': ('Package_TO_SOT_SMD:SOT-583-8', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.00, pin names 7 agree/0 differ'),
    'C112537': ('Package_TO_SOT_SMD:SOT-89-3', 180, -0.62, 0.0, True, 'HAND: EasyEDA tab pad 2 is a custom pad anchored off its copper, so fit by the body: EasyEDA body x -1.87..0.63 (leads 1 ADJ, 3 IN on +x), ours body +-1.3 (leads on -x) -> 180, EasyEDA origin 0.62 mm left of our centre; leads then land within 0.03 mm (cs_obd U6, 2026-10-16)'),
    'C36220': ('Package_TO_SOT_SMD:TO-252-2', 0, -1.843, 0, True, 'pad numbers (3 matched), residual 0.19, pin names 3 agree/0 differ'),
    'C5443912': ('Package_TO_SOT_SMD:TSOT-23-8', 180, 0, 0, True, 'pad numbers (8 matched), residual 0.09, pin names 7 agree/0 differ'),
    'C4153167': ('RF_GPS:ublox_MAX', 0, 0, 0, True, 'pad numbers (18 matched), residual 0.05, pin names 15 agree/0 differ'),
    'C5443880': ('RF_GPS:ublox_SAM-M8Q', 0, 0, 0, True, 'pad numbers (20 matched), residual 0.00, pin names 11 agree/0 differ'),
    'C5736265': ('RF_Module:ESP32-C6-MINI-1', 0, 0, 0, True, 'pad numbers (53 matched), residual 0.06, pin names 24 agree/0 differ'),
    'C106228': ('Resistor_SMD:R_0201_0603Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C270359': ('Resistor_SMD:R_0201_0603Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C100228': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C11425': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C114755': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C114756': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C11476': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C11702': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C137969': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C137973': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C137976': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C137995': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C138026': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C138044': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C138057': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C155697': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C17168': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C172058': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C18222251': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C208875': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C226744': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C226808': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25076': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25077': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25091': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25092': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25104': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25105': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25117': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25120': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25741': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25744': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25750': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25752': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25755': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25756': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25760': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25761': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25764': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25765': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25767': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25768': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25771': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25777': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25778': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25779': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25783': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25790': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25792': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25794': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25796': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25798': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25853': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25862': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25867': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25879': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25890': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25897': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25900': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25905': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25912': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C25925': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C26083': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C26969': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C26991': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C27009': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C27021': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C273736': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C276278': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2906875': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2906876': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2909321': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2909332': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2909335': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2909342': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2909343': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2909347': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2909359': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2909378': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2909391': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2909393': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2930004': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2933070': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2933105': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C29402': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2974006': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2998053': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2998055': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2998071': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2998083': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C2998131': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C3013159': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C3013173': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C321107': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C327358': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C36951': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C38586': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C4109': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C4125': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C48391713': ('Resistor_SMD:R_0402_1005Metric', 0, 0.0, 0.0, False, 'HAND: 2026-10-12 EasyEDA API has no footprint for this part; non-polarised 0402 chip resistor, EasyEDA R0402 is centred, rot 0'),
    'C49010116': ('Resistor_SMD:R_0402_1005Metric', 0, 0.0, 0.0, False, 'HAND: EasyEDA API refused this part (fetch again); non-polarised 0402 chip resistor, rot 0'),
    'C49196926': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C5126050': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C5126209': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C5126225': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C5126239': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C5159682': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C5159692': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C5451938': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C64042': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C705630': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C77131': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C8369': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C852576': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C852659': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C852758': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C852782': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C99856': ('Resistor_SMD:R_0402_1005Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.08, pin names 0 agree/0 differ'),
    'C13167': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C133974': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C13564': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C21189': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C21190': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C22775': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C22787': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C22807': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C22808': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C22809': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C22827': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C22859': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C22935': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C22936': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C22939': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C22961': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C22967': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C22976': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C22978': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C23140': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C23147': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C23153': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C23162': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C23164': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C23178': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C23179': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C23182': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C23186': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C23206': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C23212': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C23352': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C25803': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C25804': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C25808': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C25811': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C25819': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C25981': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C2892547': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C2907019': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C2907030': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C31850': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C4184': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C4190': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C4211': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C4216': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C7250': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C95204': ('Resistor_SMD:R_0603_1608Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.07, pin names 0 agree/0 differ'),
    'C149504': ('Resistor_SMD:R_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.09, pin names 0 agree/0 differ'),
    'C160917': ('Resistor_SMD:R_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.09, pin names 0 agree/0 differ'),
    'C163095': ('Resistor_SMD:R_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.09, pin names 0 agree/0 differ'),
    'C17408': ('Resistor_SMD:R_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.09, pin names 0 agree/0 differ'),
    'C17414': ('Resistor_SMD:R_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.09, pin names 0 agree/0 differ'),
    'C17415': ('Resistor_SMD:R_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.06, pin names 0 agree/0 differ'),
    'C17634': ('Resistor_SMD:R_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.09, pin names 0 agree/0 differ'),
    'C2933393': ('Resistor_SMD:R_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.09, pin names 0 agree/0 differ'),
    'C441979': ('Resistor_SMD:R_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.09, pin names 0 agree/0 differ'),
    'C728482': ('Resistor_SMD:R_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.09, pin names 0 agree/0 differ'),
    'C865142': ('Resistor_SMD:R_0805_2012Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.09, pin names 0 agree/0 differ'),
    'C17888': ('Resistor_SMD:R_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.02, pin names 0 agree/0 differ'),
    'C17903': ('Resistor_SMD:R_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.02, pin names 0 agree/0 differ'),
    'C17936': ('Resistor_SMD:R_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.02, pin names 0 agree/0 differ'),
    'C22464898': ('Resistor_SMD:R_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.02, pin names 0 agree/0 differ'),
    'C25334': ('Resistor_SMD:R_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.02, pin names 0 agree/0 differ'),
    'C2907375': ('Resistor_SMD:R_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.02, pin names 0 agree/0 differ'),
    'C2933617': ('Resistor_SMD:R_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.02, pin names 0 agree/0 differ'),
    'C316225': ('Resistor_SMD:R_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.02, pin names 0 agree/0 differ'),
    'C34068': ('Resistor_SMD:R_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.02, pin names 0 agree/0 differ'),
    'C37800': ('Resistor_SMD:R_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.02, pin names 0 agree/0 differ'),
    'C4410': ('Resistor_SMD:R_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.02, pin names 0 agree/0 differ'),
    'C48533685': ('Resistor_SMD:R_1206_3216Metric', 0, 0.0, 0.0, False, 'HAND: 2026-10-12 EasyEDA API has no footprint for this part; non-polarised 1206 chip resistor, EasyEDA R1206 is centred, rot 0'),
    'C844862': ('Resistor_SMD:R_1206_3216Metric', 0, 0.0, 0.0, False, 'HAND: 2026-10-14 (list 11) Vishay CRCW12060000Z0EAHP, a non-polarised 1206 chip jumper on the same land as C17888 (fitted rot 0, centred): EasyEDA footprint not fetched'),
    'C844909': ('Resistor_SMD:R_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.02, pin names 0 agree/0 differ'),
    'C870775': ('Resistor_SMD:R_1206_3216Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.02, pin names 0 agree/0 differ'),
    'C2903468': ('Resistor_SMD:R_2512_6332Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.11, pin names 0 agree/0 differ'),
    'C2936600': ('Resistor_SMD:R_2512_6332Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.11, pin names 0 agree/0 differ'),
    'C313993': ('Resistor_SMD:R_2512_6332Metric', 0, 0.0, 0.0, False, 'HAND: 2026-10-14 (list 11) Vishay CRCW25120000Z0EGHP, a non-polarised 2512 chip jumper on the same land as C5204052 (fitted rot 0, centred): EasyEDA footprint not fetched'),
    'C393084': ('Resistor_SMD:R_2512_6332Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.14, pin names 0 agree/0 differ'),
    'C509729': ('Resistor_SMD:R_2512_6332Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.11, pin names 0 agree/0 differ'),
    'C5204052': ('Resistor_SMD:R_2512_6332Metric', 0, 0, 0, False, 'pad numbers (2 matched), residual 0.11, pin names 0 agree/0 differ'),
    'C5188434': ('TerminalBlock:TerminalBlock_MaiXu_MX126-5.0-02P_1x02_P5.00mm', 0, 2.5, 0, True, 'HAND: demo5v J2 2026-11-20: both footprints have pad 1 on the left and the wire-entry boxes on the +y side (KiCad y), EasyEDA origin at the body centre 2.5 mm right of our pad 1; residual 0.00'),
    'C480516': ('TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal', 0, 2.54, 0, True, 'HAND: 2026-10-12 no pin-1 mark in the EasyEDA footprint; both number the pins 1,2 left to right as the Phoenix drawing (KiCad pad 1 square) -> rot 0, origin = array centre 2.54 mm right of pad 1; wire-entry side to be confirmed in the JLC preview; residual 0.00'),
    'C20627095': ('cs_cam:ESP32-C6-MINI-1U', 0, 0, 0, True, 'pad numbers (53 matched), residual 0.10, pin names 24 agree/0 differ'),
    'C262668': ('cs_cam:FPC_Jushuo_AFC01-S22FCA-00_1x22-1MP_P0.50mm_Horizontal', 180, 0, 0, True, "HAND: 2026-10-16 geometry fit, contacts and nails: EasyEDA's FGS-XJ-H2.0 has the contact row on +y (KiCad) and the nails on -y, ours (the Jushuo drawing's top view) the other way round; the pad-number fit (rot 0, dy 2.68) matched the contact row only and would turn the body so the latch faces inward. Rot 180 puts EasyEDA's contacts on our contacts and its nails on our nails (residual 0.00); the connector is symmetric end to end, so EasyEDA's pad 1 landing on our pad 22 changes nothing physical (cable conductor 1 lands where the board's pad 1 is)"),
    'C5440642': ('cs_cam:LED_RGB_1615_XL-1615RGBC', 0, 0, 0, True, "HAND: 2026-10-16 geometry fit (cs_cam D11) XL-1615RGBC-YG: EasyEDA numbers 1 TL, 2 TR, 3 BL, 4 BR; the data sheet's top view (p9, which our footprint follows) 1 TL anode, 2 BL blue, 3 BR green, 4 TR red. Both put the common anode (pin 1, the part's corner mark) top left, so rot 0 seats the real LED's anode on our pad 1 (every pad on a pad, 0.14 mm); EasyEDA's other numbers are only its labels"),
    'C7587901': ('cs_cam:MIC_LMA2718T421_2.75x1.85mm', 0, 0, 0, True, 'pad numbers (4 matched), residual 0.03, pin names 2 agree/0 differ'),
    'C9900114545': ('cs_cam:SG2002_QFN-88-1EP_9x9mm_P0.35mm_EP7.7x7.7mm', 0, 0, 0, True, "HAND: 2026-10-16 (cs_cam U10) SG2002 QFN-88, JLC's own entry for the part (0 stock: consigned or pre-ordered): all 89 pads land on our pads of the same number (0.011 mm), so pin 1 and the counter-clockwise numbering agree; 83 pin names agree, the 5 that differ are spellings (VSS18_AUD/VSS18A_AUD, VDD18A_AUD/VDD18_AUD, VDD18A_MIPI/VDD18_MIPI, JTAG_CPU_TCK/JTAG_VPU_TCK, SD1_CMD/SD1_SMD) of the same pins (NAME_SYN); residual 0.01"),
    'C91145': ('cs_cam:microSD_HRO_TF-01A', 0, 0, 0, True, "HAND: 2026-10-16 (cs_cam J4) HRO TF-01A microSD: our footprint is EasyEDA's land (pads 1-9, shell 10-13 and both peg holes 0.00 mm); the only pin-name difference is pin 9 DET (ours) / CD (EasyEDA), the same card-detect switch; residual 0.00"),
    'C415471': ('cs_core:AQY212GSX_SOP4_P2.54', 90, 0, 0, True, "HAND: 2026-10-12 AQY212GSX SOP-4 PhotoMOS: EasyEDA's pin-1 mark (LED anode) at its pad 1 lands on our pad 1 = LED anode per the Panasonic drawing; residual 0.00"),
    'C18221178': ('cs_core:BQ25628E_RYK0018A', 0, 0, 0, True, 'pad numbers (18 matched), residual 0.14, pin names 17 agree/0 differ'),
    'C6055599': ('cs_core:BQ25628E_RYK0018A', 0, 0, 0, True, "HAND: 2026-10-16 (cs_cam U2) BQ25628E RYK: all 18 pads on ours of the same number (0.14 mm); the one pin-name difference, 17 PMID (ours, TI) / PMD (EasyEDA), is EasyEDA's abbreviation; residual 0.14"),
    'C2865523': ('cs_core:CSD25404Q3_SON3.3x3.3', 270, 0.071, 0.004, True, 'pad numbers (7 matched), residual 0.13, pin names 8 agree/0 differ'),
    'C411293': ('cs_core:E22-900M22S_r2', 0, 0, -0.5, True, 'pad numbers (22 matched), residual 0.10, pin names 12 agree/0 differ'),
    'C3013946': ('cs_core:ESP32-S3-WROOM-1U_NoVia', 0, -0.001, -0.475, True, 'pad numbers (41 matched), residual 0.02, pin names 38 agree/0 differ'),
    'C2913202': ('cs_core:ESP32-S3-WROOM-1_NoVia', 0, -0.001, -3.625, True, 'pad numbers (41 matched), residual 0.02, pin names 38 agree/0 differ'),
    'C2913204': ('cs_core:ESP32-S3-WROOM-1_NoVia', 0, -0.001, -3.625, True, 'pad numbers (41 matched), residual 0.02, pin names 38 agree/0 differ'),
    'C2913205': ('cs_core:ESP32-S3-WROOM-1_NoVia', 0, -0.001, -3.625, True, 'pad numbers (41 matched), residual 0.02, pin names 38 agree/0 differ'),
    'C495559': ('cs_core:JST_PUD_B18B-PUDSS-1', 180, 8, -1, True, "HAND: 2026-10-12 JST PUD B18B top entry (our copy with the boss hole): EasyEDA's pin-1 mark at its pad 1 lands on our pad 1 = JST circuit 1; residual 0.00"),
    'C2683611': ('cs_core:JST_PUD_B22B-PUDSS-1', 180, 10, -1, True, "HAND: 2026-10-12 JST PUD B22B top entry (our copy with the boss hole): EasyEDA's pin-1 mark at its pad 1 lands on our pad 1 = JST circuit 1; residual 0.00"),
    'C19184449': ('cs_core:LED_3535_C3535F77W1KA', 180, 0.0, 0.0, True, 'HAND: re-checked 2026-10-11: EasyEDA pad 1 = C (cathode, left), 2 = A (right), 3 = NC (thermal); ours 1 = K (right), 2 = A (left), 3 = thermal -> rot 180 by pin name and by number (the earlier "2 differ" was C vs K and NC vs TP spelling); residual 0.24'),
    'C318884': ('cs_core:SW_TS-1187A', 0, 0, 0, True, 'pad numbers (4 matched), residual 0.02, pin names 4 agree/0 differ'),
    'C3662799': ('cs_core:TPS259470_RPW0010A', 0, 0, 0, True, 'pad numbers (10 matched), residual 0.22, pin names 9 agree/0 differ'),
    'C2845237': ('cs_core:TPS63802_DLA0010A', 0, -0.071, 0, True, 'pad numbers (10 matched), residual 0.01, pin names 9 agree/0 differ'),
    'C2649846': ('cs_core:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm_cs', 0, 0, 0, True, 'pad numbers (7 matched), residual 0.06, pin names 3 agree/0 differ'),
    'C523793': ('cs_core:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm_cs', 270, 0, 0, True, 'pad numbers (7 matched), residual 0.01, pin names 3 agree/0 differ'),
    'C609571': ('cs_core:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm_cs', 270, 0, 0, True, 'pad numbers (7 matched), residual 0.01, pin names 3 agree/0 differ'),
    'C91447': ('cs_io:IR_IRM-H638T', 0, 0, 0, True, 'pad numbers (4 matched), residual 0.22, pin names 2 agree/0 differ'),
    'C6326591': ('cs_io:LED_VSMB2943', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.00, pin names 2 agree/0 differ'),
    'C965840': ('cs_io:LED_XL-1615RGBC', 180, 0, 0, True, 'pad numbers (4 matched), residual 0.14, pin names 4 agree/0 differ'),
    'C138714': ('cs_io:TPD4E05U06_DQA0010A', 270, 0, 0, True, 'pad numbers (10 matched), residual 0.02, pin names 4 agree/0 differ'),
    'C3020055': ('cs_io:USB_C_ShouHan_16PFS_LTH7.45_IPX8', 0, 0, 0, True, 'pad numbers (16 matched), residual 0.00, pin names 12 agree/0 differ'),
    'C5362283': ('cs_obd:Bosch_LGA-10_2x2mm_P0.5mm', 0, 0, 0, True, 'pad numbers (10 matched), residual 0.02, pin names 10 agree/0 differ'),
    'C94598': ('cs_obd:Buzzer_MLT-5020', 0, 0, 0, True, 'pad numbers (3 matched), residual 0.00, pin names 1 agree/0 differ'),
    'C3013941': ('cs_obd:ESP32-S3-MINI-1', 0, 0, -2.55, True, 'pad numbers (60 matched), residual 0.03, pin names 41 agree/0 differ'),
    'C503097': ('cs_obd:ST_HCLGA-4_3x4mm', 90, 0, 0, True, 'pad numbers (5 matched), residual 0.01, pin names 4 agree/0 differ'),
    'C176755': ('cs_probe:AOS_DFN-8_3.3x3.3mm_EP', 0, 0.0, -0.8, True, 'HAND: cs_probe 2026-10-26 AON7262E (AOS DFN 3.3 x 3.3): EasyEDA pads 1-3 S and 4 G on its south row (1 west) as ours, the drain leads and exposed pad one polygon "5" (geometry fit 90, residual 0.67). Its origin sits 0.80 mm south of the body centre (courtyard and silk centred at KiCad y -0.80), ours on the body centre: rot 0, EasyEDA origin 0.80 mm below ours'),
    'C2758662': ('cs_probe:AOS_DFN-8_3.3x3.3mm_EP', 0, 0.0, 0.0, True, 'HAND: cs_probe 2026-10-26 AON7140 (AOS DFN 3.3 x 3.3): EasyEDA pads 1-3 S and 4 G on the south row (1 west), 5-8 D north (5 east), as ours, but it numbers the exposed pad and its two side tabs "8" too, so the automatic fit turned it 180 (residual 0.84); PADMAP matches pads 1-7 by number. Both footprints sit on the body centre: rot 0, no offset; residual 0.28 (the EasyEDA lands reach 0.28 mm further out than ours)'),
    'C269266': ('cs_probe:AOS_DFN-8_3x3mm_AON7410', 0, 0, 0, True, 'pad numbers (9 matched), residual 0.00, pin names 9 agree/0 differ'),
    'C7437326': ('cs_probe:Banana_Amass_24.245_RA', 270, 0, 1.28, True, 'HAND: cs_probe 2026-10-16: one contact (EasyEDA pad 5, the only 3.5 mm pad) and 4 retention pegs; geometry fit with no error puts the contact on ours, which is only right this way round (mouth to the board edge)'),
    'C7437327': ('cs_probe:Banana_Amass_24.245_RA', 270, 0, 1.28, True, 'HAND: cs_probe 2026-10-16: as C7437326 (the black 24.245.2)'),
    'C431535': ('cs_probe:Jack_3.5mm_PJ-320D', 0, 0, 0, True, "HAND: cs_probe 2026-10-25 PJ-320D 4-pole jack: our footprint is built from EasyEDA's pads (residual 0.00); EasyEDA pins are bare numbers, the maker's drawing gives 1 sleeve (A), 2 ring 2 (D), 3 ring 1 (C), 4 tip (B), which our symbol uses; check on a sample"),
    'C21652': ('cs_probe:LFCSP-8-1EP_3x2mm_P0.5mm_AD8319', 270, 0, 0, True, 'pad numbers (9 matched), residual 0.00, pin names 8 agree/0 differ'),
    'C47327217': ('cs_probe:L_Coilank_APS0650', 0, 0, 0, True, 'HAND: cs_probe 2026-10-25: our land is this EasyEDA footprint copied (pads 1/2 land on ours by number, residual 0.00); a shielded two-terminal inductor, either way round works'),
    'C5356643': ('cs_probe:NiceRF_LoRa1262', 0, 0, 0, True, 'pad numbers (16 matched), residual 0.47, pin names 10 agree/0 differ'),
    'C5942077': ('cs_probe:TPS55289_RYQ0021A', 0, 0, 0, True, 'pad numbers (21 matched), residual 0.00, pin names 21 agree/0 differ'),
    'C2913282': ('cs_probe:XT30PW-F_RA', 180, 0, 2.5, True, 'HAND: cs_probe 2026-10-25: our footprint is the EasyEDA one turned 180 with the origin between the contacts (EasyEDA origin 2.5 mm up in ours); contacts 1/2 and pegs 3/4 land on ours by number, residual 0.00'),
    'C192580': ('cs_ptz:R_WSL2512_Kelvin_4pad', 0, 0.0, 0.0, False, 'HAND: 2026-10-16 (cs_ptz) RLM25FEER010 2512 shunt on our 4-pad Kelvin land: EasyEDA has 2 pads at x +-3.07, y 0; our split land spans x +-1.59..3.70, y +-1.84, so it is centred on our origin too (the geometry fit weighted the pad anchors and gave dy 0.735); geometry check residual 0.47 (EasyEDA pad centres to our pad anchors, not land centres); not polarised, rot 0'),
    'C94599': ('cs_rad:Buzzer_MLT-8530', 0, 0, 0, True, 'pad numbers (4 matched), residual 0.00, pin names 1 agree/0 differ'),
    'C603293': ('cs_rad:SiPM_MICROFC-60035-SMT', 0, 0, 0, True, 'HAND: cs_rad 2026-10-20: EasyEDA pins 1 ANODE, 2 FASTOUT, 3 CATHODE, 4 NC = ours 1 anode, 2 FOUT (fast output), 3 cathode, 4 NC (onsemi datasheet p.10); the 4 pads land on ours with no error'),
    'C181295': ('cs_rad:Texas_RVC0020A_WQFN-20-1EP_3x4mm_P0.5mm_EP1.6x2.6mm_EPPaste81', 270, 0, 0, True, 'pad numbers (21 matched), residual 0.01, pin names 19 agree/0 differ'),
    'C145262': ('cs_rad:VBPW34S', 0, 0, 0, True, 'pad numbers (2 matched), residual 0.18, pin names 2 agree/0 differ'),
    'C148250': ('cs_satpower:Infineon_PG-TDSON-8_6.15x5.15mm_PW', 270, 0, 0, True, 'HAND: cs_satpower 2026-11-09 TDSON-8: EasyEDA pins 1-4 bottom row left to right, drain top; turned 270 pin 1 lands on our pin 1 (top of the left column), drain right; residual 0.65'),
    'C501508': ('cs_satpower:Infineon_PG-TDSON-8_6.15x5.15mm_PW', 270, 0, 0, True, 'HAND: cs_satpower 2026-11-09 TDSON-8: EasyEDA pins 1-4 bottom row left to right, drain top; turned 270 pin 1 lands on our pin 1 (top of the left column), drain right; residual 0.65'),
    'C534825': ('cs_satpower:Infineon_PG-TSDSO-14-22_PW', 270, 0, 0, True, 'pad numbers (15 matched), residual 0.05, pin names 9 agree/0 differ'),
    'C2903470': ('cs_satpower:R_WSL2512_Kelvin_4pad', 0, 0, 0.735, True, 'HAND: cs_satpower 2026-11-09 2512 shunt on the 4-pad Kelvin land: EasyEDA has 2 pads, both on our terminal pairs; a resistor, either way round; residual 0.67'),
    'C2904240': ('cs_satpower:R_WSL2512_Kelvin_4pad', 0, 0, 0.735, True, 'HAND: cs_satpower 2026-11-09 2512 shunt on the 4-pad Kelvin land: EasyEDA has 2 pads, both on our terminal pairs; a resistor, either way round; residual 0.67'),
    'C2904242': ('cs_satpower:R_WSL2512_Kelvin_4pad', 0, 0, 0.735, True, 'HAND: cs_satpower 2026-11-09 2512 shunt on the 4-pad Kelvin land: EasyEDA has 2 pads, both on our terminal pairs; a resistor, either way round; residual 0.67'),
    'C95063': ('cs_satpower:SOT-23F_Diodes', 180, -0.087, 0, True, 'HAND: cs_satpower 2026-11-09 ZXMS6004FF: EasyEDA pin 1 IN is the gate (our G); pads 1-3 land by number; residual 0.35'),
    'C3236215': ('cs_satpower:TI_DDF0008A', 270, 0, 0, True, 'pad numbers (8 matched), residual 0.04, pin names 6 agree/0 differ'),
    'C2887910': ('cs_satpower:TI_DGS0010A', 270, 0, 0, True, 'pad numbers (10 matched), residual 0.15, pin names 8 agree/0 differ'),
    'C70285': ('demo5v:VSSOP-8_2.3x2mm_P0.5mm_TI_DCU0008A', 180, 0, 0, True, 'HAND: demo5v U8 2026-11-20, on TI DCU0008A land: 8 pads matched by number at 180, residual 0.20 (EasyEDA rows sit 0.2 mm nearer the centre than the TI land); pin names agree through LCSC_SYN (EasyEDA CLK/~CLR/~PRE = ours CP/RDn/SDn, the DCU pin table)'),
    'C404329': ('nav54l:MMC5983MA_LGA-16_3x3mm_P0.5mm', 180, 0, 0, True, 'pad numbers (16 matched), residual 0.01, pin names 8 agree/0 differ'),
}
# ---- end TABLE ----------------------------------------------------------------------------------------------------


# =================================================================================================================
# board / library reading (text, no KiCad)
# =================================================================================================================
def _sexp():
    import sexp
    return sexp


def board_parts(path):
    """[{ref, lib, name, value, lcsc, side, rot, smd, tht, dnp, nopos, nobom, pins{num: pinfunction}}] from the file."""
    sx = _sexp()
    with open(path, encoding="utf-8") as f:
        root = sx.parse(f.read())
    pas = passives_for(path)
    netpins = netlist_pins(path)
    out = []
    for fp in sx.find(root, "footprint"):
        lib = fp[1]
        props = {p[1]: p[2] for p in sx.find(fp, "property")}
        at = sx.first(fp, "at")
        attr = [str(a) for a in (sx.first(fp, "attr") or [])[1:]]
        pins = {}
        for p in sx.find(fp, "pad"):
            pf = sx.first(p, "pinfunction")
            pins.setdefault(str(p[1]), pf[1] if pf else "")
        ref = props.get("Reference", "")
        for n, nm in netpins.get(ref, {}).items():
            if not pins.get(n):
                pins[n] = nm
        lcsc = props.get("LCSC", "") or pas.get(ref, {}).get("lcsc", "")
        out.append(dict(ref=ref, lib=lib, name=lib.split(":")[-1], value=props.get("Value", ""), lcsc=lcsc,
                        lcsc_on_board=bool(props.get("LCSC")),
                        side="bottom" if str(sx.first(fp, "layer")[1]) == "B.Cu" else "top",
                        rot=float(at[3]) if len(at) > 3 else 0.0, x=float(at[1]), y=float(at[2]),
                        smd="smd" in attr, tht="through_hole" in attr, dnp="dnp" in attr,
                        nopos="exclude_from_pos_files" in attr, nobom="exclude_from_bom" in attr, pins=pins,
                        fields={k: v for k, v in props.items() if k.startswith("FT ")}))
    return out


def assembled(parts):
    return [p for p in parts if not (p["nopos"] or p["dnp"] or p["nobom"])]


PROJECT_DIR = os.environ.get("JLC_PROJECT")   # --project: where passives.json / *.net live, for boards copied elsewhere


def _up(board_path, pattern):
    """First file matching pattern in --project, else in the board folder or up to two levels up."""
    d = os.path.dirname(os.path.abspath(board_path))
    for c in ([PROJECT_DIR] if PROJECT_DIR else []) + [d, os.path.dirname(d), os.path.dirname(os.path.dirname(d))]:
        hits = glob.glob(os.path.join(c, pattern))
        if hits:
            return hits[0]
    return None


def netlist_pins(board_path):
    """{ref: {pin: pin function (symbol pin name)}} from the project's KiCad netlist (*.net), for the pin-1 checks."""
    p = _up(board_path, "*.net")
    out = {}
    if not p:
        return out
    with open(p, encoding="utf-8") as f:
        t = f.read()
    for m in re.finditer(r'\(node\s*\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)\s*(?:\(pinfunction "([^"]*)"\))?', t):
        out.setdefault(m.group(1), {})[m.group(2)] = m.group(3) or ""
    return out


def passives_for(board_path):
    """{ref: passives.json row} of the project the board belongs to."""
    p = _up(board_path, "passives.json")
    if not p:
        return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def lib_mod(lib, board_path):
    """Path of OUR library footprint for a lib id (project .pretty folders, then the KiCad stock libraries)."""
    nick, name = lib.split(":")
    d = os.path.dirname(os.path.abspath(board_path))
    cands = []
    for up in ([PROJECT_DIR] if PROJECT_DIR else []) + [d, os.path.dirname(d), os.path.dirname(os.path.dirname(d))]:
        cands.append(os.path.join(up, nick + ".pretty"))
    import board_cfg
    libs = board_cfg.load(CORE).fp_lib_dirs()
    cands += [libs.get(nick, os.path.join(CORE, nick + ".pretty")), os.path.join(KICAD_FP, nick + ".pretty")]
    for c in cands:
        p = os.path.join(c, name + ".kicad_mod")
        if os.path.exists(p):
            return p
    return None


PAD_RE = re.compile(r'\(pad\s+"?([^"\s)]*)"?\s+(\w+)\s+\w+\s*\(at\s+([-\d.]+)\s+([-\d.]+)')


def mod_pads(path):
    """[(number, x, y_up, type)] of the copper pads of a .kicad_mod (y negated: +y = up)."""
    with open(path, encoding="utf-8") as f:
        t = f.read()
    return [(m.group(1), float(m.group(3)), -float(m.group(4)), m.group(2)) for m in PAD_RE.finditer(t)
            if m.group(2) != "np_thru_hole"]


def ee_pin_names(lcsc):
    """{pad number: pin name} from the cached EasyEDA symbol (pin number = footprint pad number in EasyEDA)."""
    p = os.path.join(CACHE, lcsc + ".kicad_sym")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        t = f.read()
    out = {}
    for m in re.finditer(r'\(pin\s.*?\(name\s+"([^"]*)".*?\(number\s+"([^"]*)"', t, re.S):
        out.setdefault(m.group(2), m.group(1))
    return out


# =================================================================================================================
# fetch
# =================================================================================================================
def drop_models(t):
    """A footprint's text without its (model ...) blocks: easyeda2kicad points them at its own output folder."""
    out, i = [], 0
    for m in re.finditer(r"[ \t]*(\(model\s)", t):
        if m.start() < i:
            continue
        depth, j = 0, m.start(1)
        while j < len(t):
            if t[j] == '"':                     # a quoted path may hold brackets and escaped quotes
                q = re.compile(r'"(?:[^"\\]|\\.)*"').match(t, j)
                j = q.end() - 1 if q else len(t)
            elif t[j] == "(":
                depth += 1
            elif t[j] == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        out.append(t[i:m.start()])
        i = j + 1
        if t[i:i + 1] == "\n":
            i += 1
    out.append(t[i:])
    return "".join(out)


def fetch_one(lcsc, force=False, tries=5):
    mod = os.path.join(CACHE, lcsc + ".kicad_mod")
    if os.path.exists(mod) and not force:
        return "cached"
    exe = EASYEDA if os.path.exists(EASYEDA) else shutil.which("easyeda2kicad")
    if not exe:
        raise SystemExit("easyeda2kicad not found (pip install easyeda2kicad, or set EASYEDA2KICAD)")
    os.makedirs(CACHE, exist_ok=True)
    for i in range(tries):
        tmp = tempfile.mkdtemp(prefix="cs_jlc_")
        r = subprocess.run([exe, "--footprint", "--symbol", f"--lcsc_id={lcsc}", "--output",
                            os.path.join(tmp, "lib")], capture_output=True, text=True, cwd=tmp)
        mods = glob.glob(os.path.join(tmp, "lib.pretty", "*.kicad_mod"))
        if mods:
            with open(mods[0], encoding="utf-8") as f:
                t = f.read()
            with open(mod, "w", encoding="utf-8") as f:
                f.write(drop_models(t))         # its model points into tmp, deleted below (and names this machine)
            sym = os.path.join(tmp, "lib.kicad_sym")
            if os.path.exists(sym):
                shutil.copyfile(sym, os.path.join(CACHE, lcsc + ".kicad_sym"))
            shutil.rmtree(tmp, ignore_errors=True)
            return "fetched " + os.path.basename(mods[0])
        shutil.rmtree(tmp, ignore_errors=True)
        msg = (r.stdout + r.stderr).strip()
        if "403" not in msg and "429" not in msg:
            return "FAILED: " + (msg.splitlines()[-1] if msg else f"exit {r.returncode}")
        time.sleep(60 * (i + 1))
    return "FAILED: EasyEDA API kept answering 403 (rate limit) - run again later"


# =================================================================================================================
# fit: EasyEDA footprint -> ours
# =================================================================================================================
def _rot(x, y, a):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return c * x - s * y, s * x + c * y


def _cent(ps):
    d = {}
    for n, x, y, _ in ps:
        d.setdefault(n, []).append((x, y))
    return {n: (sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v)) for n, v in d.items()}


def _fit_pairs(pairs):
    """Least-squares rigid 2D fit e -> o: (theta deg CCW, tx, ty, max residual)."""
    n = len(pairs)
    ex = sum(e[0] for e, _ in pairs) / n; ey = sum(e[1] for e, _ in pairs) / n
    ox = sum(o[0] for _, o in pairs) / n; oy = sum(o[1] for _, o in pairs) / n
    sxx = sum((e[0] - ex) * (o[0] - ox) + (e[1] - ey) * (o[1] - oy) for e, o in pairs)
    sxy = sum((e[0] - ex) * (o[1] - oy) - (e[1] - ey) * (o[0] - ox) for e, o in pairs)
    th = math.degrees(math.atan2(sxy, sxx)) if abs(sxx) + abs(sxy) > 1e-9 else 0.0
    return th


def _eval(pairs, th):
    r = [(_rot(*e, th), o) for e, o in pairs]
    tx = sum(o[0] - e[0] for e, o in r) / len(r)
    ty = sum(o[1] - e[1] for e, o in r) / len(r)
    res = max(math.hypot(o[0] - e[0] - tx, o[1] - e[1] - ty) for e, o in r)
    return tx, ty, res


def fit(ee, ours, padmap=None):
    """(rot, dx, dy, residual, raw angle, method). Pad numbers first; geometry when they do not match."""
    ce, co = _cent(ee), _cent(ours)
    if padmap:
        pairs = [(ce[a], co[b]) for a, b in padmap.items() if a in ce and b in co]
    else:
        pairs = [(ce[n], co[n]) for n in ce if n and n in co]
    best = None
    if len(pairs) >= 2:
        raw = _fit_pairs(pairs)
        snap = round(raw / 90.0) * 90 % 360
        d = abs((raw - snap + 180) % 360 - 180)
        th = snap if d <= 3.0 else round(raw, 1) % 360
        tx, ty, res = _eval(pairs, th)
        best = (th, tx, ty, res, raw, f"pad numbers ({len(pairs)} matched)")
    elif len(pairs) == 1 and len(ce) == 1:
        (e, o), = pairs
        best = (0, o[0] - e[0], o[1] - e[1], 0.0, 0.0, "single pad")
    if best is None or best[3] > 0.6:
        geo = None
        for th in (0, 90, 180, 270):
            r = [_rot(x, y, th) for _, x, y, _ in ee]
            bx = ((min(p[0] for p in r) + max(p[0] for p in r)) / 2, (min(p[1] for p in r) + max(p[1] for p in r)) / 2)
            ob = ((min(p[1] for p in ours) + max(p[1] for p in ours)) / 2, (min(p[2] for p in ours) + max(p[2] for p in ours)) / 2)
            tx, ty = ob[0] - bx[0], ob[1] - bx[1]
            res = max(min(math.hypot(o[1] - x - tx, o[2] - y - ty) for o in ours) for x, y in r)
            if geo is None or res < geo[3]:
                geo = (th, tx, ty, res, th, "GEOMETRY (pad numbers do not match) - pin 1 not checked")
        if best is None or geo[3] < best[3]:
            best = geo
    return best


NONPOLAR_RE = re.compile(r"^(Resistor_SMD|Capacitor_SMD|Inductor_SMD:L_0[0-9]{3}|Fuse:)")


def polarised(lib, npads):
    if NONPOLAR_RE.match(lib):
        return False
    if lib.startswith("Inductor_SMD:") and npads == 2:
        return False
    return True


def fit_boards(boards):
    """{lcsc: row} for every assembled part on the boards."""
    rows = {}
    for b in boards:
        for p in assembled(board_parts(b)):
            if not p["lcsc"]:
                print(f"  {os.path.basename(b)} {p['ref']}: no LCSC number - skipped")
                continue
            key = p["lcsc"]
            r = rows.setdefault(key, dict(lcsc=key, lib=p["lib"], refs=[], boards=set(), sides=set(), pins={}, diode=p["ref"].upper().startswith(("D", "LED"))))
            if r["lib"] != p["lib"]:
                print(f"  WARNING {key}: footprint {p['lib']} ({p['ref']}) differs from {r['lib']}")
            r["refs"].append(p["ref"]); r["boards"].add(os.path.basename(b)); r["sides"].add(p["side"])
            r["pins"] = r["pins"] or p["pins"]
            r["board"] = b
    for key, r in sorted(rows.items()):
        eemod = os.path.join(CACHE, key + ".kicad_mod")
        mine = lib_mod(r["lib"], r["board"])
        if not os.path.exists(eemod) or not mine:
            r["fit"] = None
            r["note"] = "no EasyEDA footprint cached" if mine else "our library footprint not found"
            continue
        ours = mod_pads(mine)
        ee = mod_pads(eemod)
        r["fit"] = fit(ee, ours, PADMAP.get(key))
        r["polar"] = polarised(r["lib"], len(_cent(ours)))
        r["ee_pins"] = ee_pin_names(key)
        r["npads"] = (len(_cent(ee)), len(_cent(ours)))
    return rows


def pin_check(r):
    """Compare EasyEDA pin names with ours for the matched pad numbers: (agree, disagree, [examples])."""
    ee, ours = r.get("ee_pins", {}), r.get("pins", {})
    if not ee or not ours:
        return None
    diode = r.get("diode", False)

    def norm(s, n=None):
        s = s.upper().strip()
        if n is not None:
            s = re.sub(r"_" + re.escape(n.upper()) + r"$", "", s)     # netlist names carry "_<pad>" when repeated
        out = set()
        for alt in s.split("/"):                                      # EasyEDA "PG/AUXOFF": any alternative
            alt = re.sub(r"_\d+$", "", alt.strip())
            alt = DIODE_SYN.get(alt, alt) if diode else alt
            alt = LCSC_SYN.get(r.get("lcsc"), {}).get(alt, alt)
            alt = NAME_SYN.get(alt, alt)
            alt = re.sub(r"[^A-Z0-9+]", "", alt)
            alt = "NC" if re.fullmatch(r"NC\d+", alt) else alt          # numbered no-connects (TMC2209 "NC25")
            if alt:
                out.add(alt)
        return out
    agree, dis, ex = 0, 0, []
    pm = {o: e for e, o in PADMAP.get(r["lcsc"], {}).items()}
    for n, nm in ours.items():
        en = pm.get(n, n)
        if en in ee and nm:
            a, b = norm(nm, n), norm(ee[en])
            if not a or not b or any(x.isdigit() or x in SKIP_NAMES for x in a | b):
                continue                                   # a bare number (or NC/thermal pad) says nothing
            if a & b or any(x in y or y in x for x in a for y in b):
                agree += 1
            else:
                dis += 1
                if len(ex) < 4:
                    ex.append(f"{n}:{nm}/{ee[en]}")
    return agree, dis, ex


def print_fit(rows):
    print(f"{'LCSC':10s} {'footprint':58s} {'refs':16s} rot   dx     dy     res   raw     pins(agree/dis) method")
    for key, r in sorted(rows.items(), key=lambda kv: kv[1]["lib"]):
        refs = ",".join(r["refs"][:3]) + ("+" if len(r["refs"]) > 3 else "")
        if not r.get("fit"):
            print(f"{key:10s} {r['lib']:58s} {refs:16s} -- {r.get('note')}")
            continue
        th, tx, ty, res, raw, how = r["fit"]
        pc = pin_check(r)
        pcs = f"{pc[0]}/{pc[1]} {' '.join(pc[2])}" if pc else "-"
        flag = " POLAR" if r["polar"] else ""
        print(f"{key:10s} {r['lib']:58s} {refs:16s} {th:5g} {tx:6.3f} {ty:6.3f} {res:5.3f} {raw:7.2f} {pcs:20s} "
              f"{how}{flag} {'/'.join(sorted(r['sides']))}")


def write_table(rows):
    """Merge the fit into the TABLE block of this file: rows of parts on the fitted boards are refitted (rows whose note
    starts with HAND are kept as they are), every other row stays (TABLE is shared by every board: a fit of one board
    never drops another board's parts). The playbook holds this file: one writer at a time, commit after."""
    lines = []
    libs = {k: r["lib"] for k, r in rows.items()}
    libs.update({k: t[0] for k, t in TABLE.items() if k not in libs})
    for key in sorted(libs, key=lambda k: (libs[k], k)):
        old = TABLE.get(key)
        if old and old[5].startswith("HAND"):
            lines.append(f"    {key!r}: {old!r},")
            continue
        r = rows.get(key)
        if not r and old:
            lines.append(f"    {key!r}: {old!r},")          # not on these boards: kept
            continue
        if not r or not r.get("fit"):
            print(f"  {key}: no fit and no HAND row - left out of TABLE")
            continue
        th, tx, ty, res, raw, how = r["fit"]
        tx, ty = (0.0, 0.0) if abs(tx) < 0.05 and abs(ty) < 0.05 else (round(tx, 3) + 0.0, round(ty, 3) + 0.0)
        pc = pin_check(r)
        note = f"{how}, residual {res:.2f}"
        if pc:
            note += f", pin names {pc[0]} agree/{pc[1]} differ"
        lines.append(f"    {key!r}: ({r['lib']!r}, {th:g}, {tx:g}, {ty:g}, {r['polar']}, {note!r}),")
    me = os.path.abspath(__file__)
    with open(me, encoding="utf-8") as f:
        t = f.read()
    a = t.index("TABLE = {\n") + len("TABLE = {\n")
    b = t.index("}\n# ---- end TABLE")
    with open(me, "w", encoding="utf-8", newline="\n") as f:
        f.write(t[:a] + "\n".join(lines) + "\n" + t[b:])
    print(f"wrote {len(lines)} TABLE rows into {me}")


# =================================================================================================================
# plugin database (what "Apply automatic translations" adds)
# =================================================================================================================
_DB = None


def ft_db():
    global _DB
    if _DB is None:
        _DB = []
        p = os.path.join(toolpaths.ft_plugin_dir(), "transformations.csv")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                for row in list(csv.reader(f))[1:]:
                    if row and not row[0].startswith("#"):
                        _DB.append((row[0].strip(), float(row[1] or 0), float(row[2] or 0), float(row[3] or 0)))
        else:
            # list 11 item 27: a missing database would silently change every CPL rotation/offset the plugin adds
            raise SystemExit(f"jlc_cpl: the Fabrication Toolkit's database {p} is missing (FT_PLUGIN_DIR)")
    return _DB


def db_entry(name, nick):
    """(rot, x, y) the plugin adds for this footprint with auto-translate on (same first-match rule as process.py)."""
    for rx, rot, x, y in ft_db():
        check = name if ":" in rx else name.split(":")[-1]
        if re.search(rx, check):
            return rot, x, y
    for rx, rot, x, y in ft_db():
        if nick and re.search(rx, nick):
            return rot, x, y
    return 0.0, 0.0, 0.0


def lib_match(table_lib, lib):
    """The board's footprint is the TABLE row's: the same library item, or the same footprint name in another board's
    project library (cs_cam:ESP32-C6-MINI-1U and cs_ptz:ESP32-C6-MINI-1U share one row; each board's CPL check fits its
    own copy against the row's correction). A paste-reduced copy (`..._EPPaste80`) has the same pads, so it matches its
    stock footprint's row (2026-11-03 merge: cs_probe's TPS63020 C15483 on the stock DFN-14, cs_rad's on _EPPaste80)."""
    name = lambda x: re.sub(r"_EPPaste\d+$", "", x.split(":")[-1])
    return table_lib == lib or name(table_lib) == name(lib)


def fields_for(lib, lcsc, tht, auto_translate=AUTO_TRANSLATE):
    """{field: text or None (= remove)} for one footprint. A part not in TABLE (or on another footprint) gets no
    fields, so the plugin falls back to its own behaviour (database guess when auto-translate is on)."""
    t = TABLE.get(lcsc)
    if not t or not lib_match(t[0], lib):
        return {F_ROT: None, F_POS: None, F_ORIGIN: None}
    out = {F_ROT: None, F_POS: None, F_ORIGIN: "Anchor" if tht else None}
    rot, dx, dy = t[1], t[2], t[3]
    if auto_translate:
        nick, name = lib.split(":")
        drot, ddx, ddy = db_entry(name, nick)
        rot, dx, dy = rot - drot, dx - ddx, dy - ddy
    rot = (rot + 180) % 360 - 180
    rot = 180.0 if rot == -180 else rot
    if abs(rot) > 1e-6:
        out[F_ROT] = f"{rot:g}"
    if abs(dx) >= 0.0005 or abs(dy) >= 0.0005:
        out[F_POS] = f"{round(dx, 3):g},{round(dy, 3):g}"
    return out


# =================================================================================================================
# apply (KiCad python)
# =================================================================================================================
def apply(board, board_path=None, auto_translate=AUTO_TRANSLATE, fill_lcsc=True, verbose=False):
    """Set the Fabrication Toolkit fields on every footprint of a pcbnew BOARD. Returns {ref: fields set}."""
    import pcbnew
    pas = passives_for(board_path or board.GetFileName() or os.path.join(CORE, "x"))
    done = {}
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        lib = str(fp.GetFPID().GetLibNickname()) + ":" + str(fp.GetFPID().GetLibItemName())
        lcsc = fp.GetField("LCSC").GetText() if fp.HasField("LCSC") else ""
        if not lcsc and ref in pas and pas[ref].get("lcsc"):
            lcsc = pas[ref]["lcsc"]
            if fill_lcsc:
                f = pcbnew.PCB_FIELD(fp, pcbnew.FIELD_T_USER, "LCSC")
                f.SetText(lcsc); f.SetVisible(False); f.SetLayer(pcbnew.F_Fab)
                fp.Add(f)
        tht = any(p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH for p in fp.Pads()) and not (fp.GetAttributes() & pcbnew.FP_SMD)
        t = TABLE.get(lcsc)
        if lcsc and t and not lib_match(t[0], lib):
            print(f"  jlc_cpl WARNING {ref}: {lcsc} is in TABLE for {t[0]}, board has {lib} - no correction")
        want = fields_for(lib, lcsc, tht, auto_translate)
        set_ = {}
        for k, v in want.items():
            if v is None:
                if fp.HasField(k):         # RemoveNative: KiCad 10's Remove() wrapper fails on a field ('thisown')
                    fp.RemoveNative(fp.GetField(k))
                continue
            if fp.HasField(k):
                fp.GetField(k).SetText(v)
            else:
                f = pcbnew.PCB_FIELD(fp, pcbnew.FIELD_T_USER, k)
                f.SetText(v); f.SetVisible(False); f.SetLayer(pcbnew.F_Fab)
                fp.Add(f)
            set_[k] = v
        if set_:
            done[ref] = set_
            if verbose:
                print(f"  {ref:6s} {lib:60s} {lcsc:10s} {set_}")
    return done


def ft_process_manager(board):
    """The plugin's own ProcessManager (imported from its install folder as a package)."""
    import importlib.util
    pkg = "ft_plugin"
    if pkg not in sys.modules:
        spec = importlib.util.spec_from_file_location(pkg, os.path.join(toolpaths.ft_plugin_dir(), "__init__.py"),
                                                      submodule_search_locations=[toolpaths.ft_plugin_dir()])
        mod = importlib.util.module_from_spec(spec)
        sys.modules[pkg] = mod
        # do not run __init__ (it registers the GUI action plugin); load the submodules we need
    for sub in ("config", "utils", "process"):
        name = f"{pkg}.{sub}"
        if name not in sys.modules:
            spec = importlib.util.spec_from_file_location(name, os.path.join(toolpaths.ft_plugin_dir(), sub + ".py"))
            m = importlib.util.module_from_spec(spec)
            sys.modules[name] = m
            spec.loader.exec_module(m)
    return sys.modules[f"{pkg}.process"].ProcessManager(board)


def check(board_path, auto_translate=AUTO_TRANSLATE):
    """Run the plugin's generate_tables() and check every CPL row against the EasyEDA footprint pads placed the JLC
    way (top: R(rot)*E + (X, Y); bottom: viewed from below, i.e. X mirrored: R(rot)*E + (-X, Y) must hit the
    mirrored board pads). Board pad positions come from pcbnew (absolute), not from our own transform math."""
    import pcbnew
    from kio import load_board
    b = load_board(board_path)
    pm = ft_process_manager(b)
    tmp = tempfile.mkdtemp(prefix="cs_ft_")
    pm.generate_tables(tmp, auto_translate, False)
    rows = {c["Designator"]: c for c in pm.components}
    parts = {p["ref"]: p for p in board_parts(board_path)}
    ao = b.GetDesignSettings().GetAuxOrigin()
    out = []
    bad = 0
    for fp in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
        ref = fp.GetReference()
        if ref.upper() not in rows:
            continue
        c = rows[ref.upper()]
        p = parts.get(ref, {})
        lcsc = p.get("lcsc", "")
        lib = p.get("lib", "")
        t = TABLE.get(lcsc)
        eemod = os.path.join(CACHE, lcsc + ".kicad_mod")
        verdict, err = "no EasyEDA footprint", None
        if lcsc and not t:
            verdict = "MISMATCH: LCSC number not in TABLE (no fit, no HAND row): polarity unchecked"
            bad += 1
        elif not os.path.exists(eemod):
            if t and t[5].startswith("HAND"):
                verdict = "OK: no EasyEDA footprint; hand-checked row (see TABLE note)"
            else:
                verdict = "MISMATCH: no EasyEDA footprint and no HAND row"
                bad += 1
        if os.path.exists(eemod) and (t or not lcsc):
            ee = mod_pads(eemod)
            # board pads, CPL frame: mm, +y up, origin = aux origin; bottom parts seen from below (X mirrored)
            bp = {}
            for pad in fp.Pads():
                if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                    continue
                pos = pad.GetPosition()
                x, y = (pos.x - ao.x) / 1e6, -(pos.y - ao.y) / 1e6
                bp.setdefault(pad.GetNumber(), []).append((-x if c["Layer"] == "bottom" else x, y))
            rot = float(c["Rotation"])
            X, Y = float(c["Mid X"]), float(c["Mid Y"])
            X = -X if c["Layer"] == "bottom" else X
            pm_ = PADMAP.get(lcsc) or {n: n for n, *_ in ee}
            if t and "geometry" in t[5].lower():
                pm_ = {}                                   # pad numbers do not correspond: geometry only
            allp = [q for v in bp.values() for q in v]
            ee_n = {}
            for n, ex, ey, _ in ee:
                px, py = _rot(ex, ey, rot)
                ee_n.setdefault(n, []).append((px + X, py + Y))
            errs, geo = [], []
            for n, ps in ee_n.items():
                for px, py in ps:
                    if allp:
                        geo.append(min(math.hypot(px - q[0], py - q[1]) for q in allp))
                if n not in pm_ or pm_[n] not in bp:
                    continue
                if len(ps) == 1:                           # one pad: it must sit on one of ours with that number
                    errs.append(min(math.hypot(ps[0][0] - q[0], ps[0][1] - q[1]) for q in bp[pm_[n]]))
                else:                                      # split pads (exposed pads): compare the centroids
                    q = bp[pm_[n]]
                    errs.append(math.hypot(sum(p[0] for p in ps) / len(ps) - sum(p[0] for p in q) / len(q),
                                           sum(p[1] for p in ps) / len(ps) - sum(p[1] for p in q) / len(q)))
            m = re.search(r"residual ([\d.]+)", t[5]) if t else None
            tol = max(0.15, float(m.group(1)) + 0.02) if m else 0.15
            if len(errs) >= 2:
                err = max(errs)
                ok = err <= tol
                verdict = ("OK" if ok else "MISMATCH") + f": {len(errs)} EasyEDA pads land on our pads of the same number (max err {err:.3f} mm)"
            elif geo:
                err = max(geo)
                ok = err <= tol
                verdict = ("OK" if ok else "MISMATCH") + f" by geometry only: every EasyEDA pad on one of ours (max err {err:.3f} mm), pad numbers differ"
            else:
                ok, verdict = False, "no pads"
            # polarised parts: the EasyEDA pin names on the pads JLC uses must agree with ours (a part fitted the
            # right way round by pad number can still be backwards if the two libraries number it differently)
            if t and t[4]:
                pc = pin_check(dict(lcsc=lcsc, ee_pins=ee_pin_names(lcsc), pins=p.get("pins", {}),
                                    diode=ref.upper().startswith(("D", "LED"))))
                if pc and pc[1]:
                    ok = False
                    verdict = "MISMATCH: polarised, pin names disagree " + ", ".join(pc[2]) + " (" + verdict + ")"
                elif pc and pc[0]:
                    verdict += f"; pin names {pc[0]} agree"
                elif not t[5].startswith("HAND"):
                    # nothing to compare (numeric pin names): polarity rests on pad numbers alone, as D6's did
                    ok = False
                    verdict = "MISMATCH: polarised, no pin names to compare - needs a hand-checked (HAND) row (" + verdict + ")"
            if t and t[5].startswith("HAND"):
                verdict += "; hand-checked row (see TABLE note)"
            bad += 0 if ok else 1
        fields = {k: fp.GetField(k).GetText() for k in (F_ROT, F_POS, F_ORIGIN) if fp.HasField(k)}
        out.append(dict(board=os.path.basename(board_path), ref=ref, value=fp.GetValue(), lcsc=lcsc, footprint=lib,
                        our_rot=f"{fp.GetOrientationDegrees():g}", side=c["Layer"],
                        correction=(f"rot {t[1]:g}, offset {t[2]:g},{t[3]:g}" if t else "none"),
                        ft_fields="; ".join(f"{k}={v}" for k, v in fields.items()),
                        cpl_x=f"{float(c['Mid X']):.4f}", cpl_y=f"{float(c['Mid Y']):.4f}",
                        final_cpl_rot=f"{float(c['Rotation']):g}", polarised=bool(t and t[4]),
                        how_verified=verdict, fit_note=t[5] if t else ("not in BOM (exclude_from_bom) but still in "
                                                                        "the CPL" if fp.GetAttributes() & pcbnew.FP_EXCLUDE_FROM_BOM else "not in TABLE")))
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"check {board_path}: {len(out)} CPL rows from the plugin (auto-translate {'on' if auto_translate else 'off'}), "
          f"{bad} mismatch(es)")
    for r in out:
        if not r["how_verified"].startswith("OK"):
            print(f"  {r['ref']:6s} {r['footprint']:55s} {r['side']:6s} rot {r['final_cpl_rot']:>5s} {r['how_verified']}")
    return out


# =================================================================================================================
def report(boards):
    print(f"TABLE: {len(TABLE)} LCSC numbers, {sum(1 for t in TABLE.values() if t[1] or t[2] or t[3])} with a "
          f"non-zero correction (auto-translate assumed {'ON' if AUTO_TRANSLATE else 'OFF'})")
    print(f"{'LCSC':10s} {'footprint':62s} {'rot':>5s} {'dx':>7s} {'dy':>7s} pol  note")
    for k, t in sorted(TABLE.items(), key=lambda kv: (kv[1][0], kv[0])):
        print(f"{k:10s} {t[0]:62s} {t[1]:5g} {t[2]:7.3f} {t[3]:7.3f} {'P' if t[4] else ' '}    {t[5]}")
    for b in boards:
        print(f"\n{b}: assembled parts and the FT fields apply() writes")
        for p in sorted(assembled(board_parts(b)), key=lambda p: p["ref"]):
            f = {k: v for k, v in fields_for(p["lib"], p["lcsc"], p["tht"]).items() if v}
            if f or p["lcsc"] not in TABLE:
                print(f"  {p['ref']:6s} {p['side']:6s} rot {p['rot']:6g} {p['lcsc']:10s} {p['lib']:60s} "
                      f"{f if f else ''}{'' if p['lcsc'] in TABLE else '  (NOT IN TABLE)'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=["fetch", "fit", "report", "apply", "check"])
    ap.add_argument("boards", nargs="*")
    ap.add_argument("--write", action="store_true", help="fit: regenerate TABLE in this file")
    ap.add_argument("--only", help="fit: only these LCSC numbers, comma-separated (--write merges only their rows)")
    ap.add_argument("--force", action="store_true", help="fetch: download again")
    ap.add_argument("--out", help="apply: write here instead of overwriting the board")
    ap.add_argument("--csv", help="check: write the per-part CSV here")
    ap.add_argument("--no-auto-translate", action="store_true",
                    help="the plugin's 'Apply automatic translations' box is unticked")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--project", help="project folder (passives.json, *.net) for a board copied elsewhere")
    a = ap.parse_args()
    global PROJECT_DIR
    PROJECT_DIR = a.project or PROJECT_DIR
    at = not a.no_auto_translate
    if a.mode == "fetch":
        want = sorted({p["lcsc"] for b in a.boards for p in assembled(board_parts(b)) if p["lcsc"]})
        print(f"{len(want)} LCSC numbers -> {CACHE}")
        for i, l in enumerate(want):
            print(f"  [{i + 1}/{len(want)}] {l:10s} {fetch_one(l, a.force)}", flush=True)
    elif a.mode == "fit":
        rows = fit_boards(a.boards)
        if a.only:
            only = {k.strip() for k in a.only.split(",") if k.strip()}
            if only - set(rows):
                raise SystemExit(f"--only: not assembled on these boards: {sorted(only - set(rows))}")
            rows = {k: r for k, r in rows.items() if k in only}
        print_fit(rows)
        if a.write:
            write_table(rows)
    elif a.mode == "report":
        report(a.boards)
    elif a.mode == "apply":
        from kio import load_board, save_board
        for bp in a.boards:
            b = load_board(bp)
            done = apply(b, bp, at, verbose=a.verbose)
            save_board(a.out or bp, b)
            print(f"jlc_cpl: FT fields on {len(done)} footprints -> {a.out or bp}")
    elif a.mode == "check":
        rows = []
        for bp in a.boards:
            rows += check(bp, at)
        if a.csv and rows:
            with open(a.csv, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader(); w.writerows(rows)
            print(f"wrote {len(rows)} rows -> {a.csv}")
        bad = [r for r in rows if not r["how_verified"].startswith("OK")]
        if bad:                                     # list 4 item 9: a CPL mismatch fails the gate A build
            raise SystemExit(f"CPL check FAILED: {len(bad)} row(s) not OK")


if __name__ == "__main__":
    main()
