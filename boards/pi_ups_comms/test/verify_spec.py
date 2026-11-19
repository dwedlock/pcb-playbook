"""Check hat_spec.py (what the Pi test script relies on) against the real design.

    python verify_spec.py                 # against mother_hat.net (schematic netlist), any Python
    kicad-python verify_spec.py --pcb     # against the routed mother_hat.kicad_pcb pad nets (needs KiCad's python)
    ... --drc drc.json                    # also require zero unconnected items in a `kicad-cli pcb drc --format json` report

Exit code 0 only if every expectation holds.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PRJ = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PRJ, "scripts"))
sys.path.insert(0, HERE)

import hat_spec as S            # noqa: E402
from design import ROLE, PARTS  # noqa: E402


def nets_from_netlist(path):
    import sexp
    n = sexp.parse(open(path, encoding="utf-8").read())
    out = {}
    for net in sexp.find(sexp.first(n, "nets"), "net"):
        name = sexp.first(net, "name")[1].lstrip("/")
        for node in sexp.find(net, "node"):
            if not name.startswith("unconnected-"):
                out[(sexp.first(node, "ref")[1], sexp.first(node, "pin")[1])] = name
    return out


def nets_from_pcb(path):
    import pcbnew
    b = pcbnew.LoadBoard(path)
    out = {}
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname() and not p.GetNetname().startswith("unconnected-"):
                out[(fp.GetReference(), p.GetNumber())] = p.GetNetname().lstrip("/")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcb", action="store_true")
    ap.add_argument("--file")
    ap.add_argument("--drc")
    a = ap.parse_args()
    if a.pcb:
        nets = nets_from_pcb(a.file or os.path.join(PRJ, "mother_hat.kicad_pcb"))
        what = "PCB pad nets"
    else:
        nets = nets_from_netlist(a.file or os.path.join(PRJ, "mother_hat.net"))
        what = "schematic netlist"
    bad = 0

    def net_of(role, pad):
        return nets.get((ROLE[role], pad))

    for desc, pads in S.CONNECTIONS:
        seen = {(r, p): net_of(r, p) for r, p in pads}
        names = set(seen.values())
        if len(names) != 1 or None in names:
            bad += 1
            print(f"FAIL  {desc}: {seen}")
    for (ra, pa), (rb, pb) in S.MUST_DIFFER:
        na, nb = net_of(ra, pa), net_of(rb, pb)
        if na is None or nb is None:
            bad += 1
            print(f"FAIL  missing net: {ra}.{pa}={na} / {rb}.{pb}={nb} (a must-not-short pair needs both pads on nets)")
        elif na == nb:
            bad += 1
            print(f"FAIL  short: {ra}.{pa} and {rb}.{pb} are both on {na}")
    # header pins vs GPIO table
    for pin, bcm in S.PIN_TO_BCM.items():
        got = net_of("j_pi", str(pin))
        if bcm in S.UNUSED_BCM:
            if got is not None:
                bad += 1
                print(f"FAIL  header pin {pin} (GPIO{bcm}) should be unconnected but is on {got}")
        elif bcm in S.GPIO:
            if got != S.GPIO[bcm][0]:
                bad += 1
                print(f"FAIL  header pin {pin} (GPIO{bcm}): board net {got}, spec {S.GPIO[bcm][0]}")
        else:
            bad += 1
            print(f"FAIL  GPIO{bcm} is in PIN_TO_BCM but has no role in GPIO table")
    # every design pin is on the net design.py says (catches a drifted PCB)
    for ref, (_, _, _, pins, _, _) in PARTS.items():
        for pin, net in pins.items():
            if net is None:                      # deliberately unconnected pin: must stay off every net
                if nets.get((ref, pin)) is not None:
                    bad += 1
                    print(f"FAIL  {ref}.{pin}: design.py leaves it unconnected, {what} puts it on {nets.get((ref, pin))}")
                continue
            got = nets.get((ref, pin))
            if got != net:
                bad += 1
                print(f"FAIL  {ref}.{pin}: design.py says {net}, {what} says {got}")
    if a.drc:
        rep = json.load(open(a.drc, encoding="utf-8"))
        un = rep.get("unconnected_items", [])
        viol = [v for v in rep.get("violations", []) if v.get("severity") == "error"]
        print(f"DRC report: {len(viol)} errors, {len(un)} unconnected items")
        bad += len(viol) + len(un)
    total = len(S.CONNECTIONS) + len(S.MUST_DIFFER)
    print(f"{total} spec groups + {len(PARTS)} parts checked against {what}: {'OK' if bad == 0 else f'{bad} PROBLEM(S)'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

