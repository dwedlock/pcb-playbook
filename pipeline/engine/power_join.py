"""Gate B: join what is still open on the power/ground nets after power_patch.py (separate islands of one rail, pads
whose plane was out of reach). Reads the DRC's unconnected-item pairs, and routes each pair with a two-layer grid A*
(L1 and L6 only - the stack's overflow power layers; through vias between them where the via fits). An end on an inner
layer (an L5 island) is reached by a via dropped inside that net's fill there. Clearances are the net classes' (+ margin,
power_patch.pair_clearance), vias keep the board's hole-to-hole rule from every drill and stay out of pads (the VIPPO
pad excepted), rule areas and the escape lanes (power_patch.keepouts); every join is checked exactly afterwards.
Run with KiCad's python; it runs its own DRC between rounds."""
import heapq
import math
import json
import os
import re
import sys
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

import numpy as np
import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board
import netnames as NN  # '/NAME' vs 'NAME' (list 4 item 6)
import bodies as BD                         # noqa: E402  board.NO_UNDER_BODY: IC cores (CORES)
import placement as PL
import power_patch as PP
from power_patch import draw_mask, board_items, simplify, erode, POWER, K

TO, MM = pcbnew.ToMM, pcbnew.FromMM
PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PCB = PP.PCB
import toolpaths                              # noqa: E402  (list 9 item 22: tool paths from the environment)
CLI = toolpaths.kicad_cli()
STEP = 0.1
W = 0.3
CLR = 0.15 + 0.1
VIA_D, VIA_DRILL = PP.VIA_D, PP.VIA_DRILL     # a caller may set its own (route_scripted: FinePitch 0.45/0.2)
VIA_COST = 30          # in grid steps (3 mm): prefer staying on one layer
LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)
NEAR = {}               # bare net -> minimum clearance to that net's copper (route_scripted: RF50 0.2 mm)
GRID_MARGIN = 1.0       # grid steps added to every rasterised clearance (list 6 item 18): a 0.05 mm raster could put
                        # copper ~0.07 mm inside a clearance (0.2 mm from RF50 became ~0.13), a 0.1 mm raster ~0.11 mm.
                        # Every join is then checked exactly (exact_violations) and redone one step wider, or dropped.
EXTRA_VB = []          # [(net, shape)] via obstacles set by a caller (route_finish: other nets' power zones)
EXTRA = []             # [(layer, net, shape)] obstacles set by a caller (route_scripted.py: the gate B pours)
# board.NO_UNDER_BODY (bodies.py): the IC cores (bodies.cores) a join keeps out of, its own exempt nets excepted: A*
# obstacles (_masks) and bodies.hits in the exact check. Gate B's power_join rounds and group_join set it; the route
# stage's callers (route_finish, pin_escape) put the cores in EXTRA / EXTRA_VB themselves. None: no core is an obstacle.
CORES = None
MAX_NODES = int(os.environ.get("ASTAR_MAX_NODES", "400000"))   # A* expansions before it gives up (list 14: settable)
# the A*'s heuristic weight: 1 finds the cheapest path; above 1 (weighted A*) it heads for the goal first and expands
# far fewer cells, for a path at most that factor dearer (route_finish's retry of a long join that hit MAX_NODES)
HW = float(os.environ.get("ASTAR_HW", "1.0"))
FAIL = [""]            # why the last join failed: 'search limit', 'blocked', 'exact check', ... ('' when it joined)
# (k, half width mm, end radius mm), or None: a long join first finds its way on a k times coarser copy of its masks (a
# coarse cell is free where any of its k x k fine cells is), then searches the fine grid only within the half width of
# that coarse path and within the end radius of each start and goal spot (route_finish's retry of a long pair: on the
# fine grid alone a 30-50 mm join ran past MAX_NODES, on the coarse one it could not leave a 0.4-0.65 mm pin row)
CORRIDOR = None
PAD = 4.0              # mm: the A* window round the pair's two ends (route_finish: wider on a small board)
DIRF = {}              # layer id -> {move kind: step cost factor}; JOIN_DIR=1 fills it from placement.ROUTE_LAYER_COSTS
# list 17 (route_finish sets it): the A* also starts on the through vias already joined to the end it leaves from, and
# may end on those joined to the end it goes to, on every join layer. A via's own hole sits in the via block (hole to
# hole), so the A* could never change layer at one and had to find room for a new via of its own beside each end:
# cs_probe's route preview of 2026-11-05 left the bench supply's four gate drives open between the fan-out vias that
# gate B had sunk at U19's pins and at the FETs' gates, with the inner layers between them almost empty.
VIA_ENDS = False
                       # (cs_obd gate B: an L3-only join would lay a 40 mm wrong-way rail across the vertical layer)


def dir_factors():
    """Per-layer A* step factors from ROUTE_LAYER_COSTS {layer: (direction, cost, wrong-way cost)}: a step along the
    layer's direction costs `cost`, across it the wrong-way cost, a diagonal the mean (every factor >= 1, so the
    straight-line heuristic stays a lower bound)."""
    out = {}
    for name, (d, cost, wrong) in getattr(PL, "ROUTE_LAYER_COSTS", {}).items():
        lid = PP.stack()["canon"].get(name)
        if lid is None:
            continue
        along, across = (max(1.0, cost), max(1.0, wrong))
        h, v = (along, across) if d == "horizontal" else (across, along) if d == "vertical" else (along, along)
        out[lid] = {"h": h, "v": v, "d": (h + v) / 2}
    return out
STRAIGHTEN = True      # list 13: grid paths pulled into H / V / 45 degree runs (power_patch.straighten); route_scripted: off
LNAME = {}             # board layer name -> layer id (desc_layers); filled from the board by join()
# JOIN_CLASS_W=1 (cs_cam): each join takes its net's class track width (placement.NETCLASSES), in every round, so it
# matches the router's copper it joins (copper_style's width rule); unset, joins are W, then 0.2 mm from round 3
CLASS_W = os.environ.get("JOIN_CLASS_W") == "1"


# JOIN_FINE_PITCH=<mm> (cs_cam: the SG2002's 0.35 mm QFN): an end on a pad of an IC whose pins sit this close or closer
# starts with a straight lead-in at the pad's own width, out along the pin's axis past the signal pins' escape strips
# (escapes.py), and the join runs at that width; a pin between two signal pins was walled in by their grown strips
FINE_PITCH = float(os.environ.get("JOIN_FINE_PITCH", "0"))


def pin_geom(fp, p, net):
    """A fine-pitch IC pin: (pitch, pad box (x0, y0, x1, y1), outward unit vector along its long axis, lead width) -
    the lead as wide as the pad and narrow enough for its neighbours' class clearances (a USB pin asks 0.15 + margin,
    more than the pins' own gap); None for a pin with no outward axis or no room for a 0.1 mm lead."""
    c = p.GetPosition()
    # (SWIG hands out a new wrapper per call, so the pad itself is told apart by its distance, not by identity)
    pitch = min((d for d in (math.hypot(TO(q.GetPosition().x - c.x), TO(q.GetPosition().y - c.y)) for q in fp.Pads())
                 if d > 1e-3), default=9.0)
    bb = p.GetBoundingBox()
    x0, y0, x1, y1 = TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())
    dx, dy = (x0 + x1) / 2 - TO(fp.GetPosition().x), (y0 + y1) / 2 - TO(fp.GetPosition().y)
    w = round(min(x1 - x0, y1 - y0), 3) - 0.02
    for q in fp.Pads():
        d = math.hypot(TO(q.GetPosition().x - c.x), TO(q.GetPosition().y - c.y))
        if d < 1e-3 or d > 1.5 * pitch or NN.bare(q.GetNetname()) == net:
            continue
        qb = q.GetBoundingBox()
        half = min(TO(qb.GetWidth()), TO(qb.GetHeight())) / 2
        cq = PP.pair_clearance(net, q.GetNetname())
        nk = PP.neck_at(fp.GetBoard(), q) if PP.vspace(net, NN.bare(q.GetNetname()), "pad") <= 0 else None
        cq = min(cq, nk) if nk is not None else cq     # a pin-neck part: its own pin gap
        w = min(w, round(2 * (d - half - cq - PP.MARGIN) - 0.01, 3))
    if w < 0.1:
        return None
    if (x1 - x0) >= (y1 - y0):
        u = (1.0 if dx > 0 else -1.0, 0.0) if abs(dx) >= 0.05 else None
    else:
        u = (0.0, 1.0 if dy > 0 else -1.0) if abs(dy) >= 0.05 else None
    return None if u is None else (pitch, (x0, y0, x1, y1), u, w)


def fine_lead(b, end, net):
    """(start point, lead-in point, lead width) for an end on a fine-pitch IC pad, else None. The start point is where the
    A* begins: past the escape strips by the grown clearance of the join and a grid step."""
    import escapes
    m = re.match(r"Pad (\S+) \[[^\]]*\] of (\S+)", end[2])
    if not FINE_PITCH or not m:
        return None
    fp = next((f for f in b.GetFootprints() if f.GetReference() == m.group(2)), None)
    if fp is None or len(fp.Pads()) < 5:
        return None
    p = next((q for q in fp.Pads() if q.GetNumber() == m.group(1)), None)
    if p is None or not p.IsOnLayer(pcbnew.F_Cu) and not p.IsOnLayer(pcbnew.B_Cu):
        return None
    g = pin_geom(fp, p, net)
    if g is None or g[0] > FINE_PITCH:
        return None
    _pitch, (x0, y0, x1, y1), u, w = g
    px, py = (x0 + x1) / 2, (y0 + y1) / 2
    out = escapes.ESC_LEN + w / 2 + PP.pair_clearance(net, "") + PP.MARGIN + GRID_MARGIN * STEP + 2 * STEP
    if u[1] == 0:
        return ((x1 + out) if u[0] > 0 else (x0 - out), py, end[2]), (px, py), w + 0.02
    return (px, (y1 + out) if u[1] > 0 else (y0 - out), end[2]), (px, py), w + 0.02


def class_w(net):
    """The net's class track width (mm), or None"""
    for c in PL.NETCLASSES.values():
        if net in c.get("nets", ()):
            return c.get("rules", {}).get("track_width")
    return None


class Grid:
    def __init__(self, x0, y0, x1, y1):
        self.x0, self.y0 = x0, y0
        self.n = int(round((x1 - x0) / STEP)) + 1
        self.m = int(round((y1 - y0) / STEP)) + 1

    def ij(self, x, y):
        return int(round((x - self.x0) / STEP)), int(round((y - self.y0) / STEP))

    def xy(self, i, j):
        return self.x0 + i * STEP, self.y0 + j * STEP


def mask(g, shapes):
    """draw_mask from power_patch works on square windows; draw on a padded square and crop."""
    class Sq:
        pass
    s = Sq()
    s.x0, s.y0, s.n = g.x0, g.y0, max(g.n, g.m)
    old = PP.STEP
    PP.STEP = STEP
    try:
        m = draw_mask(s, shapes)
    finally:
        PP.STEP = old
    return m[:g.m, :g.n]


def drc_pairs():
    """Open power/ground pairs: a DRC of a copy with only the power nets on their nets (power_patch.drc_nets: the full
    board's list stops at 499 items, most of them signals at gate B)."""
    tmp = os.path.join(PRJ, "gateB", "_join_drc.json")
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    j = PP.drc_nets(PCB, POWER, tmp)
    os.remove(tmp)
    out = []
    for u in j.get("unconnected_items", []):
        its = u["items"]
        m = re.search(r"\[([^\]]*)\]", its[0]["description"])
        net = NN.bare(m.group(1) if m else "")
        if os.environ.get("JOIN_NO_ZONES") and any(i["description"].startswith("Zone") for i in its):
            continue          # cs_io (list 9 F): pour pieces are gnd_pour's (join_orphans); the DRC gives a zone no real end
        if net == "GND" and BC.get("GND_POUR_FIRST", False):
            continue          # pour-first GND: the L1 / L6 pour (gnd_pour, after the joins) and gnd_reach's vias carry GND
        if net in POWER and len(its) == 2:
            out.append((net, [(i["pos"]["x"], i["pos"]["y"], i["description"]) for i in its]))
    return out


def layer_names(b):
    """{layer name: id} for the board's copper layers: user names (L1_Top_Signal_Parts) and canonical (F.Cu)."""
    out = {}
    for l in b.GetEnabledLayers().CuStack():
        out[b.GetLayerName(l)] = l
        out[b.GetStandardLayerName(l)] = l
    return out


def desc_layers(desc):
    """Copper layers of a DRC item description: 'all' for vias and through-hole pads, else {the layer named after its
    last ' on '} (list 7 item 10.7: 'Zone ... on L5_Power_Islands' used to map to F.Cu)."""
    if desc.startswith("Via") or "PTH" in desc or "TH pad" in desc:
        return "all"
    if " on " in desc:
        name = desc.rsplit(" on ", 1)[1].split(",")[0].strip()
        if name in LNAME:
            return {LNAME[name]}
    return {pcbnew.B_Cu} if ("_Bottom" in desc or "B.Cu" in desc) else {pcbnew.F_Cu}


def layers_of(desc):
    """The join layers an end can be reached on (empty: only through a via, an inner-layer end)."""
    ls = desc_layers(desc)
    return set(LAYERS) if ls == "all" else ls & set(LAYERS)


def end_vias(b, net, end):
    """[(x, y)]: the through vias of `net` joined (KiCad's connectivity) to the item at a DRC end (x, y, description):
    the net's track, via or pad under the point on the description's layer (VIA_ENDS)."""
    x, y, d = end
    p = pcbnew.VECTOR2I(MM(x), MM(y))
    lays = desc_layers(d)
    kind = d.split(" ", 1)[0]
    if kind == "Pad":
        cands = [q for fp in b.GetFootprints() for q in fp.Pads() if NN.bare(q.GetNetname()) == net]
    else:
        cands = [t for t in b.GetTracks() if NN.bare(t.GetNetname()) == net]
    item = None
    for acc in (0.01, 0.05, 0.2):
        hits = [it for it in cands if it.HitTest(p, MM(acc)) and (lays == "all" or any(it.IsOnLayer(l) for l in lays))]
        if hits:
            item = hits[0]
            break
    if item is None:
        return []
    b.BuildConnectivity()
    out = []
    for it in list(b.GetConnectivity().GetConnectedItems(item)) + [item]:
        if it.GetClass() != "PCB_VIA":
            continue
        v = it.Cast()
        if v.GetViaType() == pcbnew.VIATYPE_THROUGH:
            out.append((TO(v.GetPosition().x), TO(v.GetPosition().y)))
    return sorted(set(out))


def clearance(n, own=""):
    """The clearance a join of net `own` keeps from net n's copper (exact, before the grid margin): the join's own
    floor, a caller's NEAR, and the class clearances + margin (list 7 item 10.3)."""
    return max(CLR, NEAR.get(n, 0), PP.pair_clearance(own, n) + PP.MARGIN if own else 0)


def inner_goal(b, g, net, lays, VB, outside):
    """Cells where a via of `net` lands inside its own filled zone on one of the inner layers `lays` (eroded by the via
    radius + 0.1 mm) and may be placed (not VB)."""
    polys = []
    for z in b.Zones():
        if z.GetIsRuleArea() or NN.bare(z.GetNetname()) != net:
            continue
        for l in lays:
            if z.GetLayer() != l:
                continue
            f = z.GetFilledPolysList(l)
            for k in range(f.OutlineCount()):
                o = f.Outline(k)
                polys.append(("poly", [(TO(o.CPoint(i).x), TO(o.CPoint(i).y)) for i in range(o.PointCount())]))
    if not polys:
        return np.zeros_like(VB)
    m = erode(mask(g, polys), int(math.ceil((VIA_D / 2 + 0.1) / STEP)))
    return m & ~VB & ~outside


_ALLOWED = {}


def _allowed_nets(b, allow):
    """The nets of a box's allowed pads ((ref, pad) pairs)."""
    k = frozenset(allow)
    if k not in _ALLOWED:
        out = set()
        for ref, num in allow:
            fp = b.FindFootprintByReference(ref)
            for p in (fp.Pads() if fp else []):
                if p.GetNumber() == num:
                    out.add(NN.bare(p.GetNetname()))
        _ALLOWED[k] = out
    return _ALLOWED[k]


def _masks(b, net, ax, ay, cx, cy, keep, _try=0, pad=None):
    """The A*'s grid round the two end points (PAD round their box, or `pad`) and its masks for `net`: per join layer
    (LAYERS) the cells a track centre may not enter (O), the cells a through via may not sit in (VB) and the cells off
    the board (outside). Other nets' pads, tracks, vias and holes grown by their clearance (the voltage spacing's pad
    gap at an exposed pad or via) and half the track (W) or via (VIA_D), the keep-outs, EXTRA / EXTRA_VB, the VE strips
    and the slots; the net's own copper is cleared, per layer. join() and escape() search them."""
    global G
    pad = PAD if pad is None else pad
    g = G = Grid(min(ax, cx) - pad, min(ay, cy) - pad, max(ax, cx) + pad, max(ay, cy) + pad)   # emit() draws on G
    pads, tracks, vias, holes = board_items(b)
    gm = GRID_MARGIN * STEP * (1 + _try)          # raster margin (one grid step; a second on the retry)
    hg, hc = PP.hole_gap(), PP.hole_clr()
    obst = {l: [] for l in LAYERS}
    vblock = []
    def cl_at(n, pts, exposed=False):
        # voltage spacing: an exposed pad or via at either end takes the pad gap (A6), masked copper the outer one
        # (B4); relaxed to a part's own pin gap at that part (power_patch.clr_at)
        c = clearance(n, net)
        if not n or PP.vspace(net, n, "pad") <= 0:
            return c
        if exposed:
            c = max(c, PP.vspace(net, n, "pad") + PP.MARGIN)
        return PP.clr_at(b, net, n, pts, c)
    for q, box, n, lay in pads:
        if n != net or not n:
            c = cl_at(n, [((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)], exposed=True)
            nk = PP.neck_at(b, q) if q is not None and PP.vspace(net, n, "pad") <= 0 else None
            if nk is not None:                    # a pin-neck part: its own pin gap at its pads (exact check after)
                c = min(c, max(NEAR.get(n, 0), nk + PP.MARGIN))
            for l in LAYERS:
                if l in lay or (q is not None and q.HasHole()):      # a through-hole pad is on the inner layers too
                    obst[l].append(("rect", *box, W / 2 + c + gm))
            vblock.append(("rect", *box, VIA_D / 2 + c + gm))
        elif not PP.vippo_pad(q):                 # no via in a pad of its own net either (list 7 item 10.2)
            vblock.append(("rect", *box, VIA_D / 2 + 0.05 + gm))
    for x0, y0, x1, y1, r, n, lay in tracks:
        if n != net:
            c = cl_at(n, [(x0, y0), (x1, y1)])
            if lay in obst:
                obst[lay].append(("seg", x0, y0, x1, y1, r + W / 2 + c + gm))
            cv = cl_at(n, [(x0, y0), (x1, y1)], exposed=not PP.vias_tented(b))   # a new via: exposed unless tented
            vblock.append(("seg", x0, y0, x1, y1, r + VIA_D / 2 + cv + gm))   # a via passes every layer
    for x, y, r, n in vias:
        if n != net:
            c = cl_at(n, [(x, y)], exposed=not PP.vias_tented(b))
            for l in LAYERS:
                obst[l].append(("disc", x, y, r + W / 2 + c + gm))
            vblock.append(("disc", x, y, r + VIA_D / 2 + c + gm))
    for x, y, r, hn, hp in holes:
        vblock.append(("disc", x, y, r + VIA_DRILL / 2 + hg + gm))     # hole to hole, any two drills (item 10.1)
        if hp is not None and (hn != net or not hn or hp.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH):
            for l in LAYERS:
                obst[l].append(("disc", x, y, r + W / 2 + hc + gm))
    own_net = NN.bare(net)
    for x0, y0, x1, y1, lays, no_tr, no_via, allow, kind in keep:
        # list 11 item 21: a join may enter a placement box only when the box allows a pad of its own net (its stub and
        # via); an end inside a box that allows nothing of this net no longer opens the box (3V3_GNSS had run 9.6 mm
        # on L6 through the GNSS keep-out that way)
        if kind == "box" and allow and own_net in _allowed_nets(b, allow):
            continue
        if no_tr:
            for l in LAYERS:
                if l in lays:
                    obst[l].append(("rect", x0, y0, x1, y1, W / 2 + 0.01))
        if no_via:
            vblock.append(("rect", x0, y0, x1, y1, VIA_D / 2 + 0.01))
    for l, n, sh in EXTRA:              # extra copper of other nets (e.g. filled pours, already grown by the clearance)
        if n != net and l in obst:
            obst[l].append(sh)
    for n, sh in EXTRA_VB:                   # list 15: a caller's via keep-outs (route_finish: other nets' power zones)
        if n != net:
            vblock.append(sh)
    if CORES:                                # no join under an IC's body (bodies.py): a via beside it, the far side
        for l, _n, sh in BD.extra(CORES, net, LAYERS, W / 2 + gm + 0.01):
            obst[l].append(sh)
        vblock += [sh for _n, sh in BD.extra_vb(CORES, net, VIA_D / 2 + gm + 0.01)]
    for l, sh_t, sh_v in ve_obstacles(net):  # list 14: cs_io's VE side (host nets) and barrier strip (every net)
        if l in obst:
            obst[l].append(sh_t)
        vblock.append(sh_v)                  # a through via may not sit in either on any layer
    edge = b.GetBoardEdgesBoundingBox()
    ex0, ey0, ex1, ey1 = TO(edge.GetLeft()) + 0.8, TO(edge.GetTop()) + 0.8, TO(edge.GetRight()) - 0.8, TO(edge.GetBottom()) - 0.8
    xs = g.x0 + np.arange(g.n) * STEP
    ys = g.y0 + np.arange(g.m) * STEP
    outside = ~((ys[:, None] >= ey0) & (ys[:, None] <= ey1) & (xs[None, :] >= ex0) & (xs[None, :] <= ex1))
    for sh in slot_shapes(b, EDGE + W / 2 + gm):            # internal cutouts (NAV54L's U-slot): every layer
        for l in LAYERS:
            obst[l].append(sh)
    vblock += slot_shapes(b, EDGE + VIA_D / 2 + gm)
    O = {l: mask(g, obst[l]) | outside for l in LAYERS}
    VB = mask(g, vblock) | outside
    # own-net copper is never an obstacle (the end points sit in it): clear exactly its cells, per layer
    for l in LAYERS:
        own = [("rect", *box, 0.0) for q, box, n, lay in pads if n == net and l in lay]
        own += [("seg", x0, y0, x1, y1, r) for x0, y0, x1, y1, r, n, lay in tracks if n == net and lay == l]
        own += [("disc", x, y, r) for x, y, r, n in vias if n == net]
        if own:   # shrink by half the track width: the centre line stays inside, the track edge never pokes out
            O[l] &= ~erode(mask(g, own), int(math.ceil(W / 2 / STEP)))
    return g, O, VB, outside


def _coarse(m_, k):
    """A [j, i] obstacle mask -> its k times coarser copy: a coarse cell is an obstacle only where all of its fine
    cells are (cells past the edge count as obstacles)."""
    mj, mi = m_.shape
    J, I = -(-mj // k), -(-mi // k)
    pad = np.ones((J * k, I * k), dtype=bool)
    pad[:mj, :mi] = m_
    return pad.reshape(J, k, I, k).all(axis=(1, 3))


def _corridor(g, O, VB, start, goal_cells, gpts, inner):
    """The fine cells a CORRIDOR join may use ([j, i] bool), or None when the coarse search finds no way."""
    k, half, end_r = CORRIDOR
    Oc = {l: _coarse(O[l], k) for l in O}
    VBc = _coarse(VB, k)
    J, I = VBc.shape
    cs = {(i // k, j // k, l) for i, j, l in start}
    cg = {(i // k, j // k, l) for i, j, l in goal_cells}
    cgp = [(gi // k, gj // k) for gi, gj in gpts]

    def h(i, j):
        return 0.0 if inner else HW * min(math.hypot(i - gi, j - gj) for gi, gj in cgp)
    dist, prev, pq = {}, {}, []
    for s_ in cs:
        dist[s_] = 0.0
        heapq.heappush(pq, (h(s_[0], s_[1]), 0.0, s_))
    dirs = [(1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]
    end, seen = None, 0
    while pq:
        f, d, (i, j, l) = heapq.heappop(pq)
        if d > dist.get((i, j, l), 1e18):
            continue
        seen += 1
        if seen > MAX_NODES:
            break
        if (i, j, l) in cg:
            end = (i, j, l)
            break
        fl = DIRF.get(l)
        for di, dj, c in dirs:
            a2, b2 = i + di, j + dj
            if 0 <= a2 < I and 0 <= b2 < J and not Oc[l][b2, a2]:
                nd = d + (c * fl["d" if di and dj else "h" if di else "v"] if fl else c)
                if nd < dist.get((a2, b2, l), 1e18):
                    dist[(a2, b2, l)] = nd
                    prev[(a2, b2, l)] = (i, j, l)
                    heapq.heappush(pq, (nd + h(a2, b2), nd, (a2, b2, l)))
        if not VBc[j, i] and len(set(LAYERS)) > 1:
            for ol in LAYERS:
                if ol == l or Oc[ol][j, i]:
                    continue
                nd = d + VIA_COST / k
                if nd < dist.get((i, j, ol), 1e18):
                    dist[(i, j, ol)] = nd
                    prev[(i, j, ol)] = (i, j, l)
                    heapq.heappush(pq, (nd + h(i, j), nd, (i, j, ol)))
    if end is None:
        return None
    path = [end]
    while path[-1] in prev:
        path.append(prev[path[-1]])
    rc = int(math.ceil(half / (k * STEP)))
    ca = np.zeros((J, I), dtype=bool)
    for i, j, _l in path:
        ca[max(0, j - rc):j + rc + 1, max(0, i - rc):i + rc + 1] = True
    allowed = np.repeat(np.repeat(ca, k, axis=0), k, axis=1)[:VB.shape[0], :VB.shape[1]]
    re_ = int(math.ceil(end_r / STEP))
    yy, xx = np.ogrid[-re_:re_ + 1, -re_:re_ + 1]
    disc = xx * xx + yy * yy <= re_ * re_
    for i, j in {(i, j) for i, j, _l in start} | set(gpts):
        j0, j1, i0, i1 = j - re_, j + re_ + 1, i - re_, i + re_ + 1
        dj0, di0 = max(0, -j0), max(0, -i0)
        sj0, si0 = max(0, j0), max(0, i0)
        sj1, si1 = min(VB.shape[0], j1), min(VB.shape[1], i1)
        if sj1 > sj0 and si1 > si0:
            allowed[sj0:sj1, si0:si1] |= disc[dj0:dj0 + sj1 - sj0, di0:di0 + si1 - si0]
    return allowed


def join(b, net, a, c, keep, _try=0, lead_a=None, lead_c=None, lead_w=None):
    """Route one open pair a -> c ((x, y, DRC description) each). lead_a / lead_c: a point the route starts / ends with a
    straight lead-in of width lead_w (route_scripted: from a fine-pitch pin's centre out to its escape-lane exit, where
    the A* starts - its raster margins cannot leave a 0.4/0.5 mm pitch row); checked exactly with the rest."""
    global G
    if not LNAME:
        LNAME.update(layer_names(b))
    ends = (a, c)                 # (a and c are reused below: c is the A* step cost)
    if not layers_of(a[2]) and layers_of(c[2]):
        a, c = c, a               # an inner-layer end is always the goal (reached by a via)
        lead_a, lead_c = lead_c, lead_a
    (ax, ay, ad), (cx, cy, cd) = a, c
    net = NN.bare(net)          # board_items() names are bare (list 5 item 7: raw '/NAME' failed every join)
    if not layers_of(ad):
        print(f"    fail {net}: both ends on inner layers  {ad[:38]} -> {cd[:38]}")
        FAIL[0] = "inner ends"
        return False
    inner = not layers_of(cd)
    g, O, VB, outside = _masks(b, net, ax, ay, cx, cy, keep, _try)
    si, sj = g.ij(ax, ay)
    ti, tj = g.ij(cx, cy)
    LAST.update(O=O, VB=VB, g=g, s=(si, sj), t=(ti, tj))       # the last search's masks (for a probe's picture)
    start = [(si, sj, l) for l in layers_of(ad)]
    goal_cells = set()
    if inner:
        gm_ = inner_goal(b, g, net, desc_layers(cd), VB, outside)
        jj, ii = np.nonzero(gm_)
        goal_cells = {(i, j, l) for i, j in zip(ii.tolist(), jj.tolist()) for l in LAYERS if not O[l][j, i]}
        if not goal_cells:
            print(f"    fail {net}: no via spot in its {cd[:40]}")
            FAIL[0] = "no via spot"
            return False
    else:
        for gl in layers_of(cd):
            for di in range(-2, 3):
                for dj in range(-2, 3):
                    goal_cells.add((ti + di, tj + dj, gl))
    vs, vg = {}, {}                # VIA_ENDS: grid cell -> the via's exact position, at the start end and the goal end
    if VIA_ENDS and not inner and not (lead_a or lead_c):
        def via_cells(pts):
            out = {}
            for x, y in pts:
                i, j = g.ij(x, y)
                if 0 <= i < g.n and 0 <= j < g.m and not outside[j, i]:
                    out[(i, j)] = (x, y)
            return out
        vs, vg = via_cells(end_vias(b, net, (ax, ay, ad))), via_cells(end_vias(b, net, (cx, cy, cd)))
        if set(vs) & set(vg):      # one via in both: the two ends are joined already
            vs, vg = {}, {}
        for i, j in list(vs) + list(vg):
            for l in LAYERS:       # the via is own copper on every layer, whatever the erosion above left of it
                O[l][j, i] = False
        start += [(i, j, l) for i, j in vs for l in LAYERS]
        goal_cells |= {(i, j, l) for i, j in vg for l in LAYERS}
    gpts = [(ti, tj)] + list(vg)
    if CORRIDOR and not inner:
        allowed = _corridor(g, O, VB, start, goal_cells, gpts, inner)
        if allowed is None:
            FAIL[0] = "blocked"
            print(f"    fail {net}: no coarse way (corridor) ({cx-ax:.1f},{cy-ay:.1f}) mm  {ad[:38]} -> {cd[:38]}")
            return False
        O = {l: O[l] | ~allowed for l in O}
        VB = VB | ~allowed
        for i, j, l in start:             # the ends stay open (own copper), whatever the corridor left
            O[l][j, i] = False

    def h(i, j):
        return 0.0 if inner else HW * min(math.hypot(i - gi, j - gj) for gi, gj in gpts)
    dist, prev, pq = {}, {}, []
    for s in start:
        dist[s] = 0.0
        heapq.heappush(pq, (h(s[0], s[1]), 0.0, s))
    dirs = [(1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]
    end = None
    seen = 0
    while pq:
        f, d, (i, j, l) = heapq.heappop(pq)
        if d > dist.get((i, j, l), 1e18):
            continue
        seen += 1
        if seen > MAX_NODES:
            break
        if (i, j, l) in goal_cells:
            end = (i, j, l); break
        fl = DIRF.get(l)
        for di, dj, c in dirs:
            a2, b2 = i + di, j + dj
            if 0 <= a2 < g.n and 0 <= b2 < g.m and not O[l][b2, a2]:
                nd = d + (c * fl["d" if di and dj else "h" if di else "v"] if fl else c)
                if nd < dist.get((a2, b2, l), 1e18):
                    dist[(a2, b2, l)] = nd; prev[(a2, b2, l)] = (i, j, l)
                    heapq.heappush(pq, (nd + h(a2, b2), nd, (a2, b2, l)))
        if not VB[j, i] and len(set(LAYERS)) > 1:
            for ol in LAYERS:                  # list 14: any other join layer (cs_io 4 layers: L1, L3, L4) by a via
                if ol == l or O[ol][j, i]:
                    continue
                nd = d + VIA_COST
                if nd < dist.get((i, j, ol), 1e18):
                    dist[(i, j, ol)] = nd; prev[(i, j, ol)] = (i, j, l)
                    heapq.heappush(pq, (nd + h(i, j), nd, (i, j, ol)))
    if end is None:
        FAIL[0] = 'search limit' if seen > MAX_NODES else 'blocked'
        print(f"    fail {net}: {FAIL[0]} ({cx-ax:.1f},{cy-ay:.1f}) mm  {ad[:38]} -> {cd[:38]}")
        return False
    path = [end]
    while path[-1] in prev:
        path.append(prev[path[-1]])
    path.reverse()
    ni = NN.find(b, net)
    # split the path into same-layer runs, put a via at each layer change; the first and last runs reach the exact
    # end-point positions (the grid path stops up to two cells short); an inner-layer goal ends on a via in its fill
    runs, run = [], [path[0]]
    for node in path[1:]:
        if node[2] != run[-1][2]:
            runs.append(run)
            run = [node]
        else:
            run.append(node)
    runs.append(run)
    # list 13: each run pulled into H / V / 45 degree runs first (power_patch.straighten); the grid path as it came is
    # the fallback when the straightened copper fails the exact check
    tries = [runs]
    if STRAIGHTEN:
        tries.insert(0, [[(i, j, r[0][2]) for i, j in PP.straighten([(i, j) for i, j, _ in r], O[r[0][2]])] for r in runs])
    fa = vs.get(path[0][:2], (ax, ay))          # VIA_ENDS: a path that starts or ends on a via meets its centre
    fc = vg.get(end[:2], (cx, cy))
    for n_try, rs in enumerate(tries):
        made = []
        for k, r in enumerate(rs):
            if k:
                made.append(add_via(b, ni, *g.xy(r[0][0], r[0][1])))
            made += emit(b, ni, r, first=fa if k == 0 else None,
                         last=fc if k == len(rs) - 1 and not inner else None)
        if inner:
            made.append(add_via(b, ni, *g.xy(end[0], end[1])))
        for lead, (lx, ly), lay in ((lead_a, (ax, ay), path[0][2]), (lead_c, (cx, cy), path[-1][2])):
            if lead and math.hypot(lead[0] - lx, lead[1] - ly) > 0.001:
                t = pcbnew.PCB_TRACK(b)
                t.SetStart(pcbnew.VECTOR2I(MM(lead[0]), MM(lead[1]))); t.SetEnd(pcbnew.VECTOR2I(MM(lx), MM(ly)))
                t.SetWidth(MM(lead_w or W)); t.SetLayer(lay); t.SetNet(ni); b.Add(t)
                made.append(t)
        bad = exact_violations(b, made, net, keep)
        if not bad or n_try == len(tries) - 1:
            break
        for it in made:
            b.Delete(it)
    if bad:                                        # the raster let copper too close: remove it, one step wider, or drop
        for it in made:
            b.Delete(it)
        if _try < 1:
            return join(b, net, ends[0], ends[1], keep, _try + 1, *((lead_c, lead_a) if ends[0] is not a else (lead_a, lead_c)),
                        lead_w=lead_w)
        print(f"    fail {net}: exact check ({bad[0]})")
        FAIL[0] = "exact check"
        return False
    FAIL[0] = ""
    return True


def prune(b, new):
    """Take out the new track segments that only double the net's own copper: both ends on a pad or via of the net, or
    inside another of its tracks that is not a new one ending there, and the board no less joined without them. The
    A* ends on a point of the goal's copper, so it may run along a pin row it reached earlier (cs_probe's PTI_DN:
    2.9 mm along U15's flow-through track from pin 3 to pin 4), and it starts on the point of its own copper a DRC
    named, so it may first run along that copper (cs_probe 2026-11-14: route_escape's PTI_DN ran 3.9 mm back along
    U15's flow-through track, and PTI_DP wound round J3's A6-B6 pre-link before it left). zline_vias and route_finish
    call it on what each join laid. Returns how many went."""
    gone = 0
    news = {t.m_Uuid.AsString() for t in new}

    def held(t, p):
        n = t.GetNetCode()
        for fp in b.GetFootprints():
            for pd in fp.Pads():
                if pd.GetNetCode() == n and pd.IsOnLayer(t.GetLayer()) and pd.HitTest(p):
                    return True
        for o in b.GetTracks():
            if o is t or o.GetNetCode() != n or o.m_Uuid.AsString() == t.m_Uuid.AsString():
                continue
            if o.GetClass() == "PCB_VIA":
                if o.HitTest(p):
                    return True
                continue
            if o.GetLayer() != t.GetLayer() or not o.HitTest(p, 0):
                continue
            # a new track whose end (its round cap) holds p goes on from p only through t: not a hold
            at_end = min((o.GetStart() - p).EuclideanNorm(), (o.GetEnd() - p).EuclideanNorm()) <= o.GetWidth() / 2 + 1000
            if not (at_end and o.m_Uuid.AsString() in news):
                return True
        return False

    def open_count():
        b.BuildConnectivity()
        return b.GetConnectivity().GetUnconnectedCount(False)
    vias = {}
    for v in b.GetTracks():
        if v.GetClass() == "PCB_VIA":
            vias.setdefault(v.GetNetCode(), []).append(v)
    base = open_count()
    changed = True
    while changed:
        changed = False
        for t in [x for x in b.GetTracks() if x.m_Uuid.AsString() in news and x.GetClass() == "PCB_TRACK"]:
            if not (held(t, t.GetStart()) and held(t, t.GetEnd())):
                continue
            if any((v.GetPosition() - e).EuclideanNorm() < 1000 for v in vias.get(t.GetNetCode(), ())
                   for e in (t.GetStart(), t.GetEnd())):
                continue                     # a track's landing on a via's centre stays
            # out of the net and off the board while the count is taken: a net-less track in place still joins
            # what it touches, and a moved one still in the net is a piece of its own
            n, away = t.GetNetCode(), pcbnew.VECTOR2I(pcbnew.FromMM(1000), 0)
            t.SetNetCode(0)
            t.Move(away)
            more = open_count() > base
            t.Move(pcbnew.VECTOR2I(-away.x, 0))
            t.SetNetCode(n)
            if more:
                continue                     # it carried the join after all
            news.discard(t.m_Uuid.AsString())
            b.Delete(t)
            gone += 1
            changed = True
            break                            # the track list changed: list it again
    b.BuildConnectivity()
    return gone


def escape(b, net, ax, ay, l0, keep, reach=2.0, bar=(), tries=3):
    """list 17 (pin_escape.py, the route stage before Freerouting): a via for a pin that has none. From (ax, ay), its
    pad's centre, on its outer layer l0 (one of LAYERS), the nearest cell (path length, 8 directions, within `reach` mm)
    where a through via of `net` may sit (VB: clear of other nets' copper on every layer, holes, keep-outs, EXTRA_VB;
    never in its own pad), reached over cells free of other nets' copper on l0 (O). The stub (straightened) and the via
    go on the board, checked exactly. `bar`: [(x, y, r)] spots refused before (a via there necked an island); a spot the
    exact check refuses is barred the same way and the next nearest tried, `tries` spots in all. Returns the new items
    ([] when there is no spot)."""
    net = NN.bare(net)
    if l0 not in LAYERS:
        return []
    g, O, VB0, outside = _masks(b, net, ax, ay, ax, ay, keep, pad=reach + 0.5)
    si, sj = g.ij(ax, ay)
    if not (0 <= si < g.n and 0 <= sj < g.m):
        return []
    bar = list(bar)
    lim = reach / STEP
    dirs = [(1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]
    ni = NN.find(b, net)
    for _t in range(tries):
        VB = (VB0 | mask(g, [("disc", x, y, r) for x, y, r in bar])) if bar else VB0
        LAST.update(O=O, VB=VB, g=g, s=(si, sj), t=(si, sj))
        dist, prev, pq = {(si, sj): 0.0}, {}, [(0.0, (si, sj))]
        spot = None
        while pq:
            d, (i, j) = heapq.heappop(pq)
            if d > dist.get((i, j), 1e18):
                continue
            if d > lim:
                break
            if not VB[j, i]:
                spot = (i, j)
                break
            for di, dj, c in dirs:
                a2, b2 = i + di, j + dj
                if 0 <= a2 < g.n and 0 <= b2 < g.m and not O[l0][b2, a2]:
                    nd = d + c
                    if nd < dist.get((a2, b2), 1e18):
                        dist[(a2, b2)] = nd
                        prev[(a2, b2)] = (i, j)
                        heapq.heappush(pq, (nd, (a2, b2)))
        if spot is None:
            return []
        path = [spot]
        while path[-1] in prev:
            path.append(prev[path[-1]])
        path.reverse()
        cells = PP.straighten(path, O[l0]) if STRAIGHTEN else path
        made = emit(b, ni, [(i, j, l0) for i, j in cells], first=(ax, ay))
        made.append(add_via(b, ni, *g.xy(*spot)))
        if not exact_violations(b, made, net, keep):
            return made
        for it in made:
            b.Delete(it)
        bar.append((*g.xy(*spot), VIA_D / 2 + 2 * STEP))    # the next nearest spot, clear of this one
    return []


VE_KEEP = 0.62          # mm: cs_io's isolation clearance (0.6) + margin round its VE side and barrier strip
_VE = {}


def ve_obstacles(net):
    """[(layer, track shape, via shape)]: cs_io's VE side (for a host net) and barrier strip (for every net) on each
    layer, grown by VE_KEEP and half the track (for tracks) or the via radius (for vias), as A* obstacles; the exact
    check (ve_region_check.item_blocked) rejects any copper there. Nothing on a board without them (cs_core)."""
    import ve_region_check as VR
    host = NN.bare(net) not in VR.VE_NETS
    key = (host, round(W, 4), round(VIA_D, 4))
    if key not in _VE:
        out = []
        for _name, lay, ps, host_only in VR._regs():
            if host_only and not host:
                continue
            shapes = []
            for grow in (VE_KEEP + W / 2, VE_KEEP + VIA_D / 2):
                g = pcbnew.SHAPE_POLY_SET(ps)
                g.Inflate(MM(grow), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
                shapes.append([("poly", [(TO(g.Outline(i).CPoint(k).x), TO(g.Outline(i).CPoint(k).y))
                                         for k in range(g.Outline(i).PointCount())]) for i in range(g.OutlineCount())])
            out += [(lay, st, sv) for st, sv in zip(*shapes)]
        _VE[key] = out
    return _VE[key]


def add_via(b, ni, x, y):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL)); v.SetNet(ni); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    b.Add(v)
    return v


def exact_violations(b, items, net, keep=None):
    """power_patch.exact_violations with this join's clearances (class + margin, the join floor, NEAR) and the rule
    areas among `keep`: clearance, hole to hole, hole clearance, via in pad, rule areas and the placement boxes (with
    their allow sets, list 11) - KiCad's own shapes; with CORES, copper under an IC's body too (bodies.hits)."""
    rule = None if keep is None else [k for k in keep if len(k) > 8 and k[8] in ("rule", "box")]   # boxes too (list 11)
    return PP.exact_violations(b, items, net, clearance=lambda n: clearance(n, NN.bare(net)), keep=rule) + \
        slot_violations(b, items) + (BD.hits(CORES, items, net) if CORES else [])


EDGE = 0.3 + PP.MARGIN        # mm: copper to board edge (JLC 0.3 mm), as the .kicad_dru's edge rule
_SLOTS = {}


def slot_shapes(b, grow):
    """The board outline's internal cutouts (holes of its polygon: NAV54L's U-slot round the BME688 island), grown by
    `grow` mm, as A* obstacles ('poly'). The A* window's own bounding-box inset covers the outer edge only, so the routing
    stage's finish laid I2C and PPS copper 0.1-0.2 mm from the slot (NAV54L route 2026-10-26: 4 copper_edge_clearance)."""
    key = (id(b), round(grow, 4))
    if key not in _SLOTS:
        ps = pcbnew.SHAPE_POLY_SET()
        out = []
        if b.GetBoardPolygonOutlines(ps, False):
            for i in range(ps.OutlineCount()):
                for h in range(ps.HoleCount(i)):
                    g = pcbnew.SHAPE_POLY_SET()
                    g.AddOutline(ps.CHole(i, h))
                    g.Inflate(MM(grow), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
                    for k in range(g.OutlineCount()):
                        o = g.Outline(k)
                        out.append(("poly", [(TO(o.CPoint(q).x), TO(o.CPoint(q).y)) for q in range(o.PointCount())]))
        _SLOTS[key] = out
    return _SLOTS[key]


def slot_violations(b, items):
    """New copper closer than EDGE to an internal cutout of the outline (KiCad's own shapes; power_assist.slots_ok)."""
    ps = pcbnew.SHAPE_POLY_SET()
    if not b.GetBoardPolygonOutlines(ps, False) or not any(ps.HoleCount(i) for i in range(ps.OutlineCount())):
        return []
    out = []
    for it in items:
        via = it.GetClass() == "PCB_VIA"
        cu = pcbnew.SHAPE_POLY_SET()
        it.TransformShapeToPolygon(cu, pcbnew.F_Cu if via else it.GetLayer(), MM(EDGE), MM(0.005),
                                   pcbnew.ERROR_OUTSIDE)
        cu.BooleanSubtract(ps)
        if cu.OutlineCount():
            out.append(f"{it.GetClass()} at ({TO(it.GetPosition().x):.2f}, {TO(it.GetPosition().y):.2f}) "
                       f"within {EDGE:.2f} mm of a board cutout")
    return out


def emit(b, ni, run, first=None, last=None):
    g_pts = [(gx, gy) for gx, gy, _ in run]
    layer = run[0][2]
    pts = [(G.x0 + i * STEP, G.y0 + j * STEP) for i, j in g_pts]
    if first:
        pts.insert(0, first)
    if last:
        pts.append(last)
    if len(pts) < 2:
        return []
    pts = simplify(pts)
    out = []
    for a, c in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1]))); t.SetEnd(pcbnew.VECTOR2I(MM(c[0]), MM(c[1])))
        t.SetWidth(MM(W)); t.SetLayer(layer); t.SetNet(ni); b.Add(t)
        out.append(t)
    return out


G = None
LAST = {}


def rule_area_boxes(b):
    """Every rule area that forbids tracks or vias (board ones and the footprints' own), power_patch.keepouts format
    (x0, y0, x1, y1, {copper layers}, no_tracks, no_vias, allowed, 'rule'), KiCad mm. A u.FL's area on L6 does not
    block L1. The signal routers use these; the power joins add the escape lanes (power_patch.keepouts)."""
    return PP.keepouts(b, boxes=False)


def link_corridors(b):
    """List 12: the corridors power_links.py will fill with its L1 / L6 link zones after these joins (LINKS: anchors
    joined by segments of the link's width), as (layer, net, shape) track obstacles for the other nets: a join run
    across a corridor first cut the link zone in two (list 12's first cs_core run: a 0.3 mm 3V3_AO join across the
    charger's SYS-to-R38 link put R38's feed at 54.9 mV of 50). Arrays are read from gateB/power_links.json (written
    by the arrays step, before this one)."""
    if not BC.get("POWER_LINKS"):                     # board.py: a board with no power_links tables has no corridors
        return []
    try:
        import power_links as PLK
        from design import ROLE
    except ImportError:
        return []
    arrays = {}
    if os.path.exists(PLK.REC):
        arrays = {k: [(TO(x), TO(y)) for x, y in v] for k, v in json.load(open(PLK.REC)).items() if isinstance(v, list)}
    fps = {fp.GetReference(): fp for fp in b.GetFootprints()}
    out = []
    for name, net, side, anchors, w, *opt in PLK.LINKS:
        if side == "B" and not (opt[0] if opt else {}).get("zone"):
            continue                # list 13: the L6 trunks are tracks from the arrays step, obstacles already
        lay = pcbnew.F_Cu if side == "F" else pcbnew.B_Cu
        pts = []
        for a in anchors:
            if isinstance(a, str):
                v = arrays.get(a)
                if v:
                    pts.append((sum(x for x, _ in v) / len(v), sum(y for _, y in v) / len(v)))
            elif isinstance(a[0], str):
                fp = fps.get(ROLE.get(a[0]))
                p = next((q for q in fp.Pads() if q.GetNumber() == a[1]), None) if fp else None
                if p is not None:
                    pts.append((TO(p.GetPosition().x), TO(p.GetPosition().y)))
            else:
                pts.append(PLK.K(*a))
        r = max(w, 0.5) / 2 + 0.3 / 2 + 0.2 + 0.05      # the link's half width + a 0.3 mm join's + clearance + margin
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            out.append((lay, NN.bare(net), ("seg", x0, y0, x1, y1, r)))
    return out


def main(rounds=4):
    global G, W, CLR, EXTRA, LAYERS, PAD, CORES
    EXTRA = list(EXTRA) + link_corridors(load_board(PCB))     # list 12: keep out of the coming link zones
    names = [s for s in os.environ.get("JOIN_LAYERS", "").split(",") if s]   # list 14: cs_io 4 layers F.Cu,In2.Cu,B.Cu
    if names:
        LAYERS = tuple(PP.stack()["canon"][n] for n in names)
    PAD = float(os.environ.get("JOIN_PAD", PAD))
    w0 = W
    if os.environ.get("JOIN_DIR") == "1":
        DIRF.clear(); DIRF.update(dir_factors())
    for rnd in range(rounds):
        if rnd >= 2:                   # later rounds: narrower track, tighter margin (still above the 0.13 mm rule)
            w0, CLR = (w0 if CLASS_W else 0.2), 0.2
        pairs = drc_pairs()
        if not pairs:
            break
        b = load_board(PCB)
        LNAME.clear(); LNAME.update(layer_names(b))
        keep = PP.keepouts(b)           # rule areas + escape lanes (list 7 item 10.6)
        CORES = BD.cores(b) if BD.enabled() else None   # board.NO_UNDER_BODY: no join under an IC's body
        ok = bad = 0
        done_nets = set()
        for net, (a, c) in pairs:
            key = (net, round(a[0], 1), round(a[1], 1))
            if key in done_nets:
                continue
            done_nets.add(key)
            pad = 4.0
            G = Grid(min(a[0], c[0]) - pad, min(a[1], c[1]) - pad, max(a[0], c[0]) + pad, max(a[1], c[1]) + pad)
            W = (class_w(NN.bare(net)) or w0) if CLASS_W else w0
            la, lc = fine_lead(b, a, NN.bare(net)), fine_lead(b, c, NN.bare(net))
            if la or lc:
                # the whole join a hair narrower than the pad, at the class clearance + margin (no join floor): the lead
                # keeps the pins' own gap to its neighbours
                w_all, clr_all = W, CLR
                W, CLR = min([W] + [ld[2] - 0.02 for ld in (la, lc) if ld]), 0.0
                a2, lead_a = (la[0], la[1]) if la else (a, None)
                c2, lead_c = (lc[0], lc[1]) if lc else (c, None)
                done = join(b, net, a2, c2, keep, lead_a=lead_a, lead_c=lead_c, lead_w=W)
                if not done and rnd >= 2:
                    # last rounds: a decap that sits closer to its pin than the escape strips reach (the SG2002's,
                    # 1.4 mm out) - the pin's link may cross a neighbour's strip, as the decap's own pad already does
                    PP.ESCAPE = False
                    done = join(b, net, a, c, keep, lead_w=W)
                    PP.ESCAPE = True
                W, CLR = w_all, clr_all
                if done:
                    ok += 1
                    continue
            if join(b, net, a, c, keep):
                ok += 1
            else:
                bad += 1
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        save_board(PCB, b)
        print(f"join round {rnd + 1}: {len(pairs)} open power pairs, joined {ok}, failed {bad}")


if __name__ == "__main__":
    main()
