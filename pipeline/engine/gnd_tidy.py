"""GND tidy, the pour-first finish step (process/GND_POUR_FIRST.md step 6; generalised from cs_core's gnd_tidy.py and
gnd_cleanup.py, which took its GND from 821 tracks to 1 and 528 vias to 281 on 2026-10-18). Run after hand finishing,
stitching and the final pour (pcb.py <board> tidy), on a board with no open connection:
  A. a GND via whose only track is a short neck to a GND SMD pad over 1 x 1 mm moves into the pad's centre (the owner's
     standing rule) when the exact check allows, and the neck goes;
  B. every outer-layer GND track goes; the refilled pour bridges almost all of them, and any whose removal leaves an
     item unconnected (or adds an error) is put back;
  C. every GND via goes but these: in a GND pad; a power-stage via (within POWER_R of a GND pad with role 'power',
     gnd_roles.py); RF ground (within RF_R of RF50 copper); the decoupling via of a cap's GND pad (the nearest within
     CAP_R); a stitching via (no track on it before the tidy); a via a kept track still ends on; the only via of its pour
     piece; again with put-backs.
Locked copper (the approved gate B copy's) is left alone unless TIDY_GATE_B=1 (then gate B is re-frozen afterwards:
finish checks that the approved gate B copper is kept). The power gate runs at the end: if it fails, the board is put
back as it was. Writes the record (counts, what went, what was put back).
    python gnd_tidy.py report <board>              counts and how each via is classed (nothing written)
    python gnd_tidy.py apply <board> <out json>    the tidy, in place"""
import collections
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                       # noqa: E402
import gnd_roles as GR                                        # noqa: E402
import netnames as NN                                         # noqa: E402
import power_patch as PP                                      # noqa: E402
import toolpaths                                              # noqa: E402

TO, MM = pcbnew.ToMM, pcbnew.FromMM
NET = "GND"
OUTER = (pcbnew.F_Cu, pcbnew.B_Cu)
POWER_R = 2.0        # mm: a GND via this near a power-stage GND pad is a power-stage via
RF_R = 1.0           # mm: a GND via this near RF50 copper is RF ground
CAP_R = 1.5          # mm: the decoupling via of a cap's GND pad is the nearest GND via within this
GATE_B = os.environ.get("TIDY_GATE_B") == "1"


def free(t):
    return GATE_B or not t.IsLocked()


def gnd_items(b):
    tr = [t for t in b.GetTracks() if NN.bare(t.GetNetname()) == NET]
    return [t for t in tr if t.GetClass() == "PCB_TRACK"], [t for t in tr if t.GetClass() == "PCB_VIA"]


def near(p, q, r):
    return (p - q).EuclideanNorm() <= MM(r)


def within_box(it, c, r):
    """c within r mm of the item's bounding box (BOX2I.Distance returns 0 through KiCad 10's python bindings)."""
    bb = it.GetBoundingBox()
    bb.Inflate(MM(r))
    return bb.Contains(c)


def attached(b, v):
    c = v.GetPosition()
    return [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetCode() == v.GetNetCode()
            and (near(t.GetStart(), c, 0.01) or near(t.GetEnd(), c, 0.01))]


def part_a(b):
    """Fan-out vias on a neck to a big GND pad move into the pad (cs_core gnd_tidy.py part A)."""
    keep = PP.keepouts(b)
    pads = [p for fp in b.GetFootprints() for p in fp.Pads()
            if NN.bare(p.GetNetname()) == NET and GR.smd(p) and GR.is_big(p) and not PP.vippo_pad(p)]
    vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and NN.bare(t.GetNetname()) == NET and free(t)]
    taken = {id(p) for p in pads for v in b.GetTracks() if v.GetClass() == "PCB_VIA" and p.HitTest(v.GetPosition())}
    moved = []
    for v in vias:
        ts = attached(b, v)
        if len(ts) != 1 or not free(ts[0]):
            continue
        t = ts[0]
        c0 = v.GetPosition()
        far = t.GetEnd() if near(t.GetStart(), c0, 0.01) else t.GetStart()
        p = next((q for q in pads if id(q) not in taken and q.IsOnLayer(t.GetLayer()) and q.HitTest(far)), None)
        if p is None:
            continue
        v.SetPosition(p.GetPosition())
        bad = [e for e in PP.exact_violations(b, [v], NET, keep=keep) if "via in or within" not in e]
        if bad:
            v.SetPosition(c0)
            continue
        b.Delete(t)
        taken.add(id(p))
        moved.append(f"{p.GetParentFootprint().GetReference()}.{p.GetNumber()}")
    return moved


def class_of(b, vias, kept_tracks, bare):
    """{via id: keep reason or ''} for every GND via; bare: ids of the vias with no track on them before the tidy."""
    roles = GR.classify(b)
    gpads = [p for fp in b.GetFootprints() for p in fp.Pads() if NN.bare(p.GetNetname()) == NET]
    ppads = [p for p in gpads if roles.get(GR.key_of(p)) == "power"]
    rf_nets = GR._class_nets("RF50")
    rf = [t for t in b.GetTracks() if NN.bare(t.GetNetname()) in rf_nets] + \
         [p for fp in b.GetFootprints() for p in fp.Pads() if NN.bare(p.GetNetname()) in rf_nets]
    caps = [p for p in gpads if roles.get(GR.key_of(p)) == "decap"]
    ends = [(t.GetStart(), t.GetEnd()) for t in kept_tracks]

    def size(p):
        s = p.GetSize(pcbnew.F_Cu)
        return TO(max(s.x, s.y)) / 2

    out = {}
    for v in vias:
        c = v.GetPosition()
        why = ""
        if not free(v):
            why = "locked (gate B)"
        elif any(p.HitTest(c) for p in gpads):
            why = "in a GND pad"
        elif any(near(c, p.GetPosition(), POWER_R + size(p)) for p in ppads):
            why = "power stage"
        elif any(within_box(it, c, RF_R) for it in rf):
            why = "RF ground"
        elif id(v) in bare:
            why = "stitching"
        elif any(near(c, a, 0.01) or near(c, e, 0.01) for a, e in ends):
            why = "a kept track ends on it"
        out[id(v)] = why
    for p in caps:
        cand = [v for v in vias if near(v.GetPosition(), p.GetPosition(), CAP_R)]
        if cand:
            v = min(cand, key=lambda v: (v.GetPosition() - p.GetPosition()).EuclideanNorm())
            if not out[id(v)]:
                out[id(v)] = f"decoupling ({p.GetParentFootprint().GetReference()})"
    return out


def drc(path):
    rep = os.path.join(tempfile.mkdtemp(prefix="gnd_tidy_"), "drc.json")
    subprocess.run([toolpaths.kicad_cli(), "pcb", "drc", "--refill-zones", "--save-board", "--all-track-errors",
                    "--format", "json", "--severity-all", "-o", rep, path], capture_output=True, text=True)
    j = json.load(open(rep, encoding="utf-8"))
    err = collections.Counter(v["type"] for v in j["violations"] if v["severity"] == "error")
    un = [[(i.get("description", ""), i["pos"]["x"], i["pos"]["y"]) for i in u["items"]] for u in j["unconnected_items"]]
    return err, un, j


def snap(t):
    if t.GetClass() == "PCB_VIA":
        return dict(kind="v", x=t.GetPosition().x, y=t.GetPosition().y, w=t.GetWidth(pcbnew.F_Cu),
                    drill=t.GetDrillValue(), net=t.GetNetname(), locked=t.IsLocked())
    return dict(kind="t", x0=t.GetStart().x, y0=t.GetStart().y, x1=t.GetEnd().x, y1=t.GetEnd().y, w=t.GetWidth(),
                layer=t.GetLayer(), net=t.GetNetname(), locked=t.IsLocked())


def clone(b, d):
    if d["kind"] == "v":
        n = pcbnew.PCB_VIA(b)
        n.SetPosition(pcbnew.VECTOR2I(d["x"], d["y"]))
        n.SetWidth(d["w"])
        n.SetDrill(d["drill"])
        n.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    else:
        n = pcbnew.PCB_TRACK(b)
        n.SetStart(pcbnew.VECTOR2I(d["x0"], d["y0"]))
        n.SetEnd(pcbnew.VECTOR2I(d["x1"], d["y1"]))
        n.SetWidth(d["w"])
        n.SetLayer(d["layer"])
    n.SetNet(b.FindNet(d["net"]))
    n.SetLocked(d["locked"])
    b.Add(n)


def touches(d, pts, r):
    ps = [(d["x"], d["y"])] if d["kind"] == "v" else [(d["x0"], d["y0"]), (d["x1"], d["y1"])]
    return any(abs(TO(x) - px) <= r and abs(TO(y) - py) <= r for x, y in ps for px, py in pts)


def put_back(path, removed, base_err, what):
    """Refill + DRC; while anything is unconnected (or a new error type appears), put back the removed items at the
    unconnected items, widening the radius each round. Returns (removed kept out, put back)."""
    back = []
    r = 0.3
    for rnd in range(8):
        err, un, j = drc(path)
        new = {k: n for k, n in err.items() if n > base_err.get(k, 0)}
        print(f"  {what} round {rnd}: {len(removed)} out, unconnected {len(un)}, new errors {new}", flush=True)
        if not un and not new:
            return removed, back
        pts = [(x, y) for u in un for _, x, y in u]
        pts += [(i["pos"]["x"], i["pos"]["y"]) for v in j["violations"] if v["severity"] == "error"
                and v["type"] in new for i in v["items"]]
        hit = [d for d in removed if touches(d, pts, r)]
        if not hit:
            r *= 2
            continue
        b = load_board(path)
        for d in hit:
            clone(b, d)
        save_board(path, b)
        removed = [d for d in removed if d not in hit]
        back += hit
    raise SystemExit(f"gnd_tidy {what}: still open after 8 rounds of put-backs")


def pieces(b):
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


def touches_piece(poly, c, width):
    r = width // 2 + MM(0.3)
    pts = [c] + [pcbnew.VECTOR2I(int(c.x + r * dx), int(c.y + r * dy))
                 for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (-0.7, 0.7), (0.7, -0.7), (-0.7, -0.7))]
    return any(poly.Contains(q) for q in pts)


def report(path):
    b = load_board(path)
    tracks, vias = gnd_items(b)
    bare = {id(v) for v in vias if not attached(b, v)}
    cls = class_of(b, vias, [t for t in tracks if t.GetLayer() not in OUTER or not free(t)], bare)
    c = collections.Counter((cls[id(v)] if not cls[id(v)].startswith("decoupling") else "decoupling") or "remove"
                            for v in vias)
    by = collections.Counter(b.GetLayerName(t.GetLayer())[:2] for t in tracks)
    print(f"GND tracks {len(tracks)} by layer {dict(by)}; GND vias {len(vias)}: {dict(c)}")
    return b


def power_gate_ok(path):
    import board_cfg as BC
    r = subprocess.run([sys.executable, "-u", os.path.join(os.path.dirname(os.path.abspath(__file__)), "run.py"),
                        "power_gate", path], capture_output=True, text=True,
                       env=dict(os.environ, POWER_GATE_OUT=tempfile.mkdtemp(prefix="gnd_tidy_pg_")), cwd=BC.PRJ)
    last = [ln for ln in (r.stdout + r.stderr).splitlines() if ln.startswith("POWER GATE")]
    return r.returncode == 0, (last[-1] if last else (r.stdout + r.stderr)[-300:])


def apply(path, out_json):
    t0 = time.time()
    orig = path + ".before_tidy"
    shutil.copyfile(path, orig)
    base_err, base_un, _ = drc(path)
    if base_un:
        raise SystemExit(f"gnd_tidy: the board has {len(base_un)} unconnected item(s): finish the routing first")
    b = load_board(path)
    tracks, vias = gnd_items(b)
    n_t0, n_v0 = len(tracks), len(vias)
    moved = part_a(b)
    tracks, vias = gnd_items(b)
    bare = {(v.GetPosition().x, v.GetPosition().y) for v in vias if not attached(b, v)}
    rem_t = []
    for t in tracks:
        if t.GetLayer() in OUTER and free(t):
            rem_t.append(snap(t))
            b.Delete(t)
    save_board(path, b)
    rem_t, back_t = put_back(path, rem_t, base_err, "tracks")
    b = load_board(path)
    tracks, vias = gnd_items(b)
    bare_ids = {id(v) for v in vias if (v.GetPosition().x, v.GetPosition().y) in bare}
    cls = class_of(b, vias, tracks, bare_ids)
    tht = [p for fp in b.GetFootprints() for p in fp.Pads() if NN.bare(p.GetNetname()) == NET
           and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    lone = 0
    for lay, poly in pieces(b):
        on = [v for v in vias if touches_piece(poly, v.GetPosition(), v.GetWidth(lay))]
        if not on or any(cls[id(v)] for v in on) or any(touches_piece(poly, p.GetPosition(), 0) for p in tht):
            continue
        c = poly.BBox().Centre()
        v = min(on, key=lambda v: (v.GetPosition() - c).EuclideanNorm())
        cls[id(v)] = "only via of its pour piece"
        lone += 1
    keep = collections.Counter(cls[id(v)] if not cls[id(v)].startswith("decoupling") else "decoupling"
                               for v in vias if cls[id(v)])
    rem_v = []
    for v in vias:
        if not cls[id(v)]:
            rem_v.append(snap(v))
            b.Delete(v)
    save_board(path, b)
    rem_v, back_v = put_back(path, rem_v, base_err, "vias")
    ok, pg = power_gate_ok(path)
    if not ok:
        shutil.copyfile(orig, path)
        raise SystemExit(f"gnd_tidy: the power gate fails after the tidy ({pg}); the board is put back as it was")
    os.remove(orig)
    b = load_board(path)
    tracks, vias = gnd_items(b)
    rec = dict(before=dict(tracks=n_t0, vias=n_v0), after=dict(tracks=len(tracks), vias=len(vias)),
               moved_into_pads=moved, tracks_removed=len(rem_t), tracks_put_back=len(back_t), vias_removed=len(rem_v),
               vias_put_back=len(back_v), vias_kept_by_rule=dict(keep), lone_piece_vias=lone, power_gate=pg,
               gate_b_copper_touched=GATE_B, removed=dict(tracks=rem_t, vias=rem_v), seconds=round(time.time() - t0))
    json.dump(rec, open(out_json, "w", encoding="utf-8"), indent=0)
    print(f"GND tidy: tracks {n_t0} -> {len(tracks)} ({len(rem_t)} removed, {len(back_t)} put back), vias {n_v0} -> "
          f"{len(vias)} ({len(moved)} moved into their pad, {len(rem_v)} removed, {len(back_v)} put back, {lone} kept as a "
          f"piece's only via); kept by rule {dict(keep)}; {pg}")


if __name__ == "__main__":
    if sys.argv[1] == "report":
        report(sys.argv[2])
    elif sys.argv[1] == "apply":
        apply(sys.argv[2], sys.argv[3])
