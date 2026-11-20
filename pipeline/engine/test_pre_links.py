"""Test of pre_links._segments' pre-via split (cs_ptz gate B review, 2026-10-17): a pre-link that passes over one of its net's pre-vias
gets a vertex there, because Freerouting joins wires at their ends only; vias at a link's ends, off the line or on
another net's line change nothing.

    python run.py test_pre_links          (exit 1 on any failure)"""
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import pcbnew  # noqa: E402
from pre_links import _segments  # noqa: E402


def split_at(xy, widths, stops):
    """_segments on an empty board (no pads to split at): only the pre-via stops count."""
    return _segments(pcbnew.BOARD(), "X", pcbnew.F_Cu, xy, widths, stops)

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def pts(segs):
    return [segs[0][0]] + [c for _, c, _ in segs]


def main():
    # cs_ptz's L3 VIN feed: one straight line over the two middle stepper VS vias
    line = [(38.45, 31.2), (38.45, 47.95)]
    segs = split_at(line, [1.5], [(38.45, 36.45), (38.45, 42.7), (38.45, 31.2)])
    check(pts(segs) == [(38.45, 31.2), (38.45, 36.45), (38.45, 42.7), (38.45, 47.95)],
          "a straight link is split at both vias in its middle, in order along the link")
    check(all(w == 1.5 for _, _, w in segs), "every piece keeps the link's width")
    segs = split_at(line, [1.5], [(38.45, 42.7), (38.45, 36.45)])
    check(pts(segs) == [(38.45, 31.2), (38.45, 36.45), (38.45, 42.7), (38.45, 47.95)],
          "vias listed out of order still split in order")
    check(split_at(line, [1.0], [(38.45, 31.2), (38.45, 47.95)]) == [((38.45, 31.2), (38.45, 47.95), 1.0)],
          "vias at the link's ends add nothing")
    check(split_at(line, [1.0], [(38.6, 40.0), (38.45, 50.0)]) == [((38.45, 31.2), (38.45, 47.95), 1.0)],
          "a via beside the line or beyond its end adds nothing")
    segs = split_at([(0.0, 0.0), (2.0, 2.0), (6.0, 2.0)], [0.5, 1.0], [(1.0, 1.0), (4.0, 2.0)])
    check(pts(segs) == [(0.0, 0.0), (1.0, 1.0), (2.0, 2.0), (4.0, 2.0), (6.0, 2.0)],
          "each segment of a bent link is split on its own")
    check([w for _, _, w in segs] == [0.5, 0.5, 1.0, 1.0], "a split piece keeps its own segment's width")
    check(split_at([(0.0, 0.0), (0.0, 0.0)], [1.0], [(0.0, 0.0)]) == [((0.0, 0.0), (0.0, 0.0), 1.0)],
          "a zero-length segment is left alone")
    n = 8
    print(f"test_pre_links: {n - len(FAILS)}/{n} pass" + (f"; FAILED: {FAILS}" if FAILS else ""))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
