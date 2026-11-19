"""Prove the virtual-HAT simulation can fail, and fails for the RIGHT reasons.

1. baseline: the unmutated design must pass (otherwise a 'detected' fault proves nothing);
2. each mutation cuts one connection in memory and requires hat_selftest itself to report the matching check as FAIL/not PASS,
   while every other check keeps its baseline status.

    python mutation_test.py          # exit 0 when the baseline passes and every mutation is detected precisely
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
sys.path.insert(0, HERE)

import sim_selftest as sim   # noqa: E402
from design import ROLE      # noqa: E402

# (description, [(role, pad)] to cut, result-name prefix that must stop passing)
MUTATIONS = [
    ("INA226 SDA cut from I2C1", [("u_ina", "4")], "INA226"),
    ("LED chain broken after the series resistor", [("r_led", "2")], "LED chain"),
    ("BL5340PA nRESET pull-up missing", [("r_bl_pu", "2")], "BL5340PA reset pulse"),
    ("ME25LS03 nRESET pull-up missing", [("r_me_pu", "2")], "ME25LS03 reset pulse"),
    ("PWR_IRQ pull-up missing", [("r_pwr_irq", "1")], "PWR_IRQ"),
    ("AS3935 IRQ not wired", [("u_as", "10")], "IRQ GPIO6"),
    ("GNSS TXD not wired to the Pi RX", [("u_gnss", "13")], "GNSS UART4"),
]


def status_map(results):
    return {name: st for name, st, _ in results}


def part(name):
    """Low-power phase records ('LP ...') belong to the part they put to sleep, so a fault there is not collateral."""
    if name.startswith("LP "):
        name = name[3:]
        if name.startswith("SAM-M10Q"):
            name = "GNSS " + name
    return name


def main():
    base_nets = sim.load_nets()
    ok, base = sim.check_hat(base_nets, verbose=False)
    if not ok:
        print("BASELINE FAILED - the unmutated design does not pass, mutation results would be meaningless:", base["fails"], base["missing"])
        return 1
    base_st = status_map(base["results"])
    bad = 0
    for desc, cuts, target in MUTATIONS:
        nets = dict(base_nets)
        for i, (role, pad) in enumerate(cuts):
            nets[(ROLE[role], pad)] = f"CUT_NET_{i}"
        _, r = sim.check_hat(nets, verbose=False)
        st = status_map(r["results"])
        hit = [n for n in st if part(n).startswith(target) and st[n] != "PASS"]
        collateral = [n for n in st if not part(n).startswith(target) and st[n] != base_st.get(n) and base_st.get(n) == "PASS"
                      and not (target == "GNSS UART4" and part(n).startswith("GNSS"))]
        good = bool(hit) and not collateral
        bad += not good
        print(f"{'OK ' if good else 'BAD'} {desc}: target {hit or 'NOT detected'}" + (f", collateral {collateral}" if collateral else ""))
    print("mutation test:", "OK - baseline passes and every fault is detected where expected" if not bad else f"FAILED ({bad})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
