"""Tests for copper_style.py on synthetic boards (no KiCad needed): a tidy trunk passes, and each kind of mess fails
on its own (a mutation per rule).
    python test_copper_style.py"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import copper_style as CS                       # noqa: E402

FAILS = []

HEAD = """(kicad_pcb (version 20250000) (generator "test")
 (layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user))
 (gr_line (start 0 0) (end 100 0) (layer "Edge.Cuts"))
 (gr_line (start 100 0) (end 100 50) (layer "Edge.Cuts"))
"""


def seg(a, b, w=1.0, net="+5V", layer="B.Cu"):
    return f' (segment (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (width {w}) (layer "{layer}") (net "{net}"))\n'


def via(p, net="+5V"):
    return f' (via (at {p[0]} {p[1]}) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net "{net}"))\n'


def zone(pts, net="+5V", layer="B.Cu"):
    xy = " ".join(f"(xy {x} {y})" for x, y in pts)
    return f' (zone (net "{net}") (net_name "{net}") (layer "{layer}") (polygon (pts {xy})))\n'


# a tidy trunk: east 20 mm, a 45-degree corner, north-east run, east again; one width; via at each end
TIDY = (seg((10, 40), (30, 40)) + seg((30, 40), (35, 35)) + seg((35, 35), (60, 35)) + via((10, 40)) + via((60, 35))
        + seg((60, 35), (60.2, 35), w=0.3))     # a short pad neck at the end


def run(body, **kw):
    with tempfile.NamedTemporaryFile("w", suffix=".kicad_pcb", delete=False) as f:
        f.write(HEAD + body + ")\n")
    try:
        return CS.check(f.name, **kw)
    finally:
        os.unlink(f.name)


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def only(rep, kind):
    return rep["result"] == "FAIL" and set(k for k, v in rep["fail"].items() if v) == {kind}


def main():
    r = run(TIDY)
    check(r["result"] == "PASS", f"tidy trunk passes ({r['fail']})")
    check(r["widths"]["L2"]["+5V"] == [0.3, 1.0], "widths per net are reported")

    r = run(TIDY + seg((60, 30), (90, 20)))
    check(only(r, "angle"), "a long diagonal fails as angle")
    r = run(TIDY + seg((60, 30), (90, 30.02)))
    check(r["result"] == "PASS", "a run 0.02 mm off over 30 mm passes (lateral tolerance)")
    r = run(TIDY + seg((60, 30), (90, 30.3)))
    check(only(r, "angle"), "a run 0.3 mm off over 30 mm fails")
    r = run(TIDY + seg((60, 30), (60.4, 29.9)))
    check(r["result"] == "PASS", "a 0.4 mm escape at any angle passes")

    stair = "".join(seg((70 + 0.1 * i, 20 + 0.1 * i), (70 + 0.1 * (i + 1), 20 + 0.1 * i)) +
                    seg((70 + 0.1 * (i + 1), 20 + 0.1 * i), (70 + 0.1 * (i + 1), 20 + 0.1 * (i + 1))) for i in range(4))
    r = run(TIDY + stair)
    check(only(r, "stair") and r["fail"]["stair"][0]["segments"] == 8, "an 8-step 0.1 mm staircase fails as stair")
    r = run(TIDY + stair, stair=9)
    check(r["result"] == "PASS", "--stair 9 lets an 8-step run pass")

    r = run(seg((10, 40), (30, 40), w=1.0) + seg((30, 40), (50, 40), w=2.0) + via((10, 40)) + via((50, 40)))
    check(only(r, "width"), "a width step mid-run fails as width")
    r = run(seg((10, 40), (30, 40), w=1.0) + seg((30, 40), (50, 40), w=2.0) + via((10, 40)) + via((50, 40)) + via((30, 40)))
    check(r["result"] == "PASS", "a width change at a via passes")

    r = run(TIDY + zone([(9, 39), (31, 39), (31, 41), (9, 41)]))
    check(only(r, "duplicate"), "a track inside its own net's zone on the tracks-only layer fails as duplicate")
    r = run(TIDY + zone([(9, 39), (31, 39), (31, 41), (9, 41)], layer="F.Cu") + seg((10, 40), (30, 40), layer="F.Cu"))
    check(r["result"] == "PASS" and r["note"].get("duplicate"), "the same on L1 is a note only")
    r = run(TIDY + zone([(9, 39), (31, 39), (31, 41), (9, 41)], net="GND"))
    check(r["result"] == "PASS", "a track inside another net's zone is not a duplicate")

    r = run(TIDY + zone([(70, 10), (90, 5), (90, 8), (70, 13)]))
    check(only(r, "zone_edge"), "a skewed zone strip fails as zone_edge")
    r = run(TIDY + seg((60, 30), (90, 20), net="GND"))
    check(r["result"] == "PASS", "ground is not checked by default")
    r = run(TIDY + seg((60, 30), (90, 20), net="GND"), nets=r"^GND$")
    check(only(r, "angle"), "--nets picks the nets instead of the rails")

    r = run(TIDY + zone([(70, 10), (90, 5), (90, 8), (70, 13)]) + seg((60, 30), (90, 20), net="SDA", layer="F.Cu"),
            layers=("all",), tracks_only=(), nets=".", kinds=("angle", "stair"))
    check(only(r, "angle") and r["fail"]["angle"][0]["net"] == "SDA" and r["note"].get("zone_edge"),
          "every track (--layers all --nets . --kinds angle,stair): a signal diagonal fails, a zone edge is a note")
    r = run(TIDY + zone([(70, 10), (90, 5), (90, 8), (70, 13)]), layers=("all",), tracks_only=(), nets=".",
            kinds=("angle", "stair"))
    check(r["result"] == "PASS", "the same board without the diagonal passes")

    print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
