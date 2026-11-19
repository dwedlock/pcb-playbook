"""Track tidy: the faults a layout engineer marks on a board that is electrically right (docs/02 section 73).

The owner's review of cs_probe's final board (2026-11-17): "electrically fine but there are stubs, double tracks,
unnecessary changes in track direction". DRC, the power gate and the copper style gate all passed on it: KiCad calls a
track end dangling only when it touches nothing, so an end left inside a pad or a pour of its own net is clean to it,
and nothing looked for two tracks doing one job. Four kinds, each found on the copper graph of one net (pads, vias and
track ends as nodes, tracks as edges; a track end on another track's body splits that track first):

  stub       a track end that joins nothing (no pad, via or other track there): the copper back to the last pad, via
             or junction carries no current. It is cut back to that point. An end inside a pour of its own net counts
             as a stub too, unless taking it off opens a connection (a pad tied to its pour by that lead keeps it).
  overshoot  a track that enters a pad, passes its centre and stops further on inside it: cut back to the centre.
  loop       two paths of tracks between the same two points (a pad wired twice, a triangle): the longer path goes,
             or the narrower when the widths differ. Vias that only joined the removed path go with it. Parallel leads
             to different vias of an array are not a loop here: they meet again only through a plane.
  bend       a run between two fixed points that changes direction more often than the straight-then-45 route between
             them needs: replaced by that route when it passes the exact clearance check and is no longer.

Every removal is proven by KiCad's own connectivity: the count of unconnected items may not rise, or the copper goes
back. Every new segment passes the exact check new copper gets everywhere else (route_scripted._ok). Ground is left to
gnd_tidy.py. Nets named in board.py TRACK_TIDY_SKIP (regular expressions) are not touched, nor are the scripted RF,
crystal and switch-node nets and the impedance lines and pairs (their route is the design); TRACK_TIDY_LOOPS_KEEP names nets whose
parallel tracks are meant (current sharing).

    <KiCad python> track_tidy.py <board.kicad_pcb> [--check] [--json OUT] [--only NET[,NET]]
--check changes nothing and exits 1 when a stub, an overshoot or a loop is left (the finish stage's gate); bends are
reported as a count, because some are a routed way round an obstacle.
"""
import json
import math
import os
import re
import sys
from collections import defaultdict

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import board_cfg as BC                                       # noqa: E402
import netnames as NN                                        # noqa: E402
from kio import load_board, save_board                       # noqa: E402


def _keepouts(b):
    import power_patch as PP                   # needs the board's placement module: loaded only when a board is tidied
    return PP.keepouts(b)


def _design_nets(b, path):
    """Nets whose route is the design and is left alone: the scripted RF, crystal and switch-node nets
    (route_scripted.py) and the impedance lines and pairs (ref_plane.py)."""
    import ref_plane
    import route_scripted
    return set(route_scripted.scripted_nets()) | {NN.bare(n) for n in ref_plane.impedance_nets(b, path)}


def _clear(b, made, name, boxes):
    """Problems (a list; empty when clear) of new segments: the exact check new copper gets everywhere else."""
    from route_scripted import _ok
    return _ok(b, made, name, boxes)

TO, MM = pcbnew.ToMM, pcbnew.FromMM
SNAP = 0.002           # mm: two ends this close are one point
CENTRE = 0.03          # mm: a track "passes the centre" of a pad within this
BEND_MAX = 8.0         # mm: longest run the bend pass re-lays (longer runs are routed corridors, not jogs)
GAIN = 0.02            # mm: a re-laid run must not be longer than the old one by more than this


def V(p):
    return pcbnew.VECTOR2I(int(MM(p[0])), int(MM(p[1])))


def xy(v):
    return (TO(v.x), TO(v.y))


def proj(a, b, p):
    """(t, distance): p projected on segment a-b, t in 0..1 along it."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    if L2 < 1e-12:
        return 0.0, math.dist(a, p)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return t, math.dist((a[0] + t * dx, a[1] + t * dy), p)


class Net:
    """One net's copper as a graph. Nodes: ('pad', i), ('via', i) or ('pt', n); edges: tracks."""

    def __init__(self, b, name, tracks, pads, vias, fills):
        self.b, self.name, self.tracks, self.pads, self.vias, self.fills = b, name, tracks, pads, vias, fills
        self.build()

    def node_at(self, p, layer, hw=0.0):
        """The pad or via a track end at p joins: the end lies on its copper, or its anchor lies inside the end's
        round cap (half width hw). This is KiCad's own rule for what is connected."""
        for i, pad in enumerate(self.pads):
            x0, y0, x1, y1 = self.box(pad)
            if x0 - hw <= p[0] <= x1 + hw and y0 - hw <= p[1] <= y1 + hw and pad.IsOnLayer(layer) and \
                    (pad.HitTest(V(p), 0) or math.dist(xy(pad.GetPosition()), p) <= hw - 0.005):
                return ("pad", i)
        for i, v in enumerate(self.vias):
            c = self.vpos(v)
            if abs(c[0] - p[0]) < 2 and abs(c[1] - p[1]) < 2 and v.IsOnLayer(layer) and \
                    math.dist(c, p) <= max(TO(v.GetWidth(layer)) / 2 + SNAP, hw - 0.005):
                return self.alias.get(i, ("via", i))
        return None

    _box, _vpos = {}, {}

    def box(self, pad):
        k = id(pad)
        if k not in Net._box:
            bb = pad.GetBoundingBox()
            Net._box[k] = (TO(bb.GetLeft()) - 0.01, TO(bb.GetTop()) - 0.01, TO(bb.GetRight()) + 0.01, TO(bb.GetBottom()) + 0.01)
        return Net._box[k]

    def vpos(self, v):
        k = id(v)
        if k not in Net._vpos:
            Net._vpos[k] = xy(v.GetPosition())
        return Net._vpos[k]

    def inside(self, n, t):
        """True when track t lies wholly on node n's own copper (a tail inside a pad or a via: not a loop)."""
        ends = (V(xy(t.GetStart())), V(xy(t.GetEnd())))
        hw = int(MM(max(0.0, TO(t.GetWidth()) / 2 - 0.01)))
        if n[0] == "pad":
            pad = self.pads[n[1]]
            if all(pad.HitTest(e, hw) for e in ends):
                return True
            return all(pad.HitTest(e, hw) or any(self.alias.get(i) == n and
                       math.dist(xy(v.GetPosition()), xy(e)) <= TO(v.GetWidth(t.GetLayer())) / 2 + SNAP
                       for i, v in enumerate(self.vias)) for e in ends)
        if n[0] == "via":
            v = self.vias[n[1]]
            return all(math.dist(xy(v.GetPosition()), xy(e)) <= TO(v.GetWidth(t.GetLayer())) / 2 + SNAP for e in ends)
        return False

    def build(self):
        self.end = {}                                  # (id(track), 0|1) -> node
        self.alias = {}                                # via index -> the pad it sits in (one node)
        for i, v in enumerate(self.vias):
            c = self.vpos(v)
            for j, pad in enumerate(self.pads):
                x0, y0, x1, y1 = self.box(pad)
                if x0 <= c[0] <= x1 and y0 <= c[1] <= y1 and pad.HitTest(v.GetPosition(), 0) and any(v.IsOnLayer(l) and pad.IsOnLayer(l)
                                                           for l in (pcbnew.F_Cu, pcbnew.B_Cu)):
                    self.alias[i] = ("pad", j)
                    break
        pts = []                                       # clusters of free points: [layer, x, y]
        for t in self.tracks:
            for k, p in enumerate((xy(t.GetStart()), xy(t.GetEnd()))):
                n = self.node_at(p, t.GetLayer(), TO(t.GetWidth()) / 2)
                if n is None:
                    hw = TO(t.GetWidth()) / 2
                    for j, (lay, x, y, h) in enumerate(pts):         # only ends at one point are one node: a joint
                        if lay == t.GetLayer() and abs(x - p[0]) <= SNAP and abs(y - p[1]) <= SNAP:   # of two
                            # overlapping caps is a neck, and never the reason another path may go
                            n = ("pt", j)
                            break
                    else:
                        pts.append((t.GetLayer(), p[0], p[1], hw))
                        n = ("pt", len(pts) - 1)
                self.end[(id(t), k)] = n
        self.pts = pts
        self.at = defaultdict(list)                    # node -> [(track, end index)]
        for t in self.tracks:
            for k in (0, 1):
                self.at[self.end[(id(t), k)]].append((t, k))

    def power(self):
        """A net that carries current: it has a pour or drawn copper of its own, or a track 0.4 mm or wider. The
        tidy never takes a via off such a net (the power gate counted them)."""
        if any(k[-2] == self.name for k in self.fills):
            return True
        return any(TO(t.GetWidth()) >= 0.4 - 1e-6 for t in self.tracks)

    def bare_via(self, n):
        """A via node with no pour of its net on any layer and no pad on it."""
        if n[0] != "via":
            return False
        v = self.vias[n[1]]
        p = xy(v.GetPosition())
        return not any(self.in_fill(p, lay) for lay in self.b.GetEnabledLayers().CuStack() if v.IsOnLayer(lay))

    def touches(self, t, k, tracks=True):
        """True when track t's end k lies on another track's copper without sharing its end point (a joint of
        overlapping caps): the end is not free, and nothing here may be cut away from it."""
        p, hw, lay = xy(t.GetStart() if k == 0 else t.GetEnd()), TO(t.GetWidth()) / 2, t.GetLayer()
        for u in (self.tracks if tracks else ()):
            if u is t or u.GetLayer() != lay:
                continue
            a, c = xy(u.GetStart()), xy(u.GetEnd())
            if math.dist(a, p) <= SNAP or math.dist(c, p) <= SNAP:
                continue
            if proj(a, c, p)[1] < hw + TO(u.GetWidth()) / 2 - 0.01:
                return True
        for pad in self.pads:                            # the cap overlaps a pad's edge: joined, but only just
            x0, y0, x1, y1 = self.box(pad)
            if x0 - hw <= p[0] <= x1 + hw and y0 - hw <= p[1] <= y1 + hw and pad.IsOnLayer(lay) and \
                    pad.HitTest(V(p), int(MM(hw))):
                return True
        return False

    def deg(self, n):
        return len(self.at[n])

    def in_fill(self, p, layer):
        ps = self.fills.get((self.name, layer))
        if ps is not None and ps.Contains(V(p)):
            return True
        return any(d.HitTest(V(p), 0) for d in self.fills.get(("shapes", self.name, layer), ()))

    def through(self, n):
        """A node a run passes straight through: a point where exactly two tracks meet, or a via that joins exactly
        two tracks and nothing else (no pad on it, no pour of its net round it)."""
        if self.deg(n) != 2:
            return False
        if n[0] == "pt":                                 # not when the point rests on a pad's edge: that is a joint,
            return not any(self.touches(t, k, tracks=False) for t, k in self.at[n])      # and the run ends there
        if n[0] == "via":
            v = self.vias[n[1]]
            p = xy(v.GetPosition())
            if any(pad.HitTest(v.GetPosition(), 0) for pad in self.pads):
                return False
            return not any(self.in_fill(p, lay) for lay in self.b.GetEnabledLayers().CuStack() if v.IsOnLayer(lay))
        return False

    def chains(self):
        """[(node a, node b, [tracks in order a to b], [through nodes])]: maximal runs between nodes that are not
        `through`. A closed ring of through nodes is returned once with a == b."""
        seen, out = set(), []
        for t in self.tracks:
            if id(t) in seen:
                continue
            run, mids = [t], []
            seen.add(id(t))
            tips = []
            for k in (0, 1):
                cur, n = t, self.end[(id(t), k)]
                side = []
                while self.through(n):
                    nxt = next((u for u, _ in self.at[n] if u is not cur), None)
                    if nxt is None or id(nxt) in seen:
                        break
                    seen.add(id(nxt))
                    side.append(nxt)
                    mids.append(n)
                    k2 = next(kk for kk in (0, 1) if self.end[(id(nxt), kk)] == n)
                    cur, n = nxt, self.end[(id(nxt), 1 - k2)]
                tips.append(n)
                run = (side[::-1] + run) if k == 0 else (run + side)
            out.append((tips[0], tips[1], run, mids))
        return out


def split_tees(b, by_net, on_split=lambda u, v: None):
    """A track end resting on another track's body splits that track there, so the graph sees the junction."""
    n = 0
    for name, tracks in by_net.items():
        again = True
        while again:
            again = False
            for t in list(tracks):
                for p in (xy(t.GetStart()), xy(t.GetEnd())):
                    for u in list(tracks):
                        if u is t or u.GetLayer() != t.GetLayer():
                            continue
                        a, c = xy(u.GetStart()), xy(u.GetEnd())
                        if math.dist(a, p) <= SNAP or math.dist(c, p) <= SNAP:
                            continue
                        s, d = proj(a, c, p)
                        if d <= max(SNAP, TO(u.GetWidth()) / 2 - 0.01) and 0.0 < s < 1.0 and \
                                math.dist(a, p) > TO(u.GetWidth()) / 2 and math.dist(c, p) > TO(u.GetWidth()) / 2:
                            m = (a[0] + s * (c[0] - a[0]), a[1] + s * (c[1] - a[1]))
                            if math.dist(m, p) > SNAP:                 # the end sits beside the centre line: pull it on
                                continue
                            v = pcbnew.PCB_TRACK(b)
                            v.SetStart(V(m)); v.SetEnd(u.GetEnd()); v.SetWidth(u.GetWidth()); v.SetLayer(u.GetLayer())
                            v.SetNet(u.GetNet()); v.SetLocked(u.IsLocked())
                            on_split(u, v)
                            u.SetEnd(V(m))
                            b.Add(v)
                            tracks.append(v)
                            n += 1
                            again = True
    return n


def split_anchors(b, tracks, pads, vias, on_split=lambda u, v: None):
    """A pad or via whose centre lies inside a track's body (not at an end) splits the track at that point, so the
    graph sees that the track joins it there."""
    n = 0
    for name, ts in tracks.items():
        anchors = [(xy(v.GetPosition()), v) for v in vias.get(name, [])] + \
                  [(xy(pd.GetPosition()), pd) for pd in pads.get(name, [])]
        for t in list(ts):
            todo = [t]
            while todo:
                u = todo.pop()
                a, c, hw = xy(u.GetStart()), xy(u.GetEnd()), TO(u.GetWidth()) / 2
                for q, item in anchors:
                    if not item.IsOnLayer(u.GetLayer()):
                        continue
                    if min(a[0], c[0]) - hw > q[0] or max(a[0], c[0]) + hw < q[0] or \
                            min(a[1], c[1]) - hw > q[1] or max(a[1], c[1]) + hw < q[1]:
                        continue
                    s_, d = proj(a, c, q)
                    if d > hw - 0.005 or math.dist(a, q) <= hw or math.dist(c, q) <= hw:
                        continue
                    m = (a[0] + s_ * (c[0] - a[0]), a[1] + s_ * (c[1] - a[1]))
                    v = pcbnew.PCB_TRACK(b)
                    v.SetStart(V(m)); v.SetEnd(u.GetEnd()); v.SetWidth(u.GetWidth()); v.SetLayer(u.GetLayer())
                    v.SetNet(u.GetNet()); v.SetLocked(u.IsLocked())
                    on_split(u, v)
                    u.SetEnd(V(m))
                    b.Add(v)
                    ts.append(v)
                    todo += [u, v]
                    n += 1
                    break
    return n


def gather(b, only=None, path=None):
    skip = [re.compile(x) for x in (BC.get("TRACK_TIDY_SKIP") or [])]
    fixed = set(_design_nets(b, path)) if path else set()
    for z in (BC.get("ZLINES") or {}):                              # impedance lines: their route is the design
        fixed.add(z if isinstance(z, str) else z[0])
    for grp in (BC.get("LENGTH_MATCH") or BC.get("PAIRS") or []):
        for nm in (grp if isinstance(grp, (list, tuple)) else [grp]):
            if isinstance(nm, str):
                fixed.add(nm)
    tracks, pads, vias = defaultdict(list), defaultdict(list), defaultdict(list)
    for t in b.GetTracks():
        nm = NN.bare(t.GetNetname())
        if t.GetClass() == "PCB_VIA":
            vias[nm].append(t)
        elif t.GetClass() == "PCB_TRACK":
            tracks[nm].append(t)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            pads[NN.bare(p.GetNetname())].append(p)
    fills = {}
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        for lay in b.GetEnabledLayers().CuStack():
            if z.IsOnLayer(lay) and z.HasFilledPolysForLayer(lay):
                ps = fills.setdefault((NN.bare(z.GetNetname()), lay), pcbnew.SHAPE_POLY_SET())
                ps.BooleanAdd(z.GetFilledPolysList(lay))
    for d in list(b.GetDrawings()) + [g for fp in b.GetFootprints() for g in fp.GraphicalItems()]:
        if d.GetClass() == "PCB_SHAPE" and d.IsOnCopperLayer() and d.GetNetCode() > 0:   # copper drawn as a shape
            fills.setdefault(("shapes", NN.bare(d.GetNetname()), d.GetLayer()), []).append(d)
    names = [n for n in tracks if n and n != "GND" and n not in fixed and not any(r.search(n) for r in skip)
             and (not only or n in only)]
    return names, tracks, pads, vias, fills


def take(lst, item):
    """Remove this very object from a list. list.remove() compares with ==, and KiCad's == on two tracks compares
    their geometry: of two tracks in the same place it took the first, not the one meant, and the list and the board
    then disagreed (cs_probe PT_DP, 2026-11-17: a doubled piece came back on the saved board)."""
    for i, x in enumerate(lst):
        if x is item:
            del lst[i]
            return
    raise ValueError("take: the item is not in its list")


def geom(t):
    """A track's or via's place, for telling approved (gate B) copper from routed copper."""
    if t.GetClass() == "PCB_VIA":
        return ("via", NN.bare(t.GetNetname()), int(t.GetPosition().x), int(t.GetPosition().y))
    a, c = sorted(((int(t.GetStart().x), int(t.GetStart().y)), (int(t.GetEnd().x), int(t.GetEnd().y))))
    return ("seg", NN.bare(t.GetNetname()), int(t.GetLayer()), a, c, int(t.GetWidth()))     # in nm: exact


class Tidy:
    def __init__(self, b, only=None, check=False, keep=None, approved=None, path=None):
        self.b, self.check, self.log = b, check, []
        self.names, self.tracks, self.pads, self.vias, self.fills = gather(b, only, path)
        self.fixed, self.root = set(), {}            # ids of approved copper; id(piece) -> (first piece, its old end)
        self.frozen, self.want = bool(keep), set()   # --keep: approved copper is not touched; --approved: it is followed
        if keep or approved:
            self.want = {geom(t) for t in load_board(keep or approved).GetTracks() if t.GetClass() in ("PCB_VIA", "PCB_TRACK")}
            mine = [t for d in (self.tracks, self.vias) for lst in d.values() for t in lst]   # the wrappers this run holds
            self.appr = {id(t) for t in mine if geom(t) in self.want}
            self.fixed = set(self.appr) if keep else set()
        else:
            self.appr = set()
        self.inherit = False
        def on_split(u, v):                          # approved copper is split only for the graph: unsplit() undoes it
            if id(u) in self.appr:
                self.appr.add(id(v))
            if id(u) in self.fixed:
                self.fixed.add(id(v))
                r = self.root.get(id(u), (u, xy(u.GetEnd()), []))
                r[2].append(v)
                self.root[id(u)] = self.root[id(v)] = r
        self.on_split = on_split
        self.split = self.resplit()
        b.BuildConnectivity()
        self.base = b.GetConnectivity().GetUnconnectedCount(True)
        self.boxes = _keepouts(b)
        self.careful, self.undo, self.slow = False, [], []
        self.loops_keep = [re.compile(x) for x in (BC.get("TRACK_TIDY_LOOPS_KEEP") or [])]

    def net(self, name):
        return Net(self.b, name, self.tracks[name], self.pads[name], self.vias[name], self.fills)

    def resplit(self, names=None):
        """Track ends resting on a track's body, and pads and vias inside one, become junctions of the graph."""
        mine = {n: self.tracks[n] for n in (self.names if names is None else names)}
        return split_tees(self.b, mine, self.on_split) + split_anchors(self.b, mine, self.pads, self.vias, self.on_split)

    def unsplit(self):
        """Approved tracks go back to the one piece they were."""
        done = set()
        for first, end, pieces in self.root.values():
            if id(first) in done:
                continue
            done.add(id(first))
            first.SetEnd(V(end))
            for v in pieces:
                self.b.Remove(v)
                take(self.tracks[NN.bare(v.GetNetname())], v)

    def gate_b_ops(self):
        """(off, on): approved items no longer on the board as approved, and the items that stand in their place."""
        have, there = {}, set()
        for d in (self.tracks, self.vias):
            for lst in d.values():
                for t in lst:
                    there.add(geom(t))                   # a routed track in the same place stands for the approved one
                    if id(t) in self.appr:
                        have[geom(t)] = t
        mine = set(self.names)
        return sorted(g for g in self.want if g[1] in mine and g not in there), sorted(g for g in have if g not in self.want)

    def ok(self):
        """In careful mode (a net whose quick pass did not prove out) every change is proven on the board."""
        return self.still_joined() if self.careful else True

    def still_joined(self):
        self.b.BuildConnectivity()
        return self.b.GetConnectivity().GetUnconnectedCount(True) <= self.base

    # every change goes through these three, so a net can be put back exactly as it was
    def move(self, t, k, p):
        old = xy(t.GetStart() if k == 0 else t.GetEnd())
        (t.SetStart if k == 0 else t.SetEnd)(V(p))
        self.undo.append(lambda: (t.SetStart if k == 0 else t.SetEnd)(V(old)))

    def drop(self, name, item):
        lst = self.vias[name] if item.GetClass() == "PCB_VIA" else self.tracks[name]
        self.b.Remove(item)
        take(lst, item)
        self.undo.append(lambda: (self.b.Add(item), lst.append(item)))

    def put(self, name, item):
        lst = self.tracks[name]
        self.b.Add(item)
        lst.append(item)
        if self.inherit:                             # it replaces approved copper: it is approved copper now
            self.appr.add(id(item))
        self.undo.append(lambda: (self.b.Remove(item), take(lst, item)))

    def rewind(self, mark):
        while len(self.undo) > mark:
            self.undo.pop()()

    def note(self, kind, name, layer, p, what):
        self.log.append({"kind": kind, "net": name, "layer": self.b.GetLayerName(layer), "x": round(p[0], 3),
                         "y": round(p[1], 3), "what": what})

    # ------------------------------------------------------------------ stubs and overshoots
    def stubs(self, name):
        n_done = 0
        for _ in range(200):
            g = self.net(name)
            pw = g.power()
            hit = False
            for t in list(g.tracks):
                ends = (xy(t.GetStart()), xy(t.GetEnd()))
                if id(t) in self.fixed:
                    continue
                for k in (0, 1):
                    n, other = g.end[(id(t), k)], g.end[(id(t), 1 - k)]
                    p, lay = ends[k], t.GetLayer()
                    dead = (not pw) and g.deg(n) == 1 and g.bare_via(n) and id(g.vias[n[1]]) not in self.fixed      # a via nothing else uses
                    free = (n[0] == "pt" and g.deg(n) == 1 and not g.touches(t, k)) or dead
                    if not free:
                        # overshoot: the end lies in a pad, past its centre, and nothing else joins there
                        if n[0] == "pad" and other != n:
                            c = xy(g.pads[n[1]].GetPosition())
                            s, d = proj(ends[1 - k], p, c)
                            if d <= CENTRE and s < 1.0 and math.dist(p, c) > CENTRE and \
                                    not any(u is not t and math.dist(xy(u.GetStart() if kk == 0 else u.GetEnd()), p) <= SNAP
                                            for u, kk in g.at[n]):
                                self.note("overshoot", name, lay, p, f"{math.dist(p, c):.2f} mm past the pad centre")
                                self.move(t, k, c)
                                hit = True
                                n_done += 1
                        continue
                    # a free end: cut back to the last pad or via the segment crosses, else take the segment off
                    a = ends[1 - k]
                    back = None
                    for pad in g.pads:
                        c = xy(pad.GetPosition())
                        if not pad.IsOnLayer(lay) or math.dist(c, a) <= SNAP:
                            continue
                        s, d = proj(a, p, c)
                        if d <= CENTRE and 0.0 < s < 1.0 and (back is None or s > back[0]):
                            back = (s, c)
                    for v in g.vias:
                        c = xy(v.GetPosition())
                        if not v.IsOnLayer(lay) or math.dist(c, a) <= SNAP:
                            continue
                        s, d = proj(a, p, c)
                        if d <= CENTRE and 0.0 < s < 1.0 and (back is None or s > back[0]):
                            back = (s, c)
                    L = math.dist(p, back[1] if back else a)
                    proof = self.still_joined if g.in_fill(p, lay) else self.ok     # only a pour can hang on a free end
                    if g.in_fill(p, lay) and id(t) in self.appr and not (back and g.in_fill(back[1], lay)):
                        continue        # on the gate B board, which has no routed copper, this lead may be the tie
                    if back:
                        mark = len(self.undo)
                        self.move(t, k, back[1])
                        if dead:
                            self.drop(name, g.vias[n[1]])
                        if proof():
                            self.note("stub", name, lay, p, f"{L:.2f} mm cut back to the pad or via it passed")
                            hit, n_done = True, n_done + 1
                        else:
                            self.rewind(mark)
                    else:
                        mark = len(self.undo)
                        self.drop(name, t)
                        if dead:
                            self.drop(name, g.vias[n[1]])
                        if proof():
                            self.note("stub", name, lay, p, f"{L:.2f} mm of track that ended on nothing removed")
                            hit, n_done = True, n_done + 1
                        else:
                            self.rewind(mark)                        # the lead ties a pad to its pour: it stays
                    if hit:
                        break
                if hit:
                    break
            if not hit:
                break
        return n_done

    # ------------------------------------------------------------------ loops
    def loops(self, name):
        if any(r.search(name) for r in self.loops_keep):
            return 0
        n_done = 0
        for _ in range(100):
            g = self.net(name)
            pw = g.power()
            chains = [c for c in g.chains()]
            # graph of chains: an edge is in a loop when its ends stay joined without it
            adj = defaultdict(list)
            for i, (a, c, run, mids) in enumerate(chains):
                adj[a].append((c, i)); adj[c].append((a, i))

            full = [all(id(t) in self.appr for t in run) for (_, _, run, _) in chains]

            def joined(a, c, without, approved_only=False):
                seen, todo = {a}, [a]
                while todo:
                    x = todo.pop()
                    if x == c:
                        return True
                    for y, i in adj[x]:
                        if i != without and y not in seen and (full[i] or not approved_only):
                            seen.add(y); todo.append(y)
                return False
            cand = []
            for i, (a, c, run, mids) in enumerate(chains):
                if a == c and all(g.inside(a, t) for t in run):
                    continue                                         # a tail inside its own pad or via
                if any(id(t) in self.fixed for t in run) or any(m[0] == "via" and id(g.vias[m[1]]) in self.fixed for m in mids):
                    continue
                if pw and (any(m[0] == "via" for m in mids) or
                           any(x[0] == "via" and x != (c if x == a else a) and g.deg(x) == 1 for x in (a, c))):
                    continue                                         # a power net keeps every via and its lead
                # approved copper goes only when approved copper alone still joins its ends: the gate B board,
                # which has no routed copper, must stay as joined as it was
                if self.appr and any(id(t) in self.appr for t in run) and a != c and not joined(a, c, i, True):
                    continue
                if a == c or joined(a, c, i):
                    L = sum(TO(t.GetLength()) for t in run)
                    w = min(TO(t.GetWidth()) for t in run)
                    cand.append((all(id(t) in self.appr for t in run), w, -L, -len(run), i))   # routed copper goes first
            if not cand:
                break
            hit = False
            for _, w, negL, _, i in sorted(cand):                    # narrowest first, then the longest
                a, c, run, mids = chains[i]
                p, lay = xy(run[0].GetStart()), run[0].GetLayer()
                gone_v = [g.vias[m[1]] for m in mids if m[0] == "via"]
                mark = len(self.undo)
                for t in run:
                    self.drop(name, t)
                for v in gone_v:
                    self.drop(name, v)
                if self.ok():                                        # the graph says the ends stay joined
                    self.note("loop", name, lay, p, f"{-negL:.2f} mm of doubled track removed"
                              + (f" with {len(gone_v)} via(s)" if gone_v else ""))
                    hit, n_done = True, n_done + 1
                    break
                self.rewind(mark)
            if not hit:
                break
        return n_done

    # ------------------------------------------------------------------ bends
    @staticmethod
    def routes(a, c):
        """The straight and the two straight-then-45 routes from a to c: lists of points."""
        dx, dy = c[0] - a[0], c[1] - a[1]
        ax, ay = abs(dx), abs(dy)
        if ax < 1e-4 or ay < 1e-4 or abs(ax - ay) < 1e-4:
            return [[a, c]]
        d = min(ax, ay)
        sx, sy = math.copysign(1, dx), math.copysign(1, dy)
        if ax > ay:
            m1 = (a[0] + sx * (ax - d), a[1])                        # straight first, then 45
            m2 = (a[0] + sx * d, a[1] + sy * d)                      # 45 first
        else:
            m1 = (a[0], a[1] + sy * (ay - d))
            m2 = (a[0] + sx * d, a[1] + sy * d)
        return [[a, m1, c], [a, m2, c]]

    @staticmethod
    def turns(pts):
        n = 0
        for i in range(1, len(pts) - 1):
            a1 = math.atan2(pts[i][1] - pts[i - 1][1], pts[i][0] - pts[i - 1][0])
            a2 = math.atan2(pts[i + 1][1] - pts[i][1], pts[i + 1][0] - pts[i][0])
            if abs((a2 - a1 + math.pi) % (2 * math.pi) - math.pi) > math.radians(1):
                n += 1
        return n

    def bends(self, name):
        n_done = 0
        tried = set()
        for _ in range(300):
            g = self.net(name)
            hit = False
            for a, c, run, mids in g.chains():
                if a == c or any(id(t) in self.fixed for t in run) or any(m[0] == "via" for m in mids) or \
                        len({t.GetLayer() for t in run}) != 1 or \
                        len({t.GetWidth() for t in run}) != 1:
                    continue
                # points along the run, a to c
                pts = []
                first = run[0]
                e0 = [k for k in (0, 1) if g.end[(id(first), k)] == a]
                if not e0:
                    continue
                cur = xy(first.GetStart() if e0[0] == 0 else first.GetEnd())
                pts.append(cur)
                ok = True
                for t in run:
                    s, e = xy(t.GetStart()), xy(t.GetEnd())
                    if math.dist(s, cur) <= SNAP * 2:
                        cur = e
                    elif math.dist(e, cur) <= SNAP * 2:
                        cur = s
                    else:
                        ok = False
                        break
                    pts.append(cur)
                if not ok:
                    continue
                L = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
                k0 = (round(pts[0][0], 3), round(pts[0][1], 3), round(pts[-1][0], 3), round(pts[-1][1], 3), len(run))
                if L > BEND_MAX or L < 0.05 or k0 in tried:
                    continue
                now = self.turns(pts)
                best = None
                for r in self.routes(pts[0], pts[-1]):
                    Lr = sum(math.dist(r[i], r[i + 1]) for i in range(len(r) - 1))
                    if self.turns(r) < now and Lr <= L + GAIN:
                        best = best or []
                        best.append(r)
                if not best:
                    continue
                tried.add(k0)
                like = run[0]
                mark = len(self.undo)
                self.inherit = any(id(t) in self.appr for t in run)
                for t in run:
                    self.drop(name, t)
                placed = None
                for r in best:
                    made = []
                    for i in range(len(r) - 1):
                        v = pcbnew.PCB_TRACK(self.b)
                        v.SetStart(V(r[i])); v.SetEnd(V(r[i + 1])); v.SetWidth(like.GetWidth())
                        v.SetLayer(like.GetLayer()); v.SetNet(like.GetNet()); v.SetLocked(like.IsLocked())
                        self.put(name, v)
                        made.append(v)
                    if not _clear(self.b, made, name, self.boxes) and self.ok():
                        placed = made
                        break
                    for v in made:
                        self.drop(name, v)
                if placed:
                    self.note("bend", name, like.GetLayer(), pts[0],
                              f"{len(run)} segments with {now} turns re-laid as {len(placed)} ({L:.2f} mm)")
                    hit, n_done = True, n_done + 1
                    break
                self.rewind(mark)
            if not hit:
                break
        return n_done

    # ------------------------------------------------------------------ merge
    def merge(self, name):
        """Two collinear tracks of one width meeting at a plain point become one."""
        n = 0
        for _ in range(2000):
            g = self.net(name)
            hit = False
            for node, lst in g.at.items():
                if node[0] != "pt" or len(lst) != 2:
                    continue
                (t, k), (u, j) = lst
                if id(t) in self.fixed or id(u) in self.fixed:
                    continue
                if t is u or t.GetWidth() != u.GetWidth() or t.GetLayer() != u.GetLayer() or t.IsLocked() != u.IsLocked():
                    continue
                p = xy(t.GetStart() if k == 0 else t.GetEnd())
                a = xy(t.GetEnd() if k == 0 else t.GetStart())
                c = xy(u.GetEnd() if j == 0 else u.GetStart())
                _, d = proj(a, c, p)
                if d > 0.0015 or math.dist(a, c) < max(math.dist(a, p), math.dist(c, p)):
                    continue
                self.move(t, k, c)
                if id(u) in self.appr:
                    self.appr.add(id(t))                             # it stands for the approved piece it took in
                self.drop(name, u)
                hit, n = True, n + 1
                break
            if not hit:
                break
        return n

    def run(self):
        tot = defaultdict(int)
        todo = sorted(self.names)
        for _ in range(12):                                          # a merged or re-laid track can lie on another:
            n0 = (len(self.log), tot["merged"])                      # split again and look again
            todo = self.once(tot, todo)                              # then only the nets the last round changed
            if os.environ.get("TT_DEBUG"):
                print(f"  round: {len(self.log) - n0[0]} change(s), {tot['merged'] - n0[1]} merge(s):",
                      [(x["kind"], x["net"], x["x"], x["y"]) for x in self.log[n0[0]:]][:6])
            if (len(self.log), tot["merged"]) == n0:
                break
            self.split += self.resplit(todo)
        if self.frozen:
            self.unsplit()
        tot["overshoot"] = sum(1 for x in self.log if x["kind"] == "overshoot")
        tot["stub"] = sum(1 for x in self.log if x["kind"] == "stub")
        return dict(tot)

    def once(self, tot, names):
        changed = []
        for name in names:
            n_before = (len(self.log), tot["merged"])
            if os.environ.get("TT_DEBUG") == "2":
                print("  net", name, flush=True)
            for careful in (False, True):
                self.careful = careful
                mark, nlog, got = len(self.undo), len(self.log), defaultdict(int)
                for _ in range(4):                                   # a re-laid bend can leave a new doubled piece
                    n0 = (len(self.log), got["merged"])
                    self.stubs(name)
                    self.loops(name)
                    self.stubs(name)                                 # what a removed loop left hanging
                    self.bends(name)
                    got["merged"] += self.merge(name)
                    if (len(self.log), got["merged"]) == n0:
                        break
                if careful or len(self.undo) == mark or self.still_joined():      # nothing changed: nothing to prove
                    break
                self.rewind(mark)                                    # the quick pass did not prove out on the board:
                del self.log[nlog:]                                  # put the net back and prove each change
                if name not in self.slow:
                    self.slow.append(name)
            tot["merged"] += got["merged"]
            if (len(self.log), tot["merged"]) != n_before:
                changed.append(name)
        return changed


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    pcb = args[0]
    check = "--check" in argv
    only = None
    if "--only" in argv:
        only = set(argv[argv.index("--only") + 1].split(","))
        args = [a for a in args if a != argv[argv.index("--only") + 1]]
        pcb = args[0]
    out = argv[argv.index("--json") + 1] if "--json" in argv else None
    keep = argv[argv.index("--keep") + 1] if "--keep" in argv else None
    approved = argv[argv.index("--approved") + 1] if "--approved" in argv else None
    ops = argv[argv.index("--ops") + 1] if "--ops" in argv else None
    for opt in ("--json", "--keep", "--approved", "--ops"):
        if opt in argv:
            args = [a for a in args if a != argv[argv.index(opt) + 1]]
    pcb = args[0]
    if keep and not os.path.exists(keep):
        print(f"  no approved board at {keep}: every track counts as routed copper")
        keep = None
    b = load_board(pcb)
    T = Tidy(b, only, check, keep, approved, pcb)
    tot = T.run()
    by = defaultdict(int)
    for x in T.log:
        by[x["kind"]] += 1
    for x in T.log:
        print(f"  {x['kind']:9s} {x['net']} on {x['layer']} at ({x['x']:.2f}, {x['y']:.2f}): {x['what']}")
    if out:
        json.dump({"board": os.path.basename(pcb), "check": check, "counts": dict(by), "items": T.log},
                  open(out, "w", encoding="utf-8"), indent=1)
    word = "found (nothing changed on disk)" if check else "fixed"
    print(f"track tidy{' check' if check else ''}: {by.get('stub', 0)} stub(s), {by.get('overshoot', 0)} overshoot(s), "
          f"{by.get('loop', 0)} loop(s), {by.get('bend', 0)} bend(s) {word} on {len(T.names)} nets"
          + ("" if check else f"; {T.split} tee(s) split, {tot.get('merged', 0)} collinear joint(s) merged"))
    if T.slow:
        print(f"  {len(T.slow)} net(s) needed each change proven on the board: {', '.join(T.slow[:30])}")
    if not T.still_joined():
        print("  FAIL the board has more open links after the tidy than before: nothing saved (a bug in track_tidy)")
        return 2
    if ops and not check:
        off, on = T.gate_b_ops()
        json.dump({"off": off, "on": on}, open(ops, "w", encoding="utf-8"))
        print(f"  approved copper: {len(off)} item(s) off, {len(on)} in their place ({ops})")
    if not check and (T.log or T.split or tot.get("merged")):
        save_board(pcb, b)
        if "--refill" in argv:
            from link_prune import refill
            refill(pcb)
        print(f"  saved {pcb}" + ("" if "--refill" in argv else " (refill the zones before any check)"))
    if check and (by.get("stub") or by.get("overshoot") or by.get("loop")):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
