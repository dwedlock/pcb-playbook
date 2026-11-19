"""route_trials' fixed trial table and net-order shuffle, without Freerouting: trial k's settings are a function of k
alone (rerunning trial k reproduces it), trial 0 is the pass as it is, the first trials change one axis each, and the
shuffle reorders only the network's (net ...) blocks, the same way for the same seed.

    <kicad python> test_route_trials.py"""
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import route_trials as RTR                                     # noqa: E402

NETS = ["GND", "/VSYS", "/SDA", "/SCL", "/TX", "/RX"]
DSN = "(pcb test\n  (structure\n  )\n  (network\n%s    (class Dflt \"\" %s\n      (rule\n        (width 200)\n      )\n" \
      "    )\n  )\n  (wiring\n  )\n)\n" % ("".join(f"    (net {n}\n      (pins U1-{i} U2-{i})\n    )\n"
                                              for i, n in enumerate(NETS, 1)), " ".join(NETS))


def test_table():
    t0 = RTR.trial_settings(0)
    assert t0["order_seed"] is None and RTR.router_args(t0) == [] and RTR.passes(t0, 35) == 35 and RTR.dir_scale(t0) == 1
    assert RTR.describe(t0) == "the pass's own settings"
    seen = set()
    for k in range(1, 40):
        a, b = RTR.trial_settings(k), RTR.trial_settings(str(k))
        assert a == b and a["order_seed"] == k, (a, b)
        key = tuple(a[x] for x in ("via_costs", "dir_scale", "pass_scale", "ripup"))
        seen.add(key)
    assert len(seen) == 39, len(seen)                      # no two of the first trials share their cost settings
    assert RTR.router_args(RTR.trial_settings(2)) == ["--router.costs.via_costs=25"]
    assert RTR.trial_settings(4)["dir_scale"] == 0.6 and RTR.trial_settings(4)["via_costs"] is None
    print("ok   trial table: trial 0 is the pass's own settings, trial k a function of k, 39 distinct settings")


def test_shuffle():
    a, b = RTR.shuffle_nets(DSN, 3), RTR.shuffle_nets(DSN, 3)
    assert a == b, "the same seed gave another order"
    assert RTR.shuffle_nets(DSN, None) == DSN
    order = lambda txt: [ln.split()[1] for ln in txt.split("\n") if ln.startswith("    (net ")]
    assert sorted(order(a)) == sorted(NETS) and order(a) != NETS, order(a)
    assert any(order(RTR.shuffle_nets(DSN, s)) != order(a) for s in range(4, 10))
    strip = lambda txt: sorted(txt.split("\n"))
    assert strip(a) == strip(DSN), "the shuffle changed a line"
    assert a.split("    (class")[1] == DSN.split("    (class")[1], "the class block moved"
    for n in NETS:                                         # each net keeps its own pins line
        i = a.split("\n").index(f"    (net {n}")
        assert a.split("\n")[i + 1] == f"      (pins U1-{NETS.index(n) + 1} U2-{NETS.index(n) + 1})"
    print(f"ok   net-order shuffle: seed 3 gives {order(a)}, the same every time, every line kept")


if __name__ == "__main__":
    test_table()
    test_shuffle()
    print("PASS: test_route_trials")
