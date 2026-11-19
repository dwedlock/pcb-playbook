"""gnd_pour's join spots and island ties, on hand-made polygons (no board file):
  1. spot_grid keeps the whole via disc inside the piece and inside the main group's fill on the other layer;
  2. a spot over a reached inner fill (the L2 plane) counts too;
  3. a spot inside another net's inner island names it (via_tie tries those last, and island_vias keeps them only
     when listed), and one clear of it names none;
  4. no spot within the via's radius + CLR of another net's fill on the other outer layer;
  5. save_ties keeps an earlier entry only while its via is on the board, adds this run's, and writes nothing when
     there is nothing to write.
    pcb.py <board> test test_gnd_ties     (gnd_pour needs the board's environment: engine/run.py gives it)"""
import json
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew                                            # noqa: E402
import gnd_pour as GP                                    # noqa: E402

MM, TO = pcbnew.FromMM, pcbnew.ToMM
FAILS = []
R = 0.2
B = "B"                                                  # the other outer layer (a key only)


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def rect(x0, y0, x1, y1):
    ps = pcbnew.SHAPE_POLY_SET()
    ps.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        ps.Append(MM(x), MM(y))
    return ps


def empty():
    return pcbnew.SHAPE_POLY_SET()


def grid(mfill, reach=(), isl=(), oth=None):
    return list(GP.spot_grid(rect(0, 0, 4, 4), 0, 0, 4, 4, R, [B], {B: mfill}, list(reach), list(isl),
                             {B: oth if oth is not None else empty()}))


def test_spots():
    # 1. main fill on the other layer over the left half only
    s = grid(rect(0, 0, 2, 4))
    check(s and all(x - R >= -1e-6 and x + R <= 2 + 1e-6 and y - R >= -1e-6 and y + R <= 4 + 1e-6 for x, y, _o in s),
          f"1: {len(s)} spots, every disc inside the piece and the main fill's left half")
    # 2. the right half over a reached inner fill: spots there too, and still none past the piece
    s2 = grid(rect(0, 0, 2, 4), reach=[rect(2, 0, 4, 4)])
    check(any(x - R >= 2 - 1e-6 for x, _y, _o in s2) and all(x + R <= 4 + 1e-6 for x, _y, _o in s2),
          f"2: {len(s2)} spots with the reached inner fill (right half included)")
    # 3. an island over x 3..5: spots near it name it, the others name nothing
    named = [(x, o) for x, _y, o in grid(rect(0, 0, 4, 4), isl=[("VIO", rect(3, 0, 5, 4))])]
    check(all((o == ["VIO"]) == (x + R + GP.CLR > 3 + 1e-6) for x, o in named) and any(o for _x, o in named)
          and any(not o for _x, o in named), "3: spots over the VIO island name it, spots clear of it name none")
    # 4. another net's fill on the other layer: no spot within R + CLR of it
    s4 = grid(rect(0, 0, 4, 4), oth=rect(1, 1, 1.5, 1.5))
    far = all(math.hypot(max(1 - x, 0, x - 1.5), max(1 - y, 0, y - 1.5)) >= R + GP.CLR - 1e-3 for x, y, _o in s4)
    check(s4 and far and len(s4) < len(grid(rect(0, 0, 4, 4))),
          f"4: {len(s4)} spots, none within the via radius + CLR of the other net's fill")


class Via:
    def __init__(self, x, y):
        self.p = pcbnew.VECTOR2I(MM(x), MM(y))

    def GetClass(self):
        return "PCB_VIA"

    def GetPosition(self):
        return self.p


class Board:
    def __init__(self, vias):
        self.v = vias

    def GetTracks(self):
        return self.v


def test_save_ties():
    # 5. save_ties
    tmp = tempfile.mkdtemp(prefix="test_gnd_ties_")
    path = os.path.join(tmp, "route", "gnd_island_ties.json")
    GP.ISLAND_TIES.clear()
    check(GP.save_ties(Board([]), path) == [] and not os.path.exists(path), "5a: nothing to write, no file")
    os.makedirs(os.path.dirname(path))
    old = [dict(net="GND", at=[10.0, 10.0], d=0.45), dict(net="GND", at=[20.0, 20.0], d=0.45)]
    json.dump(old, open(path, "w"))
    GP.ISLAND_TIES.append(dict(net="GND", at=[30.123456, 40.654321], d=0.35))
    rows = GP.save_ties(Board([Via(10.0, 10.0), Via(30.123456, 40.654321)]), path)
    check([r["at"] for r in rows] == [[10.0, 10.0], [30.123456, 40.654321]] and json.load(open(path)) == rows,
          "5b: the earlier entry whose via is gone dropped, the one still there kept, this run's added")
    GP.ISLAND_TIES.clear()


if __name__ == "__main__":
    test_spots()
    test_save_ties()
    print(f"{'FAIL' if FAILS else 'PASS'}: test_gnd_ties, {len(FAILS)} failing")
    sys.exit(1 if FAILS else 0)
