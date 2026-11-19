"""power_join's corridor search (route_finish's retry of a long open pair), on hand-made masks with no board:
  1. _coarse: a coarse cell is an obstacle only where all of its k x k fine cells are, and cells past the grid's edge
     count as obstacles;
  2. a wall with one gap far from the straight line: the corridor takes in the gap and the start and goal discs, leaves
     out the wall's far end that the way never goes near, and a fine search held to it still gets through;
  3. a wall with no gap: no coarse way (None);
  4. two layers, the gap only on the second: the coarse way changes layer where vias may go, and the fine search held
     to the corridor still gets through (by a via);
  5. no via room anywhere (VB all blocked) on the same two layers: no coarse way.
    pcb.py <board> test test_corridor     (power_join needs the board's environment: engine/run.py gives it)"""
import os
import sys
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np                                       # noqa: E402
import power_join as PJ                                  # noqa: E402

FAILS = []
L1, L2 = "L1", "L2"                                      # layer keys: _corridor only uses them as keys


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def setup(layers):
    PJ.STEP = 0.025
    PJ.CORRIDOR = (4, 0.25, 0.25)                        # 4 x coarser, 0.25 mm half width, 0.25 mm end discs
    PJ.LAYERS = tuple(layers)
    PJ.DIRF.clear()
    PJ.HW = 1.0
    PJ.MAX_NODES = 400000


def reach(O, VB, allowed, start, goal):
    """A plain 4-way search of the fine grid held to the allowed cells: does start reach goal ((i, j, layer) each)?"""
    seen, q = {start}, deque([start])
    J, I = VB.shape
    while q:
        i, j, l = q.popleft()
        if (i, j, l) == goal:
            return True
        nxt = [(i + 1, j, l), (i - 1, j, l), (i, j + 1, l), (i, j - 1, l)]
        if not VB[j, i] and allowed[j, i]:
            nxt += [(i, j, ol) for ol in O if ol != l]
        for a, b_, ll in nxt:
            if 0 <= a < I and 0 <= b_ < J and allowed[b_, a] and not O[ll][b_, a] and (a, b_, ll) not in seen:
                seen.add((a, b_, ll))
                q.append((a, b_, ll))
    return False


def test_coarse():
    m = np.ones((4, 4), dtype=bool)
    m[0, 0] = False
    c = PJ._coarse(m, 2)
    check(c.shape == (2, 2) and not c[0, 0] and c[0, 1] and c[1, 0] and c[1, 1],
          "coarse: one free fine cell keeps its coarse cell free, full blocks stay blocked")
    c = PJ._coarse(np.zeros((5, 5), dtype=bool), 2)
    check(c.shape == (3, 3) and not c.any(), "coarse: a 5 x 5 free grid at k = 2 is 3 x 3 and free (edge cells too)")
    m = np.ones((5, 5), dtype=bool)
    m[4, 4] = False
    c = PJ._coarse(m, 2)
    check(not c[2, 2] and c.sum() == 8, "coarse: the edge cell with its one real free cell stays free, padding is blocked")


def test_gap():
    setup([L1])
    J, I = 80, 200
    O = {L1: np.zeros((J, I), dtype=bool)}
    O[L1][:, 96:108] = True                              # 12 fine cells: 3 whole coarse cells (a real wall is thicker)
    O[L1][68:76, 96:108] = False                         # the only gap, near the bottom edge
    VB = np.zeros((J, I), dtype=bool)
    start, goal = (10, 10, L1), (190, 10, L1)
    allowed = PJ._corridor(None, O, VB, [start], {goal}, [(190, 10)], False)
    check(allowed is not None, "gap: the coarse search finds a way")
    if allowed is None:
        return
    check(bool(allowed[72, 102]), "gap: the corridor takes in the gap")
    check(bool(allowed[10, 10]) and bool(allowed[10, 190]), "gap: the corridor takes in the start and the goal")
    check(not allowed[2, 100], "gap: the wall's far end, which the way never goes near, is left out")
    check(allowed.sum() < 0.6 * J * I, f"gap: the corridor is a part of the grid ({allowed.sum()} of {J * I} cells)")
    check(reach(O, VB, allowed, start, goal), "gap: a fine search held to the corridor gets through")


def test_no_gap():
    setup([L1])
    O = {L1: np.zeros((40, 120), dtype=bool)}
    O[L1][:, 56:68] = True
    VB = np.zeros((40, 120), dtype=bool)
    allowed = PJ._corridor(None, O, VB, [(5, 20, L1)], {(115, 20, L1)}, [(115, 20)], False)
    check(allowed is None, "no gap: no coarse way")


def test_layers():
    setup([L1, L2])
    J, I = 60, 160
    O = {L1: np.zeros((J, I), dtype=bool), L2: np.zeros((J, I), dtype=bool)}
    O[L1][:, 76:88] = True                               # L1 walled right across
    O[L2][:, 76:88] = True
    O[L2][40:48, 76:88] = False                          # L2 has the gap
    VB = np.zeros((J, I), dtype=bool)
    start, goal = (10, 20, L1), (150, 20, L1)
    allowed = PJ._corridor(None, O, VB, [start], {goal}, [(150, 20)], False)
    check(allowed is not None, "layers: the coarse search changes layer to the gap")
    if allowed is None:
        return
    check(bool(allowed[44, 82]), "layers: the corridor takes in the L2 gap")
    check(reach(O, VB, allowed, start, goal), "layers: a fine search held to the corridor gets through by vias")
    VB = np.ones((J, I), dtype=bool)
    check(PJ._corridor(None, O, VB, [start], {goal}, [(150, 20)], False) is None,
          "layers: with no via room anywhere there is no coarse way")


if __name__ == "__main__":
    test_coarse()
    test_gap()
    test_no_gap()
    test_layers()
    print(f"{'FAIL' if FAILS else 'PASS'}: test_corridor, {len(FAILS)} failing")
    sys.exit(1 if FAILS else 0)
