"""The scope's via tier against the board's signal via (docs/02 section 86).

The scope sheet has a line "Signal via tier: <hole> / <pad> mm": the owner's choice of the fab's via option, which is a
cost question (a hole under 0.3 mm moves a JLC order to a dearer option and adds the 4-wire test). The engine has its
own default signal via, so a board whose board.py never sets one can be built with a smaller hole than its scope
approved, and nothing else compares the two. demo5v rev B went to order day that way (2026-11-27): the scope said
0.3 / 0.45 mm, the copper had 0.2 mm holes, and the quote was A$55.68 over.

    PCB_PROJECT=<board dir> python run.py via_tier          exit 1 when the board's via is smaller than the scope's

A scope with no such line is reported and passes: ask the owner the via tier at scope."""
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)
import vias  # noqa: E402

PRJ = os.environ.get("PCB_PROJECT", os.getcwd())
LINE = re.compile(r"via tier[^:\n]*:\s*\**\s*([\d.]+)\s*/\s*([\d.]+)\s*mm", re.I)


def scope_tier(text):
    """(pad, hole) mm from the scope's via tier line, or None. The two numbers may be written either way round."""
    m = LINE.search(text)
    if not m:
        return None
    a, b = float(m.group(1)), float(m.group(2))
    return max(a, b), min(a, b)


def verdict(scope, board):
    """'' when the board's (pad, hole) is at least the scope's, else what is smaller."""
    if scope is None:
        return ""
    bad = []
    if board[1] < scope[1] - 1e-9:
        bad.append(f"hole {board[1]:g} mm under the scope's {scope[1]:g} mm")
    if board[0] < scope[0] - 1e-9:
        bad.append(f"pad {board[0]:g} mm under the scope's {scope[0]:g} mm")
    return ", ".join(bad)


def main():
    files = sorted(glob.glob(os.path.join(PRJ, "SCOPE_*.md")))
    tier = scope_tier(open(files[0], encoding="utf-8").read()) if files else None
    board = vias.signal_via()
    if tier is None:
        print(f"via tier: the scope names none; the board's signal via is {board[0]:g} / {board[1]:g} mm (pad / hole). "
              "Ask the owner the via tier at scope: it is a cost question")
        return 0
    bad = verdict(tier, board)
    if bad:
        print(f"via tier FAIL: the board's signal via is {board[0]:g} / {board[1]:g} mm (pad / hole): {bad}.\n"
              f"  fix: board.py VIA_MIN_HOLE = {tier[1]:g} (every via made to the scope's tier), or the owner changes the "
              "scope's via tier line")
        return 1
    print(f"via tier: the board's signal via {board[0]:g} / {board[1]:g} mm (pad / hole) meets the scope's "
          f"{tier[0]:g} / {tier[1]:g} mm")
    return 0


if __name__ == "__main__":
    sys.exit(main())
