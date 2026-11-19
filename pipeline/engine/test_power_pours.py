"""Tests for power_pours.clean (cs_probe 2026-11-15: the step took every power item of a flagged pair off, locked
copper such as a via array's included, and printed a count), on a synthetic board and a synthetic DRC report (KiCad's
python; pcb.py test runs it):
  1. a flagged pair of a locked and an unlocked power item loses the unlocked one only, and the log names both;
  2. a flagged pair of two unlocked power items loses both, as before;
  3. a hole-to-hole pair of two unlocked vias loses the later one only, as before;
  4. a hole-to-hole pair whose later via is locked loses the unlocked one;
  5. a pair of two locked items loses neither, and the log says the error stays;
  6. a signal net's item, a warning and another kind of error take nothing off.
    python test_power_pours.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FAILS = []
pcbnew = PO = MM = None


def setup():
    global pcbnew, PO, MM
    sys.path.insert(0, HERE)
    import pcbnew as _pcbnew
    import power_pours as _PO
    pcbnew, PO = _pcbnew, _PO
    MM = pcbnew.FromMM
    PO.POWER = {"VOUT", "GND"}                 # clean() reads the module's own name


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def net(b, name):
    if b.FindNet(name) is None:
        b.Add(pcbnew.NETINFO_ITEM(b, name))
    return b.FindNet(name)


def via(b, x, y, netname, locked=False):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    v.SetWidth(MM(0.8))
    v.SetDrill(MM(0.4))
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetNet(net(b, netname))
    v.SetLocked(locked)
    b.Add(v)
    return v


def track(b, x0, y0, x1, y1, netname, locked=False):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0)))
    t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
    t.SetWidth(MM(0.2))
    t.SetLayer(pcbnew.F_Cu)
    t.SetNet(net(b, netname))
    t.SetLocked(locked)
    b.Add(t)
    return t


def item(t):
    kind = "Via" if t.GetClass() == "PCB_VIA" else "Track"
    return dict(uuid=t.m_Uuid.AsString(), description=f"{kind} [{t.GetNetname()}] on F.Cu")


def viol(kind, *ts, severity="error"):
    return dict(type=kind, severity=severity, items=[item(t) for t in ts])


def left(b):
    return {t.m_Uuid.AsString() for t in b.GetTracks()}


def test_clean():
    b = pcbnew.NewBoard(os.path.join(os.environ.get("TMPDIR", "."), "pp.kicad_pcb"))
    arr = via(b, 1, 1, "VOUT", locked=True)             # 1: an array via and a fan-out via beside it
    fan = via(b, 1.7, 1, "GND")
    p1, p2 = track(b, 5, 1, 6, 1, "VOUT"), via(b, 5.5, 1.3, "GND")       # 2: two of the grid routers' own
    h1, h2 = via(b, 10, 1, "GND"), via(b, 10.6, 1, "VOUT")               # 3: two drills too close
    h3, h4 = via(b, 15, 1, "GND"), via(b, 15.6, 1, "VOUT", locked=True)  # 4: the later one is locked
    k1, k2 = via(b, 20, 1, "VOUT", locked=True), track(b, 20.5, 0, 20.5, 2, "GND", locked=True)    # 5: both locked
    s1, w1, o1 = track(b, 25, 1, 26, 1, "SIG"), via(b, 30, 1, "GND"), via(b, 35, 1, "GND")        # 6: nothing to do
    j = dict(violations=[viol("clearance", arr, fan), viol("clearance", p1, p2), viol("hole_to_hole", h1, h2),
                         viol("hole_to_hole", h3, h4), viol("shorting_items", k1, k2), viol("clearance", s1),
                         viol("clearance", w1, severity="warning"), viol("track_dangling", o1)])
    ids = {n: t.m_Uuid.AsString() for n, t in dict(arr=arr, fan=fan, p1=p1, p2=p2, h1=h1, h2=h2, h3=h3, h4=h4, k1=k1,
                                                   k2=k2, s1=s1, w1=w1, o1=o1).items()}
    gone, kept = PO.clean(b, j)
    on = left(b)
    check(ids["arr"] in on and ids["fan"] not in on, "a locked array via stays; the unlocked via flagged with it goes")
    check(any("via VOUT at (1.000, 1.000)" in ln and "the via GND at (1.700, 1.000) went" in ln for ln in kept),
          f"the log names the locked via and what went ({[ln for ln in kept if '1.000, 1.000' in ln]})")
    check(ids["p1"] not in on and ids["p2"] not in on, "two unlocked power items flagged together both go")
    check(ids["h1"] in on and ids["h2"] not in on, "a hole-to-hole pair loses its later via only")
    check(ids["h4"] in on and ids["h3"] not in on, "a hole-to-hole pair whose later via is locked loses the unlocked one")
    check(ids["k1"] in on and ids["k2"] in on, "two locked items flagged together both stay")
    check(sum("the error stays" in ln for ln in kept) == 2, f"the log says their error stays ({len(kept)} kept lines)")
    check(all(ids[n] in on for n in ("s1", "w1", "o1")), "a signal item, a warning and another kind of error take nothing off")
    check(len(gone) == 5 and any("via GND at (1.700, 1.000) (clearance)" in ln for ln in gone),
          f"five items went, each named ({len(gone)})")


if __name__ == "__main__":
    setup()
    test_clean()
    print(f"{'PASS' if not FAILS else f'{len(FAILS)} FAILED'}: test_power_pours")
    sys.exit(1 if FAILS else 0)
