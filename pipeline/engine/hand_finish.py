"""HAND_FINISH.md for one routed board (list 15): every connection the routing stage left open, from a full DRC of the
board, with its net, both ends (KiCad page mm and board frame mm, origin the board's lower-left, y up), the parts
nearest each end and a suggested layer: on cs_io L3 (the 4-layer board's power and signal layer, nearly empty); on
cs_core the inner signal layer that fits the run's direction (L3 horizontal, L4 vertical; each at most 15 % wrong
way), or L1 when both ends are within 3 mm. Also the DRC errors still on the board. Writes <board dir>/HAND_FINISH.md.
Run with KiCad's python:  python hand_finish.py <board dir> <board name>   (the finish stage runs it)"""
import collections
import json
import math
import os
import re
import subprocess
import sys
import tempfile

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board                                    # noqa: E402
import placement as PL                                        # noqa: E402
import toolpaths                                              # noqa: E402

BX0, BY0 = 20.0, 20.0
TO = pcbnew.ToMM


def board_frame(x, y):
    return round(x - BX0, 2), round(BY0 + PL.H - y, 2)


def nearest(b, x, y, k=2):
    d = []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            px, py = TO(p.GetPosition().x), TO(p.GetPosition().y)
            d.append((math.hypot(px - x, py - y), f"{fp.GetReference()}.{p.GetNumber()}"))
    d.sort()
    out = []
    for dist, name in d:
        if name.split(".")[0] not in [o.split(".")[0] for o in out]:
            out.append(name)
        if len(out) == k:
            break
    return out


_BD = {}


def bd_of(name):
    return _BD.get(name)


def _cfg(bd):
    import board_cfg
    return board_cfg.load(bd or os.environ.get("PCB_PROJECT") or ".")


def layer_hint(name, a, c, names):
    dx, dy = abs(a[0] - c[0]), abs(a[1] - c[1])
    hint = _cfg(bd_of(name)).get("HAND_FINISH_LAYER")    # board.py: one layer for every leftover (e.g. a near-empty L3)
    if hint:
        return hint
    if math.hypot(dx, dy) < 3.0:
        return "L1 (short: stay on the parts layer)"
    want = "horizontal" if dx >= dy else "vertical"
    if hasattr(PL, "stack"):
        # the board's own stack (cs_ptz, 4 layers: L3 In2.Cu vertical, L4 B.Cu the other way; the fixed text below named
        # an In3.Cu it doesn't have): a routing layer set to the run's direction, else one with none set (the bottom,
        # which then runs the other way to the layer above it)
        st = PL.stack()
        dirs = st.get("direction", {})
        inner = [l for l in st.get("route_layers", ()) if l != "F.Cu"]
        pick = next((l for l in inner if dirs.get(l) == want), None) or next((l for l in inner if l not in dirs), None)
        if pick:
            return f"{st['names'].get(st['canon'][pick], pick)} ({pick}, {dirs.get(pick, want)}): vias at both ends"
    return ("L3 (In2.Cu, horizontal)" if want == "horizontal" else "L4 (In3.Cu, vertical)") + ": vias at both ends"


def main(bd, name):
    _BD[name] = bd
    pcb = os.path.join(bd, f"{name}.kicad_pcb")
    rep = os.path.join(tempfile.mkdtemp(prefix="hand_finish_"), "drc.json")
    subprocess.run([toolpaths.kicad_cli(), "pcb", "drc", "--format", "json", "--severity-all", "-o", rep, pcb],
                   capture_output=True, text=True)
    j = json.load(open(rep, encoding="utf-8"))
    b = load_board(pcb)
    names = {b.GetLayerName(l): l for l in b.GetEnabledLayers().CuStack()}
    rows = []
    for u in j["unconnected_items"]:
        its = u["items"]
        m = re.search(r"\[([^\]]*)\]", its[0]["description"])
        net = m.group(1) if m else "?"
        a = (its[0]["pos"]["x"], its[0]["pos"]["y"])
        c = (its[1]["pos"]["x"], its[1]["pos"]["y"]) if len(its) > 1 else a
        rows.append((net, its, a, c))
    rows.sort(key=lambda r: (r[0], r[2]))
    pend = os.path.join(bd, "route", "PENDING.txt")
    out = [f"# {name}: connections left for hand-finishing", "",
           f"Board `{name}.kicad_pcb`. {len(rows)} open connection(s) after the routing stage (scripted lines, Freerouting, "
           "the A* finish). Positions: KiCad page mm, and board frame mm (origin at the board's lower-left corner, y up).",
           "Route each in KiCad (interactive router, push and shove), keep its net class width and clearance, then rerun "
           "the finish stage, `python pipeline/pcb.py <board dir> finish` (DRC 0 / 0, power gate, layer rules).",
           "Before routing, set KiCad's grid to 0.1 mm with fast grids of 0.05 and 0.025 mm (Alt+1, Alt+2); the 0.5 mm "
           "default doesn't match the parts. It is a KiCad-wide preference, set once per PC (playbook docs/01 section 0).", ""]
    if os.path.exists(pend):
        out += [f"**{open(pend, encoding='utf-8').read().strip()}.**", ""]
    out += ["| # | Net | From | To | Board frame (from -> to) | Near | Suggested layer |", "|---|---|---|---|---|---|---|"]
    for k, (net, its, a, c) in enumerate(rows, 1):
        fa, fc = board_frame(*a), board_frame(*c)
        near = ", ".join(sorted(set(nearest(b, *a) + nearest(b, *c))))
        desc = lambda i: its[i]["description"].replace("|", "/")[:60] if i < len(its) else "-"
        out.append(f"| {k} | {net} | {desc(0)} | {desc(1)} | ({fa[0]}, {fa[1]}) -> ({fc[0]}, {fc[1]}) | {near} | "
                   f"{layer_hint(name, a, c, names)} |")
    # a zone-to-zone row is a pour piece the stitching could not tie (DRC gives the zone's anchor, not the piece): name
    # the GND pads each such piece holds (gnd_pour's groups, fill pieces with no pad are islands the fill drops)
    if any(r[1][0]["description"].startswith("Zone") and r[1][-1]["description"].startswith("Zone") for r in rows):
        import gnd_pour as GP
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        gs = GP.groups(b, "GND")
        out += ["", "## GND pour pieces not tied to the plane (the 'Zone -> Zone' rows above)", "",
                "Each holds GND pads with no via (fan-out found no room): give each piece a GND via (0.45/0.2) or a short "
                "track to a GND via. Pads in each piece, board frame mm:", ""]
        for g in gs[1:]:
            pads = [(TO(bb.GetCenter().x), TO(bb.GetCenter().y)) for kind, lays, bb in g if kind == "pad"]
            if pads:
                out.append("- " + ", ".join(f"{'/'.join(nearest(b, x, y, 1))} at {board_frame(x, y)}" for x, y in pads))
    err = [v for v in j["violations"] if v["severity"] == "error"]
    out += ["", f"## DRC errors still on the board: {len(err)}", ""]
    for v in err:
        out.append(f"- {v['type']}: " + " / ".join(i["description"][:60] for i in v["items"]) +
                   f" at ({board_frame(v['items'][0]['pos']['x'], v['items'][0]['pos']['y'])})")
    # list 15: the other finish gates that fail (route/gates.json from finish_gates.sh), with what they found
    gj = os.path.join(bd, "route", "gates.json")
    if os.path.exists(gj):
        g = json.load(open(gj, encoding="utf-8"))
        bad = [k for k, v in g["gates"].items() if not v and not k.startswith("DRC")]
        if bad:
            out += ["", "## Other finish gates that fail", ""]
            for k in bad:
                out.append(f"- {k}")
                if k.startswith("power gate"):
                    pg = os.path.join(bd, "route", "power_gate.txt")
                    for ln in (open(pg, encoding="utf-8") if os.path.exists(pg) else []):
                        if ln.rstrip().endswith("FAIL") or "FAIL " in ln:
                            out.append(f"  - {ln.strip()[:200]}")
                if k.startswith("keep-outs"):
                    kj = os.path.join(bd, "route", "keepout_boxes.json")
                    v = json.load(open(kj, encoding="utf-8")).get("violations", []) if os.path.exists(kj) else []
                    for n, c in collections.Counter((x["net"], x["kind"], x.get("layer", "")) for x in v).most_common():
                        first = next(x for x in v if (x["net"], x["kind"], x.get("layer", "")) == n)
                        out.append(f"  - {n[0]} {n[1]} x{c} {n[2]} near ({first['x']:.2f}, {first['y']:.2f}) (board frame)")
    by_net = collections.Counter(r[0] for r in rows)
    out += ["", "## By net", ""] + [f"- {n}: {c}" for n, c in by_net.most_common()]
    open(os.path.join(bd, "HAND_FINISH.md"), "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
    print(f"hand finish: {len(rows)} open connection(s), {len(err)} DRC error(s) -> {os.path.join(bd, 'HAND_FINISH.md')}")


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]), sys.argv[2])
