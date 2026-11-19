"""Prove the drawn schematic matches design.py: every pin on the intended net, no shorts, no opens.

Run after `kicad-cli sch export netlist --format kicadsexpr -o mother_hat.net mother_hat.kicad_sch`.
"""
import os
import sys

import sexp
from design import PARTS
import paths

PRJ = paths.PRJ


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PRJ, "mother_hat.net")
    n = sexp.parse(open(path, encoding="utf-8").read())
    got = {}   # (ref, pin) -> net name from the schematic
    for net in sexp.find(sexp.first(n, "nets"), "net"):
        name = sexp.first(net, "name")[1].lstrip("/")
        for node in sexp.find(net, "node"):
            got[(sexp.first(node, "ref")[1], sexp.first(node, "pin")[1])] = name

    # group intended pins per design net, then check each group maps to exactly one schematic net
    want = {}
    for ref, (_, _, _, pins, _, _) in PARTS.items():
        for pin, net in pins.items():
            if net is not None:
                want.setdefault(net, []).append((ref, pin))
    problems = 0
    seen = {}
    for net, pins in sorted(want.items()):
        names = {got.get(p, "<missing>") for p in pins}
        if len(names) != 1:
            problems += 1
            print(f"OPEN   {net}: split across {sorted(names)}")
            continue
        (sch_name,) = names
        if sch_name in seen and seen[sch_name] != net:
            problems += 1
            print(f"SHORT  {net} and {seen[sch_name]} are one net ({sch_name}) in the schematic")
        seen[sch_name] = net
        if sch_name != net:
            print(f"note   {net} is named {sch_name} in the schematic")
    # no-connect pins must not have joined anything
    for ref, (_, _, _, pins, _, _) in PARTS.items():
        for pin, net in pins.items():
            if net is None and not got.get((ref, pin), "unconnected").startswith("unconnected"):
                problems += 1
                print(f"SHORT  {ref}.{pin} should be unconnected but is on {got[(ref, pin)]}")
    total = sum(len(v) for v in want.values())
    print(f"{total} connected pins in {len(want)} nets checked: {'OK' if problems == 0 else f'{problems} PROBLEM(S)'}")
    return problems


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
