"""Routing stage, before Freerouting (list 17): a via for every fine-pitch pin still to route that has none.

Gate A's fan-out (fanout_ic.py) gives each signal pin of a fine-pitch IC its own via, but leaves some pins out: nets on
a power-size pad (cs_probe's OUT_FAULT_N, an open-drain fault line on three SOT-23 FETs' drains), USB90 lines, nets
in board.FANOUT_SKIP_NETS; and gate B takes out a fan-out via that a power trunk or pre-link needs (cs_probe run 17:
23 of them, LA11_A's at U53.6 among them). Freerouting then walled such pins in on their own layer before it routed
them, and the A* finish (route_finish.py) found them "blocked": on cs_probe's route preview the last five open
connections were all at pins like these (U8.58, U12.9, U14.2, U14.3, U53.6), with the inner layers beside them empty.

Which pins: an outer-layer pad of a part fanout_ic fans (board.FANOUT min_pads / max_pitch, FANOUT_REFS_ADD) whose net
is a signal still to route: not GND or a ground net, not a plane net (route_fr.PLANE_NETS), not a net fanout_ic
skips as power (its skip_nets: power classes, islands, power paths, crystals) except USB90 lines, not in
FANOUT_SKIP_NETS (a pin that board.FANOUT_NETS_ADD names is one whatever these say); with no via in the copper joined
to it, and with pads of the net that this copper does not reach.
Where: power_join.escape(), the nearest via spot reachable from the pad on its layer within PIN_ESCAPE_REACH mm (2, then
3, then 4), the pins with the fewest via spots first,
with route_finish's obstacles (other nets' copper, outer power zone fills, island strips, keep-out boxes, no copper
under IC bodies, voltage spacing) and the net's class width (at most the pad's narrow side, at least fanout_ic's stub
floor). First only where a via leaves every other net's power island its neck (local_links.island_keep); then
anywhere gate B's neck rule still passes (local_links.via_necks), a spot that would neck one barred and tried again.
The stub and via go on locked, in fanout_ic's FANOUT group, as gate A's fan-out does (Freerouting keeps them and
starts from them; one left unused on a net that ends up joined goes in the routing stage's dangling sweep, pcb.py
dangling_route). A pin left without one where this run's escapes of its neighbours (copper within PIN_ESCAPE_RETRY_MM,
2.5) took its room escapes again first, with those taken up, and they escape after it in each order (up to 3 of them);
kept only when all of them get a via, else laid back exactly (cs_probe's route preview of gate B run 18's board: U53.6's
stub crossed in front of U53.5 to the only via spot west of the L8 VSYS trunk under that pin row, and LA10_A stayed
open to the end). Writes route/pin_escape.json. board.py PIN_ESCAPE (default board.FANOUT_AT_PLACEMENT) turns it on in
pcb.py route.

--gate-b (pcb.py gate B, step pin_escape_b, right after power_links arrays): the same escape, at once, for the pins
whose gate A fan-out via is gone (a gate B pre-link or trunk took its place: fanout_ic.yield_to), so the rest of gate
B's copper goes round the new via instead of over its room. Only those pins (gave_way: the pad had a via in its copper
on the approved gate A copy); the obstacles come from the board being built, not from an earlier frozen gate B copy;
writes gateB/pin_escape.json. (cs_probe 2026-11-14, gate B 3b4fd0d2: the VSYS trunk under U53's pin row took the
fan-out vias of LA10_A, LA11_A and LA12_A, gate B's AVDD join then ran 14.4 mm along that row on the top layer, 2.3 mm
from the pads, over the only via room they had, and all three stayed open to the end of routing.)

    PCB_PROJECT=<board> python run.py pin_escape [--dry] [--gate-b]"""
import json
import math
import os
import re
import sys

import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)
import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                       # noqa: E402
import netnames as NN                                         # noqa: E402
import bodies as BD                                           # noqa: E402
import fanout_ic as FO                                        # noqa: E402
import fanout2 as FO2                                         # noqa: E402
import local_links as LL                                      # noqa: E402
import power_join as PJ                                       # noqa: E402
import power_patch as PP                                      # noqa: E402
import route_finish as RF                                     # noqa: E402
import route_sense as RS                                      # noqa: E402
import zone_clear as ZC                                       # noqa: E402

PRJ = RF.PRJ
PCB = RF.PCB
REACH = tuple(float(v) for v in os.environ.get("PIN_ESCAPE_REACH", "2.0,3.0,4.0").split(","))   # mm, tried in turn
NECK_TRIES = 4
# mm: a pin left without a via takes up this run's escapes whose copper comes this close to its pad, escapes first, and
# they escape again after it (main); PIN_ESCAPE_RETRY=0 turns it off
RETRY_R = float(os.environ.get("PIN_ESCAPE_RETRY_MM", "2.5"))
RETRY = os.environ.get("PIN_ESCAPE_RETRY", "1") == "1"
TO = pcbnew.ToMM


def candidates(b):
    """[(fp, pad, net)]: the pins to escape (module docstring)."""
    grounds = {"GND"} | {NN.bare(g) for g in BC.get("GROUND_NETS", ())}
    plane = set()
    try:
        import route_fr as RFR
        plane = {NN.bare(n) for n in RFR.PLANE_NETS}
    except Exception:
        pass
    usb = {NN.bare(n) for n in PP.PL.NETCLASSES.get("USB90", {}).get("nets", [])}
    skip = (FO.skip_nets() - usb) | grounds | plane
    pats = list(BC.get("FANOUT_SKIP_NETS", ()))
    force = [(str(q), str(r)) for q, r in BC.get("FANOUT_NETS_ADD", ())]
    import fnmatch
    b.BuildConnectivity()
    conn = b.GetConnectivity()
    net_pads = {}
    for fp in b.GetFootprints():
        for p in fp.Pads():
            n = NN.bare(p.GetNetname())
            if n:
                net_pads.setdefault(n, set()).add((fp.GetReference(), p.GetNumber()))
    out = []
    for fp in FO.fan_parts(b):
        for p in fp.Pads():
            raw = p.GetNetname()
            n = NN.bare(raw)
            if not n or raw.startswith("unconnected-"):
                continue
            forced = any(fnmatch.fnmatch(n, q) and fnmatch.fnmatch(fp.GetReference(), r) for q, r in force)
            if not forced and (n in skip or any(fnmatch.fnmatch(n, q) for q in pats)):
                continue
            if p.GetAttribute() not in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN):
                continue
            if len(net_pads.get(n, ())) < 2:
                continue
            if n in usb and re.match(r"(J|P|CN)\d", fp.GetReference()):
                continue                       # a USB-C receptacle's data pins: its crossover and the router's lines
            items = list(conn.GetConnectedItems(p))
            if any(it.Type() == pcbnew.PCB_VIA_T for it in items):
                continue
            reach = {(it.Cast().GetParentFootprint().GetReference(), it.Cast().GetNumber())
                     for it in items if it.Type() == pcbnew.PCB_PAD_T} | {(fp.GetReference(), p.GetNumber())}
            if net_pads[n] <= reach:
                continue                       # its copper joins every pad of the net already
            out.append((fp, p, n))
    return out


def gave_way(a):
    """{(ref, pad number)}: the pads with a via in the copper joined to them on board `a` (the approved gate A copy):
    a candidate (candidates) of the gate B board that is one of these has lost its fan-out via since gate A."""
    a.BuildConnectivity()
    conn = a.GetConnectivity()
    return {(fp.GetReference(), p.GetNumber()) for fp in a.GetFootprints() for p in fp.Pads()
            if any(it.Type() == pcbnew.PCB_VIA_T for it in conn.GetConnectedItems(p))}


def group(b):
    """fanout_ic's FANOUT group (gate A's fan-out), made if the board has none."""
    for g in b.Groups():
        if g.GetName() == FO.GROUP:
            return g
    g = pcbnew.PCB_GROUP(b)
    g.SetName(FO.GROUP)
    b.Add(g)
    return g


def setup(b, net, w, vd, zones, strips, cores):
    """route_finish's obstacles for one net, at stub width w."""
    PJ.W = w
    PJ.CLR = 0.13
    PJ.EXTRA = RS.sw_keep(b) + RS.ve_keep(net) + RF.zone_keep(zones, net, w / 2)
    PJ.EXTRA_VB = [(n, sh) for _l, n, sh in RF.zone_keep(zones, net, vd / 2)] + strips
    if cores is not None:
        PJ.EXTRA += BD.extra(cores, net, (pcbnew.F_Cu, pcbnew.B_Cu), w / 2 + 0.01)
        PJ.EXTRA_VB += BD.extra_vb(cores, net, vd / 2 + 0.01)


def main(dry=False, at_gate_b=False):
    b = load_board(PCB)
    vd, vh = RF.via_size()
    PJ.VIA_D, PJ.VIA_DRILL = vd, vh
    PJ.STEP = 0.025
    PJ.GRID_MARGIN = 1.0
    PJ.LAYERS = tuple(sorted(set(RF.join_layers()) | {pcbnew.F_Cu, pcbnew.B_Cu}))
    PJ.STRAIGHTEN = True
    gb = os.path.join(PRJ, "gateB", f"{BC.NAME}_power.kicad_pcb")
    # at gate B the board being built is the gate B copper: an earlier frozen gate B copy is not this run's
    gate_b = load_board(gb) if os.path.exists(gb) and not at_gate_b else None
    keep = PP.keepouts(b)
    zones = ZC.power_zones(gate_b or b)
    strips = RF.strip_keep(gate_b or b, vd / 2)
    cores = BD.cores(b) if BD.enabled() else None
    cands = candidates(b)
    if at_gate_b:
        ga = os.path.join(PRJ, "gateA", f"{BC.NAME}_placement.kicad_pcb")
        had = gave_way(load_board(ga)) if os.path.exists(ga) else set()
        cands = [t for t in cands if (t[0].GetReference(), t[1].GetNumber()) in had]
        print(f"pin escape (gate B): {len(cands)} pin(s) whose gate A fan-out via gave way, with none now")
    else:
        print(f"pin escape: {len(cands)} pin(s) with no via still to route")

    def pin(t):
        fp, p, net = t
        q = p.GetPosition()
        lay = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
        narrow = min(TO(p.GetSize().x), TO(p.GetSize().y))
        return TO(q.x), TO(q.y), lay, max(FO.STUB_MIN, min(max(0.15, PP.class_width(net)), narrow))

    def room(t):
        """Via spots within the first reach on the board as it is: the pins with the fewest go first, so a pin
        squeezed between two others (cs_probe U14.2 between U14.1 and U14.3) is not left without one."""
        fp, p, net = t
        x, y, lay, w = pin(t)
        setup(b, net, w, vd, zones, strips, cores)
        g, O, VB, _out = PJ._masks(b, net, x, y, x, y, keep, pad=REACH[0] + 0.5)
        return int((~VB).sum())
    order = sorted(cands, key=lambda t: (room(t), t[0].GetReference(), t[1].GetNumber()))

    def esc(t):
        """One pin's escape on the board as it stands: (made items, how, barred spots)."""
        fp, p, net = t
        x, y, lay, w = pin(t)
        setup(b, net, w, vd, zones, strips, cores)
        base_vb = list(PJ.EXTRA_VB)
        made, how, bar = [], "", []
        for reach in REACH:
            # 1: only deep in other nets' islands (no neck possible); 2: anywhere the exact neck rule passes
            PJ.EXTRA_VB = base_vb + LL.island_keep(b, net, vd / 2, [v for v in vias.values() if v])
            made = PJ.escape(b, net, x, y, lay, keep, reach)
            if made:
                how = f"deep, {reach:g} mm reach"
                break
            PJ.EXTRA_VB = base_vb
            for _k in range(NECK_TRIES):
                made = PJ.escape(b, net, x, y, lay, keep, reach, bar=bar)
                if not made:
                    break
                v = next(it for it in made if it.Type() == pcbnew.PCB_VIA_T)
                vx, vy = TO(v.GetPosition().x), TO(v.GetPosition().y)
                bad = LL.via_necks(b, net, [(vx, vy, vd / 2)], [v for v in vias.values() if v])
                if not bad:
                    how = f"neck-checked, {reach:g} mm reach"
                    break
                for it in made:
                    b.Delete(it)
                made = []
                bar.append((vx, vy, 0.5))
            if made:
                break
        return made, how, bar

    def row_of(k, made, how, bar):
        fp, p, net = order[k]
        x, y, _lay, w = pin(order[k])
        row = dict(ref=fp.GetReference(), pin=p.GetNumber(), net=net, pad=[round(x, 3), round(y, 3)], width=round(w, 3))
        if made:
            v = next(it for it in made if it.Type() == pcbnew.PCB_VIA_T)
            vx, vy = TO(v.GetPosition().x), TO(v.GetPosition().y)
            vias[k] = (vx, vy, vd / 2)
            row.update(via=[round(vx, 3), round(vy, 3)], how=how, stub=len(made) - 1)
            for it in made:
                it.SetLocked(True)
                group(b).AddItem(it)
        else:
            vias[k] = None
            row.update(via=None, why=f"no via spot within {REACH[-1]:g} mm" + (f" ({len(bar)} necked an island)" if bar else ""))
        return row

    def show(row):
        if row["via"]:
            print(f"  {row['ref']}.{row['pin']} {row['net']}: via at ({row['via'][0]:.3f}, {row['via'][1]:.3f}), {row['how']}")
        else:
            print(f"  {row['ref']}.{row['pin']} {row['net']}: {row['why']}")

    vias, items, rows = {}, {}, []           # by index into order: the via (x, y, r) or None, the made items, the row
    for k, t in enumerate(order):
        made, how, bar = esc(t)
        items[k] = made
        rows.append(row_of(k, made, how, bar))
        show(rows[-1])

    def near(k, x, y):
        for it in items.get(k) or ():
            if it.Type() == pcbnew.PCB_VIA_T:
                d = math.hypot(TO(it.GetPosition().x) - x, TO(it.GetPosition().y) - y)
            else:
                d = FO2.seg_dist(x, y, TO(it.GetStart().x), TO(it.GetStart().y), TO(it.GetEnd().x), TO(it.GetEnd().y))
            if d < RETRY_R:
                return True
        return False

    def take_up(k):
        """Remove pin k's escape; its geometry, to lay it again."""
        out = []
        for it in items.get(k) or ():
            if it.Type() == pcbnew.PCB_VIA_T:
                out.append(("v", it.GetPosition().x, it.GetPosition().y, it.GetWidth(pcbnew.F_Cu), it.GetDrill(), it.GetNetCode()))
            else:
                out.append(("t", it.GetStart().x, it.GetStart().y, it.GetEnd().x, it.GetEnd().y, it.GetWidth(), it.GetLayer(), it.GetNetCode()))
            g = it.GetParentGroup()
            if g is not None:
                g.RemoveItem(it)
            b.Delete(it)
        items[k], vias[k] = [], None
        return out

    def lay_again(k, geo):
        made = []
        for s_ in geo:
            if s_[0] == "v":
                v = pcbnew.PCB_VIA(b)
                v.SetPosition(pcbnew.VECTOR2I(s_[1], s_[2])); v.SetWidth(s_[3]); v.SetDrill(s_[4]); v.SetNetCode(s_[5])
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); b.Add(v); made.append(v)
            else:
                t = pcbnew.PCB_TRACK(b)
                t.SetStart(pcbnew.VECTOR2I(s_[1], s_[2])); t.SetEnd(pcbnew.VECTOR2I(s_[3], s_[4])); t.SetWidth(s_[5])
                t.SetLayer(s_[6]); t.SetNetCode(s_[7]); b.Add(t); made.append(t)
        for it in made:
            it.SetLocked(True)
            group(b).AddItem(it)
            if it.Type() == pcbnew.PCB_VIA_T:
                vias[k] = (TO(it.GetPosition().x), TO(it.GetPosition().y), vd / 2)
        items[k] = made

    # a pin left without a via where this run's escapes of its neighbours took its room (cs_probe U53.5: U53.6's stub
    # crossed in front of it to the only via spot west of the L8 VSYS trunk under the pin row) takes those escapes up,
    # escapes first, and they escape again after it, in each order of them (up to 3); the new set is kept only when
    # every one of them has a via again, else the old one is laid back exactly
    import itertools
    for k in range(len(order)) if RETRY else ():
        if rows[k]["via"]:
            continue
        x, y = rows[k]["pad"]
        nb = [m for m in range(len(order)) if m != k and rows[m]["via"] and near(m, x, y)]
        if not nb:
            continue
        kept = False
        perms = list(itertools.permutations(nb)) if len(nb) <= 3 else [tuple(nb)]
        for perm in perms:
            geo = {m: take_up(m) for m in nb}
            trial = {}
            made, how, bar = esc(order[k])
            ok_all = bool(made)
            def via_at(made_):
                v = next(it for it in made_ if it.Type() == pcbnew.PCB_VIA_T)
                return TO(v.GetPosition().x), TO(v.GetPosition().y), vd / 2
            if made:
                trial[k] = (made, how, bar)
                items[k], vias[k] = made, via_at(made)      # the later escapes' neck checks count it
                for m in perm:
                    mm, mh, mb = esc(order[m])
                    if not mm:
                        ok_all = False
                        break
                    trial[m] = (mm, mh, mb)
                    items[m], vias[m] = mm, via_at(mm)
            if ok_all:
                for m, (mm, mh, mb) in trial.items():
                    rows[m] = row_of(m, mm, mh, mb)
                    rows[m]["how"] += f", again after {rows[k]['ref']}.{rows[k]['pin']} (walled in)" if m != k else \
                        f", first, its neighbours' escapes laid again ({', '.join(rows[n]['ref'] + '.' + rows[n]['pin'] for n in perm)})"
                    show(rows[m])
                kept = True
                break
            for m, (mm, _h, _b) in trial.items():          # back as it was
                for it in mm:
                    b.Delete(it)
                items[m], vias[m] = [], None
            for m in nb:
                lay_again(m, geo[m])
        if not kept:
            print(f"  {rows[k]['ref']}.{rows[k]['pin']} {rows[k]['net']}: still no via with {len(nb)} neighbour escape(s) laid again first")
    ok = sum(1 for r in rows if r["via"])
    print(f"pin escape: {ok} of {len(rows)} pin(s) given a via")
    out = os.path.join(PRJ, "gateB" if at_gate_b else "route")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "pin_escape.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"reach_mm": REACH, "via": [vd, vh], "pins": rows}, f, indent=1)
    if not dry and ok:
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        save_board(PCB, b)
        print(f"  saved {PCB}")


if __name__ == "__main__":
    main(dry="--dry" in sys.argv, at_gate_b="--gate-b" in sys.argv)
