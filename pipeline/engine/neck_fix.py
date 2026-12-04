"""Gate B, after route_fr's power pass (pcb.py gate_b_routed, label neck_fix): Freerouting necks a rail down where it
enters a small pad and often keeps the narrow width for the whole trace (cs_ptz 2026-10-16: VSERVO at 0.75 mm for
9.3 mm into the shunt's Kelvin pad, 3V3 at 0.3 mm for 4.9 mm), so a run steps width in open board and copper_style.py
fails it (one width per trunk, the owner 2026-10-14). For every such step (copper_style's own runs and neck limit, on the
layers of board.COPPER_STYLE), the narrow side is widened to the wide side's width: the whole narrow stretch up to
its next pad, via, branch or width change, or else the longest part of it from the step that fits and leaves at most
(neck - 0.05) mm of narrow track before the stretch's next node (a segment there is split; a side that short passes).
Each change is checked exactly (pre_links' check: class clearances + margin, holes, rule areas, keep-out boxes) and
dropped if it fails; then the whole stretch once more with one straight segment moved up to 0.1 mm sideways
(shift_fix); a step none of these fits stays for copper_style to report. The steps are found again after every fix
(a widened stretch can meet a third width). Run with KiCad's python:  run.py neck_fix [board.kicad_pcb]"""
import math
import os
import sys
from collections import defaultdict

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import board_cfg as BC                                       # noqa: E402
import check_layer_rules as CLR                              # noqa: E402
import netnames as NN                                        # noqa: E402
import power_patch as PP                                     # noqa: E402
from kio import load_board, save_board                       # noqa: E402
from route_scripted import _ok                               # noqa: E402

TO, MM = pcbnew.ToMM, pcbnew.FromMM
SNAP = 1e-3            # mm: copper_style's node snap
MAX_FIXES = 200


def key(x, y):
    return (round(x / SNAP), round(y / SNAP))


def ends(t):
    a, c = t.GetStart(), t.GetEnd()
    return (TO(a.x), TO(a.y)), (TO(c.x), TO(c.y))


def seg_len(t):
    a, c = ends(t)
    return math.dist(a, c)


def steps(b, layers, supply, neck):
    """copper_style's width steps: (layer, net, node, narrow track, wide track) at nodes joining exactly two tracks
    of one net and layer, no pad centre or via there, widths differing, both tracks longer than neck."""
    stops = defaultdict(set)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            c = p.GetPosition()
            stops[p.GetNetname()].add(key(TO(c.x), TO(c.y)))
    groups = defaultdict(list)
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            c = t.GetPosition()
            stops[t.GetNetname()].add(key(TO(c.x), TO(c.y)))
        elif t.GetClass() == "PCB_TRACK" and t.GetLayer() in layers and supply(t.GetNetname()) and seg_len(t) > SNAP:
            groups[(t.GetLayer(), t.GetNetname())].append(t)
    out = []
    for (layer, net), ts in groups.items():
        at = defaultdict(list)
        for t in ts:
            for p in ends(t):
                at[key(*p)].append(t)
        for k, two in at.items():
            if len(two) != 2 or k in stops[net]:
                continue
            p, q = two
            if abs(p.GetWidth() - q.GetWidth()) > MM(1e-4) and seg_len(p) > neck and seg_len(q) > neck:
                narrow, wide = (p, q) if p.GetWidth() < q.GetWidth() else (q, p)
                out.append((layer, net, k, narrow, wide, at, stops[net]))
    return out


def chain(first, k, at, stops):
    """The narrow stretch from node k: [(track, near end, far end)] through nodes of exactly two tracks of one width
    and no pad centre or via, and the node it ends at."""
    out, cur = [], first
    w = first.GetWidth()
    while True:
        a, c = ends(cur)
        near, far = (a, c) if key(*a) == k else (c, a)
        out.append((cur, near, far))
        k = key(*far)
        nxt = [t for t in at[k] if t is not cur]
        if len(at[k]) != 2 or k in stops or nxt[0].GetWidth() != w or any(t is nxt[0] for t, _, _ in out):
            return out, k


def pad_at(b, net, k):
    for fp in b.GetFootprints():
        for p in fp.Pads():
            c = p.GetPosition()
            if NN.bare(p.GetNetname()) == NN.bare(net) and key(TO(c.x), TO(c.y)) == k:
                return f"{fp.GetReference()}.{p.GetNumber()}"
    return None


def widen_to(b, links, cut, w0, w1):
    """Widen the stretch from its start to arc length cut (the segment there split, its far part left narrow);
    returns (changed tracks, undo)."""
    run, changed, new = 0.0, [], None
    copy = lambda v: pcbnew.VECTOR2I(int(v.x), int(v.y))   # SWIG hands back the track's own point, not a copy
    saved = [(t, copy(t.GetStart()), copy(t.GetEnd()), t.GetWidth()) for t, _, _ in links]
    for t, n, f in links:
        L = math.dist(n, f)
        if run + L <= cut + 1e-6:
            t.SetWidth(w1); changed.append(t)
        elif run < cut - 1e-6:
            s = (cut - run) / L
            m = pcbnew.VECTOR2I(MM(n[0] + (f[0] - n[0]) * s), MM(n[1] + (f[1] - n[1]) * s))
            new = pcbnew.PCB_TRACK(b)                      # the narrow rest, from the cut on
            new.SetStart(m); new.SetEnd(pcbnew.VECTOR2I(MM(f[0]), MM(f[1])))
            new.SetWidth(w0); new.SetLayer(t.GetLayer()); new.SetNet(t.GetNet()); new.SetLocked(t.IsLocked())
            b.Add(new)
            a, _ = ends(t)
            (t.SetEnd if key(*a) == key(*n) else t.SetStart)(m)
            t.SetWidth(w1); changed.append(t)
        run += L

    def undo():
        for t, s0, e0, w in saved:
            t.SetStart(s0); t.SetEnd(e0); t.SetWidth(w)
        if new is not None:
            b.Remove(new)
    return changed, undo


def fix(b, step, boxes, neck):
    """A: the whole narrow stretch at the wide width. B: the longest part of it from the step that fits, ending
    where at most (neck - 0.05) mm of narrow track is left before the stretch's next node (copper_style passes a step
    with a side that short). Returns a line saying what landed, or None."""
    layer, net, k, narrow, wide, at, stops = step
    links, end = chain(narrow, k, at, stops)
    w0, w1 = narrow.GetWidth(), wide.GetWidth()
    total = sum(math.dist(n, f) for _, n, f in links)
    keep = neck - 0.05
    tail = pad_at(b, net, end) or "its next node"
    starts = [sum(math.dist(n, f) for _, n, f in links[:i]) for i in range(len(links))]
    cuts = [total] + [s + max(0.0, math.dist(n, f) - keep) for s, (_, n, f) in reversed(list(zip(starts, links)))]
    for cut in cuts:
        if cut <= 1e-6:
            continue
        changed, undo = widen_to(b, links, cut, w0, w1)
        if not _ok(b, changed, NN.bare(net), boxes):
            what = "all of it" if cut >= total - 1e-6 else f"{cut:.2f} of {total:.2f} mm, the rest narrow to {tail}"
            return f"{NN.bare(net)} {TO(w0):.3f} -> {TO(w1):.3f} mm: {what}"
        undo()
    return shift_fix(b, links, at, stops, w0, w1, net, boxes)


SHIFTS = (0.025, -0.025, 0.05, -0.05, 0.075, -0.075, 0.1, -0.1)      # mm sideways, nearest first


def shift_fix(b, links, at, stops, w0, w1, net, boxes):
    """C: the whole stretch at the wide width after one of its horizontal or vertical segments moves sideways by up
    to 0.1 mm, its two neighbours following along their own lines (demo5v 2026-11-27: the router laid a +3V3 run
    0.05 mm nearer a resistor's pads than the run before it, so 0.5 mm copper missed the clearance by 0.02 mm and
    the run stayed 0.375 mm wide for 1.9 mm). A segment that ends at a pad, a via or a branch does not move."""
    copy = lambda v: pcbnew.VECTOR2I(int(v.x), int(v.y))
    for t, n, f in links:
        horiz, vert = abs(n[1] - f[1]) < SNAP, abs(n[0] - f[0]) < SNAP
        if horiz == vert:                                    # neither, or a dot
            continue
        nb = []
        for e in (n, f):
            others = [u for u in at[key(*e)] if u is not t]
            if len(others) != 1 or key(*e) in stops:
                break
            u = others[0]
            a, c = ends(u)
            o = c if key(*a) == key(*e) else a               # the neighbour's other end stays put
            ux, uy = e[0] - o[0], e[1] - o[1]
            if abs(uy if horiz else ux) < SNAP:              # parallel to the segment: nothing to slide along
                break
            nb.append((u, e, o, ux, uy))
        if len(nb) != 2:
            continue
        for d in SHIFTS:
            touched = {id(x): x for x in [t] + [u for u, *_ in nb] + [x for x, _, _ in links]}.values()
            saved = [(x, copy(x.GetStart()), copy(x.GetEnd()), x.GetWidth()) for x in touched]
            new_ends = []
            for u, e, o, ux, uy in nb:
                if horiz:
                    y = e[1] + d
                    pt = (o[0] + ux * (y - o[1]) / uy, y)
                else:
                    x = e[0] + d
                    pt = (x, o[1] + uy * (x - o[0]) / ux)
                new_ends.append((u, e, pt))
            if any(math.dist(e, pt) > 0.3 for _, e, pt in new_ends):
                continue
            for u, e, pt in new_ends:
                v = pcbnew.VECTOR2I(MM(pt[0]), MM(pt[1]))
                a, _ = ends(u)
                (u.SetStart if key(*a) == key(*e) else u.SetEnd)(v)
                a, _ = ends(t)
                (t.SetStart if key(*a) == key(*e) else t.SetEnd)(v)
            for x, _, _ in links:
                x.SetWidth(w1)
            if not _ok(b, list(touched), NN.bare(net), boxes):
                return (f"{NN.bare(net)} {TO(w0):.3f} -> {TO(w1):.3f} mm: all of it, one segment moved "
                        f"{abs(d):.3f} mm sideways to fit")
            for x, s0, e0, w in saved:
                x.SetStart(s0); x.SetEnd(e0); x.SetWidth(w)
    return None


def main():
    pcb = sys.argv[1] if len(sys.argv) > 1 else PP.PCB
    cs = dict(dict(layers="F.Cu,B.Cu", neck=1.0), **(BC.get("COPPER_STYLE") or {}))
    neck = float(cs["neck"])
    b = load_board(pcb)
    ids = {b.GetLayerName(l): l for l in b.GetEnabledLayers().CuStack()}
    ids.update({b.GetStandardLayerName(l): l for l in b.GetEnabledLayers().CuStack()})
    layers = {ids[x] for x in cs["layers"].split(",") if x in ids}
    supply = CLR.supply_matcher(CLR.Board(pcb))
    boxes = PP.keepouts(b)
    done, left = [], set()
    for _ in range(MAX_FIXES):                            # one fix per pass: a fix changes the runs round it
        todo = [st for st in steps(b, layers, supply, neck) if (b.GetLayerName(st[0]), NN.bare(st[1]), st[2]) not in left]
        for st in todo:
            line = fix(b, st, boxes, neck)
            if line:
                done.append(line)
                break
            left.add((b.GetLayerName(st[0]), NN.bare(st[1]), st[2]))
        else:
            break
    for line in done:
        print("  " + line)
    left = {(b.GetLayerName(st[0]), NN.bare(st[1]), st[2]) for st in steps(b, layers, supply, neck)}  # a later fix can clear one
    for lay, net, (x, y) in sorted(left):
        print(f"  LEFT {net} on {lay} at ({x * SNAP:.2f}, {y * SNAP:.2f}): neither widening fits")
    if done:
        save_board(pcb, b)
    print(f"neck_fix: {len(done)} width step(s) widened, {len(left)} left" + (f"; saved {pcb}" if done else ""))


if __name__ == "__main__":
    main()
