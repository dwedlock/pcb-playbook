"""Gate B, after power_assist (pcb.py gate_b_routed, label destair): Freerouting sometimes leaves a staircase in a rail,
several segments each shorter than copper_style's step where one straight line was meant (cs_obd trial 16: 3V3 on L4,
five segments of 0.03-0.17 mm making a 0.13 mm sideways shift between two parallel 45-degree runs), and copper_style.py
fails it. Each stair (copper_style's runs, step and stair limits, on the layers of board.COPPER_STYLE) is replaced
between the long segments either side of it: by the two lines extended to where they meet, or, when they are parallel,
by the line before it extended to the one 0/45/90-degree jog that reaches the line after it. The changed copper keeps
the run's widths (the jog takes the narrower one), is checked exactly (pre_links' check: class clearances + margin,
holes, rule areas, keep-out boxes) and dropped if it fails; a stair neither fits stays for copper_style to report.
Run with KiCad's python:  run.py destair [board.kicad_pcb]"""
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
from neck_fix import key, ends, seg_len, SNAP                # noqa: E402

TO, MM = pcbnew.ToMM, pcbnew.FromMM
MAX_FIXES = 100
REACH = 2.0            # mm: the new corner at most this far from the stair's ends
DIRS = [(math.cos(math.radians(a)), math.sin(math.radians(a))) for a in range(0, 360, 45)]


def unit(a, c):
    d = math.dist(a, c)
    return ((c[0] - a[0]) / d, (c[1] - a[1]) / d)


def solve(u, v, r):
    """s, t with s*u + t*v = r, or None when u and v are parallel."""
    det = u[0] * v[1] - u[1] * v[0]
    if abs(det) < 1e-9:
        return None
    return (r[0] * v[1] - r[1] * v[0]) / det, (u[0] * r[1] - u[1] * r[0]) / det


def runs(b, layers, supply):
    """copper_style's runs on pcbnew tracks: per (layer, net), lists of (track, start, end) in order along the run,
    through nodes where exactly two tracks meet and no pad centre or via sits."""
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
        through = lambda k: len(at[k]) == 2 and k not in stops[net]
        seen = set()
        for t in ts:
            if id(t) in seen:
                continue
            a, c = ends(t)
            run, here = [(t, a, c)], {id(t)}
            for fwd in (True, False):                          # grow from each end of t
                cur, pt = t, (c if fwd else a)
                while through(key(*pt)):
                    nxt = next(x for x in at[key(*pt)] if x is not cur)
                    if id(nxt) in here:
                        break
                    here.add(id(nxt))
                    p0, p1 = ends(nxt)
                    near, far = (p0, p1) if key(*p0) == key(*pt) else (p1, p0)
                    if fwd:
                        run.append((nxt, near, far))
                    else:
                        run.insert(0, (nxt, far, near))
                    cur, pt = nxt, far
            seen |= here
            out.append((layer, net, run))
    return out


def stairs(b, layers, supply, step, stair):
    """(layer, net, P, [stair tracks], Q): stair segments shorter than step, at least `stair` of them, with a longer
    segment P before and Q after them in the same run."""
    found = []
    for layer, net, run in runs(b, layers, supply):
        i = 0
        while i < len(run):
            if seg_len(run[i][0]) >= step:
                i += 1
                continue
            j = i
            while j < len(run) and seg_len(run[j][0]) < step:
                j += 1
            if j - i >= stair and i > 0 and j < len(run):
                found.append((layer, net, run[i - 1], run[i:j], run[j]))
            i = j
    return found


def new_track(b, like, a, c, w):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1]))); t.SetEnd(pcbnew.VECTOR2I(MM(c[0]), MM(c[1])))
    t.SetWidth(w); t.SetLayer(like.GetLayer()); t.SetNet(like.GetNet()); t.SetLocked(like.IsLocked())
    b.Add(t)
    return t


def set_ends(t, a, c):
    t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1]))); t.SetEnd(pcbnew.VECTOR2I(MM(c[0]), MM(c[1])))


# Tracks taken off the board stay referenced here for the life of the run: on KiCad 10.0.7, letting the wrapper of a
# removed track be garbage-collected broke every later SWIG return type (GetEnabledLayers() and GetStart() came back
# bare SwigPyObjects; demo5v rev B gate B, 2026-11-21, reproduced with five removed tracks and gc.collect()).
REMOVED = []


def fix(b, st, boxes):
    """Replace one stair; returns a line saying what landed, or None (the board unchanged)."""
    layer, net, (P, p0, pa), mid, (Q, qb, q1) = st
    REMOVED.extend(t for t, _, _ in mid)
    dP, dQ = unit(p0, pa), unit(qb, q1)
    plans = []
    x = solve(dP, (-dQ[0], -dQ[1]), (qb[0] - p0[0], qb[1] - p0[1]))     # p0 + s dP = qb - t dQ ... = q1 - (...)
    if x is not None:
        s = x[0]
        X = (p0[0] + s * dP[0], p0[1] + s * dP[1])
        if s > SNAP and (q1[0] - X[0]) * dQ[0] + (q1[1] - X[1]) * dQ[1] > SNAP and \
                max(math.dist(X, pa), math.dist(X, qb)) < REACH:
            plans.append(("meet", X, None))
    else:
        jogs = []
        for g in DIRS:
            r = solve(dP, g, (qb[0] - p0[0], qb[1] - p0[1]))
            if r and r[0] > SNAP and r[1] > SNAP:
                jogs.append((r[1], r[0], g))
        for u, s, g in sorted(jogs)[:3]:
            M = (p0[0] + s * dP[0], p0[1] + s * dP[1])
            if math.dist(M, pa) < REACH:
                plans.append(("jog", M, qb))
    # restore from the run's own end points, not GetStart(): after an earlier failed plan removed and re-added tracks,
    # KiCad 10's SWIG returned a bare SwigPyObject for a neighbour's GetStart() (demo5v rev B gate B, 2026-11-21)
    saved = [(P, p0, pa), (Q, qb, q1)]
    for kind, M, to in plans:
        for t, _, _ in mid:
            b.Remove(t)
        made = []
        set_ends(P, p0, M)
        if kind == "meet":
            set_ends(Q, M, q1)
        else:
            made.append(new_track(b, P, M, to, min(P.GetWidth(), Q.GetWidth())))
        if not _ok(b, [P, Q] + made, NN.bare(net), boxes):          # the stair's tracks stay removed
            what = "lines extended to meet" if kind == "meet" else f"one {math.dist(M, to):.2f} mm jog"
            return (f"{NN.bare(net)} on {b.GetLayerName(layer)} at ({pa[0]:.2f}, {pa[1]:.2f}): {len(mid)} stair "
                    f"segment(s) replaced, {what}")
        for t in made:
            b.Remove(t)
            REMOVED.append(t)
        for t, _, _ in mid:
            b.Add(t)
        for t, a, c in saved:
            set_ends(t, a, c)
    return None


def main():
    pcb = sys.argv[1] if len(sys.argv) > 1 else PP.PCB
    cs = dict(dict(layers="F.Cu,B.Cu", step=0.3, stair=4), **(BC.get("COPPER_STYLE") or {}))
    step, stair = float(cs["step"]), int(cs["stair"])
    b = load_board(pcb)
    ids = {b.GetLayerName(l): l for l in b.GetEnabledLayers().CuStack()}
    ids.update({b.GetStandardLayerName(l): l for l in b.GetEnabledLayers().CuStack()})
    layers = {ids[x] for x in cs["layers"].split(",") if x in ids}
    supply = CLR.supply_matcher(CLR.Board(pcb))
    boxes = PP.keepouts(b)
    done, left = [], set()
    for _ in range(MAX_FIXES):                            # one fix per pass: a fix changes the runs round it
        todo = [st for st in stairs(b, layers, supply, step, stair) if key(*st[2][2]) not in left]
        for st in todo:
            line = fix(b, st, boxes)
            if line:
                done.append(line)
                break
            left.add(key(*st[2][2]))
        else:
            break
    for line in done:
        print("  " + line)
    for layer, net, P, mid, Q in stairs(b, layers, supply, step, stair):
        print(f"  LEFT {NN.bare(net)} on {b.GetLayerName(layer)} at ({P[2][0]:.2f}, {P[2][1]:.2f}): {len(mid)} stair "
              "segments, no straight replacement fits")
    if done:
        save_board(pcb, b)
    print(f"destair: {len(done)} stair(s) straightened" + (f"; saved {pcb}" if done else ""))


if __name__ == "__main__":
    main()
