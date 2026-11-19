"""Tests for the router visual check (routability.py) on a synthetic two-layer board (KiCad's python, no board folder):
  1. a pad walled in on its own layer by another net's copper, with no room for a via inside the wall, is reported
     boxed in (no via site, nothing of its own net in reach) and its net BLOCKED, with the gap to the rest of the net;
  2. an open pad of another net is not: it has a via site next to it and its net joins;
  3. a pad walled in on the top layer with room for a via inside the wall escapes by that via and joins its far pad
     on the bottom layer (the layers are joined at via sites);
  4. a pad whose only way out is a lane 0.06 mm wider than its track needs has a "tight" escape (it is lost with
     0.05 mm more clearance) and a plain one with that check off;
  5. the same verdicts from the shared full-board maps the long nets use (private windows off);
  6. the report and the board map are written and the exit verdict is FAIL.
    python test_routability.py        (KiCad's python; pcb.py test runs it)
The test builds its board in memory and runs on the tool's default settings (CFG reset to DEFAULTS, so a board's
ROUTABILITY never changes it) without the board's route keep-outs. Importing it does nothing: test_netnames imports
every script in one process, and an import that changed PCB_PROJECT would point its later board test at an empty
folder."""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if __name__ == "__main__" and not os.environ.get("PCB_PROJECT"):
    # run on its own, not through run.py or pcb.py test: a scratch board folder, so the board settings the tool's
    # helpers read at import (board_cfg) exist; never on an import
    _prj = tempfile.mkdtemp(prefix="routability_test_")
    with open(os.path.join(_prj, "board.py"), "w") as f:
        f.write('NAME = "routability_test"\n')
    os.environ["PCB_PROJECT"] = _prj
import pcbnew                                   # noqa: E402
import routability as RT                        # noqa: E402

MM = pcbnew.FromMM
FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def net(b, name):
    if b.FindNet(name) is None:
        b.Add(pcbnew.NETINFO_ITEM(b, name))
    return b.FindNet(name)


def part(b, ref, pads):
    """A footprint `ref` of 0.3 x 0.3 mm top pads: [(number, x, y, net)]."""
    fp = pcbnew.FOOTPRINT(b)
    fp.SetReference(ref)
    x0, y0 = pads[0][1], pads[0][2]
    fp.SetPosition(pcbnew.VECTOR2I(MM(x0), MM(y0)))
    b.Add(fp)
    for num, x, y, n in pads:
        p = pcbnew.PAD(fp)
        p.SetNumber(num)
        p.SetShape(pcbnew.PAD_SHAPE_RECT)
        p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
        p.SetLayerSet(p.SMDMask())
        p.SetSize(pcbnew.VECTOR2I(MM(0.3), MM(0.3)))
        p.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        p.SetNet(net(b, n))
        fp.Add(p)
    return fp


def ring(b, cx, cy, s, w, n, layer=pcbnew.F_Cu):
    """A square loop of track (net n) round (cx, cy), centre line s from it."""
    pts = [(cx - s, cy - s), (cx + s, cy - s), (cx + s, cy + s), (cx - s, cy + s)]
    tracks(b, list(zip(pts, pts[1:] + pts[:1])), w, n, layer)


def lane(b, cx, cy, gap, length, w, n):
    """A dead-end lane of track (net n) round a pad at (cx, cy): walls gap apart (copper to copper) running +x for
    `length`, closed 0.55 mm behind the pad."""
    yo = gap / 2 + w / 2
    x0, x1 = cx - 0.55, cx + length
    tracks(b, [((x0, cy - yo), (x1, cy - yo)), ((x0, cy + yo), (x1, cy + yo)), ((x0, cy - yo), (x0, cy + yo))], w, n)


def tracks(b, segs, w, n, layer=pcbnew.F_Cu):
    for a, c in segs:
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
        t.SetEnd(pcbnew.VECTOR2I(MM(c[0]), MM(c[1])))
        t.SetWidth(MM(w))
        t.SetLayer(layer)
        t.SetNet(net(b, n))
        b.Add(t)


def edge(b, x0, y0, x1, y1):
    for a, c in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        s = pcbnew.PCB_SHAPE(b)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
        s.SetEnd(pcbnew.VECTOR2I(MM(c[0]), MM(c[1])))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(MM(0.1))
        b.Add(s)


def board(work):
    """30 x 20 mm, two layers. WALLED (U1.1) sits in a tight ring of net W1: the ring's inner edge is 0.45 mm from the
    pad centre, so no 0.4 mm via fits beside the pad. OPEN (U1.2) is in open board. VIAOUT (U1.3) sits in a wide ring
    of net W2 (inner edge 1.1 mm out): a via fits inside it. Each net's other pad (U2) is 20 mm away, in the open.
    In memory only (`work` names its file; nothing is saved)."""
    b = pcbnew.NewBoard(os.path.join(work, "t.kicad_pcb"))
    b.SetCopperLayerCount(2)
    edge(b, 0, 0, 30, 20)
    part(b, "U1", [("1", 5, 5, "WALLED"), ("2", 5, 10, "OPEN"), ("3", 5, 15, "VIAOUT"), ("4", 12, 15, "TIGHT")])
    part(b, "U2", [("1", 25, 5, "WALLED"), ("2", 25, 10, "OPEN"), ("3", 25, 15, "VIAOUT"), ("4", 20, 18, "TIGHT")])
    ring(b, 5, 5, 0.55, 0.2, "W1")
    ring(b, 5, 15, 1.2, 0.2, "W2")
    # TIGHT's lane: a 0.15 mm track with 0.15 + 0.01 mm each side needs 0.47 mm; the walls leave 0.53 mm
    lane(b, 12, 15, 0.53, 1.5, 0.2, "W3")
    return b


def rules():
    return RT.SimpleRules([pcbnew.F_Cu, pcbnew.B_Cu], w=0.15, c=0.15, via=(0.4, 0.2), edge=0.3, h2h=0.5)


def verdicts(rep, tag):
    pins = rep["pins"]
    bl = {x["net"]: x for x in rep["blocked"]}
    boxed = {x["pad"] for x in rep["boxed"]}
    check("WALLED" in bl, f"{tag}: the walled-in net is BLOCKED ({sorted(bl)})")
    check(pins.get("U1.1") == "boxed" and "U1.1" in boxed,
          f"{tag}: the walled-in pad is boxed in ({pins.get('U1.1')}, boxed {sorted(boxed)})")
    gap = bl.get("WALLED", {}).get("gaps", [[None, None]])[0]
    check(gap[1] is not None and abs(gap[1][0] - 5) < 0.6 and abs(gap[1][1] - 15) < 0.6,
          f"{tag}: the gap ends at the walled pad, board frame (5, 15) ({gap})")
    check("OPEN" not in bl and pins.get("U1.2") in ("escape", "ok"),
          f"{tag}: the open pad is not boxed in and its net joins ({pins.get('U1.2')})")
    check("VIAOUT" not in bl and pins.get("U1.3") == "escape",
          f"{tag}: the pad in the wide ring escapes by a via and joins on the bottom ({pins.get('U1.3')})")
    check(pins.get("U2.1") != "boxed" and pins.get("U2.1") != "blocked",
          f"{tag}: the walled net's open end is not the one reported ({pins.get('U2.1')})")
    check("TIGHT" not in bl and pins.get("U1.4") == "tight" and any(x["pad"] == "U1.4" for x in rep["tight"]),
          f"{tag}: the pad in the narrow lane joins, with a tight escape ({pins.get('U1.4')})")


def main():
    RT.CFG.clear()
    RT.CFG.update(RT.DEFAULTS)
    RT.CFG["route_keepouts"] = False             # the running board's placement.ROUTE_KEEPOUTS are not this board's
    work = tempfile.mkdtemp(prefix="routability_test_")
    out = tempfile.mkdtemp(prefix="routability_out_")
    rep = RT.analyse(board(work), out, rules=rules(), stage="B", log=lambda *_: None)
    verdicts(rep, "private windows")
    check(rep["verdict"] == "FAIL" and rep["counts"]["blocked"] == 1, f"verdict FAIL, 1 net blocked ({rep['counts']})")
    keep = RT.CFG["tight_mm"]
    RT.CFG["tight_mm"] = 0.0
    try:
        rep0 = RT.analyse(board(work), tempfile.mkdtemp(prefix="routability_out_"), rules=rules(), stage="B", images=False,
                          log=lambda *_: None)
    finally:
        RT.CFG["tight_mm"] = keep
    check(rep0["pins"].get("U1.4") == "escape", f"with the tight check off the lane pad is a plain escape "
                                                f"({rep0['pins'].get('U1.4')})")
    check(os.path.exists(os.path.join(out, "routability.png")), "the board map is written")
    j = json.load(open(os.path.join(out, "routability.json")))
    check(j["blocked"][0]["net"] == "WALLED", "the report names the blocked net")
    keep = RT.CFG["private_mm2"]
    RT.CFG["private_mm2"] = 0.0                       # every net through the shared maps and cluster windows
    try:
        rep2 = RT.analyse(board(work), tempfile.mkdtemp(prefix="routability_out_"), rules=rules(), stage="B",
                          images=False,
                          log=lambda *_: None)
    finally:
        RT.CFG["private_mm2"] = keep
    check(all(r["mode"] == "shared" for r in rep2["blocked"]), "the second run used the shared maps")
    verdicts(rep2, "shared maps")


if __name__ == "__main__":
    main()
    print(f"{'PASS' if not FAILS else f'{len(FAILS)} FAILED'}: test_routability")
    sys.exit(1 if FAILS else 0)
