"""IPC check 6, controlled-impedance lines (IPC-2141A; docs/11-ipc-rules.md, the owner 2026-11-03). A line built for an
impedance only has it while three things hold, so each is checked on the routed copper:

  - Width. Every segment of a net in an impedance class keeps the class width within 10 % (RF classes: the track
    width; pair classes: the diff-pair width). The class width is the one JLC's impedance calculator gave for the
    stack; this check makes the copper match it. An off-width run of NECK_MM (2 mm) or less that starts on one of
    the net's pads is a neck-down to the pad (fine-pitch pins) and passes, as does any off-width run of SHORT_MM
    (1 mm) or less: both are electrically short (under a twentieth of a wavelength at 2.4 GHz in FR-4, about 3 mm,
    and a tenth of a MIPI D-PHY edge). A run's length is its copper outside the net's own on-width tracks and pads
    on that layer, each spot counted once: a narrow segment inside the line or a pad narrows nothing, and a doubled
    one adds no length (cs_probe 2026-11-06: gate B's 0.15 mm pad leads lay doubled under three 0.2 mm USB lines,
    and each doubled pair summed past the 2 mm neck-down).
  - An unbroken reference plane. On one copper layer next to the line, one plane net's copper (a net with a fill
    on that layer: its fill, tracks and pads) lies under the whole line: a line over a gap, a split or a hole in the plane fails (its return current detours round
    it). RF lines need GND there. A stretch of the line's centre of GAP_MM (0.5 mm) or more off the plane fails.
    Places the plane is cut back on purpose are left out: round the line's own vias and pads (EXCL_MM), and along the
    board edge. Shorter misses, at the line's edges, and gaps in the band either side of the line, three dielectric
    heights wide (from the board's stack-up; IPC-2141A's microstrip field), go on the review sheet instead (a
    neighbour's via clearance nipping the line, a plane edge close by).
  - A via budget. Each via is a bump in impedance: RF nets take at most 2, other impedance nets 4. The two lines of
    a pair with different via counts are listed for the review sheet.

Impedance nets: nets in a class named RF..., USB..., MIPI..., LVDS..., HDMI..., ETH..., DIFF..., CSI... or DSI...
(or board.py IMPEDANCE_CLASSES, a list of class names), plus board.py SCRIPTED_RF_EXTRA (RF nets kept in another
class: plane and via checks only, their width is the board's own choice).
board.py keys: IMPEDANCE_CLASSES, IMPEDANCE_MAX_VIAS ({"RF": 2, "other": 4}), IMPEDANCE_REF_MARGIN (mm, instead of
three dielectric heights), IMPEDANCE_NECK_MM, IMPEDANCE_GAP_MM, IMPEDANCE_SHORT_MM, IPC_ACCEPT["ref_plane"] (a net, "LORA_ANT", the owner's reason). Runs on the routed board
(the finish stage). board.py IPC_CHECKS = "report" prints without failing.
    PCB_PROJECT=<board> python run.py ref_plane <board.kicad_pcb> [out dir]   (KiCad's python; writes ref_plane.json)
"""
import fnmatch
import json
import math
import os
import re
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board                                    # noqa: E402
import board_cfg as BC                                        # noqa: E402
import ipc_rules as IPC                                       # noqa: E402
import sexp                                                   # noqa: E402
from netnames import bare                                     # noqa: E402

TO, MM = pcbnew.ToMM, pcbnew.FromMM
IMP_RE = re.compile(r"^(RF|USB|MIPI|LVDS|HDMI|ETH|DIFF|CSI|DSI)", re.I)
WIDTH_TOL = 0.10
NECK_MM = 2.0           # an off-width run from a pad up to this long is a neck-down (board.py IMPEDANCE_NECK_MM)
SHORT_MM = 1.0          # and an off-width run this short passes anywhere (a jog at a via)
EXCL_MM = 0.5           # the plane's cut-back round the line's own vias and pads, beyond their copper
STEP_MM = 0.05          # sample spacing along a segment
GAP_MM = 0.5            # the line's centre off its plane this far is a break (a split, a slot, a via hole across it)
MIN_GAP_SAMPLES = 2     # shorter misses, at the line's edges or in the band beside it, go on the review sheet
GND_RE = re.compile(r"GND", re.I)


def dielectric_heights(path):
    """{(copper layer name, copper layer name): dielectric mm between them} from the board's stack-up."""
    t = open(path, encoding="utf-8").read()
    i = t.find("(stackup")
    if i < 0:
        return {}
    depth, j = 0, i
    while j < len(t):
        if t[j] == "(":
            depth += 1
        elif t[j] == ")":
            depth -= 1
            if depth == 0:
                break
        j += 1
    out, last, h = {}, None, 0.0
    for lay in sexp.find(sexp.parse(t[i:j + 1]), "layer"):
        name = str(lay[1])
        typ = sexp.first(lay, "type")
        typ = str(typ[1]) if typ else ""
        if typ == "copper":
            if last is not None:
                out[(last, name)] = out[(name, last)] = h
            last, h = name, 0.0
        elif typ in ("prepreg", "core") or "dielectric" in name:
            th = sexp.first(lay, "thickness")
            h += float(th[1]) if th else 0.0
    return out


def net_classes(path):
    """({class: (track width, diff-pair width)}, f(net) -> class) from the board's .kicad_pro (the boards here load
    without their project, so pcbnew's own classes are all Default)."""
    pro = os.path.splitext(path)[0] + ".kicad_pro"
    ns = json.load(open(pro, encoding="utf-8")).get("net_settings", {}) if os.path.exists(pro) else {}
    widths = {c.get("name", ""): (c.get("track_width"), c.get("diff_pair_width")) for c in ns.get("classes") or []}
    assigned = {}
    for n, cls in (ns.get("netclass_assignments") or {}).items():
        assigned[n] = cls[0] if isinstance(cls, list) and cls else cls
    pats = []
    for p in ns.get("netclass_patterns") or []:
        try:
            rx = re.compile(p.get("pattern", ""))
        except re.error:
            rx = None
        pats.append((p.get("pattern", ""), p.get("netclass", ""), rx))

    def of(net):
        if net in assigned:
            return assigned[net]
        for pat, cls, rx in pats:
            if net == pat or fnmatch.fnmatchcase(net, pat) or (rx is not None and rx.fullmatch(net)):
                return cls
        return "Default"
    return widths, of


def impedance_nets(b, path):
    """{net: dict(kind 'RF' or 'pair', cls, width mm or None, max_vias)}: the board's impedance nets (the docstring)."""
    widths, class_of = net_classes(path)
    imp_classes = set(BC.get("IMPEDANCE_CLASSES", ()) or ())
    rf_extra = {bare(n) for n in (BC.get("SCRIPTED_RF_EXTRA", ()) or ())}
    maxv = dict(dict(RF=2, other=4), **(BC.get("IMPEDANCE_MAX_VIAS") or {}))
    nets = {}
    for name, ni in b.GetNetsByName().items():
        name = str(name)
        if not name:
            continue
        cls = class_of(name)
        if IMP_RE.match(cls) or cls in imp_classes:
            rf = cls.upper().startswith("RF")
            tw, dw = widths.get(cls, (None, None))
            nets[name] = dict(kind="RF" if rf else "pair", cls=cls, width=(tw if rf else dw))
        elif bare(name) in rf_extra:
            nets[name] = dict(kind="RF", cls=cls, width=None)
    for v in nets.values():
        v["max_vias"] = maxv["RF"] if v["kind"] == "RF" else maxv["other"]
    return nets


def partner(n, nets):
    """The other line of a pair (OWN_DP -> OWN_DN, TX_P -> TX_N) when it is an impedance net too, else None."""
    for a, c in (("_P", "_N"), ("_N", "_P"), ("DP", "DM"), ("DM", "DP"), ("DP", "DN"), ("DN", "DP"), ("+", "-"),
                 ("-", "+")):
        if a in n:
            i = n.rfind(a)
            m = n[:i] + c + n[i + len(a):]
            if m in nets:
                return m
    return None


def width_runs(narrow, cover, on_pad):
    """One net's off-width runs: narrow = [(track, layer, width mm, length mm)], its segments off the class width;
    cover = {layer: SHAPE_POLY_SET}, the net's own on-width tracks and pads there; on_pad(point) -> True on one of the
    net's pads. Segments that share an end join into a run (a doubled segment counts once). A run's length is the area
    of its copper outside cover over its narrowest width. [(run, length mm, True when the run touches a pad)]"""
    segs, seen = [], set()
    for s in narrow:
        t, l, w, _ln = s
        a, c = t.GetStart(), t.GetEnd()
        m = t.GetMid() if t.GetClass() == "PCB_ARC" else None
        k = (l, t.GetWidth(), tuple(sorted(((a.x, a.y), (c.x, c.y)))), (m.x, m.y) if m else None)
        if k not in seen:
            seen.add(k)
            segs.append(s)
    parent = list(range(len(segs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    ends = {}
    for i, (t, l, w, ln) in enumerate(segs):
        for e in (t.GetStart(), t.GetEnd()):
            k = (l, round(TO(e.x), 3), round(TO(e.y), 3))
            if k in ends:
                parent[find(i)] = find(ends[k])
            ends[k] = i
    runs = {}
    for i in range(len(segs)):
        runs.setdefault(find(i), []).append(segs[i])
    out = []
    for run in runs.values():
        l = run[0][1]
        copper = pcbnew.SHAPE_POLY_SET()
        for t, *_ in run:
            p = pcbnew.SHAPE_POLY_SET()
            t.TransformShapeToPolygon(p, l, 0, MM(0.005), pcbnew.ERROR_INSIDE)
            copper.Append(p)
        copper.Simplify()
        if l in cover:
            copper.BooleanSubtract(cover[l])
        length = copper.Area() / 1e12 / min(r[2] for r in run)        # nm^2 to mm^2, over the narrowest width
        at_pad = any(on_pad(e) for t, *_ in run for e in (t.GetStart(), t.GetEnd()))
        out.append((run, length, at_pad))
    return out


def main(path, out_dir):
    if IPC.mode() == "off":
        print("ref_plane: off (board.py IPC_CHECKS = 'off')")
        return 0
    b = load_board(path)
    cu = list(b.GetEnabledLayers().CuStack())
    names = {l: b.GetLayerName(l) for l in cu}
    std = {l: pcbnew.LayerName(l) for l in cu}
    heights = dielectric_heights(path)
    edge = TO(b.GetDesignSettings().m_CopperEdgeClearance)

    nets = impedance_nets(b, path)                # net -> dict(kind, cls, width, max_vias)
    if not nets:
        out = dict(board=os.path.basename(path), check="IPC check 6: impedance lines", mode=IPC.mode(), nets={},
                   fails=[], warnings=[], accepted={}, ok=True)
        os.makedirs(out_dir, exist_ok=True)
        open(os.path.join(out_dir, "ref_plane.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(out, indent=1) + "\n")
        print("impedance lines (IPC-2141A): PASS (no impedance classes or RF nets on this board)")
        return 0

    # the reference copper: per copper layer, per net, the fills, tracks and pads
    cover, planes = {}, set()                 # planes: (layer, net) with a fill there, the only reference candidates
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        for l in cu:
            if z.IsOnLayer(l) and z.HasFilledPolysForLayer(l):
                cover.setdefault((l, z.GetNetname()), []).append(z.GetFilledPolysList(l))
                if z.GetNetname():
                    planes.add((l, z.GetNetname()))
    for t in b.GetTracks():
        if t.GetClass() in ("PCB_TRACK", "PCB_ARC") and t.GetNetname():
            p = pcbnew.SHAPE_POLY_SET()
            t.TransformShapeToPolygon(p, t.GetLayer(), 0, MM(0.005), pcbnew.ERROR_INSIDE)
            cover.setdefault((t.GetLayer(), t.GetNetname()), []).append(p)
    for fp in b.GetFootprints():
        for pd in fp.Pads():
            if not pd.GetNetname():
                continue
            for l in cu:
                if pd.IsOnLayer(l) and pd.FlashLayer(l):
                    p = pcbnew.SHAPE_POLY_SET()
                    pd.TransformShapeToPolygon(p, l, 0, MM(0.005), pcbnew.ERROR_INSIDE)
                    cover.setdefault((l, pd.GetNetname()), []).append(p)
    for polys in cover.values():
        for p in polys:
            p.BuildBBoxCaches()
    inner = pcbnew.SHAPE_POLY_SET()
    b.GetBoardPolygonOutlines(inner, True)
    inner.Inflate(-MM(edge + 0.05), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.005))   # the plane's edge pull-back
    inner.BuildBBoxCaches()

    def covered(l, net, pt):
        return any(p.Contains(pt, -1, 0, True) for p in cover.get((l, net), ()))

    def near_edge(pt):
        return not inner.Contains(pt, -1, 0, True)

    # own copper round which the plane is cut back: vias and pads of each impedance net
    own = {}
    for t in b.GetTracks():
        nn = t.GetNetname()
        if t.GetClass() == "PCB_VIA" and nn in nets:
            own.setdefault(nn, []).append((t.GetPosition(), TO(t.GetWidth(pcbnew.F_Cu)) / 2))
    pads_of = {}
    for fp in b.GetFootprints():
        for pd in fp.Pads():
            nn = pd.GetNetname()
            if nn in nets:
                s = pd.GetSize(pcbnew.F_Cu)
                own.setdefault(nn, []).append((pd.GetPosition(), max(TO(s.x), TO(s.y)) / 2))
                pads_of.setdefault(nn, []).append(pd)

    def excluded(net, pt):
        for c, r in own.get(net, ()):
            if math.hypot(TO(pt.x - c.x), TO(pt.y - c.y)) < r + EXCL_MM:
                return True
        return near_edge(pt)

    def on_pad(net, pt):
        return any(pd.HitTest(pt) for pd in pads_of.get(net, ()))

    per = {n: dict(segments=0, width_fails=[], gaps=[], band_gaps=0, ref=set(), vias=0, narrow=[], onw=[]) for n in nets}
    for t in b.GetTracks():
        n = t.GetNetname()
        if n not in nets:
            continue
        if t.GetClass() == "PCB_VIA":
            per[n]["vias"] += 1
            continue
        info, row = nets[n], per[n]
        row["segments"] += 1
        l = t.GetLayer()
        w = TO(t.GetWidth())
        pts = [t.GetStart(), t.GetMid(), t.GetEnd()] if t.GetClass() == "PCB_ARC" else [t.GetStart(), t.GetEnd()]
        length = sum(math.hypot(TO(a.x - c.x), TO(a.y - c.y)) for a, c in zip(pts, pts[1:]))
        # width: off-width segments are joined into runs below (a run from a pad up to NECK_MM is a neck-down)
        if info["width"] and abs(w - info["width"]) > WIDTH_TOL * info["width"] + 1e-6:
            row["narrow"].append((t, l, w, length))
        else:
            row["onw"].append(t)
        # reference plane: samples under the line (core) and in the band either side (3 dielectric heights)
        idx = cu.index(l)
        adj = [cu[k] for k in (idx - 1, idx + 1) if 0 <= k < len(cu)]
        centre, side = [], []                    # (distance along, offset, start, ux, uy)
        for a, c in zip(pts, pts[1:]):
            dx, dy = TO(c.x - a.x), TO(c.y - a.y)
            seg = math.hypot(dx, dy)
            if seg < 1e-6:
                continue
            ux, uy = dx / seg, dy / seg
            k = max(1, int(seg / STEP_MM))
            for i in range(k + 1):
                centre.append((seg * i / k, 0.0, a, ux, uy))
                side += [(seg * i / k, -0.45 * w, a, ux, uy), (seg * i / k, 0.45 * w, a, ux, uy)]

        def pt_of(sm):
            s, off, a, ux, uy = sm
            return pcbnew.VECTOR2I(int(a.x + MM(s * ux - off * uy)), int(a.y + MM(s * uy + off * ux)))
        cpts = [(p, excluded(n, p)) for p in map(pt_of, centre)]
        spts = [p for p in map(pt_of, side) if not excluded(n, p)]
        best = None
        for r in adj:
            h = heights.get((std[l], std[r])) or heights.get((names[l], names[r]))
            m = float(BC.get("IMPEDANCE_REF_MARGIN", 0) or 0) or max(0.2, min(1.0, 3 * (h or 0.1)))
            band = [(s, o, a, ux, uy) for (s, _, a, ux, uy) in centre
                    for o in (-(w / 2 + m), -(w / 2 + m / 2), w / 2 + m / 2, w / 2 + m)]
            bpts = [p for p in map(pt_of, band) if not excluded(n, p)]
            look = [p for p, ex in cpts[::5] if not ex]
            cands = {net for (ll, net) in planes if ll == r and net != n
                     and (info["kind"] != "RF" or GND_RE.search(bare(net)))}
            for net in cands:
                if sum(covered(r, net, p) for p in look) * 2 < len(look):
                    continue                    # not this net's plane (a quick look at every fifth sample)
                run, longest, at = 0, 0, None
                for p, ex in cpts:              # the longest stretch of the line's centre off this plane
                    run = run + 1 if not ex and not covered(r, net, p) else 0
                    if run > longest:
                        longest, at = run, p
                edge_miss = sum(not covered(r, net, p) for p in spts) + sum(not covered(r, net, p) for p in bpts)
                key = (longest, edge_miss)
                if best is None or key < best[0]:
                    best = (key, names[r], net, at)
        gap_mm = float(BC.get("IMPEDANCE_GAP_MM", GAP_MM))
        if best is None or best[0][0] * STEP_MM >= gap_mm:
            where = best[3] if best and best[3] else t.GetStart()
            row["gaps"].append(dict(layer=names[l], ref_layer=best[1] if best else None,
                                    ref_net=best[2] if best else None,
                                    x=round(TO(where.x), 2), y=round(TO(where.y), 2),
                                    why=("no one net's plane under most of the line on an adjacent layer"
                                         if best is None else
                                         f"{best[0][0] * STEP_MM:.2f} mm of the line off {best[2]} on {best[1]}")))
        else:
            row["ref"].add(f"{best[2]} on {best[1]}")
            if best[0][0] or best[0][1] >= MIN_GAP_SAMPLES:
                row["band_gaps"] += 1

    neck_mm = float(BC.get("IMPEDANCE_NECK_MM", NECK_MM))
    short_mm = float(BC.get("IMPEDANCE_SHORT_MM", SHORT_MM))
    for n, row in per.items():
        narrow, onw = row.pop("narrow"), row.pop("onw")
        if not narrow:
            continue
        cover = {}                                # the net's own on-width tracks and its pads, per layer
        for t in onw:
            p = pcbnew.SHAPE_POLY_SET()
            t.TransformShapeToPolygon(p, t.GetLayer(), 0, MM(0.005), pcbnew.ERROR_INSIDE)
            cover.setdefault(t.GetLayer(), pcbnew.SHAPE_POLY_SET()).Append(p)
        for pd in pads_of.get(n, ()):
            for l in cu:
                if pd.IsOnLayer(l) and pd.FlashLayer(l):
                    p = pcbnew.SHAPE_POLY_SET()
                    pd.TransformShapeToPolygon(p, l, 0, MM(0.005), pcbnew.ERROR_INSIDE)
                    cover.setdefault(l, pcbnew.SHAPE_POLY_SET()).Append(p)
        for ps in cover.values():
            ps.Simplify()
        for run, total, at_pad in width_runs(narrow, cover, lambda pt, n=n: on_pad(n, pt)):
            if total <= short_mm + 1e-6 or (at_pad and total <= neck_mm + 1e-6):
                continue
            t, l, w, _ = max(run, key=lambda r: r[3])
            row["width_fails"].append(dict(layer=names[l], width_mm=round(w, 3), want_mm=nets[n]["width"],
                                           run_mm=round(total, 2), x=round(TO(t.GetStart().x), 2),
                                           y=round(TO(t.GetStart().y), 2)))

    fails, warns, acc = [], [], {}
    report = {}
    for n, row in per.items():
        info = nets[n]
        lim = info["max_vias"]
        probs = []
        if row["width_fails"]:
            f0 = row["width_fails"][0]
            probs.append(f"{len(row['width_fails'])} run(s) off the {info['cls']} width {info['width']} mm "
                         f"(first {f0['width_mm']} mm for {f0['run_mm']} mm at {f0['x']}, {f0['y']} on {f0['layer']})")
        if row["gaps"]:
            g = row["gaps"][0]
            probs.append(f"{len(row['gaps'])} segment(s) over a break in the reference plane (first at {g['x']}, "
                         f"{g['y']} on {g['layer']}: {g['why']})")
        if row["vias"] > lim:
            probs.append(f"{row['vias']} vias, budget {lim}")
        report[n] = dict(cls=info["cls"], kind=info["kind"], segments=row["segments"], vias=row["vias"],
                         reference=sorted(row["ref"]), band_gap_segments=row["band_gaps"],
                         width_fails=row["width_fails"][:10], plane_gaps=row["gaps"][:10])
        if row["band_gaps"] and not probs:
            warns.append(f"{bare(n)}: {row['band_gaps']} segment(s) with a gap in the plane beside the line")
        m = partner(n, nets)
        if m and m > n and per[m]["vias"] != row["vias"]:
            warns.append(f"{bare(n)} / {bare(m)}: {row['vias']} and {per[m]['vias']} vias (a pair's lines should match)")
        if not probs or not row["segments"]:
            continue
        why = IPC.accepted("ref_plane", n) or IPC.accepted("ref_plane", bare(n))
        if why:
            acc[bare(n)] = why
            continue
        fails.append(dict(net=n, problems=probs))
    out = dict(board=os.path.basename(path), check="IPC check 6: impedance lines (width, reference plane, vias)",
               mode=IPC.mode(), nets=report, fails=fails, warnings=warns, accepted=acc,
               ok=not fails or IPC.mode() != "enforce")
    os.makedirs(out_dir, exist_ok=True)
    open(os.path.join(out_dir, "ref_plane.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(out, indent=1) + "\n")
    print(f"impedance lines (IPC-2141A): {IPC.verdict(fails)} ({len(nets)} net(s) in "
          f"{sorted({v['cls'] for v in nets.values()})}"
          + (f"; {[(bare(f['net']), f['problems'][0]) for f in fails[:6]]}" if fails else "")
          + (f"; review sheet: {warns[:4]}" if warns else "")
          + (f"; accepted {sorted(acc)}" if acc else "") + ")")
    return IPC.exit_code(fails)


if __name__ == "__main__":
    pcb = sys.argv[1]
    sys.exit(main(pcb, sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(pcb)), "route")))
