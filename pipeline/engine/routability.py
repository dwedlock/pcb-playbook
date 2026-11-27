"""Router visual check (routability map; the owner 2026-11-04: "When a human does this we look at the layout and have a
visual idea of the boards ability to be routed"): which pins are walled in, which nets cannot be joined at all, and
where the wiring is too dense, from the board as it stands, before any router runs. Run it at gate A (placement and
fan-out) and at gate B (power copper): a blocker found there is a part to nudge or a via to sink, not a hand-finish
list after the route.

    PCB_PROJECT=<board> python run.py routability <board.kicad_pcb> [--out DIR] [--stage A|B] [--res MM] [--no-images]
                                                                    (--out: <board's folder>/routability)

What it does (KiCad's python; numpy and Pillow, no scipy):
1. Rasterises every copper layer (0.05 mm): pads (their real shapes, per layer), tracks, vias, zone fills, pad holes,
   rule areas (no tracks / no vias), the routing-stage keep-outs (placement.ROUTE_KEEPOUTS) and the board edge.
   GND pours give way to signals (free room); other nets' zones are obstacles; on the plane layers (L2 GND, the power
   island layer) zones are no obstacle to a via (it gets an antipad).
2. Track space for each net's rules: every other net's copper grown by the pair clearance (class clearances, the
   .kicad_dru cross-class rules and the voltage-spacing gaps of voltage_spacing.py, a part's own pin gap exempt as the
   check exempts it) plus half the track, on the layers the router may use for that net (route_fr's limits: fast nets
   (HighSpeed, USB90) only on placement.FAST_LAYERS and never the bottom, supply rails and power classes on the outer
   layers only). Via sites: a through via fits on every layer, keeps the hole-to-hole rule from every drill, stays out
   of via keep-outs and off its own pads (no via-in-pad).
3. Connected free space per layer, joined across layers at via sites (3D). Each net's copper clusters (KiCad's
   connectivity: pads with the copper already joined to them) attach to the free space round them; a net is BLOCKED
   when its clusters cannot all reach each other even with no other signal routed: nobody, router or person, joins it
   without moving copper or parts. Per pin: no via escape (its free space on its own layer holds no via site: it can
   leave on that layer only) or a far escape (the nearest via site more than CFG far_mm away along the free space).
4. Congestion with the real obstacles: wiring demand (RUDY over each net's open connections, a minimum spanning tree
   of its clusters) against the free room of the routing layers in each direction; ratio map smoothed over
   CFG smooth_mm, hot spots where it passes 1.
Outputs: <out>/routability.json (verdict, blocked nets with their separated groups, walled-in and far pins, congestion
p95 and hot spots, a line per fanned IC), routability.png (board map) and routability_<ref>.png (a crop per fan-out IC,
fanout_ic.fan_parts). Positions in the board frame (x from the left edge, y up from the bottom edge), as the other
reports. Exit 1 when any net other than GND is blocked (GND islands are stitched after routing).
Stage A (no power copper yet, auto-detected): the nets gate B lays (power classes, island and plane nets, scripted RF
and crystal nets) are left out. board.py ROUTABILITY = {...} overrides CFG."""
import argparse
import json
import math
import os
import sys
import time

import numpy as np
import pcbnew
from PIL import Image, ImageDraw

import board_cfg as BC
import vias
import netnames as NN

TO = pcbnew.ToMM
# res: pixel (mm). router_margin: added to every clearance (route_fr's MARGIN: Freerouting rounds ~5 um under KiCad's
# check). margin: window round each copper cluster of a long net; window_pad: a net's own window round its pads;
# private_mm2: nets with a window up to this get it to themselves (the rest use the shared maps). far_mm: a longer
# escape to a via site is "far"; tight_mm: an escape lost with every clearance this much larger is "tight".
# Congestion: cell and smooth_mm (mm), util (share of free room usable), pitch (track + gap), outer_weight (the outer
# layers' share per direction: parts and fan-out), min_box_mm (smallest wiring box), ratio_limit (hot spot) and
# dense_ratio (times ratio_limit: a dense area). default_width, signal_via, rail_via: only without route_fr.
DEFAULTS = dict(res=0.05, router_margin=0.01, margin=2.5, window_pad=5.0, private_mm2=900.0, far_mm=2.5, tight_mm=0.05,
                cell=0.5, smooth_mm=3.0, util=0.5, pitch=0.28, outer_weight=0.3, min_box_mm=1.0, ratio_limit=1.0,
                dense_ratio=0.5, png_px_mm=10, crop_px_mm=40, crop_pad=2.5, route_keepouts=True, default_width=0.127,
                signal_via=vias.fit(0.35, 0.2), rail_via=vias.fit(0.45, 0.2), via_pad_margin=0.05)
CFG = dict(DEFAULTS)
if os.environ.get("PCB_PROJECT"):
    CFG.update(BC.get("ROUTABILITY", {}) or {})

ZONE, TRACK, VIA, PAD = 1, 2, 3, 4            # item kinds
KIND_NAME = {ZONE: "zone", TRACK: "track", VIA: "via", PAD: "pad"}


# ------------------------------------------------------------------------------------------------ raster primitives
def near(mask, r):
    """Pixels whose centre lies closer than r pixels (strictly) to the centre of a True pixel of `mask`: an exact disc
    dilation, done as the distance along each row and then an OR of the rows within r (only round the mask's box)."""
    H, W = mask.shape
    out = np.zeros((H, W), bool)
    if r <= 0:
        return out
    rows = np.flatnonzero(mask.any(1))
    if not len(rows):
        return out
    cols = np.flatnonzero(mask.any(0))
    R = int(math.ceil(r))
    i0, i1 = max(0, rows[0] - R), min(H, rows[-1] + R + 1)
    j0, j1 = max(0, cols[0] - R), min(W, cols[-1] + R + 1)
    m = mask[i0:i1, j0:j1]
    idx = np.arange(j1 - j0, dtype=np.int32)
    big = np.int32(1 << 20)
    last = np.where(m, idx, -big)
    np.maximum.accumulate(last, axis=1, out=last)
    nxt = np.where(m, idx, big)
    nxt = np.minimum.accumulate(nxt[:, ::-1], axis=1)[:, ::-1]
    hd = np.minimum(idx - last, nxt - idx)              # distance along the row to the nearest mask pixel
    sub = out[i0:i1, j0:j1]
    r2 = r * r
    rows_k = {}
    for dy in range(R + 1):
        rem = r2 - dy * dy
        if rem <= 0:
            break
        k = int(math.sqrt(rem))
        while k * k >= rem:
            k -= 1                                      # the largest k with k^2 + dy^2 < r^2
        if k < 0:
            continue
        D = rows_k.get(k)
        if D is None:
            D = rows_k[k] = hd <= k
        if dy == 0:
            sub |= D
        elif dy < sub.shape[0]:
            sub[dy:] |= D[:-dy]
            sub[:-dy] |= D[dy:]
    return out


def label(mask):
    """4-connected components of a bool image: (int32 labels, 0 = background; count). Run-length union-find with
    vectorised hooking and pointer jumping (no scipy in KiCad's python)."""
    H, W = mask.shape
    m = np.zeros((H, W + 2), np.int8)
    m[:, 1:-1] = mask
    d = np.diff(m, axis=1)
    sr, sc = np.nonzero(d == 1)
    er, ec = np.nonzero(d == -1)
    n = len(sr)
    out = np.zeros(H * W, np.int32)
    if n == 0:
        return out.reshape(H, W), 0
    W2 = np.int64(W + 2)
    skey = sr.astype(np.int64) * W2 + sc
    ekey = er.astype(np.int64) * W2 + ec
    prev = (sr.astype(np.int64) - 1) * W2
    lo = np.searchsorted(ekey, prev + sc, side="right")
    hi = np.searchsorted(skey, prev + ec, side="left")
    cnt = np.where(sr >= 1, np.maximum(hi - lo, 0), 0)
    tot = int(cnt.sum())
    parent = np.arange(n, dtype=np.int64)
    if tot:
        b_i = np.repeat(np.arange(n), cnt)
        offs = np.arange(tot) - np.repeat(np.cumsum(cnt) - cnt, cnt)
        k_i = np.repeat(lo, cnt) + offs
        a, c = k_i, b_i
        for _ in range(200):
            while True:
                pp = parent[parent]
                if np.array_equal(pp, parent):
                    break
                parent = pp
            ra, rc = parent[a], parent[c]
            ne = ra != rc
            if not ne.any():
                break
            a, c, ra, rc = a[ne], c[ne], ra[ne], rc[ne]
            np.minimum.at(parent, np.maximum(ra, rc), np.minimum(ra, rc))
        while True:
            pp = parent[parent]
            if np.array_equal(pp, parent):
                break
            parent = pp
    roots, comp = np.unique(parent, return_inverse=True)
    out[mask.ravel()] = np.repeat(comp.astype(np.int32) + 1, ec - sc)
    return out.reshape(H, W), len(roots)


def grow(mask, diag):
    """One step of 4- (or 8-) connected growth."""
    nb = mask.copy()
    nb[1:] |= mask[:-1]
    nb[:-1] |= mask[1:]
    nb[:, 1:] |= mask[:, :-1]
    nb[:, :-1] |= mask[:, 1:]
    if diag:
        nb[1:, 1:] |= mask[:-1, :-1]
        nb[1:, :-1] |= mask[:-1, 1:]
        nb[:-1, 1:] |= mask[1:, :-1]
        nb[:-1, :-1] |= mask[1:, 1:]
    return nb


def geodesic(region, seed, target, max_steps):
    """Steps (pixels, octagonal metric) from `seed` to the nearest `target` pixel through `region`, or None."""
    cur = seed & region
    if not cur.any():
        cur = grow(seed, True) & region
        if not cur.any():
            return None
    if (cur & target).any():
        return 0
    for s in range(1, max_steps + 1):
        nb = grow(cur, s % 2 == 0) & region
        if (nb & target).any():
            return s
        if np.array_equal(nb, cur):
            return None
        cur = nb
    return None


class DSU:
    def __init__(self):
        self.p = {}

    def find(self, x):
        p = self.p
        p.setdefault(x, x)
        r = x
        while p[r] != r:
            r = p[r]
        while p[x] != r:
            p[x], x = r, p[x]
        return r

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb, key=repr)] = min(ra, rb, key=repr)


# ------------------------------------------------------------------------------------------------ board geometry
class Frame:
    """The pixel grid: pixel (row i, column j) has its centre at KiCad (x0 + (j + 0.5) res, y0 + (i + 0.5) res)."""

    def __init__(self, b, res, pad=0.6):
        bb = b.GetBoardEdgesBoundingBox()
        self.left, self.top = TO(bb.GetLeft()), TO(bb.GetTop())
        self.right, self.bottom = TO(bb.GetRight()), TO(bb.GetBottom())
        self.res = res
        self.x0, self.y0 = self.left - pad, self.top - pad
        self.W = int(math.ceil((self.right - self.left + 2 * pad) / res))
        self.H = int(math.ceil((self.bottom - self.top + 2 * pad) / res))

    def xy(self, j, i):
        return self.x0 + (j + 0.5) * self.res, self.y0 + (i + 0.5) * self.res

    def bf(self, x, y):
        """KiCad mm -> board frame (x from the left edge, y up from the bottom edge)."""
        return [round(x - self.left, 2), round(self.bottom - y, 2)]

    def win(self, x0, y0, x1, y1):
        """Pixel window (row slice, column slice) covering a KiCad mm box, clipped to the grid."""
        j0 = max(0, int(math.floor((x0 - self.x0) / self.res)))
        j1 = min(self.W, int(math.ceil((x1 - self.x0) / self.res)) + 1)
        i0 = max(0, int(math.floor((y0 - self.y0) / self.res)))
        i1 = min(self.H, int(math.ceil((y1 - self.y0) / self.res)) + 1)
        return slice(i0, max(i0 + 1, i1)), slice(j0, max(j0 + 1, j1))


def chain_pts(ch):
    n = ch.PointCount()
    return np.array([(TO(ch.CPoint(k).x), TO(ch.CPoint(k).y)) for k in range(n)], dtype=float)


def poly_list(ps):
    """[N x 2 arrays] (KiCad mm) of a SHAPE_POLY_SET, fractured (each outline carries its holes)."""
    q = pcbnew.SHAPE_POLY_SET(ps)
    q.Fracture()
    return [chain_pts(q.Outline(i)) for i in range(q.OutlineCount())]


def seg_poly(ax, ay, bx, by, hw):
    dx, dy = bx - ax, by - ay
    L = math.hypot(dx, dy)
    if L < 1e-9:
        return None
    nx, ny = -dy / L * hw, dx / L * hw
    return np.array([(ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny)])


def arc_pts(t):
    s, m, e = t.GetStart(), t.GetMid(), t.GetEnd()
    (ax, ay), (bx, by), (cx, cy) = (TO(s.x), TO(s.y)), (TO(m.x), TO(m.y)), (TO(e.x), TO(e.y))
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return [(ax, ay), (cx, cy)]
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    r = math.hypot(ax - ux, ay - uy)
    a0, am, a1 = (math.atan2(p[1] - uy, p[0] - ux) for p in ((ax, ay), (bx, by), (cx, cy)))

    def norm(a):
        return a % (2 * math.pi)
    sweep = norm(a1 - a0)
    if not (norm(am - a0) <= sweep):
        sweep -= 2 * math.pi
    n = max(2, int(abs(sweep) / math.radians(10)) + 1)
    return [(ux + r * math.cos(a0 + sweep * k / n), uy + r * math.sin(a0 + sweep * k / n)) for k in range(n + 1)]


class Painter:
    """Collects shapes per layer and draws them with centre sampling: polygons through Pillow, drawn twice (once
    mirrored) and kept where both agree (Pillow floors vertex coordinates, so each pass alone grows one side by up to a
    pixel); discs exactly with numpy."""

    def __init__(self, fr):
        self.fr = fr
        self.polys, self.discs, self.pads = {}, {}, {}

    def poly(self, layer, pts, val, pad=False):
        if pts is None or len(pts) < 3:
            return
        (self.pads if pad else self.polys).setdefault(layer, []).append((pts, int(val)))

    def disc(self, layer, x, y, r, val):
        self.discs.setdefault(layer, []).append((x, y, r, int(val)))

    def seg(self, layer, ax, ay, bx, by, hw, val):
        self.poly(layer, seg_poly(ax, ay, bx, by, hw), val)
        self.disc(layer, ax, ay, hw, val)
        self.disc(layer, bx, by, hw, val)

    def _polys(self, items, H, W, mode):
        fr = self.fr
        A = Image.new(mode, (W, H), 0)
        Bm = Image.new(mode, (W, H), 0)
        da, db = ImageDraw.Draw(A), ImageDraw.Draw(Bm)
        for pts, v in items:
            u = (pts[:, 0] - fr.x0) / fr.res - 0.5
            w = (pts[:, 1] - fr.y0) / fr.res - 0.5
            da.polygon(np.column_stack((u, w)).ravel().tolist(), fill=v)
            db.polygon(np.column_stack((W - 1 - u, H - 1 - w)).ravel().tolist(), fill=v)
        a = np.array(A)
        b = np.array(Bm)[::-1, ::-1]
        return np.where(a == b, a, 0)

    def _discs(self, arr, items):
        fr = self.fr
        H, W = arr.shape
        for x, y, r, v in items:
            cu, cv = (x - fr.x0) / fr.res - 0.5, (y - fr.y0) / fr.res - 0.5
            rp = r / fr.res
            i0, i1 = max(0, int(math.ceil(cv - rp))), min(H - 1, int(math.floor(cv + rp)))
            j0, j1 = max(0, int(math.ceil(cu - rp))), min(W - 1, int(math.floor(cu + rp)))
            if i1 < i0 or j1 < j0:
                continue
            ii = np.arange(i0, i1 + 1)[:, None]
            jj = np.arange(j0, j1 + 1)[None, :]
            m = (ii - cv) ** 2 + (jj - cu) ** 2 <= rp * rp
            sub = arr[i0:i1 + 1, j0:j1 + 1]
            sub[m] = v

    def render(self, layer, mode="I"):
        fr = self.fr
        dt = np.int32 if mode == "I" else np.uint8
        arr = self._polys(self.polys.get(layer, []), fr.H, fr.W, mode).astype(dt)
        self._discs(arr, self.discs.get(layer, []))
        if self.pads.get(layer):
            p = self._polys(self.pads[layer], fr.H, fr.W, mode).astype(dt)
            arr = np.where(p != 0, p, arr)
        return arr


# ------------------------------------------------------------------------------------------------ rules
class SimpleRules:
    """One rule set for every net (tests, or a board without placement.py): width, clearance, via, layers."""

    def __init__(self, layers, w=0.15, c=0.15, via=(0.4, 0.2), edge=0.3, h2h=0.5, hole_clr=0.25, planes=()):
        self.route, self.planes = list(layers), list(planes)
        self._r = dict(w=w, c=c, vd=via[0], vdr=via[1], layers=tuple(layers), kind="signal", hv=False, volts=5.0,
                       cls="Default")
        self.edge, self.h2h, self.hole_clr, self.tented = edge, h2h, hole_clr, True
        self.gnd = {"GND"}
        self.stage_skip = set()

    def rule(self, n):
        return dict(self._r)

    def k_obstacle(self, m, item, outer, cap):
        return self._r["c"]

    def pair(self, n, m, item, outer, cap):
        return self._r["c"]

    def part_gaps(self):
        return {}


class BoardRules:
    """The board's own rules: placement.NETCLASSES and the .kicad_pro / .kicad_dru (through power_patch), the voltage
    spacing table (voltage_spacing.py), route_fr's layer limits and check_layer_rules' rail test."""

    def __init__(self, b):
        import placement as PL
        import power_patch as PP
        self.PL, self.PP = PL, PP
        self.b = b
        self.need, self.tented = None, True
        self.volts = lambda n: (5.0, "default")
        try:
            import voltage_spacing as VSP
            self.VSP = VSP
            if BC.get("NET_VOLTAGE") and os.environ.get("VSPACE_RULES", "1") != "0":
                self.need = VSP.need()
            self.volts = VSP.net_volts
            self.tented = VSP.vias_tented(b.GetFileName())
        except Exception:
            self.VSP = None
        import check_layer_rules as CLR
        self._rail = CLR.supply_matcher(None, use_classes=False)
        try:
            import route_fr as RF                        # the router's own class rules (one definition)
        except Exception:
            RF = None
        self.RF = RF
        st = PP.stack()
        canon = st["canon"]
        on = set(b.GetEnabledLayers().CuStack())         # a stack layer the board doesn't have is left out
        self.route = [canon[n] for n in st["route_layers"] if canon[n] in on]
        self.planes = [l for l in (*st["gnd_planes"], st.get("power")) if l is not None and l in on]
        self.outer = [l for l in (pcbnew.F_Cu, pcbnew.B_Cu) if l in self.route]
        if RF is not None:
            self.outer_only, self.not_bottom = tuple(RF.OUTER_ONLY), tuple(RF.NOT_BOTTOM)
            self.fast_layers = [canon[n] for n in RF.FAST_LAYERS]
            self.power_cls = set(RF.POWER_CLASSES) | {"HighCurrent"}
            self.default_w = RF.DEFAULT_RULE[0] / 1000
        else:
            self.outer_only = ("HighCurrent", "Power", "SwitchNode") + tuple(getattr(PL, "OUTER_ONLY_EXTRA", ()))
            self.not_bottom = tuple(getattr(PL, "NOT_BOTTOM", ("HighSpeed", "USB90")))
            self.fast_layers = [canon[n] for n in getattr(PL, "FAST_LAYERS", ())]
            self.power_cls = {"Power", "SwitchNode", "HighCurrent"} | set(BC.get("POWER_CLASSES", ()))
            self.default_w = CFG["default_width"]
        r = PP.rules()
        self.h2h, self.hole_clr = r["hole_to_hole"], r["hole_clearance"]
        self.cross = r.get("cross", [])
        self.edge = max(TO(b.GetDesignSettings().m_CopperEdgeClearance), 0.3)
        self.gnd = {"GND"} | {NN.bare(n) for n in BC.get("GROUND_NETS", ())}
        plane = set(self.gnd)
        try:
            import power_stage as PS
            plane |= ({NN.bare(PS.BACKGROUND)} if PS.BACKGROUND else set()) | {NN.bare(n) for n in PS.ISLAND_NETS}
        except Exception:
            pass
        self.plane_nets = plane
        self.power = {NN.bare(n) for n in PP.POWER}
        # stage A leaves out what gate B lays: power classes, islands and planes, scripted RF / crystal nets
        try:
            import fanout_ic
            skip = set(fanout_ic.skip_nets())
        except Exception:
            skip = set()
        self.stage_skip = (skip | self.power | plane) - self.gnd
        self._rules, self._k, self._pg = {}, {}, None

    def cls(self, n):
        return self.PP.net_class(n)

    def rule(self, n):
        """Net n's routing rule as route_fr gives it to Freerouting (classes()): the class width (0.127 mm without a
        class), the class via (class_via; a supply rail in a signal class gets the rails' via), the layers (supply rails
        and the outer-only classes on F.Cu / B.Cu, fast classes on FAST_LAYERS and never B.Cu); the clearance is KiCad's
        (CFG router_margin is added where it is used)."""
        if n in self._rules:
            return dict(self._rules[n])
        PL, RF = self.PL, self.RF
        cls = self.cls(n)
        rr = PL.NETCLASSES.get(cls, {}).get("rules", {})
        rail = cls not in self.outer_only and cls != "NC" and bool(self._rail(n))
        outer = cls in self.outer_only or rail
        w = float(rr.get("track_width", self.default_w))
        if RF is not None:
            vd, vdr = (x / 1000 for x in RF.class_via(cls))
            if rail and cls not in RF.POWER_CLASSES and cls != "HighCurrent":
                vd, vdr = (x / 1000 for x in RF.POWER_VIA)
        elif "via_diameter" in rr and cls in self.power_cls:
            vd, vdr = rr["via_diameter"], rr["via_drill"]
        else:
            vd, vdr = CFG["rail_via"] if outer else getattr(self.PP, "SIGNAL_VIA", CFG["signal_via"])
        fast = cls in self.not_bottom
        lays = tuple(l for l in self.route if (not outer or l in self.outer) and not (fast and l == pcbnew.B_Cu)
                     and not (fast and self.fast_layers and l not in self.fast_layers)) or tuple(self.route)
        kind = "plane" if n in self.plane_nets else "power" if cls in self.power_cls else "rail" if outer else \
            "fast" if fast else "signal"
        volts = self.volts(n)[0]
        hv = volts > 15 or any(cls == c for c, _v in self.cross)
        out = dict(cls=cls, w=w, c=float(self.PP.net_clearance(n)), vd=float(vd), vdr=float(vdr), layers=lays,
                   kind=kind, hv=bool(hv), volts=float(volts))
        self._rules[n] = out
        return dict(out)

    def _kind(self, item, outer):
        if not outer:
            return "inner"
        return "pad" if item == PAD or (item == VIA and not self.tented) else "outer"

    def k_obstacle(self, m, item, outer, cap):
        """What copper of net m (item kind, outer layer or not) asks of a low-voltage net passing it (mm)."""
        key = (m, item, outer, cap)
        if key in self._k:
            return self._k[key]
        if not m:
            k = self.PP.net_clearance("")
        else:
            k = self.PP.pair_clearance(m, "", vs=False)
            kc = k
            if self.need is not None and self.volts(m)[0] > 15:
                g = self.need.pair(m, "", self._kind(item, outer))
                if item == PAD and cap is not None:
                    g = min(g, max(cap, kc))
                k = max(k, g)
        self._k[key] = float(k)
        return float(k)

    def pair(self, n, m, item, outer, cap):
        """Clearance (mm) between a track of net n and copper of net m (exact pair, for high-voltage movers)."""
        key = (n, m, item, outer, cap)
        if key not in self._k:
            if not m:
                v = max(self.PP.net_clearance(n), self.PP.net_clearance(""))
            else:
                base = self.PP.pair_clearance(n, m, vs=False)
                g = self.need.pair(n, m, self._kind(item, outer)) if self.need is not None else 0.0
                if cap is not None:
                    g = min(g, max(base, cap))
                v = max(base, g)
            self._k[key] = float(v)
        return self._k[key]

    def part_gaps(self):
        if self._pg is None:
            try:
                self._pg = {ref: g for ref, (_n, g, _b) in self.VSP.part_gaps(self.b).items()}
            except Exception:
                self._pg = {}
        return self._pg


# ------------------------------------------------------------------------------------------------ the board model
class Model:
    """Every copper item drawn per layer as a draw id; draw ids map to (cluster, item kind, obstacle k, footprint)."""

    def __init__(self, b, rules, res, keepouts=True, log=print):
        t0 = time.time()
        self.b, self.R = b, rules
        self.fr = fr = Frame(b, res)
        self.cu = list(b.GetEnabledLayers().CuStack())
        self.lname = {l: b.GetLayerName(l) for l in self.cu}
        self.outer = {pcbnew.F_Cu, pcbnew.B_Cu}
        self._clusters(b)
        dids = {}
        self.did_rows = [(0, 0, 0.0, -1)]                       # did 0: nothing

        def did(cl, item, k, fp=-1):
            key = (cl, item, round(k, 3), fp)
            if key not in dids:
                dids[key] = len(self.did_rows)
                self.did_rows.append(key)
            return dids[key]
        P = Painter(fr)
        holes = Painter(fr)
        drills = []
        R = rules
        uid = lambda it: it.m_Uuid.AsString()           # noqa: E731
        self.fps = list(b.GetFootprints())
        self.fp_index = {fp.GetReference(): k for k, fp in enumerate(self.fps)}
        pg = R.part_gaps()
        for z in b.Zones():
            if z.GetIsRuleArea():
                continue
            n = NN.bare(z.GetNetname())
            if n in R.gnd:
                continue                                 # GND pours give way to signals
            cl = self.cl_of.get(uid(z), 0)
            for l in z.GetLayerSet().CuStack():
                if l not in self.lname:
                    continue
                k = R.k_obstacle(n, ZONE, l in self.outer, None)
                for pts in poly_list(z.GetFilledPolysList(l)):
                    P.poly(l, pts, did(cl, ZONE, k))
        for t in b.GetTracks():
            n = NN.bare(t.GetNetname())
            cl = self.cl_of.get(uid(t), 0)
            if t.GetClass() == "PCB_VIA":
                x, y = TO(t.GetPosition().x), TO(t.GetPosition().y)
                r = TO(t.GetWidth(pcbnew.F_Cu)) / 2
                for l in self.cu:
                    if t.IsOnLayer(l):
                        P.disc(l, x, y, r, did(cl, VIA, R.k_obstacle(n, VIA, l in self.outer, None)))
                drills.append((x, y, TO(t.GetDrillValue()) / 2))
            else:
                l = t.GetLayer()
                if l not in self.lname:
                    continue
                hw = TO(t.GetWidth()) / 2
                v = did(cl, TRACK, R.k_obstacle(n, TRACK, l in self.outer, None))
                if t.GetClass() == "PCB_ARC":
                    pts = arc_pts(t)
                    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                        P.seg(l, ax, ay, bx, by, hw, v)
                else:
                    P.seg(l, TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y), hw, v)
        for fi, fp in enumerate(self.fps):
            ref = fp.GetReference()
            gaps = pg.get(ref, {})
            for p in fp.Pads():
                n = NN.bare(p.GetNetname())
                cl = self.cl_of.get(uid(p), 0)
                cap = min((g for (na, nb), g in gaps.items() if n in (na, nb)), default=None) if n else None
                for l in self.cu:
                    if not p.IsOnLayer(l):
                        continue
                    if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) and hasattr(p, "FlashLayer") \
                            and not p.FlashLayer(l):
                        continue
                    k = R.k_obstacle(n, PAD, l in self.outer, cap)
                    v = did(cl, PAD, k, fi)
                    for pts in poly_list(p.GetEffectivePolygon(l, pcbnew.ERROR_INSIDE)):
                        P.poly(l, pts, v, pad=True)
                if p.HasHole():
                    q = p.GetPosition()
                    x, y = TO(q.x), TO(q.y)
                    ds = p.GetDrillSize()
                    dx, dy = TO(ds.x), TO(ds.y)
                    v = did(cl, PAD, 0.0, fi)
                    if abs(dx - dy) < 1e-3:
                        holes.disc(0, x, y, dx / 2, v)
                        drills.append((x, y, dx / 2))
                    else:
                        a = math.radians(p.GetOrientation().AsDegrees())
                        L, Wd = max(dx, dy), min(dx, dy)
                        ang = a if dx >= dy else a + math.pi / 2
                        hx, hy = (L - Wd) / 2 * math.cos(ang), -(L - Wd) / 2 * math.sin(ang)
                        holes.seg(0, x - hx, y - hy, x + hx, y + hy, Wd / 2, v)
                        drills.append((x - hx, y - hy, Wd / 2))
                        drills.append((x + hx, y + hy, Wd / 2))
        nd = len(self.did_rows)
        self.did_cl = np.array([r[0] for r in self.did_rows], np.int32)
        self.did_item = np.array([r[1] for r in self.did_rows], np.int8)
        self.did_k = np.array([r[2] for r in self.did_rows], float)
        self.did_fp = np.array([r[3] for r in self.did_rows], np.int32)
        self.cl_net = np.array([self.net_id(c["net"]) for c in self.clusters], np.int32)
        self.did_net = self.cl_net[self.did_cl]
        self.did_net[0] = -1
        self.ras = {l: P.render(l) for l in self.cu}
        self.hole = holes.render(0)                         # did of the pad whose hole it is
        dm = Painter(fr)
        for x, y, r in drills:
            dm.disc(0, x, y, r, 1)
        self.drill = dm.render(0, "L") > 0
        # board outline, rule areas, routing keep-outs
        om = Painter(fr)
        ps = pcbnew.SHAPE_POLY_SET()
        b.GetBoardPolygonOutlines(ps, False)
        for pts in poly_list(ps):
            om.poly(0, pts, 1)
        self.outside = om.render(0, "L") == 0
        tko, vko = Painter(fr), Painter(fr)
        areas = [z for z in b.Zones() if z.GetIsRuleArea()]
        for fp in self.fps:
            areas += [z for z in fp.Zones() if z.GetIsRuleArea()]
        for z in areas:
            for pts in poly_list(z.Outline()):
                for l in z.GetLayerSet().CuStack():
                    if z.GetDoNotAllowTracks() and l in self.lname:
                        tko.poly(l, pts, 1)
                if z.GetDoNotAllowVias():
                    vko.poly(0, pts, 1)
        self.route_keepouts = []
        if keepouts:
            try:
                import placement as PL
            except (Exception, SystemExit) as e:                # said, not swallowed: without them the map is kinder
                PL = None
                if not (isinstance(e, ModuleNotFoundError) and e.name == "placement"):   # no module: no keep-outs
                    log(f"  route keep-outs not loaded (placement: {type(e).__name__}: {e})")
            for box in getattr(PL, "ROUTE_KEEPOUTS", ()):
                x0, y0, x1, y1, side = box[:5]
                kx0, kx1 = fr.left + x0, fr.left + x1
                ky0, ky1 = fr.bottom - y1, fr.bottom - y0
                pts = np.array([(kx0, ky0), (kx1, ky0), (kx1, ky1), (kx0, ky1)])
                tko.poly(pcbnew.B_Cu if side == "B" else pcbnew.F_Cu, pts, 1)
                vko.poly(0, pts, 1)
                self.route_keepouts.append(box)
        self.tko = {l: tko.render(l, "L") > 0 for l in self.cu}
        self.vko = vko.render(0, "L") > 0
        log(f"  model: {len(self.clusters) - 1} copper clusters, {nd} draw ids, {len(self.cu)} layers at "
            f"{fr.W} x {fr.H} px ({res} mm) in {time.time() - t0:.1f} s")

    def net_id(self, n):
        if n not in self.net_ix:
            self.net_ix[n] = len(self.nets)
            self.nets.append(n)
        return self.net_ix[n]

    def _clusters(self, b):
        """KiCad's connectivity: each pad with the copper joined to it is a cluster; copper joined to no pad too."""
        b.BuildConnectivity()
        conn = b.GetConnectivity()
        self.nets, self.net_ix = [""], {"": 0}
        self.cl_of = {}
        self.clusters = [dict(net="", pads=[], via=False, anchors=[])]     # cluster 0: netless copper
        uid = lambda it: it.m_Uuid.AsString()           # noqa: E731

        def make(seed):
            k = len(self.clusters)
            c = dict(net=NN.bare(seed.GetNetname()), pads=[], via=False, anchors=[])
            self.clusters.append(c)
            for it in list(conn.GetConnectedItems(seed, 0)) + [seed]:
                u = uid(it)
                if u not in self.cl_of:
                    self.cl_of[u] = k
            return k
        for fp in b.GetFootprints():
            for p in fp.Pads():
                if p.GetNetCode() > 0 and uid(p) not in self.cl_of:
                    make(p)
        for t in b.GetTracks():
            if t.GetNetCode() > 0 and uid(t) not in self.cl_of:
                make(t)
        for z in b.Zones():
            if not z.GetIsRuleArea() and z.GetNetCode() > 0 and uid(z) not in self.cl_of:
                make(z)
        for fp in b.GetFootprints():
            for p in fp.Pads():
                k = self.cl_of.get(uid(p))
                if k is None:
                    continue
                q = p.GetPosition()
                lays = [l for l in (pcbnew.F_Cu, pcbnew.B_Cu) if p.IsOnLayer(l)]
                c = self.clusters[k]
                c["pads"].append(dict(ref=fp.GetReference(), pin=p.GetNumber(), x=TO(q.x), y=TO(q.y), layers=lays,
                                      tht=p.HasHole()))
                c["anchors"].append((TO(q.x), TO(q.y)))
                if p.HasHole():
                    c["via"] = True
        for t in b.GetTracks():
            k = self.cl_of.get(uid(t))
            if k is None:
                continue
            c = self.clusters[k]
            if t.GetClass() == "PCB_VIA":
                c["via"] = True
                c["anchors"].append((TO(t.GetPosition().x), TO(t.GetPosition().y)))
            else:
                for q in (t.GetStart(), t.GetEnd()):
                    c["anchors"].append((TO(q.x), TO(q.y)))


# ------------------------------------------------------------------------------------------------ the analysis
class Analysis:
    def __init__(self, model, stage="B", log=print):
        self.M, self.R, self.log = model, model.R, log
        self.stage = stage
        self.res = model.fr.res
        self._edt, self._lut, self._vok = {}, {}, {}

    # -- obstacles
    def radius_lut(self, mover, rule, purpose, layer, extra=0.0):
        """Radius (pixels) every draw id keeps from a track centre (purpose 'track') or a via centre ('via') of net
        `mover` on `layer` (None: a generic net of `rule`, every net's copper an obstacle); 0: no obstacle."""
        M, R = self.M, self.R
        hv = bool(mover and rule["hv"])
        size = rule["w"] if purpose == "track" else rule["vd"]
        key = (mover if hv else None, rule["c"], size, purpose, layer, extra)
        lut = self._lut.get(key)
        if lut is None:
            add = size / 2 + CFG["router_margin"] + extra
            if hv:                                           # exact pairs (voltage spacing, the part's own pin gap)
                outer = layer in M.outer
                pgs = R.part_gaps()
                lut = np.zeros(len(M.did_k))
                for d in range(1, len(lut)):
                    item = int(M.did_item[d])
                    m = M.nets[M.did_net[d]] if M.did_net[d] >= 0 else ""
                    cap = None
                    fp = int(M.did_fp[d])
                    if item == PAD and fp >= 0:
                        cap = pgs.get(M.fps[fp].GetReference(), {}).get(tuple(sorted((mover, m))))
                    lut[d] = (R.pair(mover, m, item, outer, cap) + add) / self.res
            else:
                lut = (np.maximum(rule["c"], M.did_k) + add) / self.res
            lut[0] = 0.0
            if purpose == "via" and layer in R.planes:
                lut[M.did_item == ZONE] = 0.0                # a via through a plane gets an antipad
            self._lut[key] = lut
        if mover:
            lut = np.where(M.did_net == M.net_ix.get(mover, -2), 0.0, lut)     # own copper
        return lut

    def blocked(self, sl, layer, mover, rule, purpose, extra=0.0):
        """Bool window: where the track centre (or via centre) of net `mover` may not go on `layer` (window `sl`,
        computed on a window grown by the largest radius so copper outside it counts)."""
        M, R = self.M, self.R
        fr = M.fr
        add = (rule["w"] if purpose == "track" else rule["vd"]) / 2
        lut = self.radius_lut(mover, rule, purpose, layer, extra)
        e = (R.edge + add + extra) / self.res
        hc = (R.hole_clr + add + extra) / self.res
        rt = max((add + extra) / self.res, 0.5)
        pad = int(math.ceil(max(float(lut.max()), e, hc, rt))) + 1
        i0, i1 = max(0, sl[0].start - pad), min(fr.H, sl[0].stop + pad)
        j0, j1 = max(0, sl[1].start - pad), min(fr.W, sl[1].stop + pad)
        ras = M.ras[layer][i0:i1, j0:j1]
        rad = lut * (np.bincount(ras.ravel(), minlength=len(lut))[:len(lut)] > 0)       # draw ids in this window
        blk = np.zeros(ras.shape, bool)
        for r in np.unique(rad[rad > 0]):
            blk |= near((rad == r)[ras], float(r))
        # board edge, pad holes (other nets'), keep-outs
        blk |= near(M.outside[i0:i1, j0:j1], e)
        ho = M.hole[i0:i1, j0:j1]
        hm = ho != 0
        if mover:
            hm &= M.did_net[ho] != M.net_ix.get(mover, -2)
        blk |= near(hm, hc)
        if purpose == "track":
            blk |= near(M.tko[layer][i0:i1, j0:j1], rt)
        oi, oj = sl[0].start - i0, sl[1].start - j0
        return blk[oi:oi + (sl[0].stop - sl[0].start), oj:oj + (sl[1].stop - sl[1].start)]

    def via_ok(self, sl, mover, rule, extra=0.0):
        """Bool window: where a through via of `mover` (rule's via) can go: clear of other copper on every layer, the
        hole-to-hole rule from every drill, out of via keep-outs, off its own pads (no via-in-pad). The map of a
        generic net (mover None) is made once for the whole board per via and clearance."""
        if mover is None:
            fr = self.M.fr
            key = (rule["c"], rule["vd"], rule["vdr"], extra)
            if key not in self._vok:
                self._vok[key] = self._via_ok((slice(0, fr.H), slice(0, fr.W)), None, rule, extra)
            return self._vok[key][sl]
        return self._via_ok(sl, mover, rule, extra)

    def _via_ok(self, sl, mover, rule, extra=0.0):
        M, R = self.M, self.R
        blk = np.zeros((sl[0].stop - sl[0].start, sl[1].stop - sl[1].start), bool)
        for l in M.cu:
            blk |= self.blocked(sl, l, mover, rule, "via", extra)
        vr = rule["vd"] / 2
        fr = M.fr
        g = (R.h2h + rule["vdr"] / 2 + extra) / self.res
        rv = (vr + CFG["via_pad_margin"]) / self.res
        pad = int(math.ceil(max(g, rv))) + 1
        i0, i1 = max(0, sl[0].start - pad), min(fr.H, sl[0].stop + pad)
        j0, j1 = max(0, sl[1].start - pad), min(fr.W, sl[1].stop + pad)
        oi, oj = sl[0].start - i0, sl[1].start - j0
        hh, ww = blk.shape

        def cut(a):
            return a[oi:oi + hh, oj:oj + ww]
        blk |= cut(near(M.drill[i0:i1, j0:j1], g))
        blk |= cut(near(M.vko[i0:i1, j0:j1], max((vr + extra) / self.res, 0.5)))
        if mover:                                            # own pads: no via in them
            own_pad = (M.did_net == M.net_ix.get(mover, -2)) & (M.did_item == PAD)
            own = np.zeros((i1 - i0, j1 - j0), bool)
            for l in M.cu:
                own |= own_pad[M.ras[l][i0:i1, j0:j1]]
            blk |= cut(near(own, rv))
        return ~blk

    # -- one net, in one window
    def solve_window(self, net, rule, sl, clusters):
        """Local analysis of net `net` in window `sl` (own copper passable, other copper grown by the pair clearance):
        returns (union edges [(a, b)] between clusters, layer components and via-site blobs; {layer: labels}; the via
        site mask; the via-site blob labels)."""
        M = self.M
        mv = M.net_ix.get(net, -2)
        edges = []
        labs = {}
        for l in rule["layers"]:
            ras = M.ras[l][sl]
            own = M.did_net[ras] == mv
            free = ~self.blocked(sl, l, net, rule, "track") | own
            lab, n = label(free)
            labs[l] = lab
        vok = self.via_ok(sl, net, rule)
        vlab, nv = label(vok)
        if nv:
            flat = vlab.ravel()
            u, first = np.unique(flat, return_index=True)
            sel = u > 0
            u, first = u[sel], first[sel]
            for l, lab in labs.items():
                g = lab.ravel()[first]
                for vb, lb in zip(u[g > 0], g[g > 0]):
                    edges.append((("v", int(vb)), ("L", l, int(lb))))
        # clusters: their copper on the routing layers, and on the plane layers (a via in its island joins it)
        for k in clusters:
            for l, lab in labs.items():
                cm = M.did_cl[M.ras[l][sl]] == k
                if cm.any():
                    for lb in np.unique(lab[cm]):
                        if lb:
                            edges.append((("c", k), ("L", l, int(lb))))
            for l in M.cu:
                if l in labs:
                    continue
                cm = M.did_cl[M.ras[l][sl]] == k
                if cm.any() and nv:
                    for vb in np.unique(vlab[cm]):
                        if vb:
                            edges.append((("c", k), ("v", int(vb))))
        return edges, labs, vok, vlab

    def escape(self, k, rule, sl, labs, vok):
        """mm from cluster k's pads to the nearest via site through its own-layer free space (None: none in the
        window), and whether that free space reaches the window's edge."""
        M = self.M
        best, open_edge = None, False
        for l, lab in labs.items():
            cm = M.did_cl[M.ras[l][sl]] == k
            if not cm.any():
                continue
            ids = np.unique(lab[cm])
            ids = ids[ids > 0]
            if not len(ids):
                continue
            region = np.isin(lab, ids)
            if region[0].any() or region[-1].any() or region[:, 0].any() or region[:, -1].any():
                open_edge = True
            s = geodesic(region, cm, vok & region, int((CFG["far_mm"] + CFG["margin"]) / self.res))
            if s is not None:
                d = s * self.res
                best = d if best is None else min(best, d)
        return best, open_edge

    # -- shared maps for long nets
    def shared(self, rule):
        """Free space and via sites over the whole board for a generic net of `rule` (all copper an obstacle), joined
        across layers: ({layer: labels}, via labels, {node: 3D component})."""
        key = (rule["w"], rule["c"], rule["vd"], rule["vdr"], rule["layers"])
        if key in self._edt:
            return self._edt[key]
        t0 = time.time()
        fr = self.M.fr
        sl = (slice(0, fr.H), slice(0, fr.W))
        labs = {}
        for l in rule["layers"]:
            free = ~self.blocked(sl, l, None, rule, "track")
            labs[l] = label(free)[0]
        vok = self.via_ok(sl, None, rule)
        vlab, nv = label(vok)
        d = DSU()
        if nv:
            u, first = np.unique(vlab.ravel(), return_index=True)
            sel = u > 0
            u, first = u[sel], first[sel]
            for l, lab in labs.items():
                g = lab.ravel()[first]
                for vb, lb in zip(u[g > 0], g[g > 0]):
                    d.union(("v", int(vb)), ("L", l, int(lb)))
        out = (labs, vlab, d)
        self._edt[key] = out
        self.log(f"  shared map {rule['kind']} w {rule['w']} c {rule['c']} via {rule['vd']} on "
                 f"{len(rule['layers'])} layers: {time.time() - t0:.1f} s")
        return out

    def cluster_windows(self, c):
        """Windows (pixel slices) round a cluster's pads, vias and track ends, merged where they overlap."""
        fr = self.M.fr
        m = CFG["margin"]
        boxes = []
        for x, y in c["anchors"]:
            boxes.append([x - m, y - m, x + m, y + m])
        merged = []
        for bx in sorted(boxes):
            for mb in merged:
                if bx[0] <= mb[2] and mb[0] <= bx[2] and bx[1] <= mb[3] and mb[1] <= bx[3]:
                    mb[0], mb[1], mb[2], mb[3] = min(mb[0], bx[0]), min(mb[1], bx[1]), max(mb[2], bx[2]), max(mb[3], bx[3])
                    break
            else:
                merged.append(list(bx))
        return [fr.win(*mb) for mb in merged]

    def net(self, net, cls_ids):
        """Analyse one net: its clusters' groups (one group = joinable), and each pad cluster's escape."""
        M = self.M
        rule = self.R.rule(net)
        fr = M.fr
        pads = [k for k in cls_ids if M.clusters[k]["pads"]]
        xs = [a[0] for k in pads for a in M.clusters[k]["anchors"]]
        ys = [a[1] for k in pads for a in M.clusters[k]["anchors"]]
        wp = CFG["window_pad"]
        bx = (min(xs) - wp, min(ys) - wp, max(xs) + wp, max(ys) + wp)
        area = (bx[2] - bx[0]) * (bx[3] - bx[1])
        d = DSU()
        esc = {}
        mode = "private" if rule["hv"] or area <= CFG["private_mm2"] else "shared"
        if mode == "private":
            sl = fr.win(*bx)
            edges, labs, vok, vlab = self.solve_window(net, rule, sl, cls_ids)
            for a, b in edges:
                d.union(a, b)
            for k in pads:
                if not M.clusters[k]["via"]:
                    esc[k] = self.escape(k, rule, sl, labs, vok)
        else:
            glabs, gvlab, gd = self.shared(rule)
            for k in cls_ids:
                c = M.clusters[k]
                if not c["anchors"]:
                    continue
                for wi, sl in enumerate(self.cluster_windows(c)):
                    edges, labs, vok, vlab = self.solve_window(net, rule, sl, cls_ids)
                    tag = (k, wi)
                    for a, b in edges:
                        d.union(tag + a if a[0] != "c" else a, tag + b if b[0] != "c" else b)
                    for l, lab in labs.items():
                        g = glabs[l][sl]
                        both = (lab > 0) & (g > 0)
                        if both.any():
                            pairs = np.unique(np.stack((lab[both], g[both]), 1), axis=0)
                            for lb, gb in pairs:
                                d.union(tag + ("L", l, int(lb)), ("G", gd.find(("L", l, int(gb)))))
                    if k in pads and not c["via"]:
                        e, open_edge = self.escape(k, rule, sl, labs, vok)
                        if e is None:
                            gv = gvlab[sl] > 0
                            if gv.any():
                                e = self.escape(k, rule, sl, labs, gv)[0]
                        e0, o0 = esc.get(k, (None, False))
                        esc[k] = (e if e0 is None else e0 if e is None else min(e, e0), open_edge or o0)
        groups = {}
        for k in pads:
            groups.setdefault(d.find(("c", k)), []).append(k)
        tight = {k for k, (e, _o) in esc.items() if e is not None and e <= CFG["far_mm"] and self.tight(net, rule, k)}
        return dict(net=net, rule=rule, mode=mode, groups=list(groups.values()), esc=esc, tight=tight)

    def tight(self, net, rule, k):
        """True when cluster k's via escape has less than CFG tight_mm to spare: with every clearance grown by it, no
        via site is left in reach of its pads on their own layer."""
        M = self.M
        c = M.clusters[k]
        x = CFG["tight_mm"]
        if x <= 0:
            return False
        lays = [l for l in rule["layers"] if any(l in p["layers"] for p in c["pads"])]
        mv = M.net_ix.get(net, -2)
        for sl in self.cluster_windows(c):
            labs = {}
            for l in lays:
                own = M.did_net[M.ras[l][sl]] == mv
                labs[l] = label(~self.blocked(sl, l, net, rule, "track", x) | own)[0]
            if self.escape(k, rule, sl, labs, self.via_ok(sl, net, rule, x))[0] is not None:
                return False
        return True

    def run(self):
        M, R = self.M, self.R
        by_net = {}
        for k, c in enumerate(M.clusters):
            if k and c["net"]:
                by_net.setdefault(c["net"], []).append(k)
        todo, skipped = [], dict(gnd=0, stage=[], single=0)
        for n, ks in sorted(by_net.items()):
            pk = [k for k in ks if M.clusters[k]["pads"]]
            if len(pk) < 2 or n.startswith("unconnected-"):
                skipped["single"] += 1
                continue
            if n in R.gnd:
                skipped["gnd"] = len(pk)
                continue
            if self.stage == "A" and n in R.stage_skip:
                skipped["stage"].append(n)
                continue
            todo.append(n)
        res = []
        t0 = time.time()
        for i, n in enumerate(todo):
            res.append(self.net(n, by_net[n]))
            if (i + 1) % 50 == 0:
                self.log(f"  {i + 1} of {len(todo)} nets ({time.time() - t0:.0f} s)")
        return res, skipped, by_net


# ------------------------------------------------------------------------------------------------ congestion
def box_filter(a, k):
    if k <= 1:
        return a
    c = np.cumsum(np.cumsum(np.pad(a, ((1, 0), (1, 0))), 0), 1)
    H, W = a.shape
    r = k // 2
    y0 = np.clip(np.arange(H) - r, 0, H)
    y1 = np.clip(np.arange(H) + r + 1, 0, H)
    x0 = np.clip(np.arange(W) - r, 0, W)
    x1 = np.clip(np.arange(W) + r + 1, 0, W)
    s = c[y1][:, x1] - c[y0][:, x1] - c[y1][:, x0] + c[y0][:, x0]
    return s / ((y1 - y0)[:, None] * (x1 - x0)[None, :])


def mst_edges(M, ks):
    """Prim's tree over the clusters (distance: nearest anchors), as [(x0, y0, x1, y1)] KiCad mm."""
    pts = [np.array(M.clusters[k]["anchors"]) for k in ks]
    if len(pts) < 2:
        return []
    inn = {0}
    best = {}
    out = []

    def closest(a, b):
        dd = ((pts[a][:, None, :] - pts[b][None, :, :]) ** 2).sum(-1)
        i, j = np.unravel_index(np.argmin(dd), dd.shape)
        return float(dd[i, j]), tuple(pts[a][i]), tuple(pts[b][j])
    for j in range(1, len(pts)):
        best[j] = closest(0, j)
    while len(inn) < len(pts):
        j = min(best, key=lambda q: best[q][0])
        dd, pa, pb = best.pop(j)
        out.append((pa[0], pa[1], pb[0], pb[1]))
        inn.add(j)
        for q in best:
            nd = closest(j, q)
            if nd[0] < best[q][0]:
                best[q] = nd
    return out


def congestion(A, results, by_net):
    """Wiring demand against free room, per direction (RUDY that knows the obstacles). Room: no copper within the
    default clearance, per routing layer, weighted by the layer's direction (inner layers 1 in theirs, the outer layers
    CFG outer_weight split over both: they carry the parts and the fan-out). Each open connection (an edge of its net's
    minimum spanning tree over the clusters) spreads its length over its box (at least CFG min_box_mm a side) in
    proportion to the room there, so a box with little room gets a high demand per unit of room and a cell with none
    gets none. Ratio: the room-weighted demand over CFG smooth_mm against what the room holds (util / pitch tracks per
    mm per layer); hot spots where it passes CFG ratio_limit (1 mm2 or more)."""
    M = A.M
    fr = M.fr
    R = M.R
    C = CFG["cell"]
    f = max(1, int(round(C / fr.res)))
    ny, nx = fr.H // f, fr.W // f
    try:
        st = R.PP.stack()
        direction = {st["canon"][k]: v for k, v in st.get("direction", {}).items()}
    except Exception:
        direction = {}
    inner = [l for l in R.route if l not in M.outer]
    phiH, phiV = np.zeros((ny, nx)), np.zeros((ny, nx))
    wH = wV = 0.0
    c0 = 0.13 / fr.res
    for l in R.route:
        room = ~near(M.ras[l] != 0, c0) & ~M.outside
        frac = room[:ny * f, :nx * f].reshape(ny, f, nx, f).mean(axis=(1, 3))
        if l in M.outer and inner:
            wh = wv = CFG["outer_weight"] / 2
        elif direction.get(l) == "horizontal":
            wh, wv = 1.0, 0.0
        elif direction.get(l) == "vertical":
            wh, wv = 0.0, 1.0
        else:
            wh = wv = 0.5
        phiH += wh * frac
        phiV += wv * frac
        wH, wV = wH + wh, wV + wv
    phiH /= max(wH, 1e-9)                                  # share of the full room, per direction (0..1)
    phiV /= max(wV, 1e-9)
    full = CFG["util"] / CFG["pitch"]                      # tracks per mm per layer-direction, with full room
    capH, capV = full * max(wH, 1e-9), full * max(wV, 1e-9)

    def integral(a):
        return np.pad(np.cumsum(np.cumsum(a, 0), 1), ((1, 0), (1, 0)))
    IH, IV = integral(phiH), integral(phiV)
    dH, dV = np.zeros((ny + 1, nx + 1)), np.zeros((ny + 1, nx + 1))
    edges = []
    half = max(CFG["min_box_mm"], C) / 2
    for r in results:
        for x0, y0, x1, y1 in mst_edges(M, [k for k in by_net[r["net"]] if M.clusters[k]["pads"]]):
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            bx0, bx1 = min(min(x0, x1), cx - half), max(max(x0, x1), cx + half)
            by0, by1 = min(min(y0, y1), cy - half), max(max(y0, y1), cy + half)
            j0, j1 = max(0, int((bx0 - fr.x0) / C)), min(nx - 1, int((bx1 - fr.x0) / C))
            i0, i1 = max(0, int((by0 - fr.y0) / C)), min(ny - 1, int((by1 - fr.y0) / C))
            if i1 < i0 or j1 < j0:
                continue
            for D, I, L in ((dH, IH, abs(x1 - x0)), (dV, IV, abs(y1 - y0))):
                room = (I[i1 + 1, j1 + 1] - I[i0, j1 + 1] - I[i1 + 1, j0] + I[i0, j0]) * C * C
                v = L / max(room, 0.05 * C * C)             # mm of wire per mm2 of room in its box
                D[i0, j0] += v
                D[i0, j1 + 1] -= v
                D[i1 + 1, j0] -= v
                D[i1 + 1, j1 + 1] += v
            edges.append((r["net"], i0, i1, j0, j1))
    DH = np.cumsum(np.cumsum(dH, 0), 1)[:ny, :nx]
    DV = np.cumsum(np.cumsum(dV, 0), 1)[:ny, :nx]
    ks = int(round(CFG["smooth_mm"] / C)) | 1
    bH, bV = box_filter(phiH, ks), box_filter(phiV, ks)
    rH = np.where(bH > 1e-3, box_filter(DH * phiH, ks) / np.maximum(bH, 1e-3) / capH, 0.0)
    rV = np.where(bV > 1e-3, box_filter(DV * phiV, ks) / np.maximum(bV, 1e-3) / capV, 0.0)
    ratio = np.maximum(rH, rV)
    inside = ~(M.outside[:ny * f, :nx * f].reshape(ny, f, nx, f).mean(axis=(1, 3)) > 0.5)
    ratio[~inside] = 0.0
    vals = ratio[inside]
    def regions(limit):
        lab, n = label(ratio > limit)
        out = []
        for i in range(1, n + 1):
            m = lab == i
            cells = int(m.sum())
            if cells * C * C < 1.0:
                continue
            ii, jj = np.nonzero(m)
            x, y = fr.xy((jj.mean() + 0.5) * f - 0.5, (ii.mean() + 0.5) * f - 0.5)
            hi0, hi1, hj0, hj1 = ii.min(), ii.max(), jj.min(), jj.max()
            nets = sorted({e[0] for e in edges if e[1] <= hi1 and e[2] >= hi0 and e[3] <= hj1 and e[4] >= hj0})
            out.append(dict(at=fr.bf(x, y), area_mm2=round(cells * C * C, 1), max_ratio=round(float(ratio[m].max()), 2),
                            dir="H" if rH[m].max() >= rV[m].max() else "V", nets=len(nets), some=nets[:8]))
        return sorted(out, key=lambda h: -h["max_ratio"])
    hots = regions(CFG["ratio_limit"])
    dense = [h for h in regions(CFG["dense_ratio"] * CFG["ratio_limit"]) if h["max_ratio"] <= CFG["ratio_limit"]]
    return dict(ratio=ratio, f=f, p95=round(float(np.percentile(vals, 95)), 3) if vals.size else 0.0,
                max=round(float(vals.max()), 3) if vals.size else 0.0, hot_spots=hots, dense=dense[:10],
                edges=len(edges))


# ------------------------------------------------------------------------------------------------ report
def pad_name(p):
    return f"{p['ref']}.{p['pin']}"


def summarise(A, results, skipped, cong):
    """Per net and per pin: blocked nets (the largest joinable group is the net; the rest are cut off), boxed-in pins (cut
    off with no via site in reach), pins with no via escape (top_only), a far one or a tight one (lost with CFG tight_mm
    more clearance), and a line per fanned IC."""
    M = A.M
    fr = M.fr
    blocked, boxed, walled, far, tight, per_pad = [], [], [], [], [], {}
    for r in results:
        rule = r["rule"]

        def noesc(k):
            return not M.clusters[k]["via"] and r["esc"].get(k, (0, 0))[0] is None
        # the net is its largest group; on a tie, the group that can still leave by a via
        groups = sorted(r["groups"], key=lambda g: (-sum(len(M.clusters[k]["pads"]) for k in g), sum(map(noesc, g))))
        for g in groups:
            for k in g:
                for p in M.clusters[k]["pads"]:
                    per_pad[(p["ref"], p["pin"])] = dict(net=r["net"], status="ok", cluster=k)
        if len(groups) > 1:
            gl = []
            for g in groups:
                ps = [p for k in g for p in M.clusters[k]["pads"]]
                xs = [p["x"] for p in ps]
                ys = [p["y"] for p in ps]
                gl.append(dict(pads=[pad_name(p) for p in ps][:12], n_pads=len(ps),
                               at=fr.bf(sum(xs) / len(xs), sum(ys) / len(ys)), clusters=g))
            gaps = []
            main = [a for k in groups[0] for a in M.clusters[k]["anchors"]]
            for g in groups[1:]:
                other = [a for k in g for a in M.clusters[k]["anchors"]]
                pa, pb = min(((a, b) for a in main for b in other),
                             key=lambda ab: math.hypot(ab[0][0] - ab[1][0], ab[0][1] - ab[1][1]))
                gaps.append([fr.bf(*pa), fr.bf(*pb)])
            blocked.append(dict(net=r["net"], cls=rule["cls"], kind=rule["kind"],
                                layers=[M.lname[l] for l in rule["layers"]],
                                groups=gl, gaps=gaps, mode=r["mode"]))
            for g in groups[1:]:
                for k in g:
                    for p in M.clusters[k]["pads"]:
                        row = per_pad[(p["ref"], p["pin"])]
                        if noesc(k):
                            row["status"] = "boxed"
                            boxed.append(dict(pad=pad_name(p), net=r["net"], at=fr.bf(p["x"], p["y"]),
                                              reach="window edge" if r["esc"][k][1] else "enclosed"))
                        else:
                            row["status"] = "blocked"
        for k, (e, open_edge) in r["esc"].items():
            for p in M.clusters[k]["pads"]:
                row = per_pad[(p["ref"], p["pin"])]
                row["escape_mm"] = None if e is None else round(e, 2)
                if row["status"] in ("blocked", "boxed"):
                    continue
                at = fr.bf(p["x"], p["y"])
                if e is None:
                    row["status"] = "top_only"
                    walled.append(dict(pad=pad_name(p), net=r["net"], at=at,
                                       reach="window edge" if open_edge else "enclosed"))
                elif e > CFG["far_mm"]:
                    row["status"] = "far"
                    far.append(dict(pad=pad_name(p), net=r["net"], at=at, escape_mm=round(e, 2)))
                elif k in r.get("tight", ()):
                    row["status"] = "tight"
                    tight.append(dict(pad=pad_name(p), net=r["net"], at=at, escape_mm=round(e, 2)))
                else:
                    row["status"] = "escape"
        for k in [k for g in groups for k in g]:
            if M.clusters[k]["via"]:
                for p in M.clusters[k]["pads"]:
                    if per_pad[(p["ref"], p["pin"])]["status"] == "ok":
                        per_pad[(p["ref"], p["pin"])]["status"] = "via"
    ics = []
    try:
        import fanout_ic
        fan = fanout_ic.fan_parts(M.b)
    except Exception:
        fan = []
    for fp in fan:
        ref = fp.GetReference()
        st = {}
        for p in fp.Pads():
            row = per_pad.get((ref, p.GetNumber()))
            if row:
                st[row["status"]] = st.get(row["status"], 0) + 1
        bad = [f"{p.GetNumber()} {per_pad[(ref, p.GetNumber())]['net']} {per_pad[(ref, p.GetNumber())]['status']}"
               for p in fp.Pads()
               if per_pad.get((ref, p.GetNumber()), {}).get("status") in ("blocked", "boxed", "top_only", "far", "tight")]
        q = fp.GetPosition()
        ics.append(dict(ref=ref, at=fr.bf(TO(q.x), TO(q.y)), pins=st, problems=bad))
    ics.sort(key=lambda d: -len(d["problems"]))
    return blocked, boxed, walled, far, tight, per_pad, ics


def draw_map(A, results, per_pad, blocked, cong, out):
    M = A.M
    fr = M.fr
    s = CFG["png_px_mm"]
    W, H = int((fr.right - fr.left) * s) + 1, int((fr.bottom - fr.top) * s) + 1
    f = max(1, int(round(1 / (s * fr.res))))
    base = np.full((fr.H, fr.W, 3), 255, np.uint8)
    l1 = M.ras.get(pcbnew.F_Cu)
    if l1 is not None:
        base[l1 != 0] = (205, 205, 205)
        base[(l1 != 0) & (M.did_item[l1] == PAD)] = (150, 150, 150)
    base[M.outside] = (235, 235, 235)
    img = Image.fromarray(base[::f, ::f]).resize((W, H), Image.NEAREST)
    ratio = cong["ratio"]
    rr = np.clip(ratio, 0, 2)
    ov = np.zeros(rr.shape + (4,), np.uint8)
    lim = CFG["ratio_limit"]
    lo = 0.35 * lim
    ov[..., 0] = 255
    ov[..., 1] = (230 * np.clip((1.2 * lim - rr) / (0.5 * lim), 0, 1)).astype(np.uint8)     # yellow to red at the limit
    ov[..., 2] = 0
    ov[..., 3] = np.where(rr > lo, np.clip((rr - lo) / lim * 200 + 30, 30, 170), 0).astype(np.uint8)
    cs = CFG["cell"] * s
    ovi = Image.fromarray(ov, "RGBA").resize((int(ratio.shape[1] * cs), int(ratio.shape[0] * cs)), Image.NEAREST)
    canvas = img.convert("RGBA")
    ox, oy = int((fr.x0 - fr.left) * s), int((fr.y0 - fr.top) * s)
    canvas.alpha_composite(ovi.crop((max(0, -ox), max(0, -oy), max(0, -ox) + W, max(0, -oy) + H)), (max(0, ox), max(0, oy)))
    d = ImageDraw.Draw(canvas)

    def P(x, y):
        return (x - fr.left) * s, (y - fr.top) * s
    for (ref, pin), row in per_pad.items():
        fp = M.b.FindFootprintByReference(ref)
        pp = next((p for p in fp.Pads() if p.GetNumber() == pin), None) if fp else None
        if pp is None:
            continue
        x, y = P(TO(pp.GetPosition().x), TO(pp.GetPosition().y))
        if row["status"] in ("blocked", "boxed"):
            d.ellipse([x - 7, y - 7, x + 7, y + 7], outline=(220, 0, 0, 255), width=3)
        elif row["status"] in ("top_only", "far", "tight"):
            d.ellipse([x - 5, y - 5, x + 5, y + 5], outline=(230, 140, 0, 255), width=2)
    for bl in blocked:
        for (ax, ay), (bx, by) in bl["gaps"]:
            ka, kb = (fr.left + ax, fr.bottom - ay), (fr.left + bx, fr.bottom - by)
            d.line([P(*ka), P(*kb)], fill=(200, 0, 200, 255), width=2)
            d.text((P(*kb)[0] + 6, P(*kb)[1] - 6), bl["net"], fill=(160, 0, 160, 255))
    d.text((6, H - 40), "red ring: blocked or boxed-in pin (no path to the rest of its net)   amber ring: no via escape, "
                        "far or tight escape",
           fill=(0, 0, 0, 255))
    d.text((6, H - 24), "magenta: gap a blocked net cannot cross   yellow to red: wiring demand / free room from 0.35 "
                        "(red: over 1)",
           fill=(0, 0, 0, 255))
    canvas.convert("RGB").save(os.path.join(out, "routability.png"))


def draw_crops(A, per_pad, ics, out):
    M = A.M
    fr = M.fr
    s = CFG["crop_px_mm"]
    paths = []
    colors = {"via": (0, 150, 0), "escape": (40, 110, 230), "far": (240, 150, 0), "top_only": (240, 150, 0),
              "tight": (200, 170, 0),
              "blocked": (220, 0, 0), "boxed": (150, 0, 0), "ok": (120, 120, 120)}
    shared = next((v for k, v in A._edt.items() if pcbnew.F_Cu in k[4] and len(k[4]) > 2), None)
    for ic in ics:
        fp = M.b.FindFootprintByReference(ic["ref"])
        bb = fp.GetBoundingBox(False)
        m = CFG["crop_pad"]
        x0, y0, x1, y1 = TO(bb.GetLeft()) - m, TO(bb.GetTop()) - m, TO(bb.GetRight()) + m, TO(bb.GetBottom()) + m
        sl = fr.win(x0, y0, x1, y1)
        ras = M.ras[pcbnew.F_Cu][sl] if not fp.IsFlipped() else M.ras[pcbnew.B_Cu][sl]
        h, w = ras.shape
        rgb = np.full((h, w, 3), 255, np.uint8)
        if shared is not None:
            lab = shared[0].get(pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu)
            if lab is not None:
                rgb[lab[sl] > 0] = (225, 245, 225)
            rgb[shared[1][sl] > 0] = (205, 225, 250)
        rgb[ras != 0] = (190, 190, 190)
        rgb[(ras != 0) & (M.did_item[ras] == VIA)] = (90, 90, 90)
        for (ref, pin), row in per_pad.items():
            if ref != ic["ref"]:
                continue
            cm = M.did_cl[ras] == row["cluster"]
            cm &= M.did_item[ras] == PAD
            rgb[cm] = colors.get(row["status"], (120, 120, 120))
        img = Image.fromarray(rgb).resize((int(w * s * fr.res), int(h * s * fr.res)), Image.NEAREST)
        d = ImageDraw.Draw(img)
        d.text((4, 4), f"{ic['ref']}: " + ", ".join(f"{k} {v}" for k, v in sorted(ic["pins"].items())), fill=(0, 0, 0))
        d.text((4, 18), "green via | blue via site near | amber far / top only | olive tight | red blocked; light green "
                        "free L1, "
                        "light blue via sites", fill=(0, 0, 0))
        p = os.path.join(out, f"routability_{ic['ref']}.png")
        img.save(p)
        paths.append(p)
    return paths


def detect_stage(b, rules):
    planes = set(getattr(rules, "planes", ()))
    for z in b.Zones():
        if not z.GetIsRuleArea() and NN.bare(z.GetNetname()) not in rules.gnd and \
                any(l in planes or l in (pcbnew.F_Cu, pcbnew.B_Cu) for l in z.GetLayerSet().CuStack()):
            return "B"
    return "A"


def analyse(b, out, rules=None, stage=None, res=None, images=True, log=print, keep=None):
    """Run the check on a loaded board; writes <out>/routability.json (+ images). Returns the report dict (`keep`, a
    dict, also gets the model, the analysis, the per-pin rows and the congestion maps, for tests and studies)."""
    t0 = time.time()
    os.makedirs(out, exist_ok=True)
    rules = rules or BoardRules(b)
    stage = stage or detect_stage(b, rules)
    M = Model(b, rules, res or CFG["res"], keepouts=CFG["route_keepouts"], log=log)
    A = Analysis(M, stage, log=log)
    results, skipped, by_net = A.run()
    cong = congestion(A, results, by_net)
    blocked, boxed, walled, far, tight, per_pad, ics = summarise(A, results, skipped, cong)
    rep = dict(board=os.path.basename(b.GetFileName()), stage=stage, res_mm=M.fr.res,
               verdict="FAIL" if blocked else "PASS",
               counts=dict(nets=len(results), blocked=len(blocked),
                           blocked_pins=sum(1 for r in per_pad.values() if r["status"] in ("blocked", "boxed")),
                           boxed=len(boxed), top_only=len(walled), far=len(far), tight=len(tight),
                           gnd_clusters=skipped["gnd"],
                           stage_skipped=len(skipped["stage"])),
               blocked=blocked, boxed=boxed, top_only=walled, far=far, tight=tight,
               congestion=dict(p95=cong["p95"], max=cong["max"], hot_spots=cong["hot_spots"][:40], dense=cong["dense"],
                               connections=cong["edges"]),
               ics=ics, stage_skipped=skipped["stage"], config={k: v for k, v in CFG.items()},
               route_keepouts=M.route_keepouts)
    if images:
        draw_map(A, results, per_pad, blocked, cong, out)
        rep["crops"] = [os.path.basename(p) for p in draw_crops(A, per_pad, ics, out)]
    rep["runtime_s"] = round(time.time() - t0, 1)
    rep["pins"] = {f"{r}.{p}": v["status"] for (r, p), v in sorted(per_pad.items())}
    json.dump(rep, open(os.path.join(out, "routability.json"), "w"), indent=1)
    if keep is not None:
        keep.update(M=M, A=A, results=results, per_pad=per_pad, cong=cong, by_net=by_net)
    return rep


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("pcb")
    ap.add_argument("--out", default=None)
    ap.add_argument("--stage", choices=("A", "B"), default=None)
    ap.add_argument("--res", type=float, default=None)
    ap.add_argument("--no-images", action="store_true")
    a = ap.parse_args()
    from kio import load_board
    b = load_board(a.pcb)
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.pcb)), "routability")
    rep = analyse(b, out, stage=a.stage, res=a.res, images=not a.no_images)
    c = rep["counts"]
    print(f"routability ({rep['stage']}): {c['nets']} nets to join, {c['blocked']} BLOCKED "
          f"({c['blocked_pins']} pins cut off, {c['boxed']} boxed in), {c['top_only']} pins with no via escape, "
          f"{c['far']} far and {c['tight']} tight escapes; "
          f"congestion p95 {rep['congestion']['p95']} max {rep['congestion']['max']}, "
          f"{len(rep['congestion']['hot_spots'])} hot spots, {len(rep['congestion']['dense'])} dense areas; "
          f"{rep['runtime_s']} s -> {out}")
    for bl in rep["blocked"][:40]:
        g = " | ".join(f"{', '.join(x['pads'][:4])} at {x['at']}" for x in bl["groups"])
        print(f"  BLOCKED {bl['net']} ({bl['kind']}, {'/'.join(bl['layers'])}): {g}")
    for w in rep["boxed"][:30]:
        print(f"  boxed in: {w['pad']} {w['net']} at {w['at']} ({w['reach']})")
    for w in rep["top_only"][:30]:
        print(f"  no via escape: {w['pad']} {w['net']} at {w['at']} ({w['reach']})")
    for w in rep["far"][:30] + rep["tight"][:30]:
        kind = "tight" if w in rep["tight"] else "far"
        print(f"  {kind} escape: {w['pad']} {w['net']} at {w['at']} ({w['escape_mm']} mm)")
    return 1 if rep["blocked"] else 0


if __name__ == "__main__":
    sys.exit(main())
