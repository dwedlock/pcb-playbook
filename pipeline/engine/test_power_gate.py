"""Tests for power_gate.py's solver (list 10 items 4 and 25), on synthetic copper (no KiCad needed):
  1. a 0.2 mm track never reads low and at most 8 % high against rho*L/(w*t), at any grid offset and angle (the old
     binary raster read up to 20 % low);
  2. a terminal pad outside the copper component of the others FAILS the path (an open THT pin, a pad joined only
     outside the crop), and a sink with no copper to the source is OPEN;
  3. two sinks at once (superposition): the shared copper carries both currents, the source current equals their sum,
     and each sink's drop matches the series/parallel hand value;
  4. (list 11) a pour neck on a raster coarser than H0 does not read low (two grid offsets); a parallel loop outside
     the crop that overloads a via fails on the whole-net solve; a pad in two terminal groups is refused;
  5. (IPC check 5) a narrow track carrying 2 A reports its current and IPC-2221's rise, and fails above HEAT_FAIL_C;
     a wide one stays quiet;
  6. the paths solved side by side (solve_all, PG_WORKERS 2) give exactly the results of solving them in turn.
    python test_power_gate.py        (system python, numpy)"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import power_gate as PG                         # noqa: E402

STACK = {"layers": ["F.Cu", "B.Cu"], "t": [0.035, 0.035], "z": [0.0175, 1.5625]}
FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def square(cx, cy, s, ang=0.0):
    c, n = math.cos(ang), math.sin(ang)
    pts = [(-s / 2, -s / 2), (s / 2, -s / 2), (s / 2, s / 2), (-s / 2, s / 2)]
    return [{"outline": [(cx + x * c - y * n, cy + x * n + y * c) for x, y in pts], "holes": []}]


def pad(role, num, cx, cy, s, ang=0.0, layer="F.Cu"):
    return {"ref": role.upper(), "role": role, "num": num, "drill": 0.0, "layers": {layer: square(cx, cy, s, ang)}}


def track(x0, y0, x1, y1, w, layer="F.Cu"):
    return {"layer": layer, "x0": x0, "y0": y0, "x1": x1, "y1": y1, "w": w}


def path(src, sinks, limit=1000.0):
    return {"name": "t", "net": "N", "src": src, "sinks": sinks, "limit_mv": limit, "cite": "-", "extra": []}


def test_narrow_track():
    w, L, t = 0.2, 5.0, 0.035
    want = PG.RHO * (L - w) / (w * t) * 1000          # mOhm: the pads (w x w, equipotential) take w/2 at each end
    lo, hi = 1e9, -1e9
    for ang_deg in (0, 10, 22.5, 30, 45, 60, 90, 135, 200, 300):   # every direction (a reversed track once lost copper)
        for off in (0.0, 0.0137, 0.0071):
            a = math.radians(ang_deg)
            x0, y0 = 50.0 + off, 50.0 + 0.6 * off
            x1, y1 = x0 + L * math.cos(a), y0 + L * math.sin(a)
            d = {"zones": [], "vias": [], "tracks": [track(x0, y0, x1, y1, w)],
                 "pads": [pad("a", "1", x0, y0, w, a), pad("b", "1", x1, y1, w, a)]}
            r = PG.solve(d, STACK, path([("a", "1")], [("s", [("b", "1")], 1.0)]))
            err = (r["sinks"][0]["drop_mv"] - want) / want   # at 1 A, mV = mOhm
            lo, hi = min(lo, err), max(hi, err)
    check(lo >= -0.005 and hi <= 0.08, f"0.2 mm x 5 mm track at 10 angles x 3 grid offsets: {100 * lo:+.1f} .. {100 * hi:+.1f} % "
          f"of rho*L/(w*t) (never low, at most +8 %)")


def test_terminal_outside():
    # the source group has two pads; the second is not joined to anything (an open THT pin)
    d = {"zones": [], "vias": [], "tracks": [track(10, 10, 20, 10, 0.5)],
         "pads": [pad("a", "1", 10, 10, 1.0), pad("a", "2", 10, 14, 1.0), pad("b", "1", 20, 10, 1.0)]}
    r = PG.solve(d, STACK, path([("a", "1"), ("a", "2")], [("s", [("b", "1")], 1.0)]))
    ok, why = PG.evaluate(path([("a", "1"), ("a", "2")], [("s", [("b", "1")], 1.0)]), r)
    check(not ok and "A.2" in " ".join(why) and not r.get("open"), "a source pad outside the copper component fails the path "
          f"({'; '.join(why)[:90]})")
    # a sink with no copper to the source: OPEN
    d2 = {"zones": [], "vias": [], "tracks": [track(10, 10, 15, 10, 0.5)],
          "pads": [pad("a", "1", 10, 10, 1.0), pad("b", "1", 20, 10, 1.0)]}
    r2 = PG.solve(d2, STACK, path([("a", "1")], [("s", [("b", "1")], 1.0)]))
    check(bool(r2.get("open")), "a sink with no copper to the source is OPEN")
    # a pad joined only outside the crop: the crop (terminals + 6 mm) cuts a loop that leaves the box
    far = 10 + 2 * PG.CROP + 5
    d3 = {"zones": [], "vias": [], "tracks": [track(10, 10, 20, 10, 0.5), track(10, 14, 10, far, 0.5),
                                                 track(10, far, 20, far, 0.5), track(20, far, 20, 10, 0.5)],
          "pads": [pad("a", "1", 10, 10, 1.0), pad("a", "2", 10, 14, 1.0), pad("b", "1", 20, 10, 1.0)]}
    r3 = PG.solve(d3, STACK, path([("a", "1"), ("a", "2")], [("s", [("b", "1")], 1.0)]))
    check(bool(r3.get("error")) and "A.2" in r3["error"], "a pad joined only outside the crop fails the path")
    p4 = path([("a", "1"), ("a", "2")], [("s", [("b", "1")], 1.0)])
    p4["extra"] = [(10.0 - 20.0, 20.0 + PG.PL_H - far)]   # board frame of the loop's far corner: the crop now holds it
    r4 = PG.solve(d3, STACK, p4)
    check(not r4.get("error"), "the same path passes once a crop point covers the loop")


def test_two_sinks():
    # source at x=0, a shared 1 mm track to x=10, then two 1 mm branches of 10 mm each to sinks b (1 A) and c (2 A)
    w, t = 1.0, 0.035
    d = {"zones": [], "vias": [], "tracks": [track(0, 0, 10, 0, w), track(10, 0, 20, 0, w), track(10, 0, 10, 10, w)],
         "pads": [pad("a", "1", 0, 0, w), pad("b", "1", 20, 0, w), pad("c", "1", 10, 10, w)]}
    r = PG.solve(d, STACK, path([("a", "1")], [("b", [("b", "1")], 1.0), ("c", [("c", "1")], 2.0)]))
    rs = PG.RHO / (w * t)                             # ohm per mm
    shared = (10 - w / 2) * rs * 3.0                  # V across the shared run at 3 A (to the branch point)
    vb = (shared + (10 - w / 2) * rs * 1.0) * 1000
    vc = (shared + (10 - w / 2) * rs * 2.0) * 1000
    gb, gc = r["sinks"][0]["drop_mv"], r["sinks"][1]["drop_mv"]
    check(abs(r["i_src"] - 3.0) < 3e-3 and r["kcl_rel"] < PG.KCL_TOL, f"source current {r['i_src']:.4f} A = 1 + 2 A "
          f"(KCL {r['kcl_rel']:.1e}, {r['cg_iterations']} CG iterations)")
    # the T junction's corner adds a little copper: allow 5 %
    check(abs(gb - vb) / vb < 0.05 and abs(gc - vc) / vc < 0.05,
          f"two-sink drops {gb:.2f} / {gc:.2f} mV vs hand {vb:.2f} / {vc:.2f} mV")


def test_via_current():
    # F.Cu track -> 4 vias -> B.Cu track: each via carries a quarter of 4 A (symmetric), at most 1.5 A per 0.3 mm
    vias = [{"x": 10 + dx, "y": 10 + dy, "drill": 0.3, "dia": 0.6, "top": "F.Cu", "bot": "B.Cu", "flashed": ["F.Cu", "B.Cu"]}
            for dx, dy in ((-0.5, -0.5), (0.5, -0.5), (-0.5, 0.5), (0.5, 0.5))]
    d = {"zones": [], "vias": vias,
         "tracks": [track(0, 10, 10, 10, 2.0), track(10, 10, 20, 10, 2.0, "B.Cu")],
         "pads": [pad("a", "1", 0, 10, 2.0), pad("b", "1", 20, 10, 2.0, layer="B.Cu")]}
    r = PG.solve(d, STACK, path([("a", "1")], [("s", [("b", "1")], 4.0)]))
    tot = sum(v["amps"] for v in r["vias"])
    check(abs(tot - 4.0) < 0.05 and len(r["vias"]) == 4, f"4 vias carry the 4 A between them ({tot:.3f} A, worst "
          f"{r['vias'][0]['amps']:.2f} A)")


def rect(x0, y0, x1, y1):
    return {"outline": [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "holes": []}


def test_pour_neck():
    # list 11 item 19: two 6 x 4 mm pour pieces joined by a 0.3 x 1.0 mm neck, solved at the 0.05 mm raster and again
    # with a 0.2 mm floor (the GND paths' raster, coarser than H0: two grid offsets, the worse kept). The coarse result
    # must not read low by more than a few %.
    neck = {"outline": [(0, 0), (6, 0), (6, 1.85), (7, 1.85), (7, 0), (13, 0), (13, 4), (7, 4), (7, 2.15), (6, 2.15),
                        (6, 4), (0, 4)], "holes": []}
    d = {"zones": [{"layer": "F.Cu", "polys": [neck]}], "vias": [], "tracks": [],
         "pads": [pad("a", "1", 0.5, 2.0, 0.8), pad("b", "1", 12.5, 2.0, 0.8)]}
    pf = path([("a", "1")], [("s", [("b", "1")], 1.0)])
    fine = PG.solve(d, STACK, pf)["sinks"][0]["drop_mv"]
    pc = dict(pf, h=0.2)
    one = PG.solve(d, STACK, pc)["sinks"][0]["drop_mv"]
    both = PG.solve_both(d, STACK, pc, whole=False)["sinks"][0]["drop_mv"]
    check(both >= fine * 0.97 and both >= one, f"a 0.3 mm pour neck: {fine:.2f} mV at 0.05 mm, {one:.2f} at 0.2 mm one "
          f"offset, {both:.2f} with two offsets (the worse; not more than 3 % low)")


def test_crop_loop():
    # list 11 item 19: a parallel loop of the net outside the 6 mm crop carries current through a via the crop cannot
    # see. a (L1) to b (L2): direct through four 0.3 mm vias (fine on the crop), and a wide loop 25 mm north through
    # one 0.2 mm via (1.0 A by the rule) that in fact carries most of the 4 A: the whole-net solve fails it.
    vias = [{"x": x, "y": 0.0, "drill": 0.3, "dia": 0.6, "top": "F.Cu", "bot": "B.Cu", "flashed": ["F.Cu", "B.Cu"]}
            for x in (4.4, 5.0, 5.6, 6.2)]
    vias.append({"x": 10, "y": 25, "drill": 0.2, "dia": 0.45, "top": "F.Cu", "bot": "B.Cu", "flashed": ["F.Cu", "B.Cu"]})
    d = {"zones": [], "vias": vias,
         "tracks": [track(0, 0, 6.2, 0, 0.6), track(4.4, 0, 10, 0, 0.6, "B.Cu"), track(0, 0, 0, 25, 3.0),
                    track(0, 25, 10, 25, 3.0), track(10, 25, 10, 0, 3.0, "B.Cu")],
         "pads": [pad("a", "1", 0, 0, 1.0), pad("b", "1", 10, 0, 1.0, layer="B.Cu")]}
    pt = path([("a", "1")], [("s", [("b", "1")], 4.0)])
    crop = PG.solve(d, STACK, pt)
    whole = PG.solve(d, STACK, pt, whole=True)
    crop["heating"] = whole["heating"] = []     # about vias: its 0.6 mm tracks at 4 A do heat (test_track_heating)
    ok_c, _ = PG.evaluate(pt, crop)
    ok_w, why_w = PG.evaluate(pt, whole)
    check(ok_c and not ok_w and any("via" in w for w in why_w),
          f"a loop outside the crop: the crop solve passes ({'ok' if ok_c else 'FAIL'}), the whole-net solve fails on its "
          f"via ({'; '.join(why_w)[:80]})")


def test_two_groups():
    # list 11 item 19: a pad in two terminal groups is refused
    d = {"zones": [], "vias": [], "tracks": [track(0, 0, 10, 0, 1.0)],
         "pads": [pad("a", "1", 0, 0, 1.0), pad("b", "1", 10, 0, 1.0)]}
    r = PG.solve(d, STACK, path([("a", "1")], [("s", [("b", "1")], 1.0), ("t", [("a", "1")], 1.0)]))
    check(bool(r.get("error")) and "two terminal groups" in r["error"], "a pad in two terminal groups is refused")


def test_track_heating():
    # IPC check 5: 0.25 mm x 10 mm on 1 oz outer copper at 2 A: IPC-2221 gives about 39 degC; 2 mm: about 2 degC (quiet)
    for w, want_fail in ((0.25, True), (2.0, False)):
        d = {"zones": [], "vias": [], "tracks": [track(0, 0, 10, 0, w)],
             "pads": [pad("a", "1", 0, 0, max(w, 0.5)), pad("b", "1", 10, 0, max(w, 0.5))]}
        p = path([("a", "1")], [("s", [("b", "1")], 2.0)])
        r = PG.solve(d, STACK, p)
        hot = r.get("heating", [])
        want = PG.IPC.ipc2221_rise(2.0, w, 0.035)
        ok, why = PG.evaluate(p, r)
        if want_fail:
            got = hot[0] if hot else {}
            # the raster reads a track up to 8 % high in resistance (test 1), so the current up to 8 % high: never low
            check(bool(hot) and -0.03 <= got["amps"] / 2.0 - 1 <= 0.09 and -0.05 <= got["rise_c"] / want - 1 <= 0.25 and not ok
                  and any("heat" in y for y in why),
                  f"{w} mm track at 2 A: {got.get('amps')} A, {got.get('rise_c')} degC (IPC-2221 {want:.1f}), fails "
                  f"({'; '.join(why)[:80]})")
        else:
            check(not hot and ok, f"{w} mm track at 2 A: quiet ({want:.1f} degC under HEAT_WARN_C)")


def test_heating_tap():
    # one 20 mm track, 0.25 mm wide, fed 2 A at its middle by a second track; the load is at its east end, so its west
    # half carries nothing. Read as one piece the two halves average to 1 A (about 10 degC); cut at the tap the east
    # half reads 2 A and fails
    w = 0.25
    d = {"zones": [], "vias": [], "tracks": [track(0, 0, 20, 0, w), track(10, 0, 10, 10, 2.0)],
         "pads": [pad("a", "1", 10, 10, 2.0), pad("b", "1", 20, 0, 0.5)]}
    p = path([("a", "1")], [("s", [("b", "1")], 2.0)])
    r = PG.solve(d, STACK, p)
    hot = [h for h in r.get("heating", []) if h["width_mm"] == w]
    ok, why = PG.evaluate(p, r)
    got = hot[0] if hot else {}
    check(bool(hot) and -0.03 <= got["amps"] / 2.0 - 1 <= 0.09 and got.get("fail") and not ok,
          f"a track tapped half way: the loaded half reads {got.get('amps')} A (2 A in it, 0 A in the other half), fails")
    check(len(PG.cut_at_taps(d)) == 3, "cut_at_taps: the tapped track becomes two pieces, the feed stays one")


def test_workers():
    # two nets, three paths: the same results (to the last digit) in turn and in 2 worker processes
    w = 1.0
    g1 = {"zones": [], "vias": [], "tracks": [track(0, 0, 10, 0, w), track(10, 0, 20, 0, w), track(10, 0, 10, 10, w)],
          "pads": [pad("a", "1", 0, 0, w), pad("b", "1", 20, 0, w), pad("c", "1", 10, 10, w)]}
    g2 = {"zones": [], "vias": [], "tracks": [track(0, 0, 8, 3, 0.3)],
          "pads": [pad("a", "1", 0, 0, 0.5), pad("b", "1", 8, 3, 0.5)]}
    paths = [dict(path([("a", "1")], [("b", [("b", "1")], 1.0), ("c", [("c", "1")], 2.0)]), net="N1", name="p1"),
             dict(path([("a", "1")], [("s", [("b", "1")], 1.5)]), net="N2", name="p2"),
             dict(path([("a", "1")], [("c", [("c", "1")], 0.5)]), net="N1", name="p3")]
    PG._W.update(paths=paths, G={"N1": g1, "N2": g2}, stack=STACK, unfilled={})
    import json
    got = {}
    for n in ("1", "2"):
        os.environ["PG_WORKERS"] = n
        got[n] = json.dumps([(r, rw, h) for r, rw, h, _s in PG.solve_all(len(paths))], sort_keys=True, default=str)
    os.environ.pop("PG_WORKERS", None)
    check(got["1"] == got["2"], "3 paths solved in 2 worker processes give exactly the results solved in turn")


if __name__ == "__main__":
    test_narrow_track()
    test_terminal_outside()
    test_two_sinks()
    test_via_current()
    test_pour_neck()
    test_crop_loop()
    test_two_groups()
    test_track_heating()
    test_heating_tap()
    test_workers()
    print(f"{'PASS' if not FAILS else f'{len(FAILS)} FAILED'}: test_power_gate")
    sys.exit(1 if FAILS else 0)
