"""Test of power_patch.straighten (list 13, the L6 tidy): the A*'s one-cell staircase becomes H / V / 45 degree runs,
only over free cells, keeping both ends.

    python test_straighten.py          (from hardware/core/scripts; exit 1 on any failure)"""
import os
import sys

import numpy as np

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def octilinear(cells):
    return all((i1 - i0 == 0) or (j1 - j0 == 0) or abs(i1 - i0) == abs(j1 - j0) for (i0, j0), (i1, j1) in zip(cells, cells[1:]))


def over_free(cells, O):
    for (i0, j0), (i1, j1) in zip(cells, cells[1:]):
        di, dj = (i1 > i0) - (i1 < i0), (j1 > j0) - (j1 < j0)
        for k in range(max(abs(i1 - i0), abs(j1 - j0)) + 1):
            if O[j0 + dj * k, i0 + di * k]:
                return False
    return True


def staircase(n):
    """a 1:2 slope as the A* lays it: one diagonal step, one straight step, repeated"""
    out, i, j = [(0, 0)], 0, 0
    for k in range(n):
        i += 1
        j += k % 2
        out.append((i, j))
    return out


def main():
    try:
        import power_patch as PP
    except ImportError as e:                    # power_patch imports pcbnew: run with KiCad's python
        print(f"test_straighten: needs KiCad's python ({e})")
        return 1
    O = np.zeros((60, 120), dtype=bool)
    path = staircase(100)
    out = PP.straighten(path, O)
    check(out[0] == path[0] and out[-1] == path[-1], "both ends kept")
    check(octilinear(out), f"every run horizontal, vertical or 45 degrees ({len(out)} cells)")
    check(len(out) <= 3, f"an open board: one 45 degree run and one straight run ({len(path) - 1} steps -> {len(out) - 1})")
    # a wall across the straight line from the start to the end (column 60), open only at row 40: the path goes up by
    # a 45 to row 40, through the gap and back down; no shortcut may cross the wall
    O2 = np.zeros((60, 120), dtype=bool)
    O2[:, 60] = True
    O2[40, 60] = False
    p2 = [(k, 10 + k) for k in range(31)] + [(30 + k, 40) for k in range(1, 60)] + [(89 + k, 40 - k) for k in range(1, 31)]
    check(over_free(p2, O2), "the test path itself is clear")
    out2 = PP.straighten(p2, O2)
    check(out2[0] == p2[0] and out2[-1] == p2[-1], "both ends kept beside a wall")
    check(octilinear(out2) and over_free(out2, O2), f"runs H / V / 45 and only over free cells ({len(out2)} cells)")
    check(PP.straighten([(0, 0), (1, 1)], O) == [(0, 0), (1, 1)], "a two-cell path is left alone")
    n = 7
    print(f"test_straighten: {n - len(FAILS)}/{n} pass" + (f"; FAILED: {FAILS}" if FAILS else ""))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
