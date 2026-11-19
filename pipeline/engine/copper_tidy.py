"""Gate B copper tidy (list 11 items 12 and 13), after the joins and before lock_all; KiCad python, then a kicad-cli
refill under the board's rules:
  - zero-length track segments are deleted;
  - a track end that lies on a via of its own net but off its centre (more than END_TOL) gets a joint segment to the
    centre at the track's width, checked exactly (an off-centre end leaves a neck: 64 such ends on supply nets in list
    10's frozen copy, 5 of them under 0.1 mm); ends that cannot be joined are counted and listed;
  - a zone every fill piece of which KiCad's DRC calls isolated copper is deleted (list 10's copy: L5 VBUS_CHG prio
    90, 3V3_IF prio 58, 3V3_COMP prio 53);
  - on a board.py COPPER_OCTILINEAR board, a power track longer than the copper style's escape and off the 0/45/90
    degree grid (a fan-out or patch lead, an array lead to its via) becomes two segments, straight then 45 or the
    other way round, the first that passes the exact check (octilinear; copper_style angle);
  - on a board.py COPPER_TIDY_ALL board, the same octilinear pass and copper_style's stair fix on every net and layer
    (ground leads, scripted RF / crystal lines, signal pre-links): the finish stage's every-track gate (copper_style_all)
    checks them all, and gate B copper cannot change after its approval (cs_probe gate B 2026-10-25: 21 stairs from the
    scripted A* and 19 skewed GND and BENCH_OUT leads passed every gate B check and would have failed the finish);
  - each connection_width warning KiCad's DRC gives (not one placement.ACCEPTED_WARNINGS lists) is a joint where two
    items only just touch: it gets a short stub between them, checked exactly (narrow_joins).
Writes gateB/copper_tidy.json (route/copper_tidy.json with COPPER_TIDY_OUT=route, the route stage). Exit 0 (what it could not fix is for the summary's warnings check to stop on)."""
import json
import math
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import pcbnew                                                  # noqa: E402
import board_cfg as BC                                         # noqa: E402
from kio import load_board, save_board                         # noqa: E402
import netnames as NN                                          # noqa: E402
import power_patch as PP                                       # noqa: E402
import power_stage as PS                                       # noqa: E402
import board_cfg as BC                                         # noqa: E402
import copper_style as CS                                      # noqa: E402
import check_layer_rules as CLR                                # noqa: E402

TO, MM = pcbnew.ToMM, pcbnew.FromMM
END_TOL = 0.01                       # mm: an end this close to a via's centre is on it


def frame(x, y):
    return round(x - PS.BX0, 3), round(PS.BY0 + PS.H - y, 3)


def zero_length(b):
    out = []
    for t in list(b.GetTracks()):
        if t.GetClass() == "PCB_TRACK" and t.GetStart() == t.GetEnd():
            out.append(dict(net=NN.bare(t.GetNetname()), at=frame(TO(t.GetStart().x), TO(t.GetStart().y))))
            b.Delete(t)
    return out


def touches(b, tracks, net, skip=()):
    """The same-net pads, vias and other tracks (not the given ones, nor skip) the tracks' copper reaches on their
    layers. A tidy keeps every one of them: cs_probe gate B run 13's every-net pass straightened a stair on the RFDET_RF
    line past C129.1, a pad the line ran through, and run 14's straightened a T on CC_RF_P past its third leg; each
    opened the net."""
    out = set()
    if not tracks:
        return out
    bb = tracks[0].GetBoundingBox()
    for t in tracks[1:]:
        bb.Merge(t.GetBoundingBox())
    bb.Inflate(MM(0.5))
    sh = [(t.GetLayer(), t.GetEffectiveShape(t.GetLayer())) for t in tracks]
    for fp in b.GetFootprints():
        if not bb.Intersects(fp.GetBoundingBox()):
            continue
        for p in fp.Pads():
            if NN.bare(p.GetNetname()) == net and any(p.IsOnLayer(l) and p.GetEffectiveShape(l).Collide(s, 0) for l, s in sh):
                out.add(p.m_Uuid.AsString())
    own = {t.m_Uuid.AsString() for t in tracks} | {t.m_Uuid.AsString() for t in skip}
    for v in b.GetTracks():
        if NN.bare(v.GetNetname()) != net or v.m_Uuid.AsString() in own or not bb.Intersects(v.GetBoundingBox()):
            continue
        if v.GetClass() == "PCB_VIA":
            c = pcbnew.SHAPE_SEGMENT(v.GetPosition(), v.GetPosition(), v.GetWidth(pcbnew.F_Cu))
            if any(c.Collide(s, 0) for _, s in sh):
                out.add(v.m_Uuid.AsString())
        elif v.GetClass() == "PCB_TRACK":
            if any(l == v.GetLayer() and v.GetEffectiveShape(l).Collide(s, 0) for l, s in sh):
                out.add(v.m_Uuid.AsString())
    return out


def in_pad(pads, layer, pt):
    """True when the point (KiCad mm) lies on one of the pads (a net's, on that layer): a stair run stops there."""
    q = pcbnew.VECTOR2I(MM(pt[0]), MM(pt[1]))
    dot = pcbnew.SHAPE_SEGMENT(q, q, MM(0.002))
    return any(p.GetEffectiveShape(layer).Collide(dot, 0) for p in pads)


def via_ends(b, keep):
    """Joint segments from off-centre track ends to their via's centre. Returns (fixed, left)."""
    vias = [v for v in b.GetTracks() if v.GetClass() == "PCB_VIA"]
    fixed, left = [], []
    for t in list(b.GetTracks()):
        if t.GetClass() != "PCB_TRACK":
            continue
        n = NN.bare(t.GetNetname())
        for end in (t.GetStart(), t.GetEnd()):
            for v in vias:
                if NN.bare(v.GetNetname()) != n:
                    continue
                c = v.GetPosition()
                d = TO(int(math.hypot(end.x - c.x, end.y - c.y)))
                if END_TOL < d <= TO(v.GetWidth(pcbnew.F_Cu)) / 2:
                    key = {(end.x, end.y), (c.x, c.y)}
                    if any(u is not t and u.GetClass() == "PCB_TRACK" and u.GetLayer() == t.GetLayer()
                           and {(u.GetStart().x, u.GetStart().y), (u.GetEnd().x, u.GetEnd().y)} == key
                           for u in b.GetTracks()):
                        break                          # already joined
                    j = pcbnew.PCB_TRACK(b)
                    j.SetStart(end); j.SetEnd(c); j.SetWidth(t.GetWidth()); j.SetLayer(t.GetLayer()); j.SetNet(t.GetNet())
                    b.Add(j)
                    rec = dict(net=n, at=frame(TO(end.x), TO(end.y)), off_mm=round(d, 3), width_mm=round(TO(t.GetWidth()), 3))
                    if PP.exact_violations(b, [j], n, keep=keep):
                        b.Delete(j)
                        left.append(rec)
                    else:
                        j.SetLocked(t.IsLocked())
                        fixed.append(rec)
                    break
    return fixed, left


def _octi_paths(a, c):
    """0/45/90 degree routes from a to c: the two doglegs (straight then 45, 45 then straight), then three-segment ones
    (45-straight-45 and straight-45-straight), their split stepped 5 % at a time from the middle out (cs_obd gate B: a
    5V bridge between two vias threaded a 0.6 mm gap that neither dogleg fits)."""
    dx, dy = c[0] - a[0], c[1] - a[1]
    m = min(abs(dx), abs(dy))
    s = max(abs(dx), abs(dy)) - m                                   # the straight part
    dg = (math.copysign(1, dx), math.copysign(1, dy))
    st = (dg[0], 0) if abs(dx) >= abs(dy) else (0, dg[1])

    def pt(p, d, k):
        return p[0] + d[0] * k, p[1] + d[1] * k
    yield [a, pt(a, st, s), c]
    yield [a, pt(a, dg, m), c]
    for f in sorted((k / 20 for k in range(1, 20)), key=lambda f: abs(f - 0.5)):
        p1 = pt(a, dg, m * f)
        yield [a, p1, pt(p1, st, s), c]
        p1 = pt(a, st, s * f)
        yield [a, p1, pt(p1, dg, m), c]


def octilinear(b, keep, every=False):
    """Skewed power tracks (copper_style.skewed at the board's escape) as two or three 0/45/90 segments (_octi_paths),
    same width, layer and lock, kept only if the exact check passes. every (board.COPPER_TIDY_ALL): every net's tracks,
    ground and signals too, at board.COPPER_STYLE_ALL's escape, as the finish stage checks them. Returns (fixed, left)."""
    import re
    cfg = (BC.get("COPPER_STYLE_ALL") if every else BC.get("COPPER_STYLE")) or {}
    esc = float(cfg.get("escape", 0.5)) - 0.02                                  # a margin: the check reads rounded text
    rail = re.compile(CLR.DEFAULT_SUPPLY, re.I)                                 # copper_style's rails: the power classes
    fixed, left = [], []                                                         # and the rail name pattern
    for t in list(b.GetTracks()):
        n = NN.bare(t.GetNetname())
        if t.GetClass() != "PCB_TRACK":
            continue
        if not every and (CLR.is_ground(n) or not (n in PP.POWER or rail.search(n))):
            continue
        a, c = (TO(t.GetStart().x), TO(t.GetStart().y)), (TO(t.GetEnd().x), TO(t.GetEnd().y))
        if not CS.skewed(a, c, esc):
            continue
        rec = dict(net=n, layer=b.GetLayerName(t.GetLayer()), at=frame(*a), to=frame(*c), width_mm=round(TO(t.GetWidth()), 3))
        held = touches(b, [t], n)                                    # pads, vias and tracks it reaches: kept
        for path in _octi_paths(a, c):
            segs = []
            for p0, p1 in zip(path, path[1:]):
                if math.dist(p0, p1) < 1e-4:
                    continue
                j = pcbnew.PCB_TRACK(b)
                j.SetStart(pcbnew.VECTOR2I(MM(p0[0]), MM(p0[1]))); j.SetEnd(pcbnew.VECTOR2I(MM(p1[0]), MM(p1[1])))
                j.SetWidth(t.GetWidth()); j.SetLayer(t.GetLayer()); j.SetNet(t.GetNet()); j.SetLocked(t.IsLocked())
                b.Add(j)
                segs.append(j)
            if not PP.exact_violations(b, segs, n, keep=keep) and held <= touches(b, segs, n, skip=[t]):
                b.Delete(t)
                fixed.append(rec)
                break
            for j in segs:
                b.Delete(j)
        else:
            left.append(rec)
    return fixed, left


def drc_violations(path):
    """kicad-cli DRC of the board file (all severities): its violations list. Stops on a cli failure."""
    import subprocess
    import tempfile
    import toolpaths
    rep = os.path.join(tempfile.mkdtemp(prefix="tidy_"), "drc.json")
    r = subprocess.run([toolpaths.kicad_cli(), "pcb", "drc", "--format", "json", "--severity-all", "-o", rep, path],
                       capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(rep):
        raise SystemExit(f"copper_tidy: kicad-cli DRC failed (exit {r.returncode}): {(r.stdout + r.stderr)[-300:]}")
    return json.load(open(rep, encoding="utf-8"))["violations"]


STUB_MIN = 0.2                       # mm: the narrowest joint stub (over the board's 0.127 mm minimum connection width)
TOUCH = 0.02                         # mm: a track this close to a via or pad of its net touches it (a tangent contact)
JOIN_TOL = 0.0015                    # mm: track ends this close are one joint (copper_style.SNAP, rounded)


def _seg_near(a, c, p):
    """The point of segment a-c nearest p (KiCad units)."""
    dx, dy = c.x - a.x, c.y - a.y
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p.x - a.x) * dx + (p.y - a.y) * dy) / L2))
    return pcbnew.VECTOR2I(int(a.x + t * dx), int(a.y + t * dy))


def _stub(b, of, layer, p, q, w, keep, locked):
    """A track p -> q on `layer`, of the net of item `of`, kept if it passes the exact check. Returns it or None."""
    if p == q:
        return None
    j = pcbnew.PCB_TRACK(b)
    j.SetStart(p); j.SetEnd(q); j.SetWidth(MM(w)); j.SetLayer(layer); j.SetNet(of.GetNet())
    b.Add(j)
    if PP.exact_violations(b, [j], NN.bare(of.GetNetname()), keep=keep):
        b.Delete(j)
        return None
    j.SetLocked(locked)
    return j


def _zone_stub(b, z, layer, p, q, w):
    """The plane-layer form of a stub (rule 9: nothing but zones on L5): a small zone of z's net and settings, one
    priority above it, covering p -> q at width w with square ends (0/45/90 degree edges when p -> q is). Returns it."""
    dx, dy = q.x - p.x, q.y - p.y
    L = math.hypot(dx, dy)
    ux, uy, h = dx / L, dy / L, MM(w) / 2
    pts = [(p.x - ux * h - uy * h, p.y - uy * h + ux * h), (q.x + ux * h - uy * h, q.y + uy * h + ux * h),
           (q.x + ux * h + uy * h, q.y + uy * h - ux * h), (p.x - ux * h + uy * h, p.y - uy * h - ux * h)]
    nz = pcbnew.ZONE(b)
    nz.SetLayer(layer); nz.SetNet(z.GetNet())
    nz.SetAssignedPriority(z.GetAssignedPriority() + 1)
    nz.SetZoneName(f"{z.GetZoneName()}_neck")
    nz.SetPadConnection(z.GetPadConnection()); nz.SetMinThickness(z.GetMinThickness())
    nz.SetLocalClearance(z.GetLocalClearance())
    o = nz.Outline(); o.NewOutline()
    for x, y in pts:
        o.Append(int(round(x)), int(round(y)))
    nz.SetLocked(True)
    b.Add(nz)
    return nz


def narrow_joins(path, keep_fn):
    """List 11 items 13 and 17: each connection_width warning on gate B copper (not one placement.ACCEPTED_WARNINGS
    lists) is a joint where two items of one net only just touch: a track grazing a via or a pad edge, a track end on a
    pad's edge, a via at a zone fill's edge. Each same-net pad or via within 1.5 mm of an item of the warning, on its layer, gets a
    stub from its centre to the nearest point of each track of the net that touches it (a track's own end excepted),
    and a via or pad named with a zone gets a stub into the zone's fill (8 directions, 0.3-1.0 mm, the end inside the
    fill): STUB_MIN or the track's width, checked exactly; on a plane layer (L2, L5) the stub is a small zone of the
    fill's net, since rule 9 allows no track there (cs_obd: a 5 V via at its island's edge). Returns (fixed, left) records; the summary stops on what is
    left."""
    import re
    import placement as PL
    acc = getattr(PL, "ACCEPTED_WARNINGS", [])
    viol = [v for v in drc_violations(path) if v["type"] == "connection_width" and v["severity"] != "error"]
    b = load_board(path)
    keep = keep_fn(b)
    idx = {t.m_Uuid.AsString(): t for t in b.GetTracks()}
    idx.update({p.m_Uuid.AsString(): p for fp in b.GetFootprints() for p in fp.Pads()})
    idx.update({z.m_Uuid.AsString(): z for z in b.Zones()})
    fixed, left = [], []
    for v in viol:
        nets = {NN.bare(m.group(1)) for i in v["items"] for m in [re.search(r"\[([^\]]*)\]", i["description"])] if m}
        if PL.accepted_warning(v, nets) if hasattr(PL, "accepted_warning") else False:
            continue
        m = re.search(r"\(([^()]*)\)\s*$", v["description"])
        lay = b.GetLayerID(m.group(1)) if m else -1
        its = [idx.get(i.get("uuid")) for i in v["items"]]
        rec = dict(net=",".join(sorted(nets)), layer=m.group(1) if m else "?",
                   at=[frame(i["pos"]["x"], i["pos"]["y"]) for i in v["items"]], actual=v["description"].split("actual ")[-1][:9])
        if lay < 0 or len(nets) != 1 or any(i is None for i in its):
            left.append(dict(rec, why="items not found on the board"))
            continue
        net = next(iter(nets))
        if CLR.STACKS.get(BC.get("LAYER_STACK"), {}).get(pcbnew.BOARD.GetStandardLayerName(lay)) == "plane":
            left.append(dict(rec, why="on a plane layer: no stub (layer rules: zones only); widen the islands instead"))
            continue                         # cs_probe gate B: an L5 stub failed check_layer_rules
        cs = [pcbnew.VECTOR2I(MM(i["pos"]["x"]), MM(i["pos"]["y"])) for i in v["items"]]   # every listed item: their
        segs = [(i.GetStart(), i.GetEnd()) for i in its if i.GetClass() == "PCB_TRACK"]   # order varies, and a track's
                                                                                           # position is its start only
        def near(q):
            return any(math.hypot(TO(q.x - c.x), TO(q.y - c.y)) <= 1.5 for c in cs) or any(
                TO(int(math.hypot(q.x - n.x, q.y - n.y))) <= 1.5 for n in (_seg_near(a_, e_, q) for a_, e_ in segs))
        tracks = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetLayer() == lay
                  and NN.bare(t.GetNetname()) == net and (near(t.GetStart()) or near(t.GetEnd()) or any(near(_seg_near(t.GetStart(), t.GetEnd(), c)) for c in cs))]
        hubs = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and NN.bare(t.GetNetname()) == net and near(t.GetPosition())]
        hubs += [p for fp in b.GetFootprints() for p in fp.Pads() if NN.bare(p.GetNetname()) == net and p.IsOnLayer(lay)
                 and near(p.GetPosition())]
        made = []
        for h in hubs:
            hc = h.GetPosition()
            hs = h.GetEffectiveShape(lay)
            for t in tracks:
                if hc in (t.GetStart(), t.GetEnd()) or not t.GetEffectiveShape(lay).Collide(hs, MM(TOUCH)):
                    continue
                q = _seg_near(t.GetStart(), t.GetEnd(), hc)
                if TO(int(math.hypot(q.x - hc.x, q.y - hc.y))) < 0.01:
                    continue                                  # the track runs over the centre: no neck there
                s = _stub(b, t, lay, hc, q, max(STUB_MIN, TO(t.GetWidth())), keep, t.IsLocked())
                if s:
                    made.append(f"{frame(TO(hc.x), TO(hc.y))} -> {frame(TO(q.x), TO(q.y))}")
        for z in [i for i in its if i.GetClass() == "ZONE"]:
            fill = z.GetFilledPolysList(lay)
            for h in [i for i in its if i.GetClass() in ("PCB_VIA", "PAD")]:
                hc = h.GetPosition()
                done = None
                for L in (0.3, 0.5, 0.7, 1.0):
                    for k in range(8):
                        a = k * math.pi / 4
                        q = pcbnew.VECTOR2I(int(hc.x + MM(L) * math.cos(a)), int(hc.y + MM(L) * math.sin(a)))
                        if not fill.Contains(q):
                            continue
                        if lay == PS.PWR or lay in PS.ST["gnd_planes"]:
                            done = _zone_stub(b, z, lay, hc, q, max(STUB_MIN, 0.3))   # a zone, not a track
                        else:
                            done = _stub(b, h, lay, hc, q, STUB_MIN, keep, True)
                        if done:
                            break
                    if done:
                        break
                if done:
                    made.append(f"{frame(TO(hc.x), TO(hc.y))} into the {z.GetZoneName()} fill")
        (fixed if made else left).append(dict(rec, stubs=made) if made else dict(rec, why="no stub passed the exact check"))
    save_board(path, b)
    return fixed, left


def island_zones(path):
    """Zones every fill piece of which KiCad's DRC calls isolated copper (it follows zone-to-zone joins as well, which
    a pad/via/track test alone misses). Deletes them from the board file. Returns their records. A zone's flagged pieces
    are counted by its uuid: two zones can share a name, net, layer and priority (cs_cam's L5 3V3 fill came out as two
    pieces of one fill rule, and the sliver's flag plus the big zone's slivers deleted the whole fill)."""
    import re
    iso, by_uuid = {}, {}
    for v in drc_violations(path):
        if v["type"] != "isolated_copper":
            continue
        for i in v["items"]:
            m = re.match(r"Zone '([^']*)' \[([^\]]*)\] on (\S+), priority (\d+)", i["description"])
            if m:
                if i.get("uuid"):
                    by_uuid[(i["uuid"], m.group(3))] = by_uuid.get((i["uuid"], m.group(3)), 0) + 1
                else:
                    k = (m.group(1), NN.bare(m.group(2)), m.group(3), int(m.group(4)))
                    iso[k] = iso.get(k, 0) + 1
    b = load_board(path)
    out = []
    for z in list(b.Zones()):
        if z.GetIsRuleArea():
            continue
        n = NN.bare(z.GetNetname())
        lays = [l for l in z.GetLayerSet().Seq() if z.HasFilledPolysForLayer(l)]
        total = sum(z.GetFilledPolysList(l).OutlineCount() for l in lays)
        flagged = sum(by_uuid.get((z.m_Uuid.AsString(), b.GetLayerName(l)), 0)
                      + iso.get((z.GetZoneName(), n, b.GetLayerName(l), z.GetAssignedPriority()), 0) for l in lays)
        if total and flagged >= total:
            out.append(dict(net=n, name=z.GetZoneName(), priority=z.GetAssignedPriority(), pieces=total,
                            layers=[b.GetLayerName(l) for l in lays]))
            b.Delete(z)
    if out:
        save_board(path, b)
    return out


def _octi(a, c, escape):
    """Octilinear paths a -> c: the straight line when copper_style would not call it off-angle, then the two
    dog-legs (diagonal first, straight first)."""
    import copper_style as CS
    dx, dy = c[0] - a[0], c[1] - a[1]
    d = min(abs(dx), abs(dy))
    sx, sy = math.copysign(1, dx), math.copysign(1, dy)
    out = [[a, (a[0] + sx * d, a[1] + sy * d), c], [a, (c[0] - sx * d, c[1] - sy * d), c]]
    if not CS.skewed(a, c, escape):
        out.insert(0, [a, c])
    return [[p for k, p in enumerate(pl) if k == 0 or math.dist(p, pl[k - 1]) > 1e-3] for pl in out]


def style_fixes(path, keep_fn, rounds=30, cs=None, kinds=("width", "stair")):
    """Width steps and stairs copper_style.py fails on the rails (board.COPPER_STYLE layers, nets and limits), mostly
    Freerouting's: it necks a track down at a small pad (0.1874 mm against cs_cam's 0.25 mm Rail_SG) and leaves the
    narrow piece running on past the pad, and its optimizer can leave a zig-zag of short segments.
      - a width step: the narrower track is widened to the wider one's width, checked exactly, round after round as
        the step moves along a necked run, until it reaches a pad or a via (where a neck passes) or no room is left;
      - a stair: the run of short segments is replaced by the straight line or an octilinear dog-leg between its two
        ends at the run's narrowest width, checked exactly.
    cs (default board.COPPER_STYLE) and kinds choose the copper and the fixes: COPPER_TIDY_ALL's pass gives every net
    and layer, stairs only (the width rule is the rails'). Returns (widened, stairs fixed, left) records; what is left
    stays for copper_style to fail."""
    import copper_style as CS
    cs = dict(dict(layers="F.Cu,B.Cu", tracks_only=""), **(cs if cs is not None else (BC.get("COPPER_STYLE") or {})))
    split = lambda s: tuple(x for x in str(s).split(",") if x)
    lim = dict(escape=float(cs.get("escape", 0.5)), step=float(cs.get("step", 0.3)), stair=int(cs.get("stair", 4)),
               neck=float(cs.get("neck", 1.0)))
    widened, stairs, tried = [], [], set()
    rep = {}
    for _ in range(rounds):
        rep = CS.check(path, split(cs["layers"]), split(cs["tracks_only"]), cs.get("nets"), **lim)
        cu = CS.Copper(path)
        b = load_board(path)
        keep = keep_fn(b)
        lays = list(b.GetEnabledLayers().CuStack())
        tracks = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"]
        P = lambda f: (f["at"][0] + cu.x0, cu.y1 - f["at"][1])
        ends = lambda t: ((TO(t.GetStart().x), TO(t.GetStart().y)), (TO(t.GetEnd().x), TO(t.GetEnd().y)))
        on = lambda f: [t for t in tracks if t.GetLayer() == lays[int(f["layer"][1:]) - 1]
                        and NN.bare(t.GetNetname()) == f["net"]]
        # copper_style reports a point to 0.01 mm: the track end nearest it, then ends joined there to the micron
        snap = lambda ts, q: min((e for t in ts for e in ends(t) if math.dist(e, q) <= 0.011),
                                 key=lambda e: math.dist(e, q), default=None)
        done = 0
        for f in rep["fail"].get("width", []) if "width" in kinds else []:
            k = ("w", f["layer"], f["net"], tuple(f["at"]))
            if k in tried:
                continue
            tried.add(k)
            pt = snap(on(f), P(f))
            ts = [t for t in on(f) if pt and min(math.dist(e, pt) for e in ends(t)) <= JOIN_TOL]
            if len(ts) != 2:
                continue
            p, q = sorted(ts, key=lambda t: t.GetWidth())
            old = p.GetWidth()
            p.SetWidth(q.GetWidth())
            rec = dict(net=f["net"], layer=f["layer"], at=f["at"], width_mm=[round(TO(old), 4), round(TO(q.GetWidth()), 4)])
            if not PP.exact_violations(b, [p], f["net"], keep=keep):
                widened.append(rec)
                done += 1
                continue
            p.SetWidth(old)
            # no room along all of it: widen from the step as far as the exact check allows, leaving at most a neck's
            # length narrow at the far end (a pinch there: a via or pad's neighbours)
            a_, c_ = ends(p)
            far = c_ if math.dist(a_, pt) <= JOIN_TOL else a_
            L = math.dist(pt, far)
            for k in range(1, int(lim["neck"] / 0.05)):
                m = (pt[0] + (far[0] - pt[0]) * (L - 0.05 * k) / L, pt[1] + (far[1] - pt[1]) * (L - 0.05 * k) / L)
                if L - 0.05 * k <= 0.05:
                    break
                j = pcbnew.PCB_TRACK(b)
                j.SetStart(pcbnew.VECTOR2I(MM(pt[0]), MM(pt[1]))); j.SetEnd(pcbnew.VECTOR2I(MM(m[0]), MM(m[1])))
                j.SetWidth(q.GetWidth()); j.SetLayer(p.GetLayer()); j.SetNet(p.GetNet()); j.SetLocked(p.IsLocked())
                b.Add(j)
                if PP.exact_violations(b, [j], f["net"], keep=keep):
                    b.Delete(j)
                    continue
                if math.dist(a_, pt) <= JOIN_TOL:
                    p.SetStart(pcbnew.VECTOR2I(MM(m[0]), MM(m[1])))
                else:
                    p.SetEnd(pcbnew.VECTOR2I(MM(m[0]), MM(m[1])))
                widened.append(dict(rec, narrow_left_mm=round(0.05 * k, 2)))
                done += 1
                break
        for f in rep["fail"].get("stair", []) if "stair" in kinds else []:
            tracks = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"]
            mine = on(f)
            stops = {(round(TO(v.GetPosition().x), 3), round(TO(v.GetPosition().y), 3)) for v in b.GetTracks()
                     if v.GetClass() == "PCB_VIA" and NN.bare(v.GetNetname()) == f["net"]}
            near = lambda pt: [t for t in mine if min(math.dist(e, pt) for e in ends(t)) <= JOIN_TOL]
            lay_f = lays[int(f["layer"][1:]) - 1]
            pads_f = [p for fp in b.GetFootprints() for p in fp.Pads()
                      if NN.bare(p.GetNetname()) == f["net"] and p.IsOnLayer(lay_f)]
            through = lambda pt: len(near(pt)) == 2 and (round(pt[0], 3), round(pt[1], 3)) not in stops
            short = lambda t: math.dist(*ends(t)) < lim["step"]
            # the streak of short segments through the run's first point, grown both ways through plain joints
            first = snap(mine, P(f))
            # one seed track per run: a run grows through plain joints only, so a T's junction (a third leg there) ends
            # it. Each run is tried once, known by its tips: two stairs can meet at one junction and be reported at the
            # same point (cs_probe gate B run 17: CC_RF_P's L4 leg was straightened, its C116 leg then left untried)
            pick = None
            for seed in [t for t in near(first) if short(t)] if first else []:
                run, todo = [], [seed]
                while todo:
                    t = todo.pop()
                    if t in run:
                        continue
                    run.append(t)
                    for e in ends(t):
                        if through(e):
                            todo += [u for u in near(e) if u not in run and short(u)]
                tips = [e for t in run for e in ends(t) if sum(min(math.dist(e, x) for x in ends(u)) <= JOIN_TOL for u in run) == 1]
                k = ("s", f["layer"], f["net"], tuple(sorted((round(e[0], 3), round(e[1], 3)) for e in tips)))
                if k in tried:
                    continue
                tried.add(k)
                if len(run) >= lim["stair"] and len(tips) == 2:
                    pick = run, tips
                    break
            if pick is None:
                continue
            run, tips = pick
            a, cur = tips
            w, lay, ni, lock = min(t.GetWidth() for t in run), run[0].GetLayer(), run[0].GetNet(), run[0].IsLocked()
            # the run in order from a; a pad of the net it runs through (C129.1 on cs_probe's RFDET_RF line) keeps one
            # vertex, the one nearest the pad's centre, and the run is straightened piece by piece between the tips and
            # those anchors
            chain, rest, q = [a], list(run), a
            while rest:
                t = next((u for u in rest if min(math.dist(e, q) for e in ends(u)) <= JOIN_TOL), None)
                if t is None:
                    break
                rest.remove(t)
                e0, e1 = ends(t)
                q = e1 if math.dist(e0, q) <= JOIN_TOL else e0
                chain.append(q)
            if rest:
                continue
            anchors = set()
            for pd in pads_f:
                if in_pad([pd], lay_f, a) or in_pad([pd], lay_f, cur):
                    continue
                inside = [k for k in range(1, len(chain) - 1) if in_pad([pd], lay_f, chain[k])]
                if inside:
                    pc = (TO(pd.GetPosition().x), TO(pd.GetPosition().y))
                    anchors.add(min(inside, key=lambda k: math.dist(chain[k], pc)))
            ends_ = [chain[0]] + [chain[k] for k in sorted(anchors)] + [chain[-1]]
            saved = [(ends(t), t.GetWidth()) for t in run]
            held = touches(b, run, f["net"])                       # pads, vias and tracks the run reaches: kept
            for t in run:
                b.Delete(t)
            items, ok = [], True
            for s0, s1 in zip(ends_, ends_[1:]):
                ok = False
                for pl in _octi(s0, s1, lim["escape"]):
                    piece = []
                    for s_, e_ in zip(pl, pl[1:]):
                        j = pcbnew.PCB_TRACK(b)
                        j.SetStart(pcbnew.VECTOR2I(MM(s_[0]), MM(s_[1]))); j.SetEnd(pcbnew.VECTOR2I(MM(e_[0]), MM(e_[1])))
                        j.SetWidth(w); j.SetLayer(lay); j.SetNet(ni); j.SetLocked(lock)
                        b.Add(j)
                        piece.append(j)
                    if not PP.exact_violations(b, piece, f["net"], keep=keep):
                        items += piece
                        ok = True
                        break
                    for j in piece:
                        b.Delete(j)
                if not ok:
                    break
            if not ok or not held <= touches(b, items, f["net"]):
                for j in items:
                    b.Delete(j)
                for (s_, e_), tw in saved:
                    j = pcbnew.PCB_TRACK(b)
                    j.SetStart(pcbnew.VECTOR2I(MM(s_[0]), MM(s_[1]))); j.SetEnd(pcbnew.VECTOR2I(MM(e_[0]), MM(e_[1])))
                    j.SetWidth(tw); j.SetLayer(lay); j.SetNet(ni); j.SetLocked(lock)
                    b.Add(j)
                continue
            stairs.append(dict(net=f["net"], layer=f["layer"], at=f["at"], segments=len(run), now=len(items),
                               pads_kept=len(anchors)))
            done += 1
        if not done:
            break
        save_board(path, b)
    rep = CS.check(path, split(cs["layers"]), split(cs["tracks_only"]), cs.get("nets"), **lim)
    left = [dict(kind=k, **f) for k in kinds for f in rep["fail"].get(k, [])]
    return widened, stairs, left


def main():
    b = load_board(PS.DST)
    keep = PP.keepouts(b)
    zl = zero_length(b)
    of, ol = octilinear(b, keep) if PS.OCTI else ([], [])
    fixed, left = via_ends(b, keep)
    save_board(PS.DST, b)
    from pour_ties import refill
    refill(PS.DST)
    iz = island_zones(PS.DST)                 # on the refilled board, by KiCad's own isolated-copper list
    if iz:
        refill(PS.DST)
    nj, nl = [], []
    for _ in range(2):                         # by KiCad's own connection-width list, on the refilled board; a second
        f, nl = narrow_joins(PS.DST, PP.keepouts)       # round for a joint the first stub left narrow
        if not f:
            break
        nj += f
        refill(PS.DST)
    if PS.OCTI and nj:                         # a narrow joint's stub runs from a centre to a nearest point: square it too
        b = load_board(PS.DST)
        f2, l2 = octilinear(b, PP.keepouts(b))
        of, ol = of + f2, ol + l2
        if f2:
            save_board(PS.DST, b)
            refill(PS.DST)
    sw, ss, sl = style_fixes(PS.DST, PP.keepouts)
    if sw or ss:
        refill(PS.DST)
    ao, al, ass, asl = [], [], [], []
    if BC.get("COPPER_TIDY_ALL"):              # every net and layer, as the finish stage's every-track gate checks
        b = load_board(PS.DST)
        ao, al = octilinear(b, PP.keepouts(b), every=True)
        if ao:
            save_board(PS.DST, b)
        ca = dict(dict(layers="all", nets="."), **(BC.get("COPPER_STYLE_ALL") or {}))
        _, ass, asl = style_fixes(PS.DST, PP.keepouts, kinds=("stair",),
                                  cs=dict(layers=ca["layers"], tracks_only="", nets=ca["nets"],
                                          **{k: ca[k] for k in ("escape", "step", "stair") if k in ca}))
        if ao or ass:
            refill(PS.DST)
    out = dict(zero_length_deleted=zl, octilinear_fixed=of, octilinear_left=ol, via_ends_joined=fixed, via_ends_left=left,
               island_zones_deleted=iz, narrow_joints_fixed=nj, narrow_joints_left=nl, width_steps_widened=sw,
               stairs_straightened=ss, style_left=sl, every_net_octilinear_fixed=ao, every_net_octilinear_left=al,
               every_net_stairs_straightened=ass, every_net_stairs_left=asl)
    # COPPER_TIDY_OUT=route (pcb.py's route stage): the routed board's record goes beside the route's other records;
    # gateB/copper_tidy.json is part of the frozen gate B package and describes that board only (cs_probe 2026-11-16:
    # the route had rewritten it)
    sub = os.environ.get("COPPER_TIDY_OUT", "gateB")
    os.makedirs(os.path.join(PS.PRJ, sub), exist_ok=True)
    open(os.path.join(PS.PRJ, sub, "copper_tidy.json"), "w", encoding="utf-8", newline="\n").write(
        json.dumps(out, indent=1) + "\n")
    print(f"copper tidy: {len(zl)} zero-length segment(s) deleted, {len(fixed)} off-centre via end(s) joined to the "
          f"centre, {len(left)} left, {len(iz)} island-only zone(s) deleted "
          f"({', '.join(z['net'] + ' prio ' + str(z['priority']) for z in iz) or 'none'})")
    if PS.OCTI:
        print(f"copper tidy: {len(of)} skewed power track(s) made a 0/45/90 dogleg, {len(ol)} left")
        for r in ol[:15]:
            print("  skewed track left:", r)
    print(f"copper tidy: {len(nj)} narrow joint(s) given a stub, {len(nl)} left (connection_width, not accepted)")
    for r in nj[:15]:
        print("  narrow joint:", r["net"], r["layer"], r["actual"], "; ".join(r["stubs"]))
    for r in left[:15]:
        print("  via end left:", r)
    for r in nl[:15]:
        print("  narrow joint left:", r)
    print(f"copper tidy: {len(sw)} width step(s) widened, {len(ss)} stair(s) straightened, {len(sl)} style item(s) "
          "left for copper_style")
    for r in sl[:15]:
        print("  style left:", r)
    if BC.get("COPPER_TIDY_ALL"):
        print(f"copper tidy, every net: {len(ao)} skewed track(s) made 0/45/90, {len(al)} left; {len(ass)} stair(s) "
              f"straightened, {len(asl)} left")
        for r in (al + asl)[:15]:
            print("  every-net item left:", r)


if __name__ == "__main__":
    main()
