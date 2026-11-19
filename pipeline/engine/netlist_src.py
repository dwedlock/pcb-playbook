"""Run after every `kicad-cli sch export netlist` (run_gate_a.sh, run_gate_a_io.sh; list 10 item 16): kicad-cli writes
the schematic's absolute path into the netlist's (design (source "...")) line, a machine path in a tracked file. This
rewrites it to the schematic's file name; nothing else in the netlist changes.

    python netlist_src.py <board>.net [...]"""
import os
import re
import sys


def fix(path):
    t = open(path, encoding="utf-8").read()
    new, n = re.subn(r'(\(design\s+\(source\s+")([^"]*)(")',
                     lambda m: m.group(1) + os.path.basename(m.group(2).replace("\\\\", "/").replace("\\", "/")) + m.group(3),
                     t, count=1)
    if n and new != t:
        open(path, "w", encoding="utf-8", newline="\n").write(new)
    return n


if __name__ == "__main__":
    miss = 0
    for p in sys.argv[1:]:
        ok = fix(p)
        miss += not ok
        print(f"{os.path.basename(p)}: source {'set to the file name' if ok else 'line not found'}")
    sys.exit(1 if miss else 0)          # list 11 item 27: a netlist without the line is a broken export
