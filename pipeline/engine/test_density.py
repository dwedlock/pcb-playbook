"""Tests of the density profiles (density.py, docs/12-compact-boards.md): a board without DENSITY keeps the rules its
gates were approved with, compact never happens without the owner's words, the scope line and board.py must agree, the
via-to-via hole rule follows the general one in the rules file, and the passives lookup knows 0201 and names what it
skips.

    python run.py test_density          (exit 1 on any failure)"""
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import density  # noqa: E402
import house_rules  # noqa: E402

FAILS = []
N = [0]


def check(cond, what):
    N[0] += 1
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


class Cfg:
    def __init__(self, **kw):
        self.kw = kw

    def get(self, key, default=None):
        return self.kw.get(key, default)


def stops(fn):
    try:
        fn()
    except SystemExit:
        return True
    return False


def main():
    check(density.name(Cfg()) == "legacy", "a board.py with no DENSITY is a legacy board")
    check(density.get("via_gap", Cfg()) is None and density.get("moat", Cfg()) == 2.0
          and density.get("part_gap", Cfg()) == 0.1 and density.get("place_edge", Cfg()) == 0.4
          and not density.get("pack", Cfg()), "legacy keeps one hole rule, the 2.0 mm ring, 0.1 / 0.4 mm margins, no packing")
    check(density.name(Cfg(DENSITY="house")) == "house" and density.get("via_gap", Cfg(DENSITY="house")) == 0.25,
          "house: vias 0.25 mm hole to hole")
    check((density.get("track", Cfg(DENSITY="house")), density.get("clearance", Cfg(DENSITY="house")),
           density.get("edge", Cfg(DENSITY="house"))) == (0.15, 0.13, 0.3) and not density.get("fine_via", Cfg(DENSITY="house")),
          "house keeps 0.15 / 0.13 mm tracks, 0.3 mm to the edge and the 0.35 / 0.2 mm via floor")
    check(stops(lambda: density.name(Cfg(DENSITY="compact"))), "compact without COMPACT_APPROVED stops")
    check(stops(lambda: density.name(Cfg(DENSITY="compact", COMPACT_APPROVED="  "))), "an empty approval stops too")
    ok = Cfg(DENSITY="compact", COMPACT_APPROVED="the owner 2026-12-09: compact, I have read the warning")
    check(density.name(ok) == "compact" and density.get("fine_via", ok) and density.get("clearance", ok) == 0.10
          and density.get("edge", ok) == 0.2, "compact with the owner's words: 0.10 mm gaps, 0.2 mm edge, the fine via")
    check(stops(lambda: density.name(Cfg(DENSITY="dense"))), "an unknown profile name stops")
    check(density.get("moat", Cfg(DENSITY="house", DENSITY_SET={"moat": 1.0})) == 1.0, "DENSITY_SET changes one number")
    check(stops(lambda: density.get("moat", Cfg(DENSITY="house", DENSITY_SET={"mote": 1.0}))), "a misspelt DENSITY_SET key stops")
    for n, p in density.PROFILES.items():
        check(set(p) == set(density.PROFILES["legacy"]), f"profile {n} has every key")
        check(p["clearance"] >= 0.09 and p["track"] >= 0.09 and (p["via_gap"] or 0.5) >= 0.2 and p["edge"] >= 0.2,
              f"profile {n} stays inside JLC's stated limits (0.09 mm track / space, 0.2 mm via holes, 0.2 mm edge)")
    # the scope line
    check(density.scope_density("- Density: **house** (default) / compact") == "house", "the unfilled template reads as house")
    check(density.scope_density("- Density: compact (the owner, 2026-12-09)") == "compact", "a filled compact line")
    check(density.scope_density("- Density: **compact**") == "compact", "bold or not")
    check(density.scope_density("| Density | House. Compact is the owner's choice |") is None
          and density.scope_density("nothing here") is None, "a table row or no line reads as none")
    check(density.verdict(None, "legacy") == "" and density.verdict(None, "house") == "" and density.verdict("house", "house") == "",
          "no line, or house on both sides, passes")
    check(density.verdict(None, "compact") != "" and density.verdict("house", "compact") != "",
          "a compact board.py without a compact scope fails")
    check(density.verdict("compact", "house") != "" and density.verdict("compact", "legacy") != "",
          "a compact scope with a house board.py fails")
    check(density.verdict("compact", "compact") == "", "compact on both sides passes")
    check(len(density.WARNING) >= 6 and "HDI" in density.hdi_note(), "the warning list names what is not supported (HDI)")
    # the rules file
    old = house_rules.jlc_lines(0.2)
    check("via to via" not in old and "(min 0.5mm)" in old and "edge_clearance (min 0.3mm)" in old,
          "legacy rules file: one 0.5 mm hole rule, 0.3 mm edge, no via rule")
    new = house_rules.jlc_lines(0.2, via_gap=0.25)
    i, j = new.index('"JLC hole to hole"'), new.index('"JLC via to via hole"')
    check(i < j and "A.Type == 'Via' && B.Type == 'Via'" in new and "hole_to_hole (min 0.25mm)" in new,
          "house rules file: the via-to-via rule follows the general one (the last matching rule wins)")
    check(new.replace(new[new.index('(rule "JLC via to via hole"'):].split("\n")[0] + "\n", "") == old,
          "and nothing else in the file changes")
    check("edge_clearance (min 0.2mm)" in house_rules.jlc_lines(0.15, via_gap=0.25, edge=0.2), "compact: 0.2 mm to the edge")
    r = house_rules.board_setup({}, 0.35, 0.2)
    check(r["min_copper_edge_clearance"] == 0.3 and house_rules.board_setup({}, 0.25, 0.15, edge=0.2)["min_copper_edge_clearance"] == 0.2,
          "board setup's edge clearance follows the profile")
    # passives
    import passives
    check(passives.pkg_of("Resistor_SMD:R_0201_0603Metric") == "0201" and passives.pkg_of("Capacitor_SMD:C_0402_1005Metric") == "0402",
          "the passives lookup sizes 0201 as well as 0402")
    parts = {"R1": dict(lib="Device:R", fp="Resistor_SMD:R_01005_0402Metric", value="10k"),
             "R2": dict(lib="Device:R", fp="Resistor_SMD:R_0201_0603Metric", value="10k"),
             "C1": dict(lib="Device:C", fp="Capacitor_SMD:C_01005_0402Metric", value="100nF", lcsc="C1"),
             "U1": dict(lib="x:MCU", fp="Package_DFN_QFN:QFN-52", value="")}
    check(passives.skipped(parts) == [("R1", "10k", "R_01005_0402Metric")],
          "a passive in a package the lookup cannot size is named, not passed over")
    print(f"test_density: {N[0] - len(FAILS)}/{N[0]} pass" + (f"; FAILED: {FAILS}" if FAILS else ""))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
