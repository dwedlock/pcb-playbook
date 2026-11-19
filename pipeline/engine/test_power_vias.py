"""Tests for power_vias.py's relief vias (cs_probe route 8, 2026-11-14: the routing cut the pour round R74 and C74.2's
0.2 mm via carried 1.56 A of its 1.00 A), on a synthetic 4-layer board (KiCad's python with numpy, the board's
environment from pcb.py test):
  1. relief_count: ceil(I / (FILL x limit)) - 1, at least one (1.56 of 1.00 A: 2; 1.12: 1; 0.5: 1);
  2. the sink pad SNK sits in a square of FIX track on F.Cu with one 0.45 / 0.2 mm GND via beside it, so the path's
     2 A climbs from the plane through that via alone: the power gate's solver puts it over its 1.00 A;
  3. spots() keeps every spot inside the FIX square (the hot via's piece on F.Cu), clear of the hot via's drill by the
     hole-to-hole rule, and none astride the SNK pad's edge;
  4. place() lays relief_count(...) vias there, each clean by power_patch.exact_violations, and after its kicad-cli
     refill the same solve puts every via of the path under its limit;
  5. a hot via whose piece has no room (a square too small for another via clear of SNK, its corners included) gets
     none: a via outside the piece, in the uncut B.Cu pour only, would relieve nothing.
    python test_power_vias.py        (KiCad's python with numpy; pcb.py test runs it)"""
import json
import math
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FAILS = []
pcbnew = PV = PG = PP = MM = TO = toolpaths = None


def setup():
    global pcbnew, PV, PG, PP, MM, TO, toolpaths
    sys.path.insert(0, HERE)
    import pcbnew as _pcbnew
    import power_vias as _PV
    import power_gate as _PG
    import power_patch as _PP
    import toolpaths as _tp
    pcbnew, PV, PG, PP, toolpaths = _pcbnew, _PV, _PG, _PP, _tp
    MM, TO = pcbnew.FromMM, pcbnew.ToMM


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def net(b, name):
    if b.FindNet(name) is None:
        b.Add(pcbnew.NETINFO_ITEM(b, name))
    return b.FindNet(name)


def pad(b, ref, x, y, netname, size):
    fp = pcbnew.FOOTPRINT(b)
    fp.SetReference(ref)
    fp.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    p = pcbnew.PAD(fp)
    p.SetNumber("1")
    p.SetShape(pcbnew.PAD_SHAPE_RECT)
    p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
    p.SetLayerSet(p.SMDMask())
    p.SetSize(pcbnew.VECTOR2I(MM(size), MM(size)))
    p.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    p.SetNet(net(b, netname))
    fp.Add(p)
    b.Add(fp)
    return p


def track(b, x0, y0, x1, y1, netname, layer, w=0.15):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0)))
    t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
    t.SetWidth(MM(w))
    t.SetLayer(layer)
    t.SetNet(net(b, netname))
    b.Add(t)
    return t


def via(b, x, y, netname, d=0.45, drill=0.2):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    v.SetWidth(MM(d))
    v.SetDrill(MM(drill))
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetNet(net(b, netname))
    b.Add(v)
    return v


def zone(b, layer, netname="GND"):
    z = pcbnew.ZONE(b)
    z.SetLayer(layer)
    z.SetNet(net(b, netname))
    z.SetLocalClearance(MM(0.2))
    z.SetMinThickness(MM(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    o = z.Outline()
    o.NewOutline()
    for x, y in ((0, 0), (22, 0), (22, 12), (0, 12)):
        o.Append(MM(x), MM(y))
    b.Add(z)
    return z


def board(tmp, half, off=0.85):
    """GND pours on F.Cu, In1 and B.Cu over 22 x 12 mm. The source pad SRC (2 x 2 mm at (17, 6)) reaches the plane by
    four 0.6 / 0.3 mm vias; the sink pad SNK (0.8 mm at (5, 6)) sits in a closed square of FIX track on F.Cu (half-size
    `half` mm) with one 0.45 / 0.2 mm GND via `off` mm north of it. Returns the board's path."""
    path = os.path.join(tmp, "pv.kicad_pcb")
    b = pcbnew.NewBoard(path)
    b.SetCopperLayerCount(4)
    pad(b, "SRC", 17, 6, "GND", 2.0)
    for dx, dy in ((-1.6, -0.6), (-1.6, 0.6), (1.6, -0.6), (1.6, 0.6)):
        via(b, 17 + dx, 6 + dy, "GND", 0.6, 0.3)
    pad(b, "SNK", 5, 6, "GND", 0.8)
    via(b, 5, 6 - off, "GND")
    c = [(5 - half, 6 - half), (5 + half, 6 - half), (5 + half, 6 + half), (5 - half, 6 + half)]
    for (x0, y0), (x1, y1) in zip(c, c[1:] + c[:1]):
        track(b, x0, y0, x1, y1, "FIX", pcbnew.F_Cu)
    for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.B_Cu):
        zone(b, layer)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(path, b)
    return path


PATH = dict(name="GND: SRC -> SNK (test)", net="GND", src=[("SRC", "1")], sinks=[("sink", [("SNK", "1")], 2.0)],
            limit_mv=50.0, cite="test", extra=[], h=0.1)
STACK = {"layers": ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"], "t": [0.035, 0.0175, 0.0175, 0.035],
         "z": [0.0175, 0.2, 1.4, 1.5825]}


def solve(path):
    """The path solved on the board's GND copper as power_gate.main exports and solves it."""
    js = path + ".geom.json"
    r = subprocess.run([toolpaths.kicad_py(), os.path.join(HERE, "power_geom.py"), path, js, "GND"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"power_geom failed: {r.stderr[-600:]}")
    G = json.load(open(js))
    stack = dict(STACK, layers=G["layers"])
    return PG.solve(G["GND"], stack, PATH)


def hot_of(res):
    return [v for v in res.get("vias") or [] if v["amps"] > v["limit"]]


def test_count():
    check(PV.relief_count(1.556, 1.0) == 2 and PV.relief_count(1.115, 1.0) == 1 and PV.relief_count(0.5, 1.0) == 1,
          f"1: relief_count 1.56 -> {PV.relief_count(1.556, 1.0)}, 1.12 -> {PV.relief_count(1.115, 1.0)}, "
          f"0.5 -> {PV.relief_count(0.5, 1.0)}")


def test_relief(tmp):
    path = board(tmp, 2.0)
    res = solve(path)
    hot = hot_of(res)
    check(not res.get("error") and len(hot) == 1 and abs(hot[0]["x_kicad"] - 5) < 1e-3 and hot[0]["amps"] > 1.5,
          f"2: the one GND via beside SNK carries the path's 2 A alone ("
          f"{res.get('error') or [(v['x_kicad'], v['y_kicad'], v['amps']) for v in hot]})")
    if len(hot) != 1:
        return
    v = hot[0]
    rq = dict(net="GND", x_kicad=v["x_kicad"], y_kicad=v["y_kicad"], x=v["x"], y=v["y"], amps=v["amps"],
              limit=v["limit"], drill=v["drill"], k=PV.relief_count(v["amps"], v["limit"]))
    b = pcbnew.LoadBoard(path)
    import gnd_pour as GP
    cands = PV.spots(b, rq, GP.islands(b, "GND"))
    inside = all(abs(x - 5) < 2.0 and abs(y - 6) < 2.0 for _s, x, y, _d, _dr in cands)
    h2h = PP.hole_gap()
    clear = all(math.hypot(x - v["x_kicad"], y - v["y_kicad"]) >= dr / 2 + v["drill"] / 2 + h2h - 1e-6
                for _s, x, y, _d, dr in cands)
    def astride(x, y, d):                   # SNK is a 0.8 mm square at (5, 6): wholly in it, or clear by the margin
        r, ax, ay = d / 2, abs(x - 5), abs(y - 6)
        if ax + r <= 0.4 + 1e-6 and ay + r <= 0.4 + 1e-6:
            return False
        return math.hypot(max(ax - 0.4, 0), max(ay - 0.4, 0)) < r + PP.VIA_PAD_MARGIN - 1e-6
    astride = [(x, y) for _s, x, y, d, _dr in cands if astride(x, y, d)]
    check(cands and inside and clear and not astride,
          f"3: {len(cands)} spot(s), all inside the FIX square ({inside}), clear of the hot via's drill ({clear}), "
          f"none astride SNK's edge ({len(astride)})")
    added = PV.place(path, [rq])
    b2 = pcbnew.LoadBoard(path)
    new = [t for t in b2.GetTracks() if t.GetClass() == "PCB_VIA"
           and any(abs(TO(t.GetPosition().x) - a["at"][0]) < 1e-3 and abs(TO(t.GetPosition().y) - a["at"][1]) < 1e-3
                   for a in added)]
    dirty = [a for a, t in zip(added, new) if PP.exact_violations(b2, [t], "GND")]
    check(len(added) == rq["k"] and len(new) == len(added) and not dirty,
          f"4: {len(added)} relief via(s) laid of {rq['k']}, clean by the exact check ({len(dirty)} not)")
    res2 = solve(path)
    hot2 = hot_of(res2)
    worst = max((w["amps"] / w["limit"] for w in res2.get("vias") or []), default=0)
    check(not res2.get("error") and not hot2,
          f"4: after the refill every via of the path is under its limit (worst {worst:.2f} of its limit)")


def test_no_room(tmp):
    path = board(tmp, 1.05, 0.7)
    res = solve(path)
    hot = hot_of(res)
    if len(hot) != 1:
        check(False, f"5: the small square's via is hot ({res.get('error') or len(hot)})")
        return
    v = hot[0]
    rq = dict(net="GND", x_kicad=v["x_kicad"], y_kicad=v["y_kicad"], x=v["x"], y=v["y"], amps=v["amps"],
              limit=v["limit"], drill=v["drill"], k=2)
    added = PV.place(path, [rq])
    check(not added, f"5: no room in a 1.05 mm square (its corners too tight for a via clear of SNK): "
                     f"{len(added)} relief via(s)")


if __name__ == "__main__":
    setup()
    test_count()
    test_relief(tempfile.mkdtemp(prefix="power_vias_test_"))
    test_no_room(tempfile.mkdtemp(prefix="power_vias_test_"))
    print(f"{'PASS' if not FAILS else f'{len(FAILS)} FAILED'}: test_power_vias")
    sys.exit(1 if FAILS else 0)
