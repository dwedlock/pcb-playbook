"""Net classes for cs_core (placement.NETCLASSES) written into cs_core.kicad_pro, and checked against the netlist.

KiCad matches netclass_patterns against the FULL net name. Eeschema names a local (label) net '/NAME' and a power-symbol
net 'NAME', so a bare pattern like 'NRF_ANT' never matches the net '/NRF_ANT' (list 4 item 5: 101 of 130 patterns did
nothing). Here every listed name is resolved to the netlist's real name before it is written, and `check` fails when
a pattern matches no net or when the exported netlist shows any listed net in the wrong class.

Run order (run_gate_a.sh): export the netlist, `python netclasses.py write`, export again (Eeschema puts the classes in
the netlist), `python netclasses.py check`.
"""
import json
import os
import re
import sys
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)
import vias                                 # noqa: E402  the signal via (the owner 2026-10-17)

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:          # append: run.py puts cs_io's placement.py ahead of the core one
    sys.path.append(HERE)
PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(HERE))
BOARD = BC.NAME          # cs_io runs the same code (list 5 item 9)


def netlist_nets(path=None):
    """{net name: class} from the Eeschema s-expression netlist."""
    path = path or os.path.join(PRJ, f"{BOARD}.net")
    t = open(path, encoding="utf-8").read()
    out = {}
    for m in re.finditer(r'\(net\s+\(code\s+"?\d+"?\)\s+\(name\s+"([^"]*)"\)(?:\s+\(class\s+"([^"]*)"\))?', t):
        out[m.group(1)] = m.group(2) or "Default"
    return out


def resolve(name, nets):
    """The netlist's real name for a listed net: 'NAME' (global) or '/NAME' (local label)."""
    if name in nets:
        return name
    if "/" + name in nets:
        return "/" + name
    import netnames as NN
    paged = [n for n in nets if n != NN.bare(n) and NN.bare(n) == name]
    return paged[0] if len(paged) == 1 else None                  # a paged schematic's '/<page>/NAME'


def house_default(default):
    """The house Default net class from a .kicad_pro's Default: 0.15 mm tracks, 0.13 mm clearance and the board's
    signal via, or board.py DEFAULT_CLASS (also what import_board.py checks a board begun elsewhere against)."""
    base = dict(default)
    vd, vh = vias.signal_via()                # 0.35/0.2 mm: every class without its own via size routes with it
    import density                            # 0.15 / 0.13 mm; 0.10 / 0.10 on a compact board (density.py)
    base.update(track_width=density.get("track"), clearance=density.get("clearance"), via_diameter=vd, via_drill=vh)
    base.update(BC.get("DEFAULT_CLASS", {}) or {})   # board.py: e.g. 0.2 / 0.2 mm for 2 oz outer copper (JLC)
    return base


def write(pro=None):
    import placement as PL
    nets = netlist_nets()
    pro = pro or os.path.join(PRJ, f"{BOARD}.kicad_pro")
    j = json.load(open(pro, encoding="utf-8"))
    ns = j["net_settings"]
    base = house_default(next(c for c in ns["classes"] if c["name"] == "Default"))
    classes = [dict(base, name="Default", priority=2147483647)]
    for i, (cname, d) in enumerate(PL.NETCLASSES.items()):
        c = dict(base); c.update(name=cname, priority=i, **d["rules"])
        classes.append(c)
    ns["classes"] = classes
    pats, missing = [], []
    for cname, d in PL.NETCLASSES.items():
        for n in d["nets"]:
            r = resolve(n, nets)
            if r is None:
                missing.append(f"{cname}:{n}")
                continue
            pats.append({"netclass": cname, "pattern": r})
    ns["netclass_patterns"] = pats
    open(pro, "w", encoding="utf-8", newline="\n").write(json.dumps(j, indent=2))
    print(f"net classes: {len(pats)} patterns written, {len(missing)} listed nets not in the netlist")
    return missing


def check():
    import placement as PL
    nets = netlist_nets()
    bad = []
    for cname, d in PL.NETCLASSES.items():
        for n in d["nets"]:
            r = resolve(n, nets)
            if r is None:
                bad.append(f"{cname}: '{n}' matches no net")
            elif nets[r] != cname:
                bad.append(f"{r}: netlist class {nets[r]}, expected {cname}")
    counts = {}
    for c in nets.values():
        counts[c] = counts.get(c, 0) + 1
    print(f"net-class check: {len(bad)} problem(s); netlist classes {dict(sorted(counts.items()))}")
    for b in bad[:30]:
        print("  FAIL", b)
    return bad


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    if mode == "write":
        sys.exit(1 if write() else 0)
    sys.exit(1 if check() else 0)
