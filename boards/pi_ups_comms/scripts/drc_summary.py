"""Summarise a `kicad-cli pcb drc --format json` report: counts by type/severity, unconnected items, and the first examples of each.

    python drc_summary.py drc.json [--show N]
"""
import json
import sys
from collections import Counter, defaultdict


def main(path, show=3):
    rep = json.load(open(path, encoding="utf-8"))
    groups = {"violations": rep.get("violations", []), "unconnected": rep.get("unconnected_items", []),
              "schematic_parity": rep.get("schematic_parity", [])}
    for name, items in groups.items():
        c = Counter((i.get("type", "?"), i.get("severity", "?")) for i in items)
        print(f"== {name}: {len(items)}")
        for (t, sev), n in sorted(c.items(), key=lambda kv: -kv[1]):
            print(f"   {n:4d}  {sev:8s} {t}")
        ex = defaultdict(list)
        for i in items:
            ex[i.get("type", "?")].append(i)
        for t, lst in ex.items():
            for i in lst[:show]:
                where = "; ".join(f"{it.get('description', '')[:70]} @({it.get('pos', {}).get('x', 0):.1f},{it.get('pos', {}).get('y', 0):.1f})"
                                  for it in i.get("items", [])[:2])
                print(f"     - {t}: {i.get('description', '')[:80]} | {where}")
    errors = sum(1 for i in groups["violations"] if i.get("severity") == "error") + len(groups["unconnected"]) + len(groups["schematic_parity"])
    print(f"BLOCKING (errors + unconnected + parity): {errors}")
    return errors


if __name__ == "__main__":
    n = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 3
    sys.exit(1 if main(sys.argv[1], n) else 0)
