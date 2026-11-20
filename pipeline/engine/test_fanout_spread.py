"""Test of fanout2.spread (GND_FANOUT=pins, cs_ptz 2026-10-19): a module's multi-square centre pad spreads its few
thermal vias, the centre square first, then each next the farthest from those already chosen.

    python run.py test_fanout_spread          (KiCad's python, with the board's environment; exit 1 on any failure)"""
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from fanout2 import spread  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def main():
    # the ESP32-C6-MINI's 3 x 3 centre pad, 1.975 mm pitch
    grid = [(63.025 + i * 1.975, 44.025 + j * 1.975, (i, j)) for i in range(3) for j in range(3)]
    check(spread(grid, 5) == {(1, 1), (0, 0), (0, 2), (2, 0), (2, 2)}, "n = 5: the centre and the four corners")
    check(spread(grid, 1) == {(1, 1)}, "n = 1: the centre square")
    check(len(spread(grid, 2)) == 2 and (1, 1) in spread(grid, 2), "n = 2: the centre and one corner")
    check(spread(grid, 20) == {q[2] for q in grid}, "n over the count: every square")
    check(spread(grid, 5) == spread(list(reversed(grid)), 5), "the choice does not depend on the pads' order")
    n = 5
    print(f"test_fanout_spread: {n - len(FAILS)}/{n} pass" + (f"; FAILED: {FAILS}" if FAILS else ""))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
