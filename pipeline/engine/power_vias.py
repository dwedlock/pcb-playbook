"""Routing stage: relief vias where the routing has pushed a power path's current through too few vias. A designer who
sees a via over its current puts another beside it; this does the same, and checks the result with the power gate's
own solver.

cs_probe route 8 (2026-11-14): the bench input's 7.6 A ground return passed gate B (C74.2's 0.2 mm via at 0.47 A of its
1.00 A), then the routed lines on L1 and L8 (BN_VCC between C74's and R74's pads, BN_SW1, the bench converter's L8
leads) cut the outer pours round the 8 mOhm sense resistor R74 into pieces, and the current crowded into the vias
left inside R74's piece: C74.2's via at 1.56 A, two more over 1.0 A, and the route's end gate failed. Route 1
(2026-11-03) had cut the same pour, and gate B took four 0.3 mm vias into R74.2's pad for it.

The paths of the nets the routing stage pours and cuts (GND and board.py GROUND_NETS; POWER_VIAS_NETS="VSYS,GND" names
others, "all" every path's net) are solved as power_gate.py solves them, on the crop and on the net's whole copper.
Each via over its current there (power_gate.VIA_A per 0.3 mm of drill; an ACCEPTED_VIAS entry is left alone) gets
relief vias of its net, at most RELIEF_R from it, nearest first, the HighCurrent size (0.6 / 0.3 mm, 1.5 A) before the
stitching size (gnd_pour.VIA_D / VIA_DRILL) at about the same distance. A spot:
  - holds the via's disc inside the hot via's piece of the net's copper (fills and pads) on each outer layer the hot
    via is in, and inside the net's copper on each inner layer it is in; when fewer spots than needed pass that, inside
    its smallest outer piece at least (the one the routing cut off, which the current must cross the via to leave);
  - lies wholly inside one of the net's pads (exact_violations allows that only in a board.py VIA_IN_PAD pad) or
    clear of it by power_patch.VIA_PAD_MARGIN, never astride its edge;
  - keeps out of other nets' inner islands (gnd_pour.islands: the island layer's background excepted, as island_vias
    does) and from under IC bodies (bodies.py, NO_UNDER_BODY);
  - is clean by power_patch.exact_violations (clearances, hole to hole, own pads, keep-outs).
A hot via of I amps under a limit L gets ceil(I / (FILL x L)) - 1 of them (at least one). After a kicad-cli refill the
paths are solved again, for up to POWER_VIAS_ROUNDS rounds; a round that places nothing ends it. A path that fails for
any other reason (its drop, an open, track heating) is reported and left as it is: no via fixes those. The end checks'
power gate stays the record. Writes route/power_vias.json.

    python run.py power_vias [board]                                   system python with numpy (the solver)
    <kicad python> run.py power_vias --place <board> <requests> <out>  the vias (JSON in, JSON out), called by main"""
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

RELIEF_R = float(os.environ.get("POWER_VIAS_R", "2.5"))        # mm: relief vias this near the hot via at most
STEP = 0.05                                                     # mm: the spot grid round the hot via
BIN = 0.25                                                      # mm: spots this close in distance rank by size first
FILL = 0.7                 # a hot via of I amps gets ceil(I / (FILL x limit)) - 1 relief vias (I/L 1.56: 2; 1.12: 1)
ROUNDS = int(os.environ.get("POWER_VIAS_ROUNDS", "3"))
CHECKS = 400               # spots per hot via checked exactly (power_patch.exact_violations), best first
SIZES = ((0.6, 0.3),)      # mm: the HighCurrent via (power_links' default) first; gnd_pour's stitching via follows


def relief_count(amps, limit):
    """Relief vias for a via carrying `amps` under its `limit`: ceil(amps / (FILL x limit)) - 1, at least one."""
    return max(1, math.ceil(amps / (FILL * limit) - 1e-9) - 1)


def scope_nets(paths):
    """The nets whose paths this step solves: POWER_VIAS_NETS (a comma list, or "all"), else GND and GROUND_NETS."""
    import board_cfg as BC
    names = os.environ.get("POWER_VIAS_NETS", "").strip()
    have = {p["net"] for p in paths}
    if names == "all":
        return have
    want = {n.strip() for n in names.split(",") if n.strip()} if names else {"GND"} | set(BC.get("GROUND_NETS", ()))
    return have & want


# ------------------------------------------------------------------------------------------------ the solves (numpy)
def solve(board, paths, work):
    """Each path solved as power_gate.main solves it: [{path, ok, why, hot: [vias over their limit, worst first]}]."""
    import power_gate as PG
    import toolpaths
    stack = PG.read_stack(board)
    nets = sorted({p["net"] for p in paths})
    js = os.path.join(work, "power_vias_geom.json")
    r = subprocess.run([toolpaths.kicad_py(), os.path.join(HERE, "power_geom.py"), board, js, ",".join(nets)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"power_vias: power_geom failed: {r.stderr[-800:]}")
    G = json.load(open(js))
    stack["stackup_names"], stack["layers"] = stack["layers"], G["layers"]
    unfilled = {}
    for u in G.get("unfilled", []):
        unfilled.setdefault(u.split()[0], []).append(u)
    PG._W.update(paths=paths, G=G, stack=stack, unfilled=unfilled)
    out = []
    for path, (res, resw, _held, secs) in zip(paths, PG.solve_all(len(paths))):
        ok, why = PG.evaluate(path, res)
        if resw is not None:
            okw, whyw = PG.evaluate(path, resw)
            ok, why = ok and okw, why + [f"whole net: {w}" for w in whyw]
        hot = {}
        for rr in (res, resw or {}):
            for v in rr.get("vias") or []:
                if v["amps"] > v["limit"] and not PG.accepted_via(v, path["net"]):
                    k = (round(v["x_kicad"], 3), round(v["y_kicad"], 3))
                    if k not in hot or v["amps"] > hot[k]["amps"]:
                        hot[k] = dict(v, net=path["net"])
        other = [w for w in why if "via(s) over their current" not in w]
        out.append(dict(path=path, ok=ok, why=why, other=other, secs=round(secs),
                        hot=sorted(hot.values(), key=lambda v: -v["amps"] / v["limit"])))
    return out


def main(board):
    import power_gate as PG
    paths_all = PG.PATHS[PG.BOARD]
    nets = scope_nets(paths_all)
    paths = [p for p in paths_all if p["net"] in nets]
    out_dir = os.path.join(PG.PRJ, "route")
    os.makedirs(out_dir, exist_ok=True)
    rec = dict(board=os.path.basename(board), nets=sorted(nets), rounds=[], added=[])
    if not paths:
        print(f"power vias: no power path on {', '.join(sorted(nets)) or 'the nets in scope'}; nothing to do")
        json.dump(rec, open(os.path.join(out_dir, "power_vias.json"), "w", encoding="utf-8", newline="\n"), indent=1)
        return 0
    import toolpaths
    import tempfile
    work = tempfile.mkdtemp(prefix="power_vias_")
    left = []
    for rnd in range(ROUNDS + 1):
        res = solve(board, paths, work)
        fail = [r for r in res if not r["ok"]]
        hot = {}
        for r in fail:
            for v in r["hot"]:
                k = (round(v["x_kicad"], 3), round(v["y_kicad"], 3))
                names = hot[k]["paths"] if k in hot else []
                if k not in hot or v["amps"] / v["limit"] > hot[k]["amps"] / hot[k]["limit"]:
                    hot[k] = dict(v, paths=names)     # the worst solve's figures, every failing path's name
                hot[k]["paths"].append(r["path"]["name"])
        hot = sorted(hot.values(), key=lambda v: -v["amps"] / v["limit"])
        rd = dict(round=rnd, solved=len(res), failing=[dict(path=r["path"]["name"], why=r["why"]) for r in fail],
                  hot=[{k: v[k] for k in ("net", "x", "y", "drill", "amps", "limit")} for v in hot], placed=[])
        rec["rounds"].append(rd)
        print(f"power vias: round {rnd}: {len(res)} path(s) solved, {len(fail)} failing, {len(hot)} via(s) over their "
              f"current" + "".join(f"\n    {v['net']} via ({v['x']}, {v['y']}) {v['drill']} mm: {v['amps']:.2f} of "
                                   f"{v['limit']:.2f} A ({'; '.join(v['paths'])})" for v in hot), flush=True)
        left = [r for r in fail]
        if not hot or rnd == ROUNDS:
            break
        reqs = [dict(net=v["net"], x_kicad=v["x_kicad"], y_kicad=v["y_kicad"], x=v["x"], y=v["y"], amps=v["amps"],
                     limit=v["limit"], drill=v["drill"], k=relief_count(v["amps"], v["limit"])) for v in hot]
        rq, po = os.path.join(work, f"requests_{rnd}.json"), os.path.join(work, f"placed_{rnd}.json")
        json.dump(reqs, open(rq, "w", encoding="utf-8"), indent=1)
        r = subprocess.run([toolpaths.kicad_py(), "-u", os.path.join(HERE, "run.py"), "power_vias", "--place", board,
                            rq, po], capture_output=True, text=True)
        sys.stdout.write(r.stdout)
        if r.returncode != 0:
            raise SystemExit(f"power_vias: placing failed: {(r.stdout + r.stderr)[-800:]}")
        placed = json.load(open(po))
        rd["placed"] = placed
        rec["added"] += placed
        if not placed:
            print("power vias: no clean spot for a relief via; the end checks' power gate will list the paths")
            break
    for r in left:
        rest = r["other"] or ([] if not r["hot"] else ["via(s) still over their current"])
        print(f"power vias: {r['path']['name']} still fails: {'; '.join(rest or r['why'])}")
    rec["failing"] = [dict(path=r["path"]["name"], why=r["why"]) for r in left]
    json.dump(rec, open(os.path.join(out_dir, "power_vias.json"), "w", encoding="utf-8", newline="\n"), indent=1)
    print(f"power vias: {len(rec['added'])} relief via(s) added; {len(left)} path(s) of {', '.join(sorted(nets))} "
          f"still failing (route/power_vias.json)")
    return 1 if left else 0


# ------------------------------------------------------------------------------------------------ the vias (KiCad)
def _disc(pcbnew, MM, x, y, r):
    return [pcbnew.VECTOR2I(MM(x), MM(y))] + \
           [pcbnew.VECTOR2I(MM(x + r * math.cos(a * math.pi / 4)), MM(y + r * math.sin(a * math.pi / 4)))
            for a in range(8)]


def net_copper(b, net, layer, box):
    """The net's copper on one layer, cut to box (KiCad mm x0, y0, x1, y1): its zones' fills and its pads."""
    import pcbnew
    import gnd_pour as GP
    import netnames as NN
    ps = pcbnew.SHAPE_POLY_SET()
    for z in b.Zones():
        if not z.GetIsRuleArea() and NN.bare(z.GetNetname()) == net and z.IsOnLayer(layer):
            ps.BooleanAdd(z.GetFilledPolysList(layer))
    bb = pcbnew.BOX2I(pcbnew.VECTOR2I(pcbnew.FromMM(box[0]), pcbnew.FromMM(box[1])),
                      pcbnew.VECTOR2L(pcbnew.FromMM(box[2] - box[0]), pcbnew.FromMM(box[3] - box[1])))
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if NN.bare(p.GetNetname()) == net and p.IsOnLayer(layer) and p.GetBoundingBox().Intersects(bb):
                p.TransformShapeToPolygon(ps, layer, 0, pcbnew.FromMM(0.005), pcbnew.ERROR_INSIDE)
    ps.Simplify()
    return GP.clip_box(ps, *box)


def spots(b, rq, isl):
    """Relief spots round one hot via, best first: [(strict, x, y, d, drill)] (KiCad mm). strict: inside the hot via's
    piece on every outer layer it is in; else inside its smallest such piece (the module docstring)."""
    import pcbnew
    import gnd_pour as GP
    import power_patch as PP
    MM = pcbnew.FromMM
    net, hx, hy = rq["net"], rq["x_kicad"], rq["y_kicad"]
    m = RELIEF_R + 1.0
    box = (hx - m, hy - m, hx + m, hy + m)
    outer = (pcbnew.F_Cu, pcbnew.B_Cu)
    hot = pcbnew.VECTOR2I(MM(hx), MM(hy))
    own_outer, inner = [], []                 # the hot via's piece on each outer layer; the net's copper on inner ones
    for l in b.GetEnabledLayers().CuStack():
        ps = net_copper(b, net, l, box)
        j = next((j for j in range(ps.OutlineCount()) if ps.Contains(hot, j)), None)
        if j is not None:
            (own_outer if l in outer else inner).append((ps, j))
    if not own_outer:
        return []
    # the outer layer where the hot via's piece is smallest: the piece the routing cut off, which the current must
    # leave or enter through the via (a spot outside it relieves nothing)
    least = min(range(len(own_outer)), key=lambda i: abs(own_outer[i][0].COutline(own_outer[i][1]).Area()))
    li = None
    if isl is not None and isl.OutlineCount():
        li = GP.clip_box(isl, *box)
        li = li if li.OutlineCount() else None
    near, drills = _near(b, net, box)
    h2h = PP.hole_gap()
    own = _own_pads(b, net, box)
    cands = []
    n = int(RELIEF_R / STEP)
    for si, (vd, vdrill) in enumerate(SIZES + ((GP.VIA_D, GP.VIA_DRILL),)):
        r = vd / 2
        for i in range(-n, n + 1):
            for k in range(-n, n + 1):
                x, y = hx + i * STEP, hy + k * STEP
                d = math.hypot(x - hx, y - hy)
                if d > RELIEF_R or d < vdrill / 2 + rq["drill"] / 2:
                    continue
                pts = _disc(pcbnew, MM, x, y, r)
                if li is not None and li.Collide(pts[0], MM(r + GP.CLR)):
                    continue                  # through another net's inner island (island_vias would take it out)
                if not all(all(ps.Contains(v) for v in pts) for ps, _j in inner):
                    continue
                if _blocked(x, y, r, vdrill, near, drills, h2h):
                    continue
                if any(pp.Collide(pts[0], MM(r + PP.VIA_PAD_MARGIN)) and not all(pp.Contains(v) for v in pts)
                       for pp in own):
                    continue                  # astride one of its own pads' edges: wholly in the pad or clear of it
                ins = [all(ps.Contains(v, j) for v in pts) for ps, j in own_outer]
                if all(ins) or ins[least]:
                    cands.append((not all(ins), round(d / BIN), si, d, all(ins), x, y, vd, vdrill))
    cands.sort(key=lambda c: c[:4])
    return [c[4:] for c in cands]


def _near(b, net, box):
    """Other nets' tracks and vias near box ([(kind, x0, y0, x1, y1, half width, clearance)], every layer: a through via
    meets them all), and every drill there ([(x, y, radius)]: the hole-to-hole rule takes any two holes)."""
    import pcbnew
    import netnames as NN
    import power_patch as PP
    TO = pcbnew.ToMM
    bb = pcbnew.BOX2I(pcbnew.VECTOR2I(pcbnew.FromMM(box[0]), pcbnew.FromMM(box[1])),
                      pcbnew.VECTOR2L(pcbnew.FromMM(box[2] - box[0]), pcbnew.FromMM(box[3] - box[1])))
    near, drills = [], []
    for t in b.GetTracks():
        if not bb.Intersects(t.GetBoundingBox()):
            continue
        n = NN.bare(t.GetNetname())
        if t.GetClass() == "PCB_VIA":
            x, y = TO(t.GetPosition().x), TO(t.GetPosition().y)
            drills.append((x, y, TO(t.GetDrillValue()) / 2))
            if n != net:
                near.append((x, y, x, y, TO(t.GetWidth(pcbnew.F_Cu)) / 2, PP.pair_clearance(net, n) + PP.MARGIN))
        elif n != net:
            near.append((TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y),
                         TO(t.GetWidth()) / 2, PP.pair_clearance(net, n) + PP.MARGIN))
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.HasHole() and bb.Intersects(p.GetBoundingBox()):
                q, h = p.GetPosition(), p.GetDrillSize()
                drills.append((TO(q.x), TO(q.y), TO(max(h.x, h.y)) / 2))
    return near, drills


def _own_pads(b, net, box):
    """The net's SMD pads near box, one polygon each (a relief via sits wholly in a pad, where VIA_IN_PAD allows it,
    or clear of it by power_patch.VIA_PAD_MARGIN: never astride its edge)."""
    import pcbnew
    import netnames as NN
    bb = pcbnew.BOX2I(pcbnew.VECTOR2I(pcbnew.FromMM(box[0]), pcbnew.FromMM(box[1])),
                      pcbnew.VECTOR2L(pcbnew.FromMM(box[2] - box[0]), pcbnew.FromMM(box[3] - box[1])))
    out = []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if NN.bare(p.GetNetname()) == net and not p.HasHole() and p.GetBoundingBox().Intersects(bb):
                ps = pcbnew.SHAPE_POLY_SET()
                lay = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
                p.TransformShapeToPolygon(ps, lay, 0, pcbnew.FromMM(0.005), pcbnew.ERROR_INSIDE)
                out.append(ps)
    return out


def _blocked(x, y, r, drill, near, drills, h2h):
    """A quick look before the exact check: the via's disc within clearance of another net's track or via on any
    layer, or its drill within the hole-to-hole rule (h2h, mm drill edge to drill edge) of any drill."""
    import gnd_pour as GP
    if any(math.hypot(x - hx, y - hy) < drill / 2 + hr + h2h for hx, hy, hr in drills):
        return True
    return any(GP.seg_dist(x, y, ax, ay, bx, by) < r + hw + cl for ax, ay, bx, by, hw, cl in near)


def place(path, reqs):
    """Relief vias for each request (net, hot via KiCad mm, k): added to the board, saved, refilled with kicad-cli.
    Returns what went in (board frame and KiCad mm, size, the hot via it relieves)."""
    import pcbnew
    from kio import load_board, save_board
    import gnd_pour as GP
    import netnames as NN
    import power_patch as PP
    import power_stage as PS
    import bodies as BD
    MM, TO = pcbnew.FromMM, pcbnew.ToMM
    b = load_board(path)
    cs = BD.cores(b) if BD.enabled() else []
    added = []
    isl_by_net = {}
    for rq in reqs:
        net = rq["net"]
        if net not in isl_by_net:
            isl_by_net[net] = GP.islands(b, net)
        got = tried = 0
        cands = spots(b, rq, isl_by_net[net])
        for strict, x, y, vd, vdrill in cands:          # the strict spots first (spots' order), then the others
            if got >= rq["k"] or tried >= CHECKS:
                break
            tried += 1
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
            v.SetWidth(MM(vd)); v.SetDrill(MM(vdrill)); v.SetNet(NN.find(b, net))
            v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            b.Add(v)
            bad = PP.exact_violations(b, [v], net)
            if not bad and cs:
                bad = BD.hits(cs, [v], net)
            if bad:
                b.Delete(v)
                continue
            got += 1
            bx, by = PS.Bf(x, y)
            added.append(dict(net=net, at=[round(x, 4), round(y, 4)], board=[round(bx, 3), round(by, 3)], d=vd,
                              drill=vdrill, strict=strict, relieves=[rq["x"], rq["y"]],
                              hot_amps=rq["amps"], hot_limit=rq["limit"]))
            print(f"power vias: {net} relief via {vd} / {vdrill} mm at ({bx:.2f}, {by:.2f}) beside the via at "
                  f"({rq['x']}, {rq['y']}) ({rq['amps']:.2f} of {rq['limit']:.2f} A)"
                  + ("" if strict else ", in its smallest outer piece only"))
        if got < rq["k"]:
            print(f"power vias: {net} via at ({rq['x']}, {rq['y']}): {got} of {rq['k']} relief via(s) found a clean "
                  f"spot ({len(cands)} spot(s) in its copper)")
    if added:
        save_board(path, b)
        GP.refill(path)
    return added


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--place":
        out = place(sys.argv[2], json.load(open(sys.argv[3])))
        json.dump(out, open(sys.argv[4], "w", encoding="utf-8"), indent=1)
        sys.exit(0)
    import power_gate as PG
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(PG.PRJ, f"{PG.BOARD}.kicad_pcb")))
