"""Tests for necks.py (a copy of KiCad 10's connection_width test) on hand-made outlines, with no board and no KiCad:
  1. two 1 mm squares joined by a 0.1 mm bridge: one neck, 0.1 mm wide, at the bridge's end (its four corners give
     one warning, as KiCad's own hit list makes them);
  2. the same with a 0.12 mm bridge under a 0.127 mm minimum: none (KiCad allows 2 x (0.5 um + max error + 0.5 um),
     so 0.115 mm is the real limit at 0.005 max error);
  3. a dead-end sliver 0.05 mm wide off a square: none (one side of the cut does not swing out in both x and y);
  4. a 0.1 mm strip between a hole and the outline, with corners facing across it: one neck (a walk that goes round a
     whole ring counts as substantial, as in KiCad 10);
  5. the winding and repeated points do not matter (the same dumbbell reversed, with a doubled corner).
    python test_necks.py        (any python; pcb.py test runs it under KiCad's)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import necks as NK                                       # noqa: E402

FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def nm(pts):
    return [(NK.MM(x), NK.MM(y)) for x, y in pts]


def limit(min_w, max_err=0.005):
    return NK.MM(min_w) - 2 * (NK.MM(0.0005) + NK.MM(max_err) + NK.MM(0.0005))


def dumbbell(w, length=0.3):
    """Square A (0..1), a bridge of width w and the given length from its right side at mid-height, square B."""
    y0, y1 = 0.5 - w / 2, 0.5 + w / 2
    x1, x2 = 1.0, 1.0 + length
    return [(0, 0), (1, 0), (1, y0), (x2, y0), (x2, 0), (x2 + 1, 0), (x2 + 1, 1), (x2, 1), (x2, y1), (x1, y1), (1, 1),
            (0, 1)]


def main():
    L = limit(0.127)
    check(L == NK.MM(0.115), f"limit for 0.127 mm at 0.005 max error is 0.115 mm ({L} nm)")

    r = NK.pairs_mm([nm(dumbbell(0.1))], L)
    check(len(r) == 1 and abs(r[0][0] - 0.1) < 1e-6, f"a 0.1 mm bridge is one 0.1 mm neck: {r}")
    if r:
        mx, my = r[0][1]
        check(abs(my - 0.5) < 1e-6 and mx in (1.0, 1.3), f"its marker sits on the bridge's end at mid-height: {r[0][1]}")

    r = NK.pairs_mm([nm(dumbbell(0.12))], L)
    check(not r, f"a 0.12 mm bridge passes a 0.127 mm minimum (0.115 mm limit): {r}")

    sliver = [(0, 0), (1, 0), (1, 0.475), (1.5, 0.475), (1.5, 0.525), (1, 0.525), (1, 1), (0, 1)]
    r = NK.pairs_mm([nm(sliver)], L)
    check(not r, f"a 0.05 mm dead-end sliver is not a neck: {r}")

    outer = [(0, 0), (2, 0), (2, 0.5), (2, 1.5), (2, 2), (0, 2)]
    hole = [(0.5, 0.5), (0.5, 1.5), (1.9, 1.5), (1.9, 0.5)]      # the other winding from the outline
    r = NK.pairs_mm([nm(outer), nm(hole)], L)
    check(len(r) == 1 and abs(r[0][0] - 0.1) < 1e-6, f"a 0.1 mm strip between a hole and the outline is one neck: {r}")

    d = dumbbell(0.1)[::-1]
    d.insert(3, d[3])
    r = NK.pairs_mm([nm(d)], L)
    check(len(r) == 1 and abs(r[0][0] - 0.1) < 1e-6, f"reversed, with a doubled corner: the same neck: {r}")


if __name__ == "__main__":
    main()
    print(f"{'PASS' if not FAILS else f'{len(FAILS)} FAILED'}: test_necks")
    sys.exit(1 if FAILS else 0)
