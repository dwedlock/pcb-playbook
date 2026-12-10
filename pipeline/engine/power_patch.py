"""Gate B: connect the power/ground pads the straight fan-out could not (power_stage.py) with a short routed track on the
pad's own outer layer (L1 or L6) to the nearest spot where a via fits inside that net's plane (L2 GND anywhere, a rail's
own L5 island), or to an existing via of the net. Rails without a reachable island fall back to the nearest copper of
their own net on the same layer. Grid A* (0.05 mm, 8 directions) in a window round each pad; everything already on the
board (pads, tracks, vias, holes, keep-outs) is an obstacle with clearance, and every patch is then checked exactly
with KiCad's own shapes (exact_violations): redone one raster step wider, or dropped. Run with KiCad's python after
power_stage.py.

This module also holds the board rules every gate B tool shares (list 7 item 10), read from the board's own files:
  rules()          hole to hole (drill edge to drill edge, ANY two holes: the .kicad_dru rule "JLC hole to hole", JLC's
                   unconditional 0.5 mm), hole clearance (copper to a through-hole drill, "JLC THT hole to copper") and
                   the net-class clearances (.kicad_pro net_settings classes + netclass_patterns)
  pair_clearance() the clearance DRC asks between two nets (the larger of their class clearances)
  keepouts()       board + footprint rule areas and the placement keep-out boxes (escape lanes) as copper keep-outs
  vippo_pad()      the pads a via may sit in (board.py VIPPO_PAD / VIPPO_ARRAY rows: exposed pads, VIPPO); no via in any
                   other pad
  exact_violations()  the exact check: clearance, hole to hole, hole clearance, via in pad, rule areas
  stack()          placement.stack(), or the roles of a 2-layer board (cs_io)
  drc_nets()       kicad-cli DRC of a copy in which only the given nets keep their nets (kicad-cli lists at most 499
                   unconnected items: with ~480 open signals at gate B the power pairs past the cap were never seen)
"""
import fnmatch
import heapq
import json
import math
import os
import re
import shutil
import subprocess
import sys
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

import numpy as np
import pcbnew
from PIL import Image, ImageDraw

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board
import netnames as NN  # '/NAME' vs 'NAME' (list 4 item 6)
import placement as PL

TO, MM = pcbnew.ToMM, pcbnew.FromMM
PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BOARD = BC.NAME     # cs_io runs the shared scripts through its run.py (PCB_LIB=cs_io)
PCB = os.path.join(PRJ, f"{BOARD}.kicad_pcb")
STEP = 0.05
W_TRACK = 0.25
CLR = 0.15            # floor of every power-track clearance; a net class asking more (RF50 0.2) raises it
MARGIN = 0.02         # on top of every board rule (class clearance, hole to hole, hole clearance), as the escape check
RASTER = STEP + 0.01  # on top of every rasterised clearance: the 0.05 mm raster can put copper up to a cell inside it
import vias                                 # noqa: E402  fit(): no via under the board's VIA_MIN_HOLE
VIA_D, VIA_DRILL = vias.fit(0.5, 0.25)
WIN = 7.0             # mm half-window round the pad
BX0, BY0, H = 20.0, 20.0, PL.H
POWER = set(PL.NETCLASSES.get("HighCurrent", {}).get("nets", [])) | set(PL.NETCLASSES.get("Power", {}).get("nets", [])) | \
    set(BC.get("POWER_NETS_EXTRA", ()))     # board.py: rails outside the Power / HighCurrent classes


def _vippo_list():
    """board.py's filled-and-capped via pads as [(role, pad)]: VIPPO_PAD = (role, pad) or a list of them, plus the
    (role, pad, n, pitch) rows of VIPPO_ARRAY when it is a list (power_stage.vippo_specs)"""
    out = []
    vp = BC.get("VIPPO_PAD")
    if vp:
        out += [(vp[0], str(vp[1]))] if isinstance(vp[0], str) else [(r, str(n)) for r, n in vp]
    va = BC.get("VIPPO_ARRAY")
    if va and not isinstance(va[0], (int, float)):
        out += [(r, str(n)) for r, n, *_ in va if (r, str(n)) not in out]
    return out


VIPPO_LIST = _vippo_list()     # board.py: the exposed pads given filled, capped vias; no via in any other pad
VIPPO_ROLE, VIPPO_PAD = VIPPO_LIST[0] if VIPPO_LIST else (None, None)   # the first one (older callers)
import vias                         # noqa: E402  the signal via: 0.35/0.2 mm on every board (the owner 2026-10-17)
SIGNAL_VIA = vias.signal_via()      # (diameter, drill) mm; power, ground and thermal vias keep their own sizes


def signal_via(net, default=None):
    """(diameter, drill) mm for a via on `net`: the board's signal via when it is a signal net (not a ground, not a rail,
    its class in placement.NETCLASSES setting no via of its own), else `default`."""
    n = NN.bare(net or "")
    if not n or n == "GND" or n in set(BC.get("GROUND_NETS", ())) or n in POWER:
        return default
    cls = next((c for c, v in PL.NETCLASSES.items() if n in v.get("nets", ())), None)
    if cls and "via_diameter" in PL.NETCLASSES[cls].get("rules", {}):
        return default
    return SIGNAL_VIA


def K(x, y):
    return BX0 + x, BY0 + H - y


# ------------------------------------------------------------------------------------------------ board rules
_RULES = {}
_CLASS = {}


def rules():
    """{'hole_to_hole', 'hole_clearance', 'classes': {class: clearance}, 'patterns': [(bare pattern, class)]}, mm.
    Read once from the board's .kicad_dru / .kicad_pro (power_stage installs the frozen gate A copies beside the board,
    so these are the rules gate B's DRC runs under). Never below the .kicad_pro board minimums."""
    if _RULES:
        return _RULES
    pro = json.load(open(os.path.join(PRJ, f"{BOARD}.kicad_pro"), encoding="utf-8"))
    mins = pro["board"]["design_settings"]["rules"]
    h2h, hcl = mins.get("min_hole_to_hole", 0.0), mins.get("min_hole_clearance", 0.0)
    v2v = None               # the .kicad_dru's "JLC via to via hole" rule (density.py): two vias may sit closer
    dru = os.path.join(PRJ, f"{BOARD}.kicad_dru")
    named = False
    necks = {}               # ref -> clearance (mm) to that part's own pads for copper inside its courtyard (PIN_NECK)
    cross = []               # list 9 item 9: cross-class clearance rules (cs_io's 'Isolation barrier', 0.6 mm)
    if os.path.exists(dru):
        for line in open(dru, encoding="utf-8"):       # one rule per line (gen_pcb.jlc_rules)
            if line.lstrip().startswith("#"):
                continue
            m = re.search(r"\(constraint hole_to_hole \(min ([\d.]+)mm\)", line)
            if m and ('"JLC hole to hole"' in line or "(condition" not in line):
                h2h, named = max(h2h, float(m.group(1))), named or '"JLC hole to hole"' in line
            if m and '"JLC via to via hole"' in line:
                v2v = float(m.group(1))
            m = re.search(r"\(constraint hole_clearance \(min ([\d.]+)mm\)", line)
            if m:
                hcl = max(hcl, float(m.group(1)))
            m = re.search(r'\(rule "pin neck (\S+)"\s*\(condition "[^"]*"\)\s*\(constraint clearance \(min ([\d.]+)mm\)\)', line)
            if m:                                              # gen_pcb.pin_neck_rules (board placement.PIN_NECK)
                necks[m.group(1)] = float(m.group(2))
                continue
            m = re.search(r'\(condition "([^"]*)"\)\s*\(constraint clearance \(min ([\d.]+)mm\)\)', line)
            if m and "memberOfFootprint" not in m.group(1):      # (the per-footprint RF50 rules relax, never widen)
                ca = re.search(r"A\.NetClass\s*==\s*'([^']+)'", m.group(1))
                cb = re.search(r"B\.NetClass\s*!=\s*'([^']+)'", m.group(1))
                if ca and cb and ca.group(1) == cb.group(1):
                    cross.append((ca.group(1), float(m.group(2))))
    if not named:
        print(f"WARNING: no 'JLC hole to hole' rule in {os.path.basename(dru)}: hole to hole {h2h} mm from the board minimums")
    ns = pro.get("net_settings", {})
    classes = {c["name"]: c["clearance"] for c in ns.get("classes", [])}
    widths = {c["name"]: c.get("track_width") for c in ns.get("classes", []) if c.get("track_width")}
    pats = [(NN.bare(p["pattern"]), p["netclass"]) for p in ns.get("netclass_patterns", [])]
    if not pats:                                       # no patterns written yet: placement.NETCLASSES lists the same nets
        classes.update({c: d["rules"]["clearance"] for c, d in PL.NETCLASSES.items() if "clearance" in d["rules"]})
        pats = [(NN.bare(n), c) for c, d in PL.NETCLASSES.items() for n in d["nets"]]
    classes.setdefault("Default", mins.get("min_clearance", 0.13))
    _RULES.update(hole_to_hole=h2h, via_to_via=min(h2h, v2v) if v2v is not None else h2h, hole_clearance=hcl, classes=classes, patterns=pats, cross=cross, widths=widths,
                  necks=necks)
    return _RULES


def hole_gap():
    """Drill edge to drill edge kept by the via placers: the board's hole-to-hole rule + MARGIN (list 7 item 10.1)."""
    return rules()["hole_to_hole"] + MARGIN


def hole_clr():
    """Copper edge to another net's drill: the board's hole clearance (JLC THT hole to copper 0.3 mm) + MARGIN."""
    return rules()["hole_clearance"] + MARGIN


def net_class(net):
    n = NN.bare(net)
    if n not in _CLASS:
        _CLASS[n] = next((c for pat, c in rules()["patterns"] if fnmatch.fnmatchcase(n, pat)), "Default")
    return _CLASS[n]


def class_width(net):
    """The track width (mm) of a net's class in the board's .kicad_pro (W_TRACK where the class gives none)."""
    return rules().get("widths", {}).get(net_class(net), W_TRACK)


def net_clearance(net):
    """The DRC clearance (mm) of a net's class (unconnected pads and unknown nets: Default)."""
    cl = rules()["classes"]
    return cl.get(net_class(net), cl["Default"])


def pair_clearance(a, b, vs=True):
    """The clearance DRC asks between copper of nets a and b: the larger of the two class clearances, and a cross-class
    rule from the .kicad_dru when exactly one of the two is in its class (cs_io: VE side to every other net 0.6 mm;
    list 9 item 9, so fanout2, power_fanout, power_patch and power_join honour the isolation barrier). A pad with no net
    or an unconnected-* pad is outside such a rule, as in the DRU's own condition."""
    c = max(net_clearance(a), net_clearance(b))
    na, nb = NN.bare(a or ""), NN.bare(b or "")
    if na and nb and not na.startswith("unconnected-") and not nb.startswith("unconnected-"):
        ka, kb = net_class(na), net_class(nb)
        for cls, v in rules().get("cross", []):
            if (ka == cls) != (kb == cls):
                c = max(c, v)
        if vs:
            c = max(c, vspace(na, nb))
    return c


_VS = []


def vspace(a, b, kind="outer"):
    """The voltage spacing gap (outer layers) between nets a and b (voltage_spacing.py, board.py NET_VOLTAGE): the
    power tools keep it like a class clearance, so gate B's copper passes the check the pours already keep."""
    if not _VS:
        try:
            import voltage_spacing as VSP
            _VS.append(VSP.need() if BC.get("NET_VOLTAGE") and os.environ.get("VSPACE_RULES", "1") != "0" else None)
        except Exception:
            _VS.append(None)
    return _VS[0].pair(a, b, kind) if _VS[0] else 0.0


def vias_tented(b):
    """The board tents its vias on both sides (voltage_spacing.vias_tented): a via is masked copper then."""
    import voltage_spacing as VSP
    return VSP.vias_tented(b.GetFileName())


_PG = {}


def vs_part_gap(b, net, other, pts):
    """At a part: the voltage spacing check exempts a gap no smaller than the part's own pin gap between the same two
    nets (its pins can do no better). When one of `pts` (KiCad mm) lies in the box of a footprint with pads on both
    nets, that pin gap (mm), else None. The tools then keep the larger of the class clearance and the pin gap there."""
    if vspace(NN.bare(net), NN.bare(other), "pad") <= 0:
        return None
    if id(b) not in _PG:
        import voltage_spacing as VSP
        _PG.clear()
        _PG[id(b)] = VSP.part_gaps(b)
    pk = tuple(sorted((NN.bare(net), NN.bare(other))))
    best = None
    _PG_REF[:] = []
    for _ref, (_nets, g, box) in _PG[id(b)].items():
        if pk in g and any(box.Contains(pcbnew.VECTOR2I(MM(x), MM(y))) for x, y in pts):
            best = g[pk] if best is None else min(best, g[pk])
            _PG_REF.append(_ref)
    return best


_PG_REF = []          # the parts vs_part_gap's last answer came from (clr_at: a pin-neck part's floor)


def part_pin_gap(b, ref, net, other):
    """The gap (mm) DRC keeps between copper of `net` and the pads of part `ref` on `other`, where it is under the
    voltage spacing's pad gap: voltage_spacing.part_rules writes the part's own pin gap (floored to 1 um, never under the
    class floor) last in the block, so KiCad's last matching rule gives it to any copper against that part's pads. None
    where no such rule is written (cs_probe gate B run 15, 2026-11-05: the fan-out kept 0.42 mm from U10.14's HGATE pin
    and gave U10.13's GND pin no via, where the board's rule is U10's own 0.25 mm pin gap)."""
    na, nb = NN.bare(net or ""), NN.bare(other or "")
    if not na or not nb or na.startswith("unconnected-") or nb.startswith("unconnected-"):
        return None
    vs = vspace(na, nb, "pad")
    if vs <= 0:
        return None
    if id(b) not in _PG:
        import voltage_spacing as VSP
        _PG.clear()
        _PG[id(b)] = VSP.part_gaps(b)
    e = _PG[id(b)].get(ref)
    d = e[1].get(tuple(sorted((na, nb)))) if e else None
    if d is None:
        return None
    mm = max(math.floor(d * 1000 + 1e-6) / 1000, pair_clearance(na, nb, vs=False))
    return mm if mm + 1e-6 < vs else None


def clr_at(b, net, other, pts, full):
    """`full` (the clearance with voltage spacing) relaxed to the part's own pin gap where vs_part_gap applies."""
    g = vs_part_gap(b, net, other, pts)
    if g is None:
        return full
    fl = pair_clearance(net, other, vs=False)
    nk = [rules().get("necks", {}).get(r) for r in _PG_REF]
    nk = [v for v in nk if v is not None]
    if nk:                                     # a pin-neck part: its own pin gap is the floor (voltage_spacing.part_rules)
        fl = min(fl, min(nk))
    return min(full, max(CLR, fl + MARGIN, g))


_CY = {}


def neck_at(b, pad, pts=None, bbox=None):
    """The pin-neck clearance (mm) to `pad` for copper at `pts` (KiCad mm) or with bounding box `bbox` (a BOX2I) that
    lies in the pad's footprint's courtyard (its bounding box), where the .kicad_dru has a 'pin neck <ref>' rule
    (gen_pcb.pin_neck_rules from placement.PIN_NECK: at a fine-pitch part, copper against its own pads keeps the
    part's own pin gap, not the net class's; cs_satpower 2 oz, 2026-11-09: GND's 0.25 mm class walled in every 0.5 mm
    pin beside a GND pin); else None. pts None and bbox None: the pad's own footprint (any copper at its pins)."""
    fp = pad.GetParentFootprint() if pad is not None else None
    if fp is None:
        return None
    ref = fp.GetReference()
    nk = rules().get("necks", {}).get(ref)
    if nk is None:
        return None
    if pts is None and bbox is None:
        return nk
    key = (id(b), ref)
    if key not in _CY:
        cy = None
        for lay in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
            try:
                ps = fp.GetCourtyard(lay)
                if ps.OutlineCount():
                    bx = ps.BBox()
                    cy = (TO(bx.GetLeft()), TO(bx.GetTop()), TO(bx.GetRight()), TO(bx.GetBottom()))
                    break
            except Exception:
                pass
        if cy is None:
            bx = fp.GetBoundingBox(False)
            cy = (TO(bx.GetLeft()), TO(bx.GetTop()), TO(bx.GetRight()), TO(bx.GetBottom()))
        _CY[key] = cy
    x0, y0, x1, y1 = _CY[key]
    if bbox is not None:
        bx0, by0, bx1, by1 = TO(bbox.GetLeft()), TO(bbox.GetTop()), TO(bbox.GetRight()), TO(bbox.GetBottom())
        if bx0 <= x1 and bx1 >= x0 and by0 <= y1 and by1 >= y0:
            return nk
    for x, y in (pts or ()):
        if x0 <= x <= x1 and y0 <= y <= y1:
            return nk
    return None


def clr_to(net, other):
    """What a power track/via of `net` keeps from `other`'s copper (before the raster margin)."""
    return max(CLR, pair_clearance(net, other) + MARGIN)


import toolpaths                              # noqa: E402  (list 9 item 22: tool paths from the environment)
CLI = toolpaths.kicad_cli()


def drc_nets(pcb, nets, out_json):
    """kicad-cli DRC (JSON, parsed) of a scratch copy of `pcb` in which only `nets` (any mix of bare/'/NAME' names) keep
    their nets; every other pad, track, via and zone goes to no net, so the unconnected list holds only those nets.
    kicad-cli reports at most 499 unconnected items: the first gate B dry runs hit exactly 499 (about 480 open signals),
    so power pairs past the cap were never joined, poured or counted (list 7). The copy uses the board's .kicad_pro and
    .kicad_dru. Violations (errors) of the copy are not the board's: read those from a full DRC."""
    b = load_board(pcb)
    keep = {NN.bare(n) for n in nets}
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if NN.bare(p.GetNetname()) not in keep:
                p.SetNetCode(0)
    for t in b.GetTracks():
        if NN.bare(t.GetNetname()) not in keep:
            t.SetNetCode(0)
    for z in b.Zones():
        if not z.GetIsRuleArea() and NN.bare(z.GetNetname()) not in keep:
            z.SetNetCode(0)
    base = os.path.join(os.path.dirname(os.path.abspath(out_json)), "_nets_only")
    save_board(base + ".kicad_pcb", b)
    for ext in ("kicad_pro", "kicad_dru"):
        src = os.path.splitext(pcb)[0] + "." + ext
        if os.path.exists(src):
            shutil.copyfile(src, base + "." + ext)
    if os.path.exists(out_json):
        os.remove(out_json)
    r = subprocess.run([CLI, "pcb", "drc", "--format", "json", "--severity-all", "-o", out_json, base + ".kicad_pcb"],
                       capture_output=True, text=True)
    for ext in ("kicad_pcb", "kicad_pro", "kicad_dru", "kicad_prl"):
        if os.path.exists(base + "." + ext):
            os.remove(base + "." + ext)
    if r.returncode != 0 or not os.path.exists(out_json):        # list 11 item 16: never read an old or missing report
        raise SystemExit(f"drc_nets: kicad-cli DRC failed (exit {r.returncode}): {(r.stdout + r.stderr)[-400:]}")
    j = json.load(open(out_json, encoding="utf-8"))
    if len(j.get("unconnected_items", [])) >= 499:
        print(f"WARNING: {len(j['unconnected_items'])} unconnected items even among the {len(keep)} nets asked for: "
              f"the list may be capped")
    return j


def stack():
    """placement.stack() (cs_core, 6 or 8 layers). A 2-layer board's placement has none (cs_io: L1 F.Cu signal + parts,
    L2 B.Cu GND pour and jumpers): no inner planes, no rail islands, both layers routable."""
    if hasattr(PL, "stack"):
        return PL.stack()
    if getattr(PL, "COPPER_LAYERS", None) != 2:
        raise SystemExit("placement.py has no stack() and is not a 2-layer board: add its layer roles")
    return dict(names={pcbnew.F_Cu: "L1_Top_Signal_Parts", pcbnew.B_Cu: "L2_Bottom_GND_Jumpers"}, gnd_planes=(),
                rail_planes={}, power=None, power_fill=None, inner_signal=(),
                canon={"F.Cu": pcbnew.F_Cu, "B.Cu": pcbnew.B_Cu}, route_layers=("F.Cu", "B.Cu"), direction={})


ISLAND_STRIP_MM = 2.5          # board.ISLAND_STRIP_MM overrides: an island narrower than this is a strip
ISLAND_HOLE_MM2 = 2.0          # holes in an island's fill smaller than this (via antipads, a via row's merged ones) are
                               # filled before the strip test: an island perforated by vias is still a body, not strips


def island_strips(b, width=None):
    """[(bare net, SHAPE_POLY_SET)]: the strips of each inner power-layer island (stack()["power"], one island per rail),
    i.e. the parts of its fill narrower than board.ISLAND_STRIP_MM (the fill, its via holes filled, less its opening
    by that width). The routing stage keeps other nets' vias off them (route_fr's DSN, route_finish's A*): a via there
    cuts the rail's trunk, where in the island's body it only perforates it (cs_cam's second route, 2026-10-20: four
    signal vias across the 1.4 mm 0V9_SG strip on L5 left the SG2002's VDDC pins off the inductor's copper; the power
    gate failed it)."""
    pw = stack().get("power")
    if pw is None:
        return []
    r = pcbnew.FromMM((BC.get("ISLAND_STRIP_MM", ISLAND_STRIP_MM) if width is None else width) / 2)
    err = pcbnew.FromMM(0.005)
    small = ISLAND_HOLE_MM2 * 1e12
    out = []
    # the background fill round the islands (stack()["power_fill"]) is a plane, not a trunk: its narrow bits between
    # islands and round via antipads are everywhere, and keeping vias off them walled in the escapes of the parts above
    # (cs_probe 2026-11-01: 153 3V3 strips, 244 mm2 of no-via area, U17 / U10 / U8's pins left unrouted on 6 and 8
    # layers alike). DRC (unconnected pads) and the power gate check the background after routing.
    # board.ISLAND_STRIP_BACKGROUND = True keeps the old behaviour.
    bg = "" if BC.get("ISLAND_STRIP_BACKGROUND", False) else NN.bare(stack().get("power_fill") or "")
    for z in b.Zones():
        n = NN.bare(z.GetNetname())
        if z.GetIsRuleArea() or not n or not z.IsOnLayer(pw) or (bg and n == bg):
            continue
        fill = z.GetFilledPolysList(pw)
        if not fill or not fill.OutlineCount():
            continue
        f = pcbnew.SHAPE_POLY_SET(fill)
        f.Unfracture()
        solid = pcbnew.SHAPE_POLY_SET()
        for i in range(f.OutlineCount()):
            k = solid.AddOutline(f.COutline(i))
            for h in range(f.HoleCount(i)):
                if abs(f.CHole(i, h).Area()) >= small:
                    solid.AddHole(f.CHole(i, h), k)
        body = pcbnew.SHAPE_POLY_SET(solid)
        body.Deflate(r, pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, err)
        body.Inflate(r + err, pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, err)
        solid.BooleanSubtract(body)
        solid.Fracture()
        if solid.OutlineCount():
            out.append((n, solid))
    return out


_VIPPO = None


def vippo_pad(p):
    """True only for a pad a via may sit in: board.py's VIPPO pads (cs_core: U33's exposed pad, role u_nrf pad 53,
    filled and capped, the owner 2026-10-09). Every other pad stays via-free (list 7 item 10.2)."""
    global _VIPPO
    if _VIPPO is None:
        try:
            from design import ROLE
        except ImportError:
            ROLE = {}
        _VIPPO = {(ROLE.get(r, r), n) for r, n in VIPPO_LIST}   # a role, or a reference
    return p is not None and (p.GetParentFootprint().GetReference(), p.GetNumber()) in _VIPPO


# board.py VIA_IN_PAD: [(role, pad), ...] pads a via may sit in besides the VIPPO pad (the owner 2026-10-17: vias in pads
# larger than 1 x 1 mm are fine at JLC, a standing rule for every board). Listed pad by pad, so no step puts a via in a
# pad unasked; a listed pad 1 x 1 mm or smaller stops the run.
VIA_IN_PAD = [tuple(x) for x in BC.get("VIA_IN_PAD", ())]
_VIP = {}


def via_ok_pad(p):
    """True for a pad a via may sit in: the VIPPO pad, or a board.py VIA_IN_PAD pad (larger than 1 x 1 mm)."""
    if vippo_pad(p):
        return True
    if p is None or not VIA_IN_PAD:
        return False
    if not _VIP:
        from design import ROLE
        _VIP.update({(ROLE[r], str(n)): (r, str(n)) for r, n in VIA_IN_PAD})
    key = (p.GetParentFootprint().GetReference(), p.GetNumber())
    if key not in _VIP:
        return False
    sz = p.GetSize(pcbnew.F_Cu) if p.IsOnLayer(pcbnew.F_Cu) else p.GetSize(pcbnew.B_Cu)
    if min(pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)) <= 1.0:
        raise SystemExit(f"board.py VIA_IN_PAD: {key[0]}.{key[1]} {_VIP[key]} is not larger than 1 x 1 mm")
    return True


BOX_PAD_TOL = 0.1          # mm: a pad this close to a keep-out box counts as in it (its allow set)


def keepouts(b, boxes=True):
    """Copper keep-outs for the gate B tools (list 7 item 10.6), KiCad mm:
    [(x0, y0, x1, y1, {copper layers}, no_tracks, no_vias, {(ref, pad) allowed inside}, kind)]
      kind 'rule': every rule area that forbids tracks or vias, the board's and every footprint's own (fp.Zones(): u.FL,
              Tag-Connect, module antennas), on its own layers (bounding boxes: every one here is a rectangle).
      kind 'box' (boxes=True): placement.KEEPOUT_BOXES (pin escape lanes, the nRF match zone, antenna strips, label spots),
              board frame (x0, y0, x1, y1, side, tag[, roles allowed]) -> KiCad (x + BX0, BY0 + H - y). An 'F' box keeps
              F.Cu tracks and every through via out, 'both' every layer; a 'B' box is a bottom-part keep-out (under the
              GNSS) and keeps only B.Cu tracks out (the module's own pads above it need their vias). A pad of a part
              allowed in a box (its roles) that lies in that box may put its own stub and via there (the RF shunt caps'
              GND vias in the match zone, the U33 caps' GND vias in its bottom-edge row); everything else stays out.
              board.py KEEPOUT_BOXES_SIGNALS = True: the boxes are signal lanes (cs_cam's SG2002 lanes: "parts and the
              gate B power copper stay out, signals route in"), so every signal-net pad joins each box's allow set and
              the routing stage's signal copper may use them; ground and rail copper still stays out."""
    cu = set(b.GetEnabledLayers().CuStack())
    out = []
    lane = set()
    if boxes and BC.get("KEEPOUT_BOXES_SIGNALS"):
        ground = {"GND"} | set(BC.get("GROUND_NETS", ()))
        for fp in b.GetFootprints():
            for p in fp.Pads():
                n = NN.bare(p.GetNetname())
                if n and n not in ground and n not in POWER and not n.startswith("unconnected-"):
                    lane.add((fp.GetReference(), p.GetNumber()))
    zones = list(b.Zones()) + [z for fp in b.GetFootprints() for z in fp.Zones()]
    for z in zones:
        if z.GetIsRuleArea() and (z.GetDoNotAllowTracks() or z.GetDoNotAllowVias()):
            lays = set(z.GetLayerSet().CuStack()) & cu
            o = z.Outline()
            for i in range(o.OutlineCount()):
                bb = o.Outline(i).BBox()
                out.append((TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom()), lays,
                            z.GetDoNotAllowTracks(), z.GetDoNotAllowVias(), set(), "rule"))
    if not boxes:
        return out
    try:
        from design import ROLE
    except ImportError:
        ROLE = {}
    for x0, y0, x1, y1, side, tag, *roles in getattr(PL, "KEEPOUT_BOXES", []):
        (kx0, ky1), (kx1, ky0) = K(x0, y0), K(x1, y1)
        if side == "F":
            lays, vias = {pcbnew.F_Cu}, True
        elif side == "B":
            lays, vias = {pcbnew.B_Cu}, False
        else:
            lays, vias = set(cu), True
        refs = {ROLE[r] for r in (roles[0] if roles else ()) if r in ROLE}
        allow = set()
        for fp in b.GetFootprints():
            if fp.GetReference() not in refs:
                continue
            for p in fp.Pads():
                bb = p.GetBoundingBox()
                # a pad up to BOX_PAD_TOL outside the box counts (list 11: the boxes start just past the pin tips, so
                # U33's XC1/XC2 and DECRF pins, 0.05 mm short of their pocket, were never its allowed pads)
                if (any(p.IsOnLayer(l) for l in lays) and TO(bb.GetRight()) > kx0 - BOX_PAD_TOL
                        and TO(bb.GetLeft()) < kx1 + BOX_PAD_TOL and TO(bb.GetBottom()) > ky0 - BOX_PAD_TOL
                        and TO(bb.GetTop()) < ky1 + BOX_PAD_TOL):
                    allow.add((fp.GetReference(), p.GetNumber()))
        out.append((kx0, ky0, kx1, ky1, lays, True, vias, allow | lane, "box"))
    # placement.ROUTE_KEEPOUTS (routing-stage keep-outs, board frame (x0, y0, x1, y1, side, tag)): route_fr gives them
    # to Freerouting; the route stage's own tools after it (power fan-out, patches, joins, zone clear, the A* finish)
    # keep them too when pcb.py's route tail sets ROUTE_KEEPOUTS_ON=1. Never at gate B: they guard approved copper
    # (cs_io's Y1 lines are gate B pre-links inside its box). A pad lying in one may still take its own stub and via.
    # cs_probe route 3: the A* and the patches ran BN_SW2 and BENCH_VIN round R74.2, the bench return's GND pad
    if os.environ.get("ROUTE_KEEPOUTS_ON") == "1":
        for x0, y0, x1, y1, side, tag in getattr(PL, "ROUTE_KEEPOUTS", []):
            (kx0, ky1), (kx1, ky0) = K(x0, y0), K(x1, y1)
            lays = {pcbnew.F_Cu} if side == "F" else {pcbnew.B_Cu} if side == "B" else set(cu)
            allow = set()
            for fp in b.GetFootprints():
                for p in fp.Pads():
                    bb = p.GetBoundingBox()
                    if (any(p.IsOnLayer(l) for l in lays) and TO(bb.GetRight()) > kx0 and TO(bb.GetLeft()) < kx1
                            and TO(bb.GetBottom()) > ky0 and TO(bb.GetTop()) < ky1):
                        allow.add((fp.GetReference(), p.GetNumber()))
            out.append((kx0, ky0, kx1, ky1, lays, True, True, allow, "box"))
    return out


def screw_heads(b):
    """[(ref, x, y, r)] KiCad mm: each mounting hole's screw head, its footprint's Cmts.User circle (list 11 item 14:
    no non-GND copper inside one, on either face)."""
    out = []
    for fp in b.GetFootprints():
        if "MountingHole" not in fp.GetFPID().GetLibItemName().wx_str():
            continue
        best = None
        for g in fp.GraphicalItems():
            if g.GetClass() == "PCB_SHAPE" and g.GetShape() == pcbnew.SHAPE_T_CIRCLE and g.GetLayer() == pcbnew.Cmts_User:
                r = TO(g.GetRadius())
                best = r if best is None else max(best, r)
        if best:
            c = fp.GetPosition()
            out.append((fp.GetReference(), TO(c.x), TO(c.y), best))
    return out


def head_violations(b):
    """Non-GND copper (tracks, vias, pads, zone fills) inside a screw head's circle on F.Cu or B.Cu."""
    out = []
    for ref, hx, hy, r in screw_heads(b):
        disc = pcbnew.SHAPE_POLY_SET()
        disc.NewOutline()
        for k in range(48):
            disc.Append(MM(hx + r * math.cos(k * math.pi / 24)), MM(hy + r * math.sin(k * math.pi / 24)))
        for t in b.GetTracks():
            n = NN.bare(t.GetNetname())
            if n == "GND":
                continue
            if t.GetClass() == "PCB_VIA":
                d = math.hypot(TO(t.GetPosition().x) - hx, TO(t.GetPosition().y) - hy) - TO(t.GetWidth(pcbnew.F_Cu)) / 2
            elif t.GetLayer() in (pcbnew.F_Cu, pcbnew.B_Cu):
                d = _seg_pt(TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y), hx, hy) - TO(t.GetWidth()) / 2
            else:
                continue
            if d < r:
                out.append((ref, "via" if t.GetClass() == "PCB_VIA" else "track", n, round(r - d, 3)))
        for fp in b.GetFootprints():
            if fp.GetReference() == ref:
                continue
            for p in fp.Pads():
                n = NN.bare(p.GetNetname())
                if n == "GND" or not (p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.B_Cu)):
                    continue
                lay = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
                ps = pcbnew.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(ps, lay, 0, MM(0.005), pcbnew.ERROR_OUTSIDE)
                ps.BooleanIntersection(disc)
                if ps.OutlineCount():
                    out.append((ref, f"pad {fp.GetReference()}.{p.GetNumber()}", n, 0))
        for z in b.Zones():
            n = NN.bare(z.GetNetname())
            if z.GetIsRuleArea() or n == "GND":
                continue
            for l in (pcbnew.F_Cu, pcbnew.B_Cu):
                if z.IsOnLayer(l) and z.HasFilledPolysForLayer(l):
                    c = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(l))
                    c.BooleanIntersection(disc)
                    if c.OutlineCount():
                        out.append((ref, f"zone {z.GetZoneName()}", n, 0))
    return out


def _seg_pt(ax, ay, bx, by, px, py):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def box_violations(b, keep=None):
    """List 11 item 21: every copper item on the board (tracks, vias, zone fills) inside a placement keep-out box or a
    rule area that forbids it, other than the net of a pad the box allows. [(kind, net, layer, x, y, box tag)]."""
    keep = keepouts(b) if keep is None else keep
    pad_net = {(p.GetParentFootprint().GetReference(), p.GetNumber()): NN.bare(p.GetNetname())
               for fp in b.GetFootprints() for p in fp.Pads()}
    out = []
    for x0, y0, x1, y1, lays, no_tr, no_via, allow, kind in keep:
        ok_nets = {pad_net.get(a) for a in allow}
        rect = pcbnew.SHAPE_POLY_SET()
        rect.NewOutline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            rect.Append(MM(x), MM(y))
        for t in b.GetTracks():
            n = NN.bare(t.GetNetname())
            if n in ok_nets:
                continue
            if t.GetClass() == "PCB_VIA":
                x, y = TO(t.GetPosition().x), TO(t.GetPosition().y)
                if no_via and _seg_rect(x, y, x, y, x0, y0, x1, y1) < TO(t.GetWidth(pcbnew.F_Cu)) / 2:
                    out.append(("via", n, "", round(x, 3), round(y, 3), kind))
            elif no_tr and t.GetLayer() in lays and _seg_rect(TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x),
                                                              TO(t.GetEnd().y), x0, y0, x1, y1) < TO(t.GetWidth()) / 2:
                out.append(("track", n, b.GetLayerName(t.GetLayer()), round(TO(t.GetStart().x), 3),
                            round(TO(t.GetStart().y), 3), kind))
        if not no_tr:
            continue
        for z in b.Zones():
            n = NN.bare(z.GetNetname())
            if z.GetIsRuleArea() or n in ok_nets:
                continue
            for l in z.GetLayerSet().Seq():
                if l not in lays or not z.HasFilledPolysForLayer(l):
                    continue
                c = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(l))
                c.BooleanIntersection(rect)
                if c.OutlineCount() and c.Area() > MM(0.01) ** 2:
                    bb = c.BBox()
                    out.append(("zone", n, b.GetLayerName(l), round(TO(bb.Centre().x), 3), round(TO(bb.Centre().y), 3),
                                kind))
    return out


def _seg_rect(ax, ay, bx, by, x0, y0, x1, y1):
    """Distance (mm) from segment a-b to the rectangle (0 when they touch or cross)."""
    def inside(x, y):
        return x0 <= x <= x1 and y0 <= y <= y1
    if inside(ax, ay) or inside(bx, by):
        return 0.0
    edges = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]

    def cross(p, q, r, s):
        d = (q[0] - p[0]) * (s[1] - r[1]) - (q[1] - p[1]) * (s[0] - r[0])
        if abs(d) < 1e-12:
            return False
        t = ((r[0] - p[0]) * (s[1] - r[1]) - (r[1] - p[1]) * (s[0] - r[0])) / d
        u = ((r[0] - p[0]) * (q[1] - p[1]) - (r[1] - p[1]) * (q[0] - p[0])) / d
        return 0 <= t <= 1 and 0 <= u <= 1
    if any(cross((ax, ay), (bx, by), e0, e1) for e0, e1 in edges):
        return 0.0
    d = min(_pseg(cx, cy, ax, ay, bx, by) for cx, cy in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)))
    for px, py in ((ax, ay), (bx, by)):
        d = min(d, math.hypot(px - min(max(px, x0), x1), py - min(max(py, y0), y1)))
    return d


def _pseg(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


VIA_PAD_MARGIN = 0.05     # mm: a new via keeps this far from its own net's pads (list 11; the escape check's gap)


def gap_to(b, it, o, net, n, cl):
    """The gap (mm) a new track or via `it` of `net` keeps from `o`, a pad, track or via of another net `n`: `cl` (the
    class clearance with its margin) raised to the voltage spacing's pad gap where an exposed pad or via is at either
    end (A6; masked copper keeps the outer gap, B4), relaxed at a part to its own pin gap (clr_at), and never under a
    pad's own clearance (the fiducials' 0.6 mm, list 11). exact_violations and power_links.local_violations both read
    it here (cs_probe 2026-11-15: the arrays step's local check kept the class clearance alone, and laid a 0.8 mm via
    0.219 mm from a pad its net keeps 0.25 mm from)."""
    via = it.GetClass() == "PCB_VIA"
    if o.GetClass() == "PAD":
        nk = neck_at(b, o, bbox=it.GetBoundingBox())
        if nk is not None:                     # copper inside a pin-neck part's courtyard: its own pin gap (PIN_NECK)
            cl = min(cl, nk + MARGIN)
    if vspace(net, n, "pad") > 0:
        tent = vias_tented(b)
        if o.GetClass() == "PAD" or (not tent and (via or o.GetClass() == "PCB_VIA")):
            cl = max(cl, vspace(net, n, "pad") + MARGIN)
        ob = o.GetBoundingBox()
        cl = clr_at(b, net, n, [(TO(ob.Centre().x), TO(ob.Centre().y))] +
                    [(TO(q.x), TO(q.y)) for q in ((it.GetStart(), it.GetEnd()) if not via else (it.GetPosition(),))], cl)
    if o.GetClass() == "PAD":
        lc = o.GetLocalClearance()
        if lc:
            cl = max(cl, TO(lc) + MARGIN)
    return cl


def exact_violations(b, items, net, clearance=None, keep=None, via_pad_margin=None):
    """New tracks/vias of `net`, checked with KiCad's own shapes (no raster; list 6 item 18, list 7 item 10.1-3):
      - copper closer than clearance(other net) to another net's pad, track or via (a via at full diameter on every
        copper layer); default clearance: the larger class clearance + MARGIN;
      - a new via's drill closer than the hole-to-hole rule to ANY other drill (vias, through-hole and NPTH pads);
      - copper closer than the hole clearance to another net's (or an NPTH) pad drill;
      - a new via within VIA_PAD_MARGIN of a pad of its own net (no via in pad; the VIPPO pad excepted; list 11;
        via_pad_margin overrides it for a named via: route_scripted.TIP_VIA_PAD_MARGIN, the nRF54 DC/DC tip vias);
      - copper closer than a pad's own local clearance (the fiducials' 0.6 mm) to that pad (list 11);
      - copper in a rule area or a placement keep-out box that forbids it (keep: keepouts(b, boxes=False) unless given;
        pass keepouts(b) for the boxes too), unless it is the net of a pad the box allows (its own stub and via);
      - host copper in cs_io's VE side or any copper in its barrier strip (ve_region_check.item_blocked; list 10 item 10).
    Returns descriptions (empty: clean)."""
    import ve_region_check as VR
    if clearance is None:
        def clearance(n):
            return pair_clearance(net, n) + MARGIN
    net = NN.bare(net)
    out = []
    vpm = VIA_PAD_MARGIN if via_pad_margin is None else via_pad_margin
    cu = list(b.GetEnabledLayers().CuStack())
    mine = {it.m_Uuid.AsString() for it in items}
    h2h, hcl = MM(rules()["hole_to_hole"]) - 1, MM(rules()["hole_clearance"]) - 1
    keep = keepouts(b, boxes=False) if keep is None else keep

    def shape(it, lay):
        if it.GetClass() == "PCB_VIA":
            # full diameter, whatever the padstack keeps on unconnected layers (SWIG's SHAPE_CIRCLE.Collide takes a SEG
            # only, so a zero-length segment of the via's width)
            return pcbnew.SHAPE_SEGMENT(it.GetPosition(), it.GetPosition(), it.GetWidth(pcbnew.F_Cu))
        return it.GetEffectiveShape(lay)

    def hole(it):
        if it.GetClass() == "PCB_VIA":
            return pcbnew.SHAPE_SEGMENT(it.GetPosition(), it.GetPosition(), it.GetDrillValue())
        return it.GetEffectiveHoleShape()
    pads = [p for fp in b.GetFootprints() for p in fp.Pads()]
    pad_net = {(p.GetParentFootprint().GetReference(), p.GetNumber()): NN.bare(p.GetNetname()) for p in pads}
    others = [(p, NN.bare(p.GetNetname())) for p in pads] + \
             [(t, NN.bare(t.GetNetname())) for t in b.GetTracks() if t.m_Uuid.AsString() not in mine]
    holes = [(p, NN.bare(p.GetNetname()), p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH) for p in pads if p.HasHole()]
    holes += [(t, NN.bare(t.GetNetname()), False) for t in b.GetTracks()
              if t.GetClass() == "PCB_VIA" and t.m_Uuid.AsString() not in mine]
    for it in items:
        via = it.GetClass() == "PCB_VIA"
        lays = cu if via else [it.GetLayer()]
        bb = it.GetBoundingBox()
        bb.Inflate(MM(1.0))
        where = f"{it.GetClass()} at ({TO(it.GetPosition().x):.2f}, {TO(it.GetPosition().y):.2f})"
        for o, n in others:
            if not bb.Intersects(o.GetBoundingBox()):
                continue
            if n == net and n:
                if via and o.GetClass() == "PAD" and not via_ok_pad(o) and \
                        any(o.IsOnLayer(l) and shape(o, l).Collide(shape(it, l), MM(vpm) - 1) for l in cu):
                    out.append(f"{where}: via in or within {vpm} mm of pad "
                               f"{o.GetParentFootprint().GetReference()}.{o.GetNumber()}")
                continue
            cl = gap_to(b, it, o, net, n, clearance(n))
            req = MM(cl) - 1
            for lay in lays:
                if o.IsOnLayer(lay) and shape(o, lay).Collide(shape(it, lay), req):
                    out.append(f"{where} within {cl:.3f} mm of {n or 'no-net'} {o.GetClass()}")
                    break
        for o, n, npth in holes:
            if not bb.Intersects(o.GetBoundingBox()):
                continue
            # two vias keep the via-to-via rule where the board has one (density.py), any other pair the general one
            both = via and o.GetClass() == "PCB_VIA"
            v2v = rules().get("via_to_via", rules()["hole_to_hole"])
            lim = MM(v2v) - 1 if both else h2h
            if via and hole(o).Collide(hole(it), lim):
                out.append(f"{where}: hole within {v2v if both else rules()['hole_to_hole']} mm of another hole")
            elif o.GetClass() == "PAD" and (npth or n != net or not n) and \
                    any(shape(it, l).Collide(hole(o), hcl) for l in lays):
                out.append(f"{where}: copper within {rules()['hole_clearance']} mm of a pad drill")
        x, y = TO(it.GetPosition().x), TO(it.GetPosition().y)
        for x0, y0, x1, y1, klays, no_tr, no_via, allow, kind in keep:
            if allow and net in {pad_net.get(a) for a in allow}:
                continue                                # the allowed pads' own stubs and vias (keepouts() 'box')
            if via and no_via and _seg_rect(x, y, x, y, x0, y0, x1, y1) < TO(it.GetWidth(pcbnew.F_Cu)) / 2:
                out.append(f"{where} in a no-via rule area")
            elif not via and no_tr and it.GetLayer() in klays and _seg_rect(
                    TO(it.GetStart().x), TO(it.GetStart().y), TO(it.GetEnd().x), TO(it.GetEnd().y), x0, y0, x1, y1) < TO(it.GetWidth()) / 2:
                out.append(f"{where} in a no-track rule area")
        if VR.item_blocked(it, net):
            out.append(f"{where}: host copper in the VE side or copper in the barrier strip")
    return out


# ------------------------------------------------------------------------------------------------ the patch router
class Grid:
    def __init__(self, cx, cy):
        self.x0, self.y0 = cx - WIN, cy - WIN
        self.n = int(2 * WIN / STEP) + 1

    def ij(self, x, y):
        return int(round((x - self.x0) / STEP)), int(round((y - self.y0) / STEP))

    def xy(self, i, j):
        return self.x0 + i * STEP, self.y0 + j * STEP


def draw_mask(g, shapes):
    """shapes: ('rect', x0, y0, x1, y1, grow) | ('seg', ax, ay, bx, by, r) | ('disc', x, y, r) | ('poly', pts) -> bool mask [j, i]."""
    img = Image.new("1", (g.n, g.n), 0)
    d = ImageDraw.Draw(img)
    s = 1.0 / STEP

    def P(x, y):
        return (x - g.x0) * s, (y - g.y0) * s
    for sh in shapes:
        k = sh[0]
        if k == "rect":
            _, x0, y0, x1, y1, gr = sh
            d.rounded_rectangle([P(x0 - gr, y0 - gr), P(x1 + gr, y1 + gr)], radius=max(0, gr * s), fill=1)
        elif k == "disc":
            _, x, y, r = sh
            cx, cy = P(x, y)
            d.ellipse([cx - r * s, cy - r * s, cx + r * s, cy + r * s], fill=1)
        elif k == "seg":
            _, ax, ay, bx, by, r = sh
            d.line([P(ax, ay), P(bx, by)], fill=1, width=max(1, int(round(2 * r * s))))
            for x, y in ((ax, ay), (bx, by)):
                cx, cy = P(x, y)
                d.ellipse([cx - r * s, cy - r * s, cx + r * s, cy + r * s], fill=1)
        elif k == "poly":
            d.polygon([P(x, y) for x, y in sh[1]], fill=1)
    return np.array(img, dtype=bool)


ESCAPE = True      # signal pin escape channels count as signal copper (escapes.py); the signal routers turn this off


def board_items(b):
    """pads [(pad or None, box, bare net, {outer layers})], tracks [(ax, ay, bx, by, half width, net, layer)],
    vias [(x, y, r, net)], holes [(x, y, drill r, net, pad or None)]: every drilled hole, through-hole and NPTH pads and
    vias alike (list 7 item 10.1: the hole-to-hole rule counts any two holes)."""
    pads, tracks, vias, holes = [], [], [], []
    if ESCAPE:
        from escapes import escape_boxes
        pads += [(None, (x0, y0, x1, y1), n, lay) for x0, y0, x1, y1, n, lay in escape_boxes(b)]
    for fp in b.GetFootprints():
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            box = (TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom()))
            lay = {l for l in (pcbnew.F_Cu, pcbnew.B_Cu) if p.IsOnLayer(l)}
            if p.HasHole():
                holes.append((TO(p.GetPosition().x), TO(p.GetPosition().y), TO(max(p.GetDrillSize().x, p.GetDrillSize().y)) / 2,
                              NN.bare(p.GetNetname()), p))
            if lay or p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                pads.append((p, box, NN.bare(p.GetNetname()), lay or {pcbnew.F_Cu, pcbnew.B_Cu}))
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            x, y = TO(t.GetPosition().x), TO(t.GetPosition().y)
            vias.append((x, y, TO(t.GetWidth(pcbnew.F_Cu)) / 2, NN.bare(t.GetNetname())))
            holes.append((x, y, TO(t.GetDrillValue()) / 2, NN.bare(t.GetNetname()), None))
        else:
            tracks.append((TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y), TO(t.GetWidth()) / 2,
                           NN.bare(t.GetNetname()), t.GetLayer()))
    return pads, tracks, vias, holes


def connected_pads(b, tracks, vias):
    """(ref, pad) of SMD pads that already have a track or via of their net touching them."""
    out = set()
    for fp in b.GetFootprints():
        for p in fp.Pads():
            net = NN.bare(p.GetNetname())
            bb = p.GetBoundingBox()
            x0, y0, x1, y1 = TO(bb.GetLeft()) - 0.01, TO(bb.GetTop()) - 0.01, TO(bb.GetRight()) + 0.01, TO(bb.GetBottom()) + 0.01
            for ax, ay, bx, by, r, n, lay in tracks:
                if n == net and p.IsOnLayer(lay) and (x0 <= ax <= x1 and y0 <= ay <= y1 or x0 <= bx <= x1 and y0 <= by <= y1):
                    out.add((fp.GetReference(), p.GetNumber())); break
    return out


def regions(b):
    """net -> list of polygons (KiCad mm) where a via of that net lands in its plane."""
    st = stack()
    planes = {l for l in (*st["gnd_planes"], st["power"], *st.get("rail_planes", {})) if l is not None}
    out = {}
    for z in b.Zones():
        if z.GetIsRuleArea() or z.GetLayer() not in planes:
            continue
        if z.GetLayer() == st["power"] and NN.bare(z.GetNetname()) == "GND":
            continue
        o = z.Outline()
        for i in range(o.OutlineCount()):
            ln = o.Outline(i)
            out.setdefault(NN.bare(z.GetNetname()), []).append([(TO(ln.CPoint(k).x), TO(ln.CPoint(k).y)) for k in range(ln.PointCount())])
    return out


FANOUT_YIELD_MM = 2.5                      # fan-out vias this close to a pad with no patch path are lifted and retried
FANOUT_YIELDED = []


def route_pad(b, fp, p, items, regs, keep, width=None, win=None, own_only=False):
    """One patch for pad p; on an exact-check failure (raster let copper too close) it is redone one raster step wider
    (with fresh board items), then given up ('exact: ...')."""
    global W_TRACK, WIN
    W0, WIN0 = W_TRACK, WIN
    if width:
        W_TRACK = width
    if win:
        WIN = win
    try:
        r = _route_pad(b, fp, p, items, regs, keep, own_only)
        if r.startswith("exact"):
            r = _route_pad(b, fp, p, board_items(b), regs, keep, own_only, extra=STEP)
        if r not in ("via", "track"):           # gate A's fan-out vias (routing reservations) give way to power copper
            import fanout_ic
            c = p.GetPosition()
            sets = fanout_ic.lift_near(b, TO(c.x), TO(c.y), FANOUT_YIELD_MM)
            if sets:
                r2 = _route_pad(b, fp, p, board_items(b), regs, keep, own_only)
                if r2 in ("via", "track"):
                    r = r2
                    fanout_ic.put_back(b, sets, lambda s: exact_violations(b, s, NN.bare(s[0].GetNetname())),
                                       f"the {fp.GetReference()}.{p.GetNumber()} power patch", FANOUT_YIELDED)
                else:
                    fanout_ic.put_back(b, sets)
        return r
    finally:
        W_TRACK, WIN = W0, WIN0


def _route_pad(b, fp, p, items, regs, keep, own_only, extra=0.0):
    pads, tracks, vias, holes = items
    net = NN.bare(p.GetNetname())
    key = (fp.GetReference(), p.GetNumber())
    layer = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
    px, py = TO(p.GetPosition().x), TO(p.GetPosition().y)
    g = Grid(px, py)
    gr = W_TRACK / 2
    rm = RASTER + extra
    hg, hc = hole_gap(), hole_clr()
    obst, vblock, target_cu = [], [], []
    for q, box, n, lay in pads:
        if q is p:
            continue
        if n != net or not n:
            if layer in lay:
                obst.append(("rect", *box, gr + clr_to(net, n) + rm))
            vblock.append(("rect", *box, VIA_D / 2 + clr_to(net, n) + rm))
        else:
            if layer in lay:
                target_cu.append(("rect", *box, 0.0))
            if not vippo_pad(q):                    # no via in a pad of its own net either (list 7 item 10.2)
                vblock.append(("rect", *box, VIA_D / 2 + 0.05))
    for ax, ay, bx, by, r, n, lay in tracks:
        if n != net:
            if lay == layer:
                obst.append(("seg", ax, ay, bx, by, r + gr + clr_to(net, n) + rm))
            vblock.append(("seg", ax, ay, bx, by, r + VIA_D / 2 + clr_to(net, n) + rm))   # a via passes every layer
        elif lay == layer:
            target_cu.append(("seg", ax, ay, bx, by, r))
    via_target = []
    for x, y, r, n in vias:
        if n != net:
            obst.append(("disc", x, y, r + gr + clr_to(net, n) + rm))
            vblock.append(("disc", x, y, r + VIA_D / 2 + clr_to(net, n) + rm))
        else:
            via_target.append(("disc", x, y, r))
    for x, y, r, hn, hp in holes:
        vblock.append(("disc", x, y, r + VIA_DRILL / 2 + hg + rm))          # hole to hole, any two holes (item 10.1)
        if hp is not None and (hn != net or not hn or hp.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH):
            obst.append(("disc", x, y, r + gr + hc + rm))
    for x0, y0, x1, y1, lays, no_tr, no_via, allow, kind in keep:
        if key in allow:
            continue
        if no_tr and layer in lays:
            obst.append(("rect", x0, y0, x1, y1, gr + 0.01))
        if no_via:
            vblock.append(("rect", x0, y0, x1, y1, VIA_D / 2 + 0.01))
    ob = p.GetBoundingBox()
    own_box = (TO(ob.GetLeft()), TO(ob.GetTop()), TO(ob.GetRight()), TO(ob.GetBottom()))
    if not vippo_pad(p):
        vblock.append(("rect", *own_box, VIA_D / 2 + 0.05))                  # no via in its own pad (item 10.2)
    edge = b.GetBoardEdgesBoundingBox()
    ex0, ey0, ex1, ey1 = TO(edge.GetLeft()) + 0.6, TO(edge.GetTop()) + 0.6, TO(edge.GetRight()) - 0.6, TO(edge.GetBottom()) - 0.6
    O = draw_mask(g, obst)
    VB = draw_mask(g, vblock)
    own = draw_mask(g, [("rect", *own_box, 0.0)])
    O &= ~own
    xs = g.x0 + np.arange(g.n) * STEP
    ys = g.y0 + np.arange(g.n) * STEP
    inb = (ys[:, None] >= ey0 + 0.3) & (ys[:, None] <= ey1 - 0.3) & (xs[None, :] >= ex0 + 0.3) & (xs[None, :] <= ex1 - 0.3)
    # the patch's copper keeps the board's 0.3 mm copper-to-edge rule (+0.08 margin): centre lines at most 0.6 - 0.38 - gr
    # outside ex0..ex1 (cs_probe gate B: the old fixed 0.4 let a 0.4 mm VIO patch run 0.17 mm from the right edge)
    em = 0.6 - 0.38 - gr
    O |= ~((ys[:, None] >= ey0 - em) & (ys[:, None] <= ey1 + em) & (xs[None, :] >= ex0 - em) & (xs[None, :] <= ex1 + em))
    if net in regs:
        reg = draw_mask(g, [("poly", pts) for pts in regs[net]])
        # shrink the region by the via radius + margin so the via disc lies inside
        reg = erode(reg, int(math.ceil((VIA_D / 2 + 0.3) / STEP)))
        goal_via = reg & ~VB & inb
    else:
        goal_via = np.zeros_like(O)
    goal = goal_via | draw_mask(g, via_target)
    if own_only:
        goal_via = np.zeros_like(O)
        goal = np.zeros_like(O)
    if not goal.any():
        goal = draw_mask(g, target_cu) & ~own          # fall back: nearest own-net copper on this layer
    if not goal.any():
        return "no target"
    si, sj = g.ij(px, py)
    if not (0 <= si < g.n and 0 <= sj < g.n):
        return "outside"
    dist = {(si, sj): 0.0}
    prev = {}
    pq = [(0.0, si, sj)]
    dirs = [(1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]
    end = None
    while pq:
        dd, i, j = heapq.heappop(pq)
        if dd > dist.get((i, j), 1e9):
            continue
        if goal[j, i] and (i, j) != (si, sj) or (goal[j, i] and goal_via[j, i]):
            end = (i, j); break
        if dd > 2 * WIN / STEP:
            break
        for di, dj, c in dirs:
            a, bb = i + di, j + dj
            if 0 <= a < g.n and 0 <= bb < g.n and not O[bb, a]:
                nd = dd + c
                if nd < dist.get((a, bb), 1e9):
                    dist[(a, bb)] = nd; prev[(a, bb)] = (i, j)
                    heapq.heappush(pq, (nd, a, bb))
    if end is None:
        return "no path"
    path = [end]
    while path[-1] in prev:
        path.append(prev[path[-1]])
    path.reverse()
    tries = [straighten(path, O), path] if STRAIGHTEN else [path]
    for n_try, cells in enumerate(tries):
        res = _lay_patch(b, p, net, layer, [g.xy(i, j) for i, j in cells], end, goal_via, via_target, keep)
        if not res.startswith("exact") or n_try == len(tries) - 1:
            return res
    return res


def _lay_patch(b, p, net, layer, pts, end, goal_via, via_target, keep):
    """Lay one patch along pts (KiCad mm) and check it exactly: 'track' / 'via', or 'exact: why' (nothing left laid)."""
    pts = simplify(pts)
    # list 11 item 13: a patch that reaches an own-net via ends on the via's centre (it stopped at the disc's edge, so
    # its end sat off-centre and left a neck; U26.26 hung on 0.097 mm)
    ex, ey = pts[-1]
    on_via = False
    for _k, vx, vy, vr in via_target:
        if math.hypot(ex - vx, ey - vy) <= vr + 2 * STEP:
            if math.hypot(ex - vx, ey - vy) > 1e-6:
                pts.append((vx, vy))
            on_via = True
            break
    ni = NN.find(b, net)
    made = []
    for a, c in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1]))); t.SetEnd(pcbnew.VECTOR2I(MM(c[0]), MM(c[1])))
        t.SetWidth(MM(W_TRACK)); t.SetLayer(layer); t.SetNet(ni); b.Add(t)
        made.append(t)
    ei, ej = end
    res = "track"
    if goal_via[ej, ei] and not on_via:
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(pts[-1][0]), MM(pts[-1][1])))
        v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL)); v.SetNet(ni); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        b.Add(v)
        made.append(v)
        res = "via"
    bad = exact_violations(b, made, net, clearance=lambda n: clr_to(net, n),
                           keep=[k for k in keep if k[8] == "rule"])
    if bad:                                    # list 7 item 10.3: the raster let copper too close - remove it
        for it in made:
            b.Delete(it)
        return "exact: " + bad[0]
    return res


def erode(m, k):
    """Binary erosion by k cells (4-neighbourhood, repeated): numpy only (KiCad's python has no scipy)."""
    m = m.copy()
    for _ in range(k):
        e = m.copy()
        e[1:, :] &= m[:-1, :]; e[:-1, :] &= m[1:, :]; e[:, 1:] &= m[:, :-1]; e[:, :-1] &= m[:, 1:]
        e[0, :] = e[-1, :] = False; e[:, 0] = e[:, -1] = False
        m = e
    return m


def simplify(pts):
    if len(pts) < 3:
        return pts
    out = [pts[0]]
    for k in range(1, len(pts) - 1):
        ax, ay = out[-1]; bx, by = pts[k]; cx, cy = pts[k + 1]
        if abs((bx - ax) * (cy - by) - (by - ay) * (cx - bx)) > 1e-9:
            out.append(pts[k])
    out.append(pts[-1])
    return out


STRAIGHTEN = True     # list 13: the power routers' grid paths pulled into H / V / 45 degree runs (route_scripted: off)


def straighten(path, O, give_up=25):
    """list 13 (L6 tidy): the A*'s grid path (8 directions, the diagonal at its true length, so a slanted run comes out
    as a staircase of one-cell steps: 164 segments of 0.1-0.14 mm on one 5V_SW join) pulled into horizontal, vertical
    and 45 degree runs. From each kept cell, the farthest later cell of the path that one 45 degree run plus one straight
    run (either order) reaches over free cells of O ([j, i], True = no centre line there; the same mask the A* used) is
    kept next, with the corner between. Cells [(i, j)] in, corner cells out; the caller's exact check still decides."""
    if len(path) < 3:
        return list(path)

    def free(a, c):
        (i0, j0), (i1, j1) = a, c
        di, dj = (i1 > i0) - (i1 < i0), (j1 > j0) - (j1 < j0)
        return all(not O[j0 + dj * k, i0 + di * k] for k in range(max(abs(i1 - i0), abs(j1 - j0)) + 1))

    def corner(a, c):
        (i0, j0), (i1, j1) = a, c
        dx, dy = i1 - i0, j1 - j0
        m = min(abs(dx), abs(dy))
        sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
        for mid in ((i0 + sx * m, j0 + sy * m), (i1 - sx * m, j1 - sy * m)):   # 45 degrees first, or straight first
            if free(a, mid) and free(mid, c):
                return mid
        return None
    out, k = [path[0]], 0
    while k < len(path) - 1:
        best, miss = (k + 1, path[k + 1]), 0
        for j in range(k + 2, len(path)):
            mid = corner(path[k], path[j])
            if mid is None:
                miss += 1
                if miss > give_up:
                    break
                continue
            best, miss = (j, mid), 0
        j, mid = best
        if mid != path[k] and mid != path[j]:
            out.append(mid)
        out.append(path[j])
        k = j
    return out


def ep_tie(b, fp, p, keep):
    """An IC pin on the same net as the IC's exposed pad (a QFN's GND pins next to its GND thermal pad): a straight track
    from the pin's centre along its long axis into the exposed pad, no via (the usual pin-to-thermal-pad tie; with no via
    in pads and 0.5 mm hole to hole these pins rarely find a via spot). Widest of 0.8 x the pin width (at most 0.25),
    0.15, 0.12, 0.1 mm that passes the exact check. True when made."""
    net = NN.bare(p.GetNetname())
    layer = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu

    def area(q):
        return q.GetSize().x * q.GetSize().y
    pads = [q for q in fp.Pads() if q.IsOnLayer(layer) and q.GetNumber()]
    if len(pads) < 5:
        return False
    ep = max(pads, key=area)
    if ep is p or NN.bare(ep.GetNetname()) != net or area(ep) < 4 * area(p):
        return False
    bb, eb = p.GetBoundingBox(), ep.GetBoundingBox()
    px, py = TO(p.GetPosition().x), TO(p.GetPosition().y)
    x0, y0, x1, y1 = TO(eb.GetLeft()), TO(eb.GetTop()), TO(eb.GetRight()), TO(eb.GetBottom())
    w_pin = min(TO(bb.GetWidth()), TO(bb.GetHeight()))
    if TO(bb.GetWidth()) > TO(bb.GetHeight()):          # long axis horizontal: into the pad along x
        if not y0 + 0.1 <= py <= y1 - 0.1:
            return False
        end = (x1 - 0.1 if px > x1 else x0 + 0.1, py)
    else:
        if not x0 + 0.1 <= px <= x1 - 0.1:
            return False
        end = (px, y1 - 0.1 if py > y1 else y0 + 0.1)
    ni = NN.find(b, net)
    for w in (min(0.8 * w_pin, 0.25), 0.15, 0.12, 0.1):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(MM(px), MM(py))); t.SetEnd(pcbnew.VECTOR2I(MM(end[0]), MM(end[1])))
        t.SetWidth(MM(w)); t.SetLayer(layer); t.SetNet(ni); b.Add(t)
        if not exact_violations(b, [t], net, clearance=lambda n: clr_to(net, n), keep=[k for k in keep if k[8] == "rule"]):
            return True
        b.Delete(t)
    return False


def main():
    b = load_board(PCB)
    NN.require(b, POWER, "power net")
    regs = regions(b)
    keep = keepouts(b)            # rule areas + escape lanes (list 7 item 10.6; was the antenna boxes only)
    res = {}
    fails = []
    narrow = []                   # list 14: wider-search patches laid under their class width
    # pour-first GND (board.GND_POUR_FIRST): a 'pour' GND pad is joined by the L1 / L6 GND pour, not a patch (cs_obd:
    # 145 GND tracks went to pour pads, 15 of them from the radio module's pins to its centre pad); gnd_reach proves it
    pour_only = set()
    if BC.get("GND_POUR_FIRST", False):
        import gnd_roles as GR
        pour_only = {k for k, r in GR.classify(b).items() if r in ("pour", "in_pad")}   # a big pad: its via, else the pour
    for fp in b.GetFootprints():
        for p in fp.Pads():
            net = NN.bare(p.GetNetname())
            if net not in POWER or p.GetAttribute() not in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN):
                continue
            if pour_only and net == "GND" and GR.key_of(p) in pour_only:
                res["pour"] = res.get("pour", 0) + 1
                continue
            if not (p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.B_Cu)):
                continue
            items = board_items(b)
            if (fp.GetReference(), p.GetNumber()) in connected_pads_one(b, fp, p, items[1]):
                continue
            # a pad its net's own pour (a gate B power-link zone) already joins needs no patch: at the route stage
            # cs_probe's Q3 source pins, joined by the PT_VEF link zone, each got a 0.25 mm patch to a via 8 mm off,
            # 23.8 mm of thin copper in parallel with the zone, and the power gate failed it on heating (+25 degC).
            # Rails only: a GND pad on an outer GND pour still gets its own way into the L2 plane
            if net != "GND" and pour_joined(b, p):
                res["pour"] = res.get("pour", 0) + 1
                continue
            if ep_tie(b, fp, p, keep):
                res["ep tie"] = res.get("ep tie", 0) + 1
                continue
            r = route_pad(b, fp, p, items, regs, keep)
            cw = class_width(net)
            laid = None
            # fine pitch / far island: a wider search, first at the net's class width (list 14: D13's LED_A anode link
            # went in at 0.15 mm, 8.8 mm long, here), then narrow, then to its own nearby copper only
            for w, own in ((max(W_TRACK, cw), False), (0.15, False), (0.15, True)):
                if r in ("via", "track"):
                    break
                r = route_pad(b, fp, p, board_items(b), regs, keep, width=w, win=10.0, own_only=own)
                laid = w
            if r in ("via", "track") and laid is not None and laid < cw:
                narrow.append(f"{fp.GetReference()}.{p.GetNumber()}({net}) at {laid} mm, class {net_class(net)} {cw} mm")
            tag = r.split(":")[0]
            res[tag] = res.get(tag, 0) + 1
            if r not in ("via", "track"):
                fails.append(f"{fp.GetReference()}.{p.GetNumber()}({net}):{r[:60]}")
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    save_board(PCB, b)
    print("power patch:", res, "failed:", fails[:40])
    if FANOUT_YIELDED:
        print(f"power patch: {len(FANOUT_YIELDED)} fan-out via(s) gave way: " + "; ".join(FANOUT_YIELDED[:30]))
    print(f"power patch: {len(narrow)} wider-search patch(es) under their class width" + (f": {narrow}" if narrow else ""))


def pour_joined(b, p):
    """True when a filled zone of the pad's own net overlaps the pad on one of the pad's outer layers (a solid
    connection or a thermal spoke reaching it)."""
    net = p.GetNetCode()
    if net <= 0:
        return False
    for z in b.Zones():
        if z.GetIsRuleArea() or z.GetNetCode() != net:
            continue
        for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
            if not (z.IsOnLayer(lay) and p.IsOnLayer(lay)) or not z.HasFilledPolysForLayer(lay):
                continue
            fill = z.GetFilledPolysList(lay)
            if fill.IsEmpty():
                continue
            pad = p.GetEffectivePolygon(lay, pcbnew.ERROR_INSIDE)
            inter = pcbnew.SHAPE_POLY_SET(pad)
            inter.BooleanIntersection(fill)
            if inter.OutlineCount() and inter.Area() > 1e3:      # nm^2: any real overlap, not a touching edge
                return True
    return False


def connected_pads_one(b, fp, p, tracks):
    bb = p.GetBoundingBox()
    x0, y0, x1, y1 = TO(bb.GetLeft()) - 0.01, TO(bb.GetTop()) - 0.01, TO(bb.GetRight()) + 0.01, TO(bb.GetBottom()) + 0.01
    for ax, ay, bx, by, r, n, lay in tracks:
        if n == NN.bare(p.GetNetname()) and p.IsOnLayer(lay) and (x0 <= ax <= x1 and y0 <= ay <= y1 or x0 <= bx <= x1 and y0 <= by <= y1):
            return {(fp.GetReference(), p.GetNumber())}
    return set()


if __name__ == "__main__":
    main()
