"""Tests of the board's smallest via hole (board.py VIA_MIN_HOLE, docs/02 section 90): vias.fit() raises a via to it
and keeps the ring, a board that sets none is unchanged, and the IC fan-out spaces its staggered rows for the larger
hole.

    python run.py test_via_min_hole          (KiCad's python, with the board's environment; exit 1 on any failure)"""
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import vias  # noqa: E402
import fanout_ic  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def main():
    keep = vias.min_hole
    try:
        vias.min_hole = lambda: 0.0
        check(vias.fit(0.35, 0.2) == (0.35, 0.2), "no setting: a 0.35 / 0.2 mm via is unchanged")
        vias.min_hole = lambda: 0.3
        check(vias.fit(0.35, 0.2) == (0.45, 0.3), "0.3 mm: a 0.35 / 0.2 mm via becomes 0.45 / 0.3 (0.075 mm ring)")
        check(vias.fit(0.45, 0.2) == (0.45, 0.3), "0.3 mm: a 0.45 / 0.2 mm via keeps its pad, hole 0.3")
        check(vias.fit(0.5, 0.25) == (0.5, 0.3), "0.3 mm: a 0.5 / 0.25 mm via keeps its pad, hole 0.3")
        check(vias.fit(0.6, 0.3) == (0.6, 0.3), "0.3 mm: a 0.6 / 0.3 mm via is unchanged")
        check(vias.fit(0.8, 0.4) == (0.8, 0.4), "0.3 mm: a larger via is unchanged")
        check(vias.floor()[1] >= 0.3 - 1e-9, "0.3 mm: the rules file's smallest via hole is 0.3 mm")
    finally:
        vias.min_hole = keep
    base, gap = fanout_ic.CFG["row_step"], min(fanout_ic.CFG["hole_gap"], fanout_ic.VIA_GAP)   # via to via (density.py)
    check(fanout_ic.row_step(0.5, 0.2) == base, "fan-out rows at 0.5 mm pitch, 0.2 mm hole: the usual row step")
    rs = fanout_ic.row_step(0.5, 0.3)
    check((rs > base or 0.3 + gap <= (base * base + 0.25) ** 0.5) and (rs * rs + 0.25) ** 0.5 >= 0.3 + gap - 1e-9,
          f"fan-out rows at 0.5 mm pitch, 0.3 mm hole: {rs} mm, neighbours' holes {gap} mm apart")
    check(fanout_ic.row_step(1.0, 0.3) == base, "a pitch wider than hole + gap needs no more")
    import via_tier
    check(via_tier.scope_tier("- Signal via tier: 0.3 / 0.45 mm (no extra cost)") == (0.45, 0.3),
          "the scope's via tier line reads as pad 0.45, hole 0.3")
    check(via_tier.scope_tier("- Signal via tier: **0.35 / 0.2 mm**") == (0.35, 0.2), "either way round, bold or not")
    check(via_tier.scope_tier("no such line") is None, "a scope with no via tier line reads as none")
    check(via_tier.verdict((0.45, 0.3), (0.35, 0.2)) != "", "a 0.35 / 0.2 mm board under a 0.3 / 0.45 mm scope fails")
    check(via_tier.verdict((0.45, 0.3), (0.45, 0.3)) == "" and via_tier.verdict(None, (0.35, 0.2)) == "",
          "a board at the scope's tier passes, and so does a scope with no line")
    n = 15
    print(f"test_via_min_hole: {n - len(FAILS)}/{n} pass" + (f"; FAILED: {FAILS}" if FAILS else ""))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
