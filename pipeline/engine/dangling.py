"""Gate B (list 10 item 11): remove dangling copper. kicad-cli DRC (the board's own rules) names every via connected on
fewer than two layers (via_dangling) and every track with an unconnected end (track_dangling); they are deleted, the
zones refilled under the board's rules, and the DRC run again, until none are left (at most ROUNDS rounds; deleting a
stub can leave the track it hung on dangling). A via that is the junction of tracks on its one layer is removed only once
those tracks are pulled to its centre (junction_ok). Exit 1 if any are left. Writes gateB/dangling.json (what was removed,
net and board-frame position, and whether it was locked) with the board's approval hash. Run with KiCad's python on the
gate B board after lock_all, before the DRC (both boards: cs_io through run.py); gate_b_summary.py also fails on any
dangling item in the final DRC.

The routing stage (pcb.py dangling_route: DANGLING_OUT=route/, DANGLING_FANOUT=1) runs it on the routed board after the
A* finish: it takes only the routing stage's own copper (pin_escape's vias, the router's stubs) on nets that are joined,
keeps it on a net still open, and keeps every item of the frozen gate B copy (frozen_copper), which routing never
changes (canon.py --kept, the route's end checks and the finish stage)."""
import json
import os
import re
import subprocess
import sys
import tempfile
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import pcbnew                                                  # noqa: E402
from kio import load_board, save_board                         # noqa: E402
import netnames as NN                                          # noqa: E402
import placement as PL                                         # noqa: E402
import toolpaths                                               # noqa: E402

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BOARD = BC.NAME
PCB = os.path.join(PRJ, f"{BOARD}.kicad_pcb")
KINDS = ("via_dangling", "track_dangling")
# each round takes one link off a dead-end chain, and the rounds stop once nothing is left. Six left a via on cs_probe's
# routed board (2026-11-06): the A* finish rejoined PT_DVDT round a power zone, and the router's old branch (a via on
# two tracks hanging off a via of the new way) needed more rounds than that
ROUNDS = int(os.environ.get("DANGLING_ROUNDS", "20"))
TO = pcbnew.ToMM


def drc(path, refill=False):
    rep = os.path.join(tempfile.mkdtemp(prefix="dangling_"), "drc.json")
    args = [toolpaths.kicad_cli(), "pcb", "drc", "--format", "json", "--severity-all", "-o", rep, path]
    if refill:
        args[3:3] = ["--refill-zones", "--save-board"]
    r = subprocess.run(args, capture_output=True, text=True)
    # list 11 item 20: a non-zero exit, a missing report, or a refill that did not save the board stops the sweep
    if r.returncode != 0 or not os.path.exists(rep) or (refill and "Saved board" not in r.stdout + r.stderr):
        raise SystemExit(f"dangling: kicad-cli DRC failed (exit {r.returncode}): {(r.stdout + r.stderr).strip()[-400:]}")
    return json.load(open(rep, encoding="utf-8"))


def dangling(j):
    return [(v["type"], i.get("uuid"), i["description"]) for v in j["violations"] if v["type"] in KINDS for i in v["items"][:1]]


def open_nets(j):
    """The nets with a connection still open in a DRC report (unconnected_items; an item's description names its net in
    brackets). The routing stage's sweep keeps their dangling copper: a fan-out via beside a pin the router left open is
    where the hand finish starts."""
    out = set()
    for v in j.get("unconnected_items", []):
        for i in v.get("items", []):
            m = re.search(r"\[([^\]]+)\]", i.get("description", ""))
            if m:
                out.add(NN.bare(m.group(1)))
    return out


def frame(x, y):
    return round(x - 20.0, 3), round(20.0 + PL.H - y, 3)


def copper_key(t):
    """A via, track or arc by net and geometry (nm), as canon.py --kept tells approved copper apart."""
    n = NN.bare(t.GetNetname())
    if t.GetClass() == "PCB_VIA":
        p = t.GetPosition()
        return ("via", n, p.x, p.y)
    a, b = sorted([(t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y)])
    return (t.GetClass(), n, t.GetLayer(), a, b, t.GetWidth())


def frozen_copper():
    """The routing stage: the copper of the frozen gate B copy (gateB/<board>_power.kicad_pcb). Routing never changes
    approved copper (canon.py --kept: the route's end checks and the finish stage), so an unused gate A fan-out via or
    gate B pre-via stays as approved, a dangling-via warning the finish lists (cs_probe route preview 2026-11-05: 40 of
    the 48 items the sweep took were approved copper, and the route's end check would have failed on them)."""
    gb = os.path.join(PRJ, "gateB", f"{BOARD}_power.kicad_pcb")
    return {copper_key(t) for t in load_board(gb).GetTracks()} if os.path.exists(gb) else set()


def junction_ok(b, v):
    """A via KiCad calls dangling because it joins copper on one layer only can still be the junction of two tracks
    there (list 10's first sweep removed such a VE_DEV_TX via and opened the net). Every same-net track that ends on
    the via gets a joint from its end to the via's centre first (exact check, power_patch.exact_violations), so the
    tracks still meet once it is gone. False (keep the via) when one of them cannot be joined. (A joint, not the end
    pulled to the centre: cs_probe gate B, a pulled end turned a 45 degree track 4 degrees off, copper_style angle.)"""
    import power_patch as PP
    net = NN.bare(v.GetNetname())
    c, r = v.GetPosition(), v.GetWidth(pcbnew.F_Cu) / 2
    made = []
    for t in list(b.GetTracks()):
        if t.GetClass() != "PCB_TRACK" or NN.bare(t.GetNetname()) != net:
            continue
        for e in (t.GetStart(), t.GetEnd()):
            if e != c and (e - c).EuclideanNorm() <= r:
                j = pcbnew.PCB_TRACK(b)
                j.SetStart(e); j.SetEnd(c); j.SetWidth(t.GetWidth()); j.SetLayer(t.GetLayer()); j.SetNet(t.GetNet())
                j.SetLocked(t.IsLocked())
                b.Add(j)
                made.append(j)
                if PP.exact_violations(b, [j], net):
                    for j_ in made:
                        b.Delete(j_)
                    return False
    return True


def pad_groups(b, nets):
    """For each net in `nets`, how many groups apart its pads form on board `b` (KiCad's connectivity, zones included).
    Deleting an item that raises its net's count opens the net."""
    b.BuildConnectivity()
    conn = b.GetConnectivity()

    def key(p):
        return (p.GetParentFootprint().GetReference(), p.GetNumber())
    out = {n: 0 for n in nets}
    seen = set()
    for fp in b.GetFootprints():
        for p in fp.Pads():
            n = NN.bare(p.GetNetname())
            if n not in out or key(p) in seen:
                continue
            out[n] += 1
            seen.add(key(p))
            for it in conn.GetConnectedItems(p):
                if it.Type() == pcbnew.PCB_PAD_T:
                    seen.add(key(it.Cast()))
    return out


FAR = pcbnew.FromMM(1000)                 # an item moved this far off the board touches nothing


def apart(t, back=False):
    """Move t off the board (back=True: back where it was), so KiCad's connectivity reads the board as if t were gone.
    (Setting its net to none does not: the connectivity joins copper by shape, and a netless track still links its
    net's pieces. cs_probe route 2026-11-14: BB_PS read as joined with or without its 44 mm L7 run on no net.)"""
    t.Move(pcbnew.VECTOR2I(-FAR if back else FAR, 0))


def trim(b, t, net, want):
    """A dangling track whose deletion would open its net carries the join with its body, not its ends: other copper
    of the net touches it part way along. It is cut back from its free end (the end that touches nothing of its net,
    KiCad's own hit test at half the track's width, as the DRC's dangling check reads an end) to the first place
    along it, from that end, where a via or pad centre, or another track's end, of its net lies on it: the cut end then
    touches that copper, and the join is kept (pad_groups unchanged, or the track is put back as it was). Returns
    ((x, y) mm, mm cut off) or None. (cs_probe route 2026-11-14: the A* finish joined BB_PS with a via that sat on the
    side of a 44 mm L7 run, 0.3 mm from its end; the sweep took the run's dead end, then the whole run, and BB_PS
    was open.)"""
    lay = t.GetLayer()
    w2 = t.GetWidth() // 2
    me = t.m_Uuid.AsString()
    others = [it for it in b.GetTracks()
              if it.m_Uuid.AsString() != me and NN.bare(it.GetNetname()) == net and it.IsOnLayer(lay)]
    pads = [p for fp in b.GetFootprints() for p in fp.Pads() if NN.bare(p.GetNetname()) == net and p.IsOnLayer(lay)]
    zones = [z for z in b.Zones() if not z.GetIsRuleArea() and NN.bare(z.GetNetname()) == net and z.IsOnLayer(lay)]

    def touches(q):
        return (any(o.HitTest(q, w2) for o in others) or any(p.HitTest(q, w2) for p in pads)
                or any(z.HitTestFilledArea(lay, q, w2) for z in zones))
    a, e = pcbnew.VECTOR2I(t.GetStart()), pcbnew.VECTOR2I(t.GetEnd())
    free_a, free_e = not touches(a), not touches(e)
    if free_a == free_e:
        return None                     # both ends free (an island) or neither: nothing to cut back
    d, o = (a, e) if free_a else (e, a)
    dx, dy = o.x - d.x, o.y - d.y
    ln2 = float(dx * dx + dy * dy)
    if ln2 <= 0:
        return None
    marks = []                          # (distance from the free end along the track, point on it)
    for q in ([it.GetPosition() for it in others if it.GetClass() == "PCB_VIA"] + [p.GetPosition() for p in pads] +
              [v for it in others if it.GetClass() != "PCB_VIA" for v in (it.GetStart(), it.GetEnd())]):
        f = ((q.x - d.x) * dx + (q.y - d.y) * dy) / ln2
        if not 0.0 < f < 1.0:
            continue
        c = pcbnew.VECTOR2I(int(round(d.x + f * dx)), int(round(d.y + f * dy)))
        if touches(c):
            marks.append((f, c))
    for f, c in sorted(marks, key=lambda m: m[0]):
        (t.SetStart if free_a else t.SetEnd)(c)
        if pad_groups(b, {net})[net] <= want:
            return (TO(c.x), TO(c.y)), round(TO(int(f * ln2 ** 0.5)), 3)
        (t.SetStart if free_a else t.SetEnd)(d)
    return None


def main():
    removed, kept, left, gone, fan_kept = [], [], None, [], []
    trimmed = []                         # tracks cut back to the copper that joins them (trim)
    # a signal net's pre-via (placement.PRE_VIAS) is a pin's escape the router continues, as gate A's fan-out vias are:
    # kept at gate B (pre_links.signal_vias); the routing stage's sweep (DANGLING_OUT) takes one the router left unused
    sig_vias = set()
    if not os.environ.get("DANGLING_OUT"):
        import power_patch as PP
        import pre_links
        sig_vias = pre_links.signal_vias(PP.POWER)
    route_stage = bool(os.environ.get("DANGLING_OUT"))
    held = []                            # the routing stage: dangling copper on a net that is still open
    frozen = frozen_copper() if route_stage else set()
    approved = []                        # the routing stage: dangling copper of the frozen gate B copy, kept
    for rnd in range(1, ROUNDS + 1):
        j = drc(PCB)
        still_open = open_nets(j) if route_stage else set()
        items = [it for it in dangling(j) if it[1] not in {k["uuid"] for k in kept} | set(fan_kept)]
        if not items:
            left = []
            break
        want = {u for _, u, _ in items if u}
        b = load_board(PCB)
        n = 0
        cand = []                        # (item, record, via?, (x, y) nm): to delete, once its net is known to stay joined
        for t in list(b.GetTracks()):
            if t.m_Uuid.AsString() not in want:
                continue
            via = t.GetClass() == "PCB_VIA"
            p = t.GetPosition() if via else t.GetStart()
            p = (p.x, p.y)
            rec = dict(round=rnd, kind="via" if via else "track", net=NN.bare(t.GetNetname()), at=frame(TO(p[0]), TO(p[1])),
                       locked=bool(t.IsLocked()), width_mm=round(TO(t.GetWidth(pcbnew.F_Cu) if via else t.GetWidth()), 3))
            if rec["net"] in still_open:
                # routing stage: the net is still open, so its fan-out via or the router's stub stays for the hand finish
                fan_kept.append(t.m_Uuid.AsString())
                held.append(rec)
                continue
            if frozen and copper_key(t) in frozen:
                # routing stage: approved copper (an unused gate A fan-out via, a gate B pre-via) stays as frozen
                fan_kept.append(t.m_Uuid.AsString())
                approved.append(rec)
                continue
            g = t.GetParentGroup()
            if g is not None and g.GetName() == "FANOUT" and os.environ.get("DANGLING_FANOUT") != "1":
                # an IC fan-out via (fanout_ic.py, gate A) waits for the router; the routing stage's sweep after the
                # A* finish (pcb.py dangling_route: DANGLING_OUT, DANGLING_FANOUT=1) drops the unused ones
                fan_kept.append(t.m_Uuid.AsString())
                continue
            if via and sig_vias:
                import pre_links
                if pre_links.is_signal_via(sig_vias, t.GetNetname(), TO(p[0]), TO(p[1])):
                    fan_kept.append(t.m_Uuid.AsString())       # a signal pre-via waits for the router too
                    continue
            if via and not junction_ok(b, t):
                kept.append(dict(rec, uuid=t.m_Uuid.AsString(), why="a track ending on it cannot be pulled to its centre"))
                continue
            cand.append((t, rec, via, p))
        # never open a net: every candidate is moved off the board at once, and a net whose pads then fall into more
        # groups than before is taken item by item; an item whose deletion alone would split it is cut back (a track
        # that carries the join with its body, trim) or kept
        nets = {rec["net"] for _, rec, _, _ in cand}
        base = pad_groups(b, nets) if cand else {}
        for t, *_ in cand:
            apart(t)
        now = pad_groups(b, nets) if cand else {}
        split = {k for k in nets if now[k] > base[k]}
        for t, rec, _, _ in cand:
            if rec["net"] in split:
                apart(t, back=True)
        for t, rec, via, p in cand:
            if rec["net"] in split:
                apart(t)
                if pad_groups(b, {rec["net"]})[rec["net"]] > base[rec["net"]]:
                    apart(t, back=True)
                    cut = None if via else trim(b, t, rec["net"], base[rec["net"]])
                    if cut:
                        trimmed.append(dict(rec, to=frame(*cut[0]), cut_mm=cut[1]))
                        n += 1
                    else:
                        kept.append(dict(rec, uuid=t.m_Uuid.AsString(), why="its deletion would open the net"))
                    continue
            removed.append(rec)
            if via:
                gone.append(p)
            b.Delete(t); n += 1
        if n == 0:                                    # nothing that could go: stop, report what is left
            left = [it for it in items if it[1] not in set(fan_kept)]
            break
        save_board(PCB, b)
        drc(PCB, refill=True)                         # refill under the board's rules (kio loads none)
        print(f"dangling round {rnd}: removed {n} item(s)")
    if left is None:                                  # every round removed something: what is left now
        left = [it for it in dangling(drc(PCB)) if it[1] not in set(fan_kept)]
    import canon
    # list 11 item 20: a dangling via kept because its track cannot be pulled to its centre is still dangling: it is
    # left, and the record fails on it
    left = list(left) + [(k["kind"], k["uuid"], f"kept: {k['net']} {k['kind']} at {k['at']}: {k['why']}") for k in kept]
    out = dict(board=BOARD, approval_sha256=canon.approval_hash(PCB), cli_ok=True, removed=removed, kept=kept,
               trimmed=trimmed, fanout_kept=len(set(fan_kept)), open_net_kept=held, approved_kept=approved,
               left=[dict(kind=k, description=d) for k, _, d in left])
    # list 15: DANGLING_OUT (the routing stage: route/) keeps gate B's own record and power_links.json as frozen
    od = os.environ.get("DANGLING_OUT") or os.path.join(PRJ, "gateB")
    os.makedirs(od, exist_ok=True)
    open(os.path.join(od, "dangling.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(out, indent=1) + "\n")
    pruned = [] if os.environ.get("DANGLING_OUT") else prune_links(gone)
    by = {}
    for r in removed:
        by.setdefault((r["kind"], r["net"]), 0)
        by[(r["kind"], r["net"])] += 1
    print(f"dangling: removed {len(removed)} item(s) ({', '.join(f'{c} {k} {n}' for (k, n), c in sorted(by.items())) or 'none'}), "
          f"{len(left)} left" + (f", {len(held)} kept on still-open nets" if held else "") +
          (f", {len(trimmed)} track(s) cut back to the copper that joins them "
           f"({', '.join(sorted({r['net'] for r in trimmed}))})" if trimmed else "") +
          (f", {len(approved)} approved gate B item(s) kept as frozen" if approved else "") +
          ("" if not any(r["locked"] for r in removed) else
                                 f"; {sum(r['locked'] for r in removed)} of them were locked"))
    if pruned:
        print(f"dangling: power_links.json no longer lists the removed via(s) of {', '.join(pruned)}")
    for k, _, d in left[:10]:
        print("  LEFT", k, d[:100])
    return 1 if left else 0


def prune_links(gone):
    """List 11 item 27: gateB/power_links.json (power_links.py's arrays, KiCad nm) drops the vias this sweep removed, so
    it lists only vias on the board (list 10's listed sens_adc's via, which its link's end in the L6 pour made
    dangling). Returns the arrays changed."""
    rec = os.path.join(PRJ, "gateB", "power_links.json")
    if not gone or not os.path.exists(rec):
        return []
    j = json.load(open(rec))
    g = set(gone)
    changed = []
    for k, vs in list(j.items()):
        if not isinstance(vs, list):
            continue
        keep = [v for v in vs if not (isinstance(v, list) and len(v) == 2 and tuple(v) in g)]
        if len(keep) != len(vs):
            changed.append(k)
            if keep:
                j[k] = keep
            else:
                del j[k]
    if changed:
        json.dump(j, open(rec, "w"), indent=1)
    return changed


if __name__ == "__main__":
    sys.exit(main())
