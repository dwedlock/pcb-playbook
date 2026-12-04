"""GND reach (pour-first GND, gate B; process/GND_POUR_FIRST.md step 3): will the L1 / L6 GND pour still join every
GND pad that has no GND copper of its own once the signals are routed? That is every 'pour' pad, and every role pad
(decap, power, in_pad, ep_stub) the fan-out found no room for (cs_cam trial 12: eight SG2002 decoupling caps' GND pads
sat on pour pieces with no via, and the check, then only of 'pour' pads, passed them). A copy of the gate B board gets
every IC signal pin's escape strip (escapes.py, the corridors the fan-out already keeps clear) as copper of the signal's
net, the GND pours are filled round them, and each fill piece counts as tied when it holds a GND via or a through-hole
GND pad, or touches a GND pad that has its own via (gnd_roles: in_pad, ep_stub, power, rf, decap). An unreached pad
first gets a decoupling-style via on the real board (fanout2, role 'decap', a stub to a GND via up to REACH_SHARE mm
away); a pad still unreached then gets one via inside its predicted pour piece (so clear of every escape strip), checked
exactly (power_patch.exact_violations) and kept out of other nets' inner-layer islands, as pour_ties does for supply
pours. Then the ground map: every GND pad coloured by how it joins, over the predicted pour, for the owner to approve
with gate B. Writes gateB/gnd_reach.json and gateB/ground_map.png. Run with KiCad's python on the gate B board, after
gnd_pour.

    gnd_reach.py            ties what it must, draws the map (pcb.py's gnd_reach step)
    gnd_reach.py --verify   the same check on the finished gate B board, changing nothing: gnd_reach.json then carries
                            the board's approval hash, and the gate B record's 'gnd_reach' check reads it"""
import collections
import json
import math
import os
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                       # noqa: E402
import board_cfg as BC                                        # noqa: E402
import fanout2                                                # noqa: E402
import gnd_roles as GR                                        # noqa: E402
import netnames as NN                                         # noqa: E402
import power_patch as PP                                      # noqa: E402
import power_stage as PS                                      # noqa: E402

TO, MM = pcbnew.ToMM, pcbnew.FromMM
NET = "GND"
OUTER = (pcbnew.F_Cu, pcbnew.B_Cu)
TIED_ROLES = ("in_pad", "ep_stub", "power", "rf", "decap")
TIE_EDGE, TIE_STEP, TIE_TRIES = 0.02, 0.05, 400   # mm, mm, spots: a via inside an untied pour piece (tie_pieces)
import vias                                 # noqa: E402  fit(): no via under the board's VIA_MIN_HOLE
PAD_VIA = vias.fit(0.35, 0.2)  # mm: a via in a small pad (board.py GND_REACH_PAD_VIAS), the signal via size (the owner 2026-10-17)
TIE_VIAS = ((fanout2.VIA_D, fanout2.VIA_DRILL), PAD_VIA)   # a piece tie: the fan-out's via, else the signal via (same drill)
REACH_SHARE = 1.5    # mm: a pad the pour can't reach may take a stub to a GND via this close when no via of its own fits
COLOURS = {"in_pad": (30, 150, 60), "ep_stub": (0, 150, 150), "power": (230, 120, 0), "rf": (150, 60, 190),
           "decap": (40, 90, 220), "pour": (150, 150, 150), "added": (220, 30, 30)}
LABELS = {"in_pad": "via in the pad (over 1 x 1 mm)", "ep_stub": "stub to the exposed pad", "power": "own via (power stage)",
          "rf": "own via (RF)", "decap": "decoupling via (own or shared)", "pour": "pour only",
          "added": "pour can't reach: via added"}


def reserve_escapes(b):
    """Every IC signal pin's escape strip as a 0.01 mm-clearance track of its net, so the fill keeps out of it as it
    will keep out of the routed escape."""
    import escapes
    ids = {n: NN.find(b, n) for n in {e[4] for e in escapes.escape_boxes(b)}}
    for x0, y0, x1, y1, net, lays in escapes.escape_boxes(b):
        ni = ids.get(net)
        if ni is None:
            continue
        w = min(x1 - x0, y1 - y0)
        if (x1 - x0) >= (y1 - y0):
            a, c = (x0 + w / 2, (y0 + y1) / 2), (x1 - w / 2, (y0 + y1) / 2)
        else:
            a, c = ((x0 + x1) / 2, y0 + w / 2), ((x0 + x1) / 2, y1 - w / 2)
        for lay in lays:
            if lay in OUTER:
                fanout2.add_track(b, a, c, net, lay, w=max(w, 0.1))


def pieces(b):
    """[(layer, SHAPE_POLY_SET)] of every outer-layer GND fill piece."""
    out = []
    for z in b.Zones():
        if z.GetIsRuleArea() or NN.bare(z.GetNetname()) != NET:
            continue
        for lay in OUTER:
            if z.IsOnLayer(lay) and z.HasFilledPolysForLayer(lay):
                ps = z.GetFilledPolysList(lay)
                for k in range(ps.OutlineCount()):
                    one = pcbnew.SHAPE_POLY_SET()
                    one.AddOutline(ps.Outline(k))
                    for h in range(ps.HoleCount(k)):
                        one.AddHole(ps.CHole(k, h))
                    out.append((lay, one))
    return out


def rules_fill(b, path):
    """b (a scratch load of path: escape strips added, island removal off) with its pours filled under the board's
    own rules, loaded back from a copy kicad-cli refilled beside path's .kicad_pro and .kicad_dru. KiCad's python
    filler reads no .kicad_dru: the voltage spacing round a gate drive's pads (0.4 mm, cs_probe U18's HGATE) was
    missing from the prediction, so U18.13's pour piece looked joined to the board's pour while the DRC's fill cut it
    off (gate B summary, 2026-11-05). Falls back to the python fill (said so) when kicad-cli cannot refill."""
    import shutil
    import subprocess
    import tempfile
    import toolpaths
    d = tempfile.mkdtemp(prefix="gnd_reach_")
    name = os.path.splitext(os.path.basename(path))[0]
    tmp = os.path.join(d, name + ".kicad_pcb")
    try:
        for ext in (".kicad_pro", ".kicad_dru"):
            src = os.path.splitext(path)[0] + ext
            if os.path.exists(src):
                shutil.copy(src, os.path.join(d, name + ext))
        save_board(tmp, b)
        r = subprocess.run([toolpaths.kicad_cli(), "pcb", "drc", "--refill-zones", "--save-board", "--format", "json",
                            "-o", os.path.join(d, "drc.json"), tmp], capture_output=True, text=True)
        if r.returncode != 0 or "Saved board" not in r.stdout + r.stderr:
            raise RuntimeError(f"exit {r.returncode}: {(r.stdout + r.stderr)[-200:]}")
        return load_board(tmp)
    except (OSError, RuntimeError) as ex:
        print(f"  gnd_reach: kicad-cli refill failed ({ex}); KiCad's python fill instead (no .kicad_dru rules)")
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        return b
    finally:
        shutil.rmtree(d, ignore_errors=True)


def wired_pads(b, pads, gvias):
    """Keys of the GND pads with GND copper of their own that reaches a GND via: a via in the pad, or GND tracks from
    the pad (a track end within half its width of a pad) that lead, end to end, onto another track or through another
    GND pad, to a GND via, a pad holding one or a through-hole GND pad. A dead-end stub is not enough (cs_probe U17.13,
    2026-11-05: a 0.3 mm GND stub off the pad into a pour piece walled in by HGATE and FLT tracks passed the reach
    check, and the DRC found the piece cut off)."""
    gtr = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and NN.bare(t.GetNetname()) == NET]
    vias = [v for v in b.GetTracks() if v.GetClass() == "PCB_VIA" and NN.bare(v.GetNetname()) == NET]
    plist = list(pads.values())
    held = {id(q) for q in plist if any(q.HitTest(v) for v in gvias)}            # a pad holding a GND via
    tht = [q for q in plist if q.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]

    def seg_d(pt, t):
        ax, ay, cx, cy = t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y
        dx, dy = cx - ax, cy - ay
        u = max(0.0, min(1.0, ((pt.x - ax) * dx + (pt.y - ay) * dy) / ((dx * dx + dy * dy) or 1)))
        return math.hypot(pt.x - ax - u * dx, pt.y - ay - u * dy)

    def at_pad(q):
        return [t for t in gtr if any(t.IsOnLayer(lay) and q.IsOnLayer(lay) for lay in OUTER)
                and (q.HitTest(t.GetStart(), t.GetWidth() // 2) or q.HitTest(t.GetEnd(), t.GetWidth() // 2))]

    out = set()
    for k, p in pads.items():
        if id(p) in held:
            out.add(k)
            continue
        front, seen_t, seen_p, ok = at_pad(p), set(), {id(p)}, False
        while front and not ok:
            t = front.pop()
            if id(t) in seen_t:
                continue
            seen_t.add(id(t))
            for e in (t.GetStart(), t.GetEnd()):
                if any(v.HitTest(e) for v in vias) or any(q.HitTest(e) for q in tht):
                    ok = True
                    break
                for q in plist:
                    if id(q) not in seen_p and q.IsOnLayer(t.GetLayer()) and q.HitTest(e, t.GetWidth() // 2):
                        seen_p.add(id(q))
                        if id(q) in held:
                            ok = True
                            break
                        front += at_pad(q)
                if ok:
                    break
                front += [s for s in gtr if id(s) not in seen_t and s.GetLayer() == t.GetLayer()
                          and seg_d(e, s) <= (s.GetWidth() + t.GetWidth()) / 2]
        if ok:
            out.add(k)
    return out


def touches(poly, p, lay):
    """A pad touches a fill piece: its centre or a point just inside each side is in the piece."""
    c = p.GetPosition()
    bb = p.GetBoundingBox()
    ix, iy = max(bb.GetWidth() // 2 - MM(0.05), 0), max(bb.GetHeight() // 2 - MM(0.05), 0)
    pts = [c] + [pcbnew.VECTOR2I(c.x + dx, c.y + dy) for dx, dy in ((ix, 0), (-ix, 0), (0, iy), (0, -iy))]
    return any(poly.Contains(q) for q in pts)


def analyse(path, roles):
    """{pad key: 'reached' | 'untied' | 'no piece'} for every GND pad that has no GND copper of its own (the 'pour'
    pads, and role pads the fan-out left bare), on a scratch load of the board, and the predicted pieces (for the
    map: (layer, piece, tied))."""
    b = load_board(path)
    reserve_escapes(b)
    for z in b.Zones():
        if not z.GetIsRuleArea() and NN.bare(z.GetNetname()) == NET:
            z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER)
    b = rules_fill(b, path)
    pcs = pieces(b)
    gvias = [v.GetPosition() for v in b.GetTracks() if v.GetClass() == "PCB_VIA" and NN.bare(v.GetNetname()) == NET]
    pads = {GR.key_of(p): p for fp in b.GetFootprints() for p in fp.Pads() if NN.bare(p.GetNetname()) == NET}
    tht = [p for p in pads.values() if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    # a pour pad that already has its own GND copper (a placement pre-link to its via, a via in it) needs no pour; a
    # track end counts within half its width of the pad (cs_obd: group_join ended a track on an 0402's rounded corner),
    # when its tracks reach a GND via (wired_pads)
    wired = wired_pads(b, pads, gvias)
    # a role pad ties its piece only when it got its copper (a fan-out with no room leaves a decap pad bare)
    tied_pads = [p for k, p in pads.items() if (roles.get(k) in TIED_ROLES or PP.vippo_pad(p)) and k in wired]
    tied = []
    for lay, poly in pcs:
        t = any(poly.Contains(v) for v in gvias) or any(touches(poly, p, lay) for p in tht) or \
            any(p.IsOnLayer(lay) and touches(poly, p, lay) for p in tied_pads)
        tied.append(t)
    out = {}
    for k, role in roles.items():
        if k not in pads:
            continue
        if k in wired:                      # its own via or track: a role pad that got its copper, or a wired pour pad
            if role == "pour":
                out[k] = "reached"
            continue
        p = pads[k]
        lay = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
        hit = [i for i, (pl, poly) in enumerate(pcs) if pl == lay and touches(poly, p, lay)]
        out[k] = "no piece" if not hit else ("reached" if any(tied[i] for i in hit) else "untied")
    return out, [(lay, poly, t) for (lay, poly), t in zip(pcs, tied)]


def draw(b, roles, added, pcs, png, still=()):
    from PIL import Image, ImageDraw
    from draw_map import font
    S, M = 12.0, 30
    W, H = PS.W, PS.H
    img = Image.new("RGB", (int(2 * W * S + 3 * M), int(H * S + 2 * M + 150)), "white")
    d = ImageDraw.Draw(img)

    def xy(kx, ky, side):
        bx, by = PS.Bf(kx, ky)
        x0 = M if side == 0 else 2 * M + W * S
        return x0 + (bx if side == 0 else W - bx) * S, M + (H - by) * S      # bottom side seen from below

    for side, lay, name in ((0, pcbnew.F_Cu, "L1 (top)"), (1, pcbnew.B_Cu, "L6 / bottom, seen from below")):
        x0 = M if side == 0 else 2 * M + W * S
        d.rectangle([x0, M, x0 + W * S, M + H * S], outline=(0, 0, 0))
        d.text((x0, 8), name, fill=(0, 0, 0), font=font(14))
        for pl, poly, t in pcs:
            if pl != lay:
                continue
            for k in range(poly.OutlineCount()):
                ol = poly.Outline(k)
                pts = [xy(TO(ol.CPoint(i).x), TO(ol.CPoint(i).y), side) for i in range(ol.PointCount())]
                if len(pts) > 2:
                    d.polygon(pts, fill=(225, 235, 225) if t else (250, 215, 215))
        for fp in b.GetFootprints():
            for p in fp.Pads():
                if not p.IsOnLayer(lay):
                    continue
                bb = p.GetBoundingBox()
                (ax, ay), (cx, cy) = xy(TO(bb.GetLeft()), TO(bb.GetTop()), side), xy(TO(bb.GetRight()), TO(bb.GetBottom()), side)
                box = [min(ax, cx), min(ay, cy), max(ax, cx), max(ay, cy)]
                if NN.bare(p.GetNetname()) != NET:
                    d.rectangle(box, outline=(200, 200, 200))
                    continue
                k = GR.key_of(p)
                r = "added" if k in added else roles.get(k, "in_pad" if PP.vippo_pad(p) else "pour")
                d.rectangle(box, fill=COLOURS[r])
                if k in still:                                       # still unreached: ringed in red
                    d.rectangle([box[0] - 4, box[1] - 4, box[2] + 4, box[3] + 4], outline=COLOURS["added"], width=3)
        for v in b.GetTracks():
            if v.GetClass() == "PCB_VIA" and NN.bare(v.GetNetname()) == NET:
                x, y = xy(TO(v.GetPosition().x), TO(v.GetPosition().y), side)
                rr = TO(v.GetWidth(pcbnew.F_Cu)) / 2 * S
                d.ellipse([x - rr, y - rr, x + rr, y + rr], outline=(0, 0, 0), width=1)
    y = M + H * S + 14
    c = collections.Counter("added" if k in added else r for k, r in roles.items())
    for i, r in enumerate(("in_pad", "ep_stub", "power", "rf", "decap", "pour", "added")):
        x = M + (i % 4) * 260
        yy = y + (i // 4) * 24
        d.rectangle([x, yy, x + 14, yy + 14], fill=COLOURS[r])
        d.text((x + 20, yy), f"{LABELS[r]}: {c.get(r, 0)}", fill=(0, 0, 0), font=font(13))
    if still:
        d.text((M + 3 * 260, y + 24), f"red ring: still unreached ({len(still)})", fill=COLOURS["added"], font=font(13))
    d.text((M, y + 56), "Green fill: predicted GND pour, tied to ground (a via, a through-hole pad or a pad with a via). "
           "Red fill: a piece with no tie. Circles: GND vias.", fill=(0, 0, 0), font=font(12))
    d.text((M, y + 76), "Predicted with every IC signal pin's escape strip kept clear; the pour is filled for real after "
           "routing and stitching.", fill=(0, 0, 0), font=font(12))
    img.save(png)


def rail_islands(b):
    """[(net, outline)] of other nets' zones on the inner layers, the L5 background excepted (gnd_pour.islands, by net)."""
    out = []
    for z in b.Zones():
        if z.GetIsRuleArea() or NN.bare(z.GetNetname()) in (NET, getattr(PS, "BACKGROUND", None)):
            continue
        if any(lay not in OUTER for lay in z.GetLayerSet().CuStack()):
            out.append((NN.bare(z.GetNetname()), pcbnew.SHAPE_POLY_SET(z.Outline())))
    return out


def tie_pieces(b, pcs, keys, keep):
    """One GND via inside the predicted (escape-reserved) pour piece of each still-unreached pad in `keys`, nearest the
    piece's unreached pads first: the disc inside the piece by TIE_EDGE, checked exactly (power_patch.exact_violations:
    clearances, holes, no via in a pad, keep-outs). Spots clear of other nets' inner-layer islands come first (a via
    cuts a hole in a rail's island; gnd_pour's stitching never crosses one); a piece that lies wholly over an island (cs_cam:
    SG2002 caps over the 1V8_SG, VSYS and VPTZ islands) takes its one via through it, named in the report, and the power
    gate that follows measures the hole. Returns ([what was tied], {pad keys now on a tied piece})."""
    import gnd_pour as GP
    isl = rail_islands(b)
    pads = {GR.key_of(p): p for fp in b.GetFootprints() for p in fp.Pads() if NN.bare(p.GetNetname()) == NET}
    net = NN.find(b, NET)
    made, done = [], set()
    for (lay, poly, tied), (vd, vdrill) in ((pc, sz) for pc in pcs for sz in TIE_VIAS):
        r = vd / 2
        if tied:
            continue
        mine = [k for k in keys if k in pads and k not in done and pads[k].IsOnLayer(lay) and touches(poly, pads[k], lay)]
        if not mine:
            continue
        cx = sum(TO(pads[k].GetPosition().x) for k in mine) / len(mine)
        cy = sum(TO(pads[k].GetPosition().y) for k in mine) / len(mine)
        bb = poly.BBox()
        x0, y0, x1, y1 = TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())
        cands = []
        x = x0
        while x <= x1:
            y = y0
            while y <= y1:
                ring = [(x, y)] + [(x + (r + TIE_EDGE) * math.cos(a * math.pi / 4),
                                    y + (r + TIE_EDGE) * math.sin(a * math.pi / 4)) for a in range(8)]
                if all(poly.Contains(pcbnew.VECTOR2I(MM(px), MM(py))) for px, py in ring):
                    over = sorted({n for n, ol in isl if ol.Collide(pcbnew.VECTOR2I(MM(x), MM(y)), MM(r + GP.CLR))})
                    cands.append((bool(over), math.hypot(x - cx, y - cy), x, y, over))
                y += TIE_STEP
            x += TIE_STEP
        cands.sort()
        for _o, _d, x, y, over in cands[:TIE_TRIES]:
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
            v.SetWidth(MM(vd)); v.SetDrill(MM(vdrill)); v.SetNet(net)
            v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            b.Add(v)
            if PP.exact_violations(b, [v], NET, keep=keep):
                b.Delete(v)
                continue
            v.SetLocked(True)
            done |= set(mine)
            bx, by = PS.Bf(x, y)
            made.append(f"{', '.join(f'{k[0]}.{k[1]}' for k in mine)}: {vd} / {vdrill} mm via at ({bx:.2f}, {by:.2f})"
                        + (f" through the {'/'.join(over)} island" if over else ""))
            break
        if set(mine) <= done or (vd, vdrill) != TIE_VIAS[-1] or not BC.get("GND_REACH_PAD_VIAS"):
            continue
        # the piece is no bigger than its pads (cs_cam: 0402 caps walled in by a rail's lead): board.py
        # GND_REACH_PAD_VIAS lets one filled, capped via sit in one of its pads, each named for the owner at gate B
        for k in sorted(mine, key=lambda k: -TO(pads[k].GetSize(lay).x) * TO(pads[k].GetSize(lay).y)):
            p = pads[k]
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(p.GetPosition())
            v.SetWidth(MM(PAD_VIA[0])); v.SetDrill(MM(PAD_VIA[1])); v.SetNet(net)
            v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            b.Add(v)
            bad = [m for m in PP.exact_violations(b, [v], NET, keep=keep) if not m.endswith(f" of pad {k[0]}.{k[1]}")]
            if bad:
                b.Delete(v)
                continue
            v.SetLocked(True)
            done |= set(mine)
            sx, sy = TO(p.GetSize(lay).x), TO(p.GetSize(lay).y)
            made.append(f"{', '.join(f'{q[0]}.{q[1]}' for q in mine)}: via IN PAD {k[0]}.{k[1]} ({sx:.2f} x {sy:.2f} mm, "
                        f"{PAD_VIA[0]} / {PAD_VIA[1]} mm, filled and capped)")
            break
    return made, done


def report(path, out_dir, roles, added, verify, ties=()):
    """Analyse the board as it stands, draw the map, write gnd_reach.json; exit code 0 when every pad is reached."""
    res, pcs = analyse(path, roles)
    still_k = [k for k, r in res.items() if r != "reached"]
    still = {f"{k[0]}.{k[1]}": res[k] for k in still_k}
    b = load_board(path)
    draw(b, roles, set(added), pcs, os.path.join(out_dir, "ground_map.png"), set(still_k))
    c = collections.Counter(roles.values())
    gv = sum(1 for v in b.GetTracks() if v.GetClass() == "PCB_VIA" and NN.bare(v.GetNetname()) == NET)
    gt = sum(1 for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and NN.bare(t.GetNetname()) == NET)
    import canon
    rec = dict(board=BC.NAME, approval_sha256=canon.approval_hash(path), verified=verify, roles=dict(c),
               pour_pads=sum(1 for r in roles.values() if r == "pour"),
               bare_role_pads=sorted(f"{k[0]}.{k[1]} ({roles[k]})" for k in res if roles.get(k) != "pour"),
               vias_added=sorted(f"{k[0]}.{k[1]} ({why})" for k, why in added.items()),
               added_keys=sorted([k[0], k[1], k[2], k[3]] for k in added), piece_ties=list(ties),
               still_unreached=still, gnd_vias=gv, gnd_tracks=gt, ok=not still)
    json.dump(rec, open(os.path.join(out_dir, "gnd_reach.json"), "w", encoding="utf-8"), indent=1)
    print(f"GND reach{' (verify)' if verify else ''}: {'PASS' if not still else 'FAIL'}; roles {dict(c)}; "
          f"{len(rec['bare_role_pads'])} role pad(s) with no copper of their own, joined by the pour; {len(added)} pad(s) "
          f"given a via ({', '.join(rec['vias_added'][:12])}); {len(still)} still unreached {list(still)[:12]}; "
          f"GND copper: {gv} vias, {gt} tracks; map {os.path.join(out_dir, 'ground_map.png')}")
    return 0 if not still else 1


def main():
    path = PS.DST
    out_dir = os.environ.get("GND_REACH_OUT") or os.path.join(BC.PRJ, "gateB")
    os.makedirs(out_dir, exist_ok=True)
    b = load_board(path)
    roles = GR.classify(b)
    if "--verify" in sys.argv[1:]:
        # the finished gate B board, unchanged: the pads the gate B step gave a via keep their colour on the map
        prev = os.path.join(out_dir, "gnd_reach.json")
        keys = json.load(open(prev, encoding="utf-8")).get("added_keys", []) if os.path.exists(prev) else []
        return report(path, out_dir, roles, {tuple(k): "gate B step" for k in keys}, True,
                      json.load(open(prev, encoding="utf-8")).get("piece_ties", []) if os.path.exists(prev) else [])
    # GND_REACH_AGAIN=1 (pcb.py, after the tidy and the spokes): the first run's vias stay in the record and the map
    prior, prior_ties = {}, []
    if os.environ.get("GND_REACH_AGAIN") == "1" and os.path.exists(os.path.join(out_dir, "gnd_reach.json")):
        pj = json.load(open(os.path.join(out_dir, "gnd_reach.json"), encoding="utf-8"))
        prior = {tuple(k): "gate B step" for k in pj.get("added_keys", [])}
        prior_ties = list(pj.get("piece_ties", []))
    res, _ = analyse(path, roles)
    need = [k for k, r in res.items() if r != "reached"]
    added, made = {}, []
    if need:
        keep = PP.keepouts(b)
        only = {f"{k[0]}.{k[1]}" for k in need}
        fanout2.SHARE = REACH_SHARE
        left = fanout2.fanout(b, keepouts=keep, regions={}, only=only, gnd_roles={k: "decap" for k in need},
                              inside=lambda kx, ky: PS.inside_board(*PS.Bf(kx, ky), 0.6))
        added = {k: f"{res[k]}, own via" for k in need if f"{k[0]}.{k[1]}({NET})" not in left}
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        save_board(path, b)
        res2, pcs = analyse(path, roles)
        need2 = [k for k, r in res2.items() if r != "reached"]
        if need2:
            b = load_board(path)
            made, done = tie_pieces(b, pcs, need2, PP.keepouts(b))
            for ln in made:
                print("  piece tie:", ln)
            added.update({k: f"{res2[k]}, via in its pour piece" for k in done})
            if made:
                pcbnew.ZONE_FILLER(b).Fill(b.Zones())
                save_board(path, b)
    return report(path, out_dir, roles, {**prior, **added}, False, prior_ties + list(made))


if __name__ == "__main__":
    sys.exit(main())
