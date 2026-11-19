"""Impedance lines over their via budget (IPC check 6, ref_plane.py: RF nets 2 vias, other impedance nets 4; board.py
IMPEDANCE_MAX_VIAS), joined again with fewer vias. The routing stage's own copper of such a net is taken up (never the
frozen gate B copy's copper, canon.py --kept, nor the owner's hand routes) and the net joined again by power_join's A*
(route_finish's settings: the class width, the fast layers placement.FAST_LAYERS, the inner layers' direction costs),
shortest link first, with a via dearer at each try (ZLINE_VIA_COSTS grid steps, 100, 300, 1000; route_finish's is
30), so the A* buys a via only where staying on one layer costs more than that. Then the net and its partner (the
pair's other line) are tried together, each order. A try is kept only when every net in it is joined and within its
budget, a DRC of the refilled board has no more errors and no more unconnected signal or power items than before,
every inner signal layer's wrong-way copper stays at or under route_report's 15 % (or under what it was), and the
power gate still passes; else the board stays exactly as it was and the net is listed. A try whose new copper cuts a
GND pour piece off (a pad that reached its vias through the outer pour) is joined again with the net's tracks kept out
of the ground round that piece as it was poured before (ZLINE_GUARD mm round it, up to ZLINE_GUARD_ROUNDS times); a
try that still cuts one off is not kept. Scripted nets (route_scripted) and sense nets are left to their scripts.

cs_probe 2026-11-06: Freerouting laid PTI_DN (USB90) with 6 vias where the budget is 4: three L1 / L3 hops past its
partner PTI_DP and the pin fan-outs round U15; the finish stage's impedance check stopped the fab package. The first
re-join (3 vias) wrapped round U15's west pin column on L1 and cut its GND pin 2 off the pour, with no room for a via.

Runs in the route tail after the dangling step (pcb.py), before the GND pour. On a board already past that, re-run the
route tail from it (ROUTE_FROM=zline_vias pcb.py <board> route: the GND steps and the route end's checks follow), then
the tidy stage.
    PCB_PROJECT=<board> python run.py zline_vias <board.kicad_pcb>   (KiCad's python; writes route/zline_vias.json)
"""
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import board_cfg as BC                                        # noqa: E402
from kio import load_board, save_board                       # noqa: E402
import netnames as NN                                         # noqa: E402
import bodies as BD                                           # noqa: E402
import chip_spokes as CS                                      # noqa: E402
import gnd_pour as GP                                         # noqa: E402
import power_join as PJ                                       # noqa: E402
import power_patch as PP                                      # noqa: E402
import ref_plane as RP                                        # noqa: E402
import route_finish as RF                                     # noqa: E402
import route_report as RR                                     # noqa: E402
import zone_clear as ZC                                       # noqa: E402

PRJ = RF.PRJ
HERE = os.path.dirname(os.path.abspath(__file__))
VIA_COSTS = tuple(float(v) for v in os.environ.get("ZLINE_VIA_COSTS", "100,300,1000").split(",") if v)
PAD = float(os.environ.get("ZLINE_PAD", "8"))                 # mm: the A* window round each link's two ends
MAX_NODES = int(os.environ.get("ZLINE_MAX_NODES", "3000000"))
GUARD_MM = float(os.environ.get("ZLINE_GUARD", "1.5"))         # mm: the ground kept round a GND piece a try cut off
GUARD_ROUNDS = int(os.environ.get("ZLINE_GUARD_ROUNDS", "2"))
TO, MM = pcbnew.ToMM, pcbnew.FromMM


def left_alone():
    """Bare names of the nets whose copper comes from a script (route_scripted's RF and crystal nets, sense nets)."""
    out = set()
    flags = (PP.ESCAPE, PP.STRAIGHTEN, PJ.STRAIGHTEN)     # route_scripted sets these at import: keep route_finish's
    try:
        import route_scripted as RSC
        out |= set(RSC.scripted_nets())
    except Exception:
        pass
    PP.ESCAPE, PP.STRAIGHTEN, PJ.STRAIGHTEN = flags
    try:
        out |= {NN.bare(n) for n in RF.RS.nets()}
    except Exception:
        pass
    return out


def project_copy(src, folder):
    """`src` as <board name>.kicad_pcb in `folder`, with the board's .kicad_pro and .kicad_dru (kicad-cli reads the
    rules from them)."""
    os.makedirs(folder, exist_ok=True)
    dst = os.path.join(folder, f"{BC.NAME}.kicad_pcb")
    shutil.copyfile(src, dst)
    for ext in ("kicad_pro", "kicad_dru"):
        p = os.path.join(PRJ, f"{BC.NAME}.{ext}")
        if os.path.exists(p):
            shutil.copyfile(p, os.path.join(folder, f"{BC.NAME}.{ext}"))
    return dst


def counts(j):
    """(DRC errors, unconnected items of signal and power nets, unconnected GND pour pieces) of a DRC report."""
    ground = {"GND"} | {NN.bare(g) for g in BC.get("GROUND_NETS", ())}
    sig = gnd = 0
    for u in j.get("unconnected_items", []):
        m = re.search(r"\[([^\]]*)\]", u["items"][0]["description"]) if u.get("items") else None
        if m and NN.bare(m.group(1)) in ground:
            gnd += 1
        else:
            sig += 1
    return sum(1 for v in j.get("violations", []) if v["severity"] == "error"), sig, gnd


def wrong(path):
    b = load_board(path)
    out = {}
    for name, (h, v, d) in RR.layer_dirs(b).items():
        w = RR.wrong_way(h, v, d, name)
        if w is not None:
            out[name] = round(w, 2)
    return out


def power_gate(path, folder):
    """True when the power gate passes on the board at `path` (its report goes to `folder`)."""
    env = dict(os.environ, POWER_GATE_OUT=folder, PCB_PROJECT=PRJ)
    r = subprocess.run([sys.executable, "-u", os.path.join(HERE, "run.py"), "power_gate", path], env=env,
                       capture_output=True, text=True)
    return r.returncode == 0


def via_counts(b, nets):
    """{bare net name: vias} for the nets (bare names) in `nets`."""
    c = collections.Counter()
    for t in b.GetTracks():
        n = NN.bare(t.GetNetname())
        if t.GetClass() == "PCB_VIA" and n in nets:
            c[n] += 1
    return c


def apart(b, net="GND"):
    """[(pad names, {layers}, (x0, y0, x1, y1) nm)] of the net's outer pour pieces apart from its main group and not
    tied to an inner fill through their own vias: gnd_pour.join_orphans' view (a refilled board)."""
    gs = GP.groups(b, net)
    if len(gs) < 2:
        return []
    main, fills, names = gs[0], GP.inner_fills(b, net), GP.pad_index(b, net)
    out = []
    for g in gs[1:]:
        if fills and GP.plane_tied(g, main, fills):
            continue
        lays = {l for _k, ls, _q in g for l in ls}
        box = (min(q.GetLeft() for _k, _l, q in g), min(q.GetTop() for _k, _l, q in g),
               max(q.GetRight() for _k, _l, q in g), max(q.GetBottom() for _k, _l, q in g))
        out.append((tuple(GP.piece_pads(g, names)), lays, box))
    return out


def guard_regions(before_b, pieces, net="GND"):
    """[(layer, SHAPE_POLY_SET)]: the net's fill on the board as it was (refilled), within GUARD_MM of each piece the
    new copper cut off, on the piece's layers: the ground through which the piece reached the rest of the net."""
    out = []
    g = MM(GUARD_MM)
    for _names, lays, (x0, y0, x1, y1) in pieces:
        for l in lays:
            fill = pcbnew.SHAPE_POLY_SET()
            for z in before_b.Zones():
                if not z.GetIsRuleArea() and NN.bare(z.GetNetname()) == net and z.IsOnLayer(l):
                    fill.BooleanAdd(pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(l)))
            box = pcbnew.SHAPE_POLY_SET()
            box.NewOutline()
            for x, y in ((x0 - g, y0 - g), (x1 + g, y0 - g), (x1 + g, y1 + g), (x0 - g, y1 + g)):
                box.Append(int(x), int(y))
            fill.BooleanIntersection(box)
            if fill.OutlineCount():
                out.append((l, fill))
    return out


def guard_obstacles(guard, half, net="GND"):
    """power_join EXTRA-style ('poly', points) obstacles of the guard regions, grown by the pour's clearance and
    `half` (half the track, or the via): [(layer, net, shape)]."""
    out = []
    for l, ps in guard:
        g = pcbnew.SHAPE_POLY_SET(ps)
        g.Inflate(MM(ZC.CLR + half), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
        g.Fracture()
        for i in range(g.OutlineCount()):
            o = g.Outline(i)
            out.append((l, net, ("poly", [(TO(o.CPoint(k).x), TO(o.CPoint(k).y)) for k in range(o.PointCount())])))
    return out


def join_layers(net, kind, used):
    """A pair line: the fast layers (placement.FAST_LAYERS, beside a solid plane), else the layers it used; an RF line:
    only the layers it used (RF stays on L1 over L2, playbook rule 9)."""
    if kind != "RF" and RF.FAST_LAYERS:
        return tuple(sorted(RF.FAST_LAYERS))
    return tuple(sorted(used.get(net) or {pcbnew.F_Cu}))


# taken out of each re-join here and of route_finish's joins: power_join.prune
prune = PJ.prune


def attempt(path, group, nets, vc, frozen, hand, gate_b, folder, vd, vh, guard=()):
    """Take up the routing copper of each net in `group` (bare names), join the nets again in that order at via cost
    `vc`, kept out of the `guard` regions (guard_regions), and save the result to `folder`. (path of the try,
    {net: vias}, why it failed or '')."""
    b = load_board(path)
    left = collections.Counter(frozen)
    used, gone = {}, 0
    for t in list(b.GetTracks()):
        n = NN.bare(t.GetNetname())
        if n not in group:
            continue
        if t.GetClass() != "PCB_VIA":
            used.setdefault(n, set()).add(t.GetLayer())
        k = RF.ckey(t)
        if left[k] > 0:
            left[k] -= 1                       # the frozen gate B copy's copper stays
            continue
        if RF.hkey(t) in hand:
            continue                           # the owner's hand routes stay
        g = t.GetParentGroup()
        if g is not None:
            g.RemoveItem(t)
        b.Delete(t)
        gone += 1
    ripped = project_copy(path, os.path.join(folder, "ripped"))
    save_board(ripped, b)
    j = PP.drc_nets(ripped, set(group), os.path.join(folder, "ripped", "drc.json"))
    prs = [(n, ends) for n, ends in RF.pairs(j) if n in group]
    b = load_board(ripped)
    had = {t.m_Uuid.AsString() for t in b.GetTracks()}
    keep = PP.keepouts(b)
    zones = ZC.power_zones(gate_b)
    strips = RF.strip_keep(gate_b, vd / 2)
    cores = BD.cores(b) if BD.enabled() else None
    order = {n: i for i, n in enumerate(group)}
    prs.sort(key=lambda pr: (order[pr[0]], abs(pr[1][0][0] - pr[1][1][0]) + abs(pr[1][0][1] - pr[1][1][1])))
    for net, (a, c) in prs:
        ok = False
        for rnd in (0, 2):                     # route_finish's first grid, then its fine one (0.025 mm)
            RF.setup_pair(b, net, a, c, rnd, zones, strips, cores, vd, vh)
            PJ.W = PP.class_width(net)         # an impedance line at its class width or not at all
            PJ.EXTRA = list(PJ.EXTRA) + guard_obstacles(guard, PJ.W / 2)
            PJ.EXTRA_VB = list(PJ.EXTRA_VB) + [(n, sh) for _l, n, sh in guard_obstacles(guard, vd / 2)]
            PJ.LAYERS = join_layers(net, nets[net]["kind"], used)
            PJ.VIA_COST = vc
            PJ.PAD = max(PJ.PAD, PAD)
            PJ.MAX_NODES = max(PJ.MAX_NODES, MAX_NODES)
            if PJ.join(b, net, a, c, keep) or RF.corridor_join(b, net, a, c, keep):
                ok = True
                break
        if not ok:
            return None, {}, f"{net}: {a[2][:30]} -> {c[2][:30]} not joined ({PJ.FAIL[0]})"
    new = [t for t in b.GetTracks() if t.m_Uuid.AsString() not in had]
    pruned = prune(b, new)
    if pruned:
        print(f"    {'+'.join(group)}: {pruned} new segment(s) that only doubled the net's copper taken out")
    for t in b.GetTracks():
        if NN.bare(t.GetNetname()) in group:
            t.SetLocked(True)
    out = project_copy(ripped, os.path.join(folder, "try"))
    save_board(out, b)
    j = PP.drc_nets(out, set(group), os.path.join(folder, "try", "drc.json"))
    still = [n for n, _ in RF.pairs(j) if n in group]
    if still:
        return None, {}, f"{sorted(set(still))} still open after the joins"
    return out, dict(via_counts(b, set(group))), ""


def main(path):
    t0 = time.time()
    out_dir = os.path.join(PRJ, "route")
    os.makedirs(out_dir, exist_ok=True)
    rep = os.path.join(out_dir, "zline_vias.json")
    b = load_board(path)
    nets = {NN.bare(n): v for n, v in RP.impedance_nets(b, path).items()}      # bare names from here on
    vias = via_counts(b, set(nets))
    over = [n for n in sorted(nets) if vias[n] > nets[n]["max_vias"]]
    res = dict(board=os.path.basename(path), check="impedance lines over their via budget (IPC check 6)",
               over={n: dict(vias=vias[n], budget=nets[n]["max_vias"]) for n in over}, results={})

    def done(msg):
        open(rep, "w", encoding="utf-8", newline="\n").write(json.dumps(res, indent=1) + "\n")
        print(f"zline_vias: {msg} ({time.time() - t0:.0f} s; route/zline_vias.json)")
        return 0
    if not over:
        return done("every impedance line within its via budget")
    gb = os.path.join(PRJ, "gateB", f"{BC.NAME}_power.kicad_pcb")
    if not os.path.exists(gb):
        return done(f"{len(over)} net(s) over budget, no frozen gate B copy to tell the routing copper by: left")
    gate_b = load_board(gb)
    frozen = collections.Counter(RF.ckey(t) for t in gate_b.GetTracks())
    hand = RF.hand_keys()
    alone = left_alone()
    vd, vh = RF.via_size()
    RF.set_dirs()
    tmp = tempfile.mkdtemp(prefix="zline_vias_")
    before = {}

    def baseline():
        if not before:
            ref = project_copy(path, os.path.join(tmp, "before"))
            before["drc"] = counts(CS.refill_drc(ref))
            before["wrong"] = wrong(ref)
            before["ref"] = ref
            before["board"] = load_board(ref)            # refilled: guard_regions reads its GND fill
            before["apart"] = {p[0] for p in apart(before["board"])}
            print(f"  before: DRC errors {before['drc'][0]}, unconnected {before['drc'][1]} (GND pieces "
                  f"{before['drc'][2]}); wrong-way {before['wrong']}")
        return before

    def power_before():
        """The power gate on the board as it was (asked only when a try fails it: the gate takes minutes)."""
        if "power" not in baseline():
            before["power"] = power_gate(before["ref"], os.path.join(tmp, "before", "power"))
            print(f"  before: power gate {'PASS' if before['power'] else 'FAIL'}")
        return before["power"]

    def one(n, group, vc, row):
        """One via cost for one group: tried again clear of the ground round each GND piece a try cuts off (up to
        GUARD_ROUNDS times). The kept try's summary, or None."""
        guard, cut_at = [], []
        for gr in range(GUARD_ROUNDS + 1):
            folder = os.path.join(tmp, f"{len(row['tries'])}")
            cand, vc_n, why = attempt(path, group, nets, vc, frozen, hand, gate_b, folder, vd, vh, guard)
            tr = dict(nets=list(group), via_cost=vc, vias=dict(vc_n))
            if cut_at:
                tr["clear_of_gnd_at"] = list(cut_at)
            row["tries"].append(tr)
            what = f"  {n}: {'+'.join(group)} at via cost {vc:g}" + (f", clear of the GND at {', '.join(cut_at)}"
                                                                     if cut_at else "")
            if not cand:
                tr["why"] = why
                print(f"{what}: {why}")
                return None
            if any(vc_n.get(g, 0) > nets[g]["max_vias"] for g in group):
                tr["why"] = f"over budget: {tr['vias']}"
                print(f"{what}: joined, {tr['vias']} vias")
                return None
            base = baseline()
            drc = counts(CS.refill_drc(cand))
            tr["gnd_pieces"] = drc[2]
            cut = [p for p in apart(load_board(cand)) if p[0] not in base["apart"]] if drc[2] > base["drc"][2] else []
            names = sorted({nm for p in cut for nm in p[0]}) or ["a piece with no pad"]
            if cut and gr < GUARD_ROUNDS:
                guard += guard_regions(base["board"], cut)
                cut_at += [nm for nm in names if nm not in cut_at]
                tr["why"] = f"cuts the GND at {', '.join(names)} off its pour: joined again clear of it"
                print(f"{what}: {tr['vias']} vias, {tr['why']}")
                continue
            ww = wrong(cand)
            bad_w = {k: v for k, v in ww.items() if v > max(RR.WRONG_MAX, base["wrong"].get(k, 0) + 0.05)}
            why = []
            if drc[0] > base["drc"][0] or drc[1] > base["drc"][1]:
                why.append(f"DRC errors {drc[0]}, unconnected {drc[1]} (before {base['drc'][0]}, {base['drc'][1]})")
            if drc[2] > base["drc"][2]:
                why.append(f"GND pour pieces {drc[2]} (before {base['drc'][2]}; at {', '.join(names)})")
            if bad_w:
                why.append(f"wrong-way copper {bad_w}")
            if not why and not power_gate(cand, os.path.join(folder, "power")) and power_before():
                why.append("the power gate fails")
            if why:
                tr["why"] = "; ".join(why)
                print(f"{what}: {tr['vias']} vias, not kept: {tr['why']}")
                return None
            shutil.copyfile(cand, path)               # refilled by the DRC above
            tr["kept"] = True
            return dict(group=list(group), via_cost=vc, vias=tr["vias"], drc=list(drc), wrong_way=ww,
                        clear_of_gnd_at=list(cut_at))
        return None

    try:
        for n in over:
            row = res["results"].setdefault(n, dict(before=vias[n], budget=nets[n]["max_vias"], tries=[]))
            if n in alone:
                row["kept"] = False
                row["why"] = "a scripted or sense net: its script lays it"
                print(f"  {n}: {vias[n]} vias, budget {nets[n]['max_vias']}: scripted, left to its script")
                continue
            p = RP.partner(n, nets)
            groups = [(n,)] + ([(n, p), (p, n)] if p and p not in alone else [])
            kept = None
            for group in groups:
                for vc in VIA_COSTS:
                    kept = one(n, group, vc, row)
                    if kept:
                        break
                if kept:
                    break
            row["kept"] = bool(kept)
            if kept:
                row.update(kept)
                print(f"  {n}: {vias[n]} -> {kept['vias']} vias (budget {nets[n]['max_vias']}), "
                      f"{'+'.join(kept['group'])} joined again at via cost {kept['via_cost']:g}"
                      + (f" clear of the GND at {', '.join(kept['clear_of_gnd_at'])}" if kept["clear_of_gnd_at"] else "")
                      + f"; DRC errors {kept['drc'][0]}, unconnected {kept['drc'][1]}, GND pieces {kept['drc'][2]}")
            else:
                row["why"] = "no try within the budget and the checks: the board is as it was"
                print(f"  {n}: {vias[n]} vias, budget {nets[n]['max_vias']}: no try kept, left as it was")
    finally:
        if os.environ.get("ZLINE_KEEP") == "1":          # each try's boards, for a look
            print(f"  tries kept in {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    left = [k for k, v in res["results"].items() if not v.get("kept")]
    return done(f"{len(over) - len(left)} of {len(over)} net(s) brought within the via budget"
                + (f"; still over: {left} (the finish stage's impedance check lists them)" if left else ""))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else RF.PCB))
