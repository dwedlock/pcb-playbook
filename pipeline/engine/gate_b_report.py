"""Gate B package (list 9 F, playbook docs/08 section 7): the parts of the review no other gate B tool writes.

  decoupling   every capacitor of placement.ANCHOR: its pad on the pin's net, the bounding-box gap to the pin (gen_pcb's
               gate A number), and the copper path between them: its layer ('L1', or the bottom layer for a bottom-side
               part) when copper on the cap's own outer layer alone joins them (a track or a zone of the net), else
               'through vias' (the planes or islands carry it); its other pad on GND: the GND
               vias within 1 mm of it and the nearest one
  switchers    each converter cell's input loop (input cap, VIN pin, GND pin, as TI's layout example draws it): the
               loop's area (the triangle of the three pads' centres, with the cap's GND pad), whether the cap's GND
               pad and the IC's GND pin are joined on L1, and the GND vias at each
  direction    on each layer with a preferred direction (cs_core L3 horizontal, L4 vertical): the track length along
               it and against it, and the nets against it (power is not allowed there at all: check_layer_rules); L1
               and L6 have no preferred direction, so no power trunk there breaks one
  tht pads     every plated through-hole pad in a pour of its net (list 11 item 15), per layer: solid or thermal
               spokes (count from the fill, width), the spokes' IPC-2221 current against the pin's current from
               gateB/power_gate.json
  locked       tracks, vias and zones by layer: locked / not locked
  power arrays every via array of board.py POWER_LINK_ARRAYS with fewer vias on the board than it asks (power_arrays.py):
               never placed, or taken off after the arrays step recorded it; the gate B record refuses a short array
  copper       every outer and inner layer's copper outlines (gateB/routing_room.json) for draw_room.py, which maps the
               routing room left per layer

Run with KiCad's python on the gate B board: writes gateB/gate_b_report.json and .txt (and routing_room.json)."""
import json
import math
import os
import sys
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board                                   # noqa: E402
from design import ROLE                                      # noqa: E402
import netnames as NN                                        # noqa: E402
import placement as PL                                       # noqa: E402
import power_stage as PS                                     # noqa: E402

TO, MM = pcbnew.ToMM, pcbnew.FromMM
BX0, BY0, H = 20.0, 20.0, PL.H
OUT = os.path.join(PS.PRJ, "gateB")

# converter hot loops (list 11 item 24): (name, the loop's pads in order round it, the IC's power-GND pin). The cap's
# + pad, the IC pins, the cap's GND pad; the area is the polygon through them in that order (a simple polygon: the
# order follows the loop, so it is not the self-crossing 4-point shape list 10 computed for U7's input). U6's power GND
# is pin 8 (pin 2 is MODE, pin 3 AGND); U15's loop is C49 - D14 (the freewheel diode) - U15.7/8 (SW) - EP - C49.2
SWITCHERS = list(BC.get("SWITCHER_LOOPS", []))   # board.py: (name, [loop pads (role, pad)], power-GND pin)
# each IC's power-GND pin, for its via count (list 11 item 18)
POWER_GND_PINS = list(BC.get("POWER_GND_PINS", []))


def bf(x, y):
    return round(x - BX0, 2), round(BY0 + H - y, 2)


def pad_of(fps, role, num):
    fp = fps.get(ROLE.get(role))
    if fp is None:
        return None
    return next((p for p in fp.Pads() if p.GetNumber() == num), None)


def l1_group(b, net, layer=pcbnew.F_Cu):
    """Union-find of a net's copper on one outer layer (its pads there, its tracks, its zone fill pieces): returns
    find(pad) -> group id. L1 for a top-side part, the bottom layer for a bottom-side one (cs_io's U6 and its caps)."""
    items = []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if NN.bare(p.GetNetname()) == net and p.IsOnLayer(layer):
                items.append(("pad", p, p.GetEffectiveShape(layer), p.GetBoundingBox()))
    for t in b.GetTracks():
        if NN.bare(t.GetNetname()) == net and t.GetClass() == "PCB_TRACK" and t.GetLayer() == layer:
            items.append(("track", t, t.GetEffectiveShape(layer), t.GetBoundingBox()))
        elif NN.bare(t.GetNetname()) == net and t.GetClass() == "PCB_VIA":
            items.append(("via", t, pcbnew.SHAPE_SEGMENT(t.GetPosition(), t.GetPosition(), t.GetWidth(pcbnew.F_Cu)),
                          t.GetBoundingBox()))
    for z in b.Zones():
        if not z.GetIsRuleArea() and NN.bare(z.GetNetname()) == net and z.IsOnLayer(layer) and                 z.HasFilledPolysForLayer(layer):
            fl = z.GetFilledPolysList(layer)
            for i in range(fl.OutlineCount()):
                one = pcbnew.SHAPE_POLY_SET(); one.AddOutline(fl.Outline(i))
                for h in range(fl.HoleCount(i)):
                    one.AddHole(fl.Hole(i, h))
                items.append(("fill", one, one, one.BBox()))
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            ki, _, si, bi = items[i]
            kj, _, sj, bj = items[j]
            if (ki == "fill" and kj == "fill") or not bi.Intersects(bj):
                continue
            hit = si.Collide(sj, 0) if ki == "fill" else sj.Collide(si, 0) if kj == "fill" else si.Collide(sj, 0)
            if hit:
                parent[find(i)] = find(j)
    where = {}
    for i, (k, o, _, _) in enumerate(items):
        if k == "pad":
            where[o.m_Uuid.AsString()] = find(i)
    return where


def _copper_um(b):
    """Copper thickness (um) of each copper layer from the board file's stack-up section (the python API does not give
    the stack-up); 35 um where a layer is not listed."""
    import re
    txt = open(b.GetFileName(), encoding="utf-8").read()
    out = {}
    for m in re.finditer(r'\(layer "([^"]+)"\s*\(type "copper"\)\s*\(thickness ([\d.]+)\)', txt):
        lid = b.GetLayerID(m.group(1))
        if lid >= 0:
            out[lid] = float(m.group(2)) * 1000
    return out


def spoke_amps(w_mm, t_um, outer):
    """IPC-2221 current of one thermal spoke for a 10 degC rise (k 0.048 outer, 0.024 inner; area in mil^2): a
    conservative figure (a spoke is short, so it runs cooler than the chart's long track)."""
    a = (w_mm / 0.0254) * (t_um / 25.4)
    return (0.048 if outer else 0.024) * 10 ** 0.44 * a ** 0.725


def pin_amps():
    """Each terminal pad's current at the power gate's worst case (gateB/power_gate.json): a path's current shared
    evenly by its source pads, and each sink's by its pads; the highest over all paths."""
    f = os.path.join(OUT, "power_gate.json")
    if not os.path.exists(f):
        return {}
    out = {}
    for r in json.load(open(f, encoding="utf-8")).get("paths", []):
        if not r.get("sinks"):
            continue
        groups = [(r.get("src_terminals") or [], r.get("amps", 0))] + [(s["terminals"], s["amps"]) for s in r["sinks"]]
        for terms, amps in groups:
            for t in terms:
                out[t] = max(out.get(t, 0.0), amps / max(1, len(terms)))
    return out


def tht_pads(b):
    """List 11 item 15: every plated through-hole pad of a net that has copper zones, per layer where a zone of its net
    takes it: solid, or thermal with its spokes counted from the fill (runs of fill on a ring half a relief gap out
    from the pad) and their width; the pin's current (pin_amps) against the spokes' IPC-2221 current."""
    cu = _copper_um(b)
    outer = {pcbnew.F_Cu, pcbnew.B_Cu}
    amps = pin_amps()
    zones = {}
    for z in b.Zones():
        if not z.GetIsRuleArea():
            zones.setdefault(NN.bare(z.GetNetname()), []).append(z)
    rows = []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            n = NN.bare(p.GetNetname())
            if p.GetAttribute() != pcbnew.PAD_ATTRIB_PTH or not n or n not in zones:
                continue
            c = p.GetPosition()
            r0 = TO(max(p.GetSize(pcbnew.F_Cu).x, p.GetSize(pcbnew.F_Cu).y)) / 2
            per = []
            for z in zones[n]:
                for lay in z.GetLayerSet().Seq():
                    if not p.IsOnLayer(lay) or not z.HasFilledPolysForLayer(lay):
                        continue
                    fill = z.GetFilledPolysList(lay)
                    loc = p.GetLocalZoneConnection()
                    conn = z.GetPadConnection() if loc == pcbnew.ZONE_CONNECTION_INHERITED else loc
                    gap = TO(z.GetThermalReliefGap())
                    ring = [pcbnew.VECTOR2I(int(c.x + MM(r0 + gap / 2) * math.cos(a * math.pi / 180)),
                                            int(c.y + MM(r0 + gap / 2) * math.sin(a * math.pi / 180))) for a in range(0, 360, 2)]
                    ins = [fill.Contains(q) for q in ring]
                    if not any(ins) and not fill.Contains(c):
                        continue                                       # the pad is not in this zone's fill
                    if conn == pcbnew.ZONE_CONNECTION_FULL:
                        kind, spokes, w = "solid", None, None
                    elif conn in (pcbnew.ZONE_CONNECTION_THERMAL, pcbnew.ZONE_CONNECTION_THT_THERMAL):
                        kind = "spokes"
                        spokes = sum(1 for i in range(len(ins)) if ins[i] and not ins[i - 1]) if not all(ins) else 0
                        w = round(TO(z.GetThermalReliefSpokeWidth()), 3)
                    else:
                        kind, spokes, w = "none", 0, None
                    cap = None if kind != "spokes" else round(spokes * spoke_amps(w, cu.get(lay, 35.0), lay in outer), 2)
                    per.append(dict(layer=b.GetLayerName(lay), zone=z.GetZoneName(), connection=kind, spokes=spokes,
                                    spoke_mm=w, spokes_amps=cap))
            if not per:
                continue
            ref = f"{fp.GetReference()}.{p.GetNumber()}"
            a = amps.get(ref)
            solid = any(q["connection"] == "solid" for q in per)
            tot = sum(q["spokes_amps"] or 0 for q in per)
            rows.append(dict(pad=ref, net=n, pin_amps=None if a is None else round(a, 3), layers=per,
                             ok=solid or a is None or tot >= a))
    return rows


def main():
    pcb = PS.DST
    b = load_board(pcb)
    fps = {fp.GetReference(): fp for fp in b.GetFootprints()}
    gnd_vias = [(TO(t.GetPosition().x), TO(t.GetPosition().y)) for t in b.GetTracks()
                if t.GetClass() == "PCB_VIA" and NN.bare(t.GetNetname()) == "GND"]
    groups = {}

    def side(p):
        return pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu

    def same_l1(net, pa, pb):
        """True if pa and pb are joined by copper on pa's own outer layer alone."""
        k = (net, side(pa))
        if k not in groups:
            groups[k] = l1_group(b, net, side(pa))
        g = groups[k]
        return g.get(pa.m_Uuid.AsString()) is not None and g.get(pa.m_Uuid.AsString()) == g.get(pb.m_Uuid.AsString())

    def gnd_near(p, r=1.0):
        bb = p.GetBoundingBox()
        x0, y0, x1, y1 = TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())
        d = [math.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1)) for x, y in gnd_vias]
        return sum(1 for v in d if v <= r), (round(min(d), 2) if d else None)

    dec = []
    for role, spec in PL.ANCHOR.items():
        if not isinstance(spec, tuple) or not isinstance(spec[0], str) or not role.startswith("c_"):
            continue
        tgt = pad_of(fps, spec[0], spec[1])
        fp = fps.get(ROLE.get(role))
        if tgt is None or fp is None:
            continue
        net = NN.bare(tgt.GetNetname())
        mine = next((p for p in fp.Pads() if NN.bare(p.GetNetname()) == net), None)
        gnd = next((p for p in fp.Pads() if NN.bare(p.GetNetname()) == "GND"), None)
        if mine is None:
            continue
        ba, bb_ = mine.GetBoundingBox(), tgt.GetBoundingBox()
        gap = max(TO(max(ba.GetLeft() - bb_.GetRight(), bb_.GetLeft() - ba.GetRight(), 0)), 0)
        gapy = max(TO(max(ba.GetTop() - bb_.GetBottom(), bb_.GetTop() - ba.GetBottom(), 0)), 0)
        n, near = gnd_near(gnd) if gnd is not None else (None, None)
        dec.append(dict(cap=fp.GetReference(), role=role, pin=f"{ROLE[spec[0]]}.{spec[1]}", net=net,
                        gap_mm=round(math.hypot(gap, gapy), 2), path=b.GetLayerName(side(mine))[:2] if same_l1(net, mine, tgt) else "through vias",
                        gnd_vias_1mm=n, nearest_gnd_via_mm=near))
    sw = []
    for name, loop, gpin in SWITCHERS:
        pads = [pad_of(fps, r, n) for r, n in loop]
        g0 = pad_of(fps, *gpin)
        if any(q is None for q in pads) or g0 is None:
            continue
        pts = [(TO(q.GetPosition().x), TO(q.GetPosition().y)) for q in pads]
        k = len(pts)
        area = abs(sum(pts[i][0] * pts[(i + 1) % k][1] - pts[(i + 1) % k][0] * pts[i][1] for i in range(k))) / 2
        cgnd = pads[-1]
        sw.append(dict(cell=name, loop="-".join(f"{q.GetParentFootprint().GetReference()}.{q.GetNumber()}" for q in pads),
                       gnd=f"{g0.GetParentFootprint().GetReference()}.{g0.GetNumber()}", loop_area_mm2=round(area, 2),
                       gnd_joined_on_L1=same_l1("GND", cgnd, g0), cap_gnd_vias_1mm=gnd_near(cgnd)[0],
                       ic_gnd_vias_1mm=gnd_near(g0)[0]))
    pgnd = []
    for r, n, *_ in POWER_GND_PINS:   # (role, pad[, vias])
        q = pad_of(fps, r, n)
        if q is None:
            continue
        # list 12 item 28: within 1 mm of the pad's edge (its bounding box), as gnd_near counts the switcher table's
        bb = q.GetBoundingBox()
        bx0, by0, bx1, by1 = TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())
        vs = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and NN.bare(t.GetNetname()) == "GND"]
        near = [v for v in vs if math.hypot(max(bx0 - TO(v.GetPosition().x), 0, TO(v.GetPosition().x) - bx1),
                                            max(by0 - TO(v.GetPosition().y), 0, TO(v.GetPosition().y) - by1)) <= 1.0]
        pgnd.append(dict(pin=f"{q.GetParentFootprint().GetReference()}.{n}", gnd_vias=len(near),
                         drills_mm=sorted(round(TO(v.GetDrillValue()), 2) for v in near)))
    lk = {}
    for t in b.GetTracks():
        k = ("via" if t.GetClass() == "PCB_VIA" else f"track {b.GetLayerName(t.GetLayer())}")
        a = lk.setdefault(k, [0, 0]); a[0 if t.IsLocked() else 1] += 1
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        k = f"zone {b.GetLayerName(z.GetLayer())}"
        a = lk.setdefault(k, [0, 0]); a[0 if z.IsLocked() else 1] += 1
    dirs = []
    for cname, d in sorted(PS.ST.get("direction", {}).items()):
        lid = PS.ST.get("canon", {}).get(cname)
        if lid is None or lid not in b.GetEnabledLayers().CuStack():
            continue
        along = against = 0.0
        wrong = {}
        for t in b.GetTracks():
            if t.GetClass() != "PCB_TRACK" or t.GetLayer() != lid:
                continue
            dx, dy = abs(TO(t.GetEnd().x - t.GetStart().x)), abs(TO(t.GetEnd().y - t.GetStart().y))
            ln = math.hypot(dx, dy)
            if (dx >= dy) == (d == "horizontal"):
                along += ln
            else:
                against += ln
                n = NN.bare(t.GetNetname())
                wrong[n] = wrong.get(n, 0.0) + ln
        dirs.append(dict(layer=b.GetLayerName(lid), direction=d, along_mm=round(along, 2), against_mm=round(against, 2),
                         against_by_net={k: round(v, 2) for k, v in sorted(wrong.items(), key=lambda kv: -kv[1])}))
    # copper outlines per layer for the routing-room map
    room = {"board": [PL.W, H], "layers": {}}
    planes = set(PS.ST.get("gnd_planes", ())) | ({PS.PWR} if PS.PWR is not None else set())
    for l in b.GetEnabledLayers().CuStack():
        if l in planes:                     # plane layers carry no signals (cs_core L2 GND, L5 islands)
            continue
        name = b.GetLayerName(l)
        polys = []
        ps = pcbnew.SHAPE_POLY_SET()
        for fp in b.GetFootprints():
            for p in fp.Pads():
                if p.IsOnLayer(l):
                    p.TransformShapeToPolygon(ps, l, 0, MM(0.02), pcbnew.ERROR_INSIDE)
        for t in b.GetTracks():
            if t.IsOnLayer(l):
                t.TransformShapeToPolygon(ps, l, 0, MM(0.02), pcbnew.ERROR_INSIDE)
        for z in b.Zones():
            # GND pours (cs_io's GND / VE_GND, priority 0) give way to the signals: room; power zones do not
            if not z.GetIsRuleArea() and z.IsOnLayer(l) and not (NN.bare(z.GetNetname()) in ("GND", "VE_GND")
                                                                  and z.GetAssignedPriority() == 0):
                ps.Append(z.GetFilledPolysList(l))
        for i in range(ps.OutlineCount()):
            ln = ps.Outline(i)
            polys.append([bf(TO(ln.CPoint(k).x), TO(ln.CPoint(k).y)) for k in range(ln.PointCount())])
        room["layers"][name] = polys
    room["keepouts"] = [[bf(x0, y0), bf(x1, y1), sorted(b.GetLayerName(q) for q in lays), kind]
                        for x0, y0, x1, y1, lays, no_tr, no_via, allow, kind in __import__("power_patch").keepouts(b)
                        if no_tr]
    os.makedirs(OUT, exist_ok=True)
    import canon
    ah = canon.approval_hash(pcb)                  # list 12 item 23: both outputs name the board they describe
    room["approval_sha256"] = ah
    json.dump(room, open(os.path.join(OUT, "routing_room.json"), "w"))
    tht = tht_pads(b)
    # the via arrays of board.py POWER_LINK_ARRAYS against the arrays step's record: an array short of its vias stops
    # the gate B record (power_arrays.py; cs_probe 2026-11-15, a via laid at USB-C OUT and taken off again unseen)
    import power_arrays as PA
    arrays = dict(BC.get("POWER_LINK_ARRAYS", {}) or {})
    pa = None
    if arrays:
        rows = PA.short(b, arrays, PA.load_record(os.environ.get("POWER_LINKS_REC") or os.path.join(OUT, "power_links.json")))
        pa = dict(arrays=len(arrays), asked=sum(int(s[2]) for s in arrays.values()), short=rows)
    rep = dict(board=os.path.basename(pcb), approval_sha256=ah, decoupling=dec, switchers=sw, power_gnd_vias=pgnd, tht_pads=tht, direction=dirs, locked={k: dict(locked=v[0], unlocked=v[1]) for k, v in sorted(lk.items())}, power_arrays=pa)
    json.dump(rep, open(os.path.join(OUT, "gate_b_report.json"), "w", encoding="utf-8"), indent=1)
    lines = [f"gate B report: {os.path.basename(pcb)}", "", "decoupling caps (placement.ANCHOR): pad on the pin's net, gap to the pin, path, GND vias",
             f"{'cap':6} {'pin':8} {'net':10} {'gap mm':>6}  {'path':13} {'GND vias <=1 mm':>15} {'nearest':>7}"]
    for r in dec:
        lines.append(f"{r['cap']:6} {r['pin']:8} {r['net'][:10]:10} {r['gap_mm']:6.2f}  {r['path']:13} {str(r['gnd_vias_1mm']):>15} "
                     f"{str(r['nearest_gnd_via_mm']):>7}")
    nl1 = sum(1 for r in dec if r["path"] != "through vias")
    lines += [f"  {nl1} of {len(dec)} caps joined to their pin on their own side's outer layer; {sum(1 for r in dec if r['gnd_vias_1mm'] == 0)} with no GND via within 1 mm of their GND pad", "",
              "switcher hot loops (pads in loop order): pad-centre polygon area, cap GND and IC power GND joined on L1, "
              "GND vias within 1 mm"]
    for r in sw:
        lines.append(f"  {r['cell']:40} {r['loop']}: {r['loop_area_mm2']:5.2f} mm2, GND on L1 {r['gnd_joined_on_L1']}, "
                     f"vias cap {r['cap_gnd_vias_1mm']} / IC {r['ic_gnd_vias_1mm']}")
    if pgnd:
        lines += ["", "power-GND pins: GND vias within 1 mm of the pad's edge (drills mm)"]
        lines += [f"  {r['pin']:8} {r['gnd_vias']} {r['drills_mm']}" for r in pgnd]
    if tht:
        lines += ["", "THT pads in pours (list 11 item 15): per layer solid or spokes (count x width, their IPC-2221 10 degC "
                  "current), the pin's current at the power gate's worst case"]
        for r in tht:
            per = "; ".join(f"{q['layer'][:6]} " + (q["connection"] if q["connection"] != "spokes" else
                            f"{q['spokes']} x {q['spoke_mm']} mm ({q['spokes_amps']} A)") for q in r["layers"])
            lines.append(f"  {r['pad']:8} {r['net'][:10]:10} {'-' if r['pin_amps'] is None else r['pin_amps']:>6} A  {per}"
                         + ("" if r["ok"] else "  SPOKES UNDER THE PIN CURRENT"))
    if dirs:
        lines += ["", "layer direction (tracks; power copper is not allowed on these layers, check_layer_rules)"]
        for r in dirs:
            tot = r["along_mm"] + r["against_mm"]
            lines.append(f"  {r['layer']:20} {r['direction']:10} along {r['along_mm']:7.2f} mm, against {r['against_mm']:6.2f} mm"
                         f" ({100 * r['against_mm'] / tot if tot else 0:.0f} %)" +
                         (": " + ", ".join(f"{k} {v:.2f}" for k, v in r["against_by_net"].items()) if r["against_by_net"] else ""))
    lines += ["", "locked (locked / not locked)"] + [f"  {k:32} {v[0]:5} / {v[1]}" for k, v in sorted(lk.items())]
    if pa:
        lines += ["", "power via arrays (board.py POWER_LINK_ARRAYS against gateB/power_links.json)",
                  "  " + PA.summary(pa["short"], arrays)]
        lines += [f"  {r['array']:12} {r['net'][:10]:10} asked {r['asked']}, placed {r['placed']}, on the board {r['on_board']}"
                  + ("; taken off at " + ", ".join(f"({x}, {y})" for x, y in r["gone"]) if r["gone"] else "")
                  for r in pa["short"]]
    open(os.path.join(OUT, "gate_b_report.txt"), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
    print("\n".join(lines[-12:]))


if __name__ == "__main__":
    main()
