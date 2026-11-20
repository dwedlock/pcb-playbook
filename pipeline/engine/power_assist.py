"""Gate B, after neck_fix (pcb.py gate_b_routed, label power_assist): two repairs of the router's rail copper that
Freerouting cannot make itself, each set in board.py and skipped when the board sets neither (cs_ptz 2026-10-16: the
5 V rail reached the camera eFuse over 62 mm of 1 mm track with a layer change through single 0.6 / 0.3 mm vias, 2.9 A
in each against the 1.5 A via rule, and 107 mV of drop):
  RAIL_WIDEN = {net: (width, ...)}  every run of the net (copper_style's runs: through nodes of exactly two tracks, no
                                    pad centre or via) on board.COPPER_STYLE's layers is widened to the first width that
                                    fits, the whole run or not at all (one width per run); a run's narrower neck
                                    segments, at most the neck limit long, stay as they are; {net: dict(widths=...,
                                    between=((role, pad), (role, pad)))} widens only the runs on the path between them;
  VIA_TWIN = {net: extra}           every via of the net gets up to `extra` vias of its own size beside it, each on one
                                    of the via's tracks (at the hole-to-hole distance) or else beside it, joined to it
                                    by a stub of each layer's track width; a via with no room for any is made
                                    0.8 / 0.4 mm (2.0 A) where that fits. Only a via whose every layer has a track at
                                    least board.VIA_TWIN_MIN_TRACK (0.45 mm) wide: a via fed by a narrower track
                                    carries no more than that track (cs_ptz: the lens drivers' 0.3 mm 5 V escapes
                                    got twins that walled in the lens connector's pins).
Every change is checked exactly (pre_links' check: class clearances + margin, holes, no via in a pad, rule areas,
keep-out boxes; and the board-edge clearance) and dropped if it fails. Run with KiCad's python:
    run.py power_assist [board.kicad_pcb]"""
import math
import os
import sys
from collections import defaultdict

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import board_cfg as BC                                       # noqa: E402
import netnames as NN                                        # noqa: E402
import power_patch as PP                                     # noqa: E402
from kio import load_board, save_board                       # noqa: E402
from route_scripted import _ok                               # noqa: E402
from neck_fix import SNAP, key, ends, seg_len                # noqa: E402

TO, MM = pcbnew.ToMM, pcbnew.FromMM
EDGE = 0.3 + PP.MARGIN        # mm: copper to board edge (JLC 0.3 mm), as the .kicad_dru's edge rule
UPSIZE = (0.8, 0.4)           # mm: a via with no room for a twin is made this size instead (2.0 A by the via rule)
TWIN_MIN_TRACK = float(BC.get("VIA_TWIN_MIN_TRACK") or 0.45)   # mm: a via is twinned only if every layer has this wide


def edge_ok(b, items):
    """Every new or widened track and via keeps EDGE from the board outline's bounding box."""
    bb = b.GetBoardEdgesBoundingBox()
    x0, y0, x1, y1 = TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())
    for it in items:
        r = TO(it.GetWidth(pcbnew.F_Cu) if it.GetClass() == "PCB_VIA" else it.GetWidth()) / 2
        pts = [it.GetPosition()] if it.GetClass() == "PCB_VIA" else [it.GetStart(), it.GetEnd()]
        for p in pts:
            x, y = TO(p.x), TO(p.y)
            if min(x - x0, x1 - x, y - y0, y1 - y) < r + EDGE:
                return False
    return slots_ok(b, items)


def slots_ok(b, items):
    """Every item keeps EDGE from the board's internal cutouts too (NAV54L's U-slot round the BME688 island, whose +3V3
    run passes its tip): the item's copper, grown by EDGE, may not reach outside the board outline's polygon."""
    ps = pcbnew.SHAPE_POLY_SET()
    if not b.GetBoardPolygonOutlines(ps, False) or not any(ps.HoleCount(i) for i in range(ps.OutlineCount())):
        return True
    for it in items:
        cu = pcbnew.SHAPE_POLY_SET()
        it.TransformShapeToPolygon(cu, pcbnew.F_Cu if it.GetClass() == "PCB_VIA" else it.GetLayer(), MM(EDGE),
                                   MM(0.005), pcbnew.ERROR_OUTSIDE)
        cu.BooleanSubtract(ps)
        if cu.OutlineCount():
            return False
    return True


def check(b, items, net, boxes):
    return not _ok(b, items, NN.bare(net), boxes) and edge_ok(b, items)


def stops_of(b, net):
    s = set()
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if NN.bare(p.GetNetname()) == NN.bare(net):
                c = p.GetPosition()
                s.add(key(TO(c.x), TO(c.y)))
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA" and NN.bare(t.GetNetname()) == NN.bare(net):
            c = t.GetPosition()
            s.add(key(TO(c.x), TO(c.y)))
    return s


def runs(ts, stops):
    """copper_style.runs on pcbnew tracks of one net and layer: lists of tracks joined end to end through nodes where
    exactly two tracks meet and no pad centre or via sits."""
    at = defaultdict(list)
    for t in ts:
        for p in ends(t):
            at[key(*p)].append(t)
    seen, out = set(), []
    for t in ts:
        if id(t) in seen:
            continue
        run, here = [t], {id(t)}
        for side in (1, 0):
            cur, k = t, key(*ends(t)[side])
            while len(at[k]) == 2 and k not in stops:
                nxt = at[k][0] if at[k][1] is cur else at[k][1]
                if id(nxt) in here:
                    break
                here.add(id(nxt))
                run.append(nxt) if side else run.insert(0, nxt)
                a, c = ends(nxt)
                cur, k = nxt, key(*(c if key(*a) == k else a))
        seen |= here
        out.append(run)
    return out


def pad_of(b, role, num):
    from design import ROLE                                  # the board's role -> reference map
    fp = next(f for f in b.GetFootprints() if f.GetReference() == ROLE[role])
    return next(p for p in fp.Pads() if p.GetNumber() == num)


def on_path(b, name, a, z):
    """uuids of the tracks on the shortest copper path (by length) of net `name` from pad a to pad z: tracks joined at
    shared ends, vias joining layers at their centre, a pad joining every track end inside it."""
    import heapq
    G = defaultdict(list)
    ts = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and NN.bare(t.GetNetname()) == NN.bare(name)]
    for t in ts:
        p, q = ends(t)
        G[key(*p)].append((key(*q), seg_len(t), t)); G[key(*q)].append((key(*p), seg_len(t), t))
    for pad, tag in ((a, "A"), (z, "Z")):
        for t in ts:
            for e in ends(t):
                if pad.IsOnLayer(t.GetLayer()) and pad.HitTest(pcbnew.VECTOR2I(MM(e[0]), MM(e[1]))):
                    G[tag].append((key(*e), 0.0, None)); G[key(*e)].append((tag, 0.0, None))
    dist, prev, pq = {"A": 0.0}, {}, [(0.0, 0, "A")]
    n = 0
    while pq:
        d, _, u = heapq.heappop(pq)
        if u == "Z" or d > dist.get(u, 1e18):
            if u == "Z":
                break
            continue
        for v, w, t in G[u]:
            if d + w < dist.get(v, 1e18):
                n += 1
                dist[v], prev[v] = d + w, (u, t)
                heapq.heappush(pq, (d + w, n, v))
    out, u = set(), "Z"
    while u in prev:
        u, t = prev[u]
        if t is not None:
            out.add(t.m_Uuid.AsString())          # not id(): SWIG hands out a new proxy for each GetTracks()
    return out


def widen(b, nets, layers, neck, boxes):
    """board.RAIL_WIDEN = {net: widths} or {net: dict(widths=..., between=((role, pad), (role, pad)))}: the second
    widens only the runs on the copper path between the two pads (the trunk to the heavy load, not every branch)."""
    lines = []
    for net, spec in nets.items():
        spec = spec if isinstance(spec, dict) else dict(widths=spec)
        widths = spec["widths"]
        widths = [widths] if isinstance(widths, (int, float)) else list(widths)
        name = NN.find(b, net).GetNetname()
        stops = stops_of(b, name)
        keep = on_path(b, name, pad_of(b, *spec["between"][0]), pad_of(b, *spec["between"][1])) \
            if spec.get("between") else None
        for layer in layers:
            ts = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and NN.bare(t.GetNetname()) == NN.bare(name)
                  and t.GetLayer() == layer and seg_len(t) > SNAP]
            got = defaultdict(int)
            for run in runs(ts, stops):
                if keep is not None and not any(t.m_Uuid.AsString() in keep for t in run):
                    continue
                w_main = max(t.GetWidth() for t in run)
                main = [t for t in run if abs(t.GetWidth() - w_main) <= MM(1e-4)]
                if any(seg_len(t) > neck for t in run if t not in main):
                    continue                     # a long narrower piece: widening the rest would add a width step
                for w in widths:
                    if MM(w) <= w_main:
                        break
                    for t in main:
                        t.SetWidth(MM(w))
                    if check(b, main, name, boxes):
                        got[w] += 1
                        break
                    for t in main:
                        t.SetWidth(w_main)
            for w, n in sorted(got.items()):
                lines.append(f"widen {NN.bare(name)} on {b.GetLayerName(layer)}: {n} run(s) to {w} mm")
    return lines


def twin(b, nets, boxes):
    lines = []
    h2h = PP.rules()["hole_to_hole"] + 2 * PP.MARGIN
    for net, extra in nets.items():
        name = NN.find(b, net).GetNetname()
        vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and NN.bare(t.GetNetname()) == NN.bare(name)]
        added = upsized = 0
        for v in vias:
            c = v.GetPosition()
            P = (TO(c.x), TO(c.y))
            mine = defaultdict(list)                      # layer -> tracks ending at the via
            for t in b.GetTracks():
                if t.GetClass() == "PCB_TRACK" and NN.bare(t.GetNetname()) == NN.bare(name):
                    a, e = ends(t)
                    if math.dist(a, P) < 0.01 or math.dist(e, P) < 0.01:
                        mine[t.GetLayer()].append(t)
            if len(mine) < 2:
                continue                                  # a via joining one layer's tracks (to a pour or pad): leave it
            if min(max(TO(t.GetWidth()) for t in ts) for ts in mine.values()) < TWIN_MIN_TRACK - 1e-6:
                continue                                  # fed by a narrow track on some layer: low current
            dia, drill = TO(v.GetWidth(pcbnew.F_Cu)), TO(v.GetDrillValue())
            s = max(dia + 0.05, drill + h2h)
            cands = []
            for lay, ts in sorted(mine.items(), key=lambda kv: -max(t.GetWidth() for t in kv[1])):
                for t in ts:
                    a, e = ends(t)
                    far = e if math.dist(a, P) < 0.01 else a
                    L = math.dist(P, far)
                    if L > 1e-3:
                        d = ((far[0] - P[0]) / L, (far[1] - P[1]) / L)
                        cands += [(lay, d, L, k) for k in range(1, extra + 1)]
            # then off the tracks: back along each one and square to it (stubs on every layer)
            cands += [(lay, dd, 0.0, 1) for lay, d, _, k in list(cands) if k == 1
                      for dd in ((-d[0], -d[1]), (-d[1], d[0]), (d[1], -d[0]))]
            n_here = 0
            for lay, d, L, k in cands:
                if n_here >= extra:
                    break
                Q = (P[0] + d[0] * s * k, P[1] + d[1] * s * k)
                if any(math.dist(Q, (TO(o.GetPosition().x), TO(o.GetPosition().y))) < s - 1e-3
                       for o in b.GetTracks() if o.GetClass() == "PCB_VIA" and o is not v and NN.bare(o.GetNetname()) == NN.bare(name)):
                    continue
                nv = pcbnew.PCB_VIA(b)
                nv.SetPosition(pcbnew.VECTOR2I(MM(Q[0]), MM(Q[1])))
                nv.SetWidth(MM(dia)); nv.SetDrill(MM(drill)); nv.SetNet(v.GetNet())
                nv.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); nv.SetLocked(True)
                b.Add(nv)
                new = [nv]
                for l2, ts in mine.items():
                    if l2 == lay and L >= s * k - 1e-3:
                        continue                          # the twin sits on this layer's track already
                    st = pcbnew.PCB_TRACK(b)
                    st.SetStart(c); st.SetEnd(pcbnew.VECTOR2I(MM(Q[0]), MM(Q[1])))
                    st.SetWidth(max(t.GetWidth() for t in ts)); st.SetLayer(l2); st.SetNet(v.GetNet()); st.SetLocked(True)
                    b.Add(st)
                    new.append(st)
                if check(b, new, name, boxes):
                    n_here += 1
                else:
                    for it in new:
                        b.Remove(it)
            if not n_here and drill < UPSIZE[1]:              # no room for a twin: one size up, if that fits
                v.SetWidth(MM(UPSIZE[0])); v.SetDrill(MM(UPSIZE[1]))
                if check(b, [v], name, boxes):
                    upsized += 1
                else:
                    v.SetWidth(MM(dia)); v.SetDrill(MM(drill))
            added += n_here
        lines.append(f"twin {NN.bare(name)}: {added} via(s) added beside {len(vias)}"
                     + (f", {upsized} with no room for one made {UPSIZE[0]} / {UPSIZE[1]} mm" if upsized else ""))
    return lines


def main():
    pcb = sys.argv[1] if len(sys.argv) > 1 else PP.PCB
    wid, tw = BC.get("RAIL_WIDEN") or {}, BC.get("VIA_TWIN") or {}
    if not wid and not tw:
        print("power_assist: no board.RAIL_WIDEN or board.VIA_TWIN, nothing to do")
        return
    cs = dict(dict(layers="F.Cu,B.Cu", neck=1.0), **(BC.get("COPPER_STYLE") or {}))
    b = load_board(pcb)
    ids = {b.GetLayerName(l): l for l in b.GetEnabledLayers().CuStack()}
    ids.update({b.GetStandardLayerName(l): l for l in b.GetEnabledLayers().CuStack()})
    layers = [ids[x] for x in cs["layers"].split(",") if x in ids]
    boxes = PP.keepouts(b)
    lines = twin(b, tw, boxes) + widen(b, wid, layers, float(cs["neck"]), boxes)
    for ln in lines:
        print("  " + ln)
    save_board(pcb, b)
    print(f"power_assist: saved {pcb}")


if __name__ == "__main__":
    main()
