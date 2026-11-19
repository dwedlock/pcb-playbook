"""Routed-board checkpoint numbers for the board being built (for the owner's review): DRC errors by type, unconnected items by kind
(signal / rail / GND), copper direction per layer (L3 must be horizontal, L4 vertical; wrong-way share <= 15 %, playbook
docs/08 section 4), via count, and for every supply rail the narrowest track it uses and its total track length.
Writes route/ROUTE_REPORT.md and prints it. Run with KiCad's python after the route stage."""
import collections
import json
import math
import os
import re
import subprocess
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board
import placement as PL
import netnames as NN

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)
PCB = os.environ.get("PCB_FILE", os.path.join(PRJ, f"{BC.NAME}.kicad_pcb"))
import toolpaths                              # noqa: E402  (list 9 item 22: tool paths from the environment)
CLI = toolpaths.kicad_cli()
OUT = os.path.join(PRJ, "route", "ROUTE_REPORT.md")
RAILS = set(PL.NETCLASSES.get("HighCurrent", {}).get("nets", [])) | set(PL.NETCLASSES.get("Power", {}).get("nets", []))
WRONG_MAX = 15.0
TO = pcbnew.ToMM


def layer_dirs(b):
    """{layer name: [horizontal, vertical, diagonal mm]} of the board's tracks."""
    lay = collections.defaultdict(lambda: [0.0, 0.0, 0.0])
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            continue
        dx, dy = abs(TO(t.GetEnd().x - t.GetStart().x)), abs(TO(t.GetEnd().y - t.GetStart().y))
        lay[b.GetLayerName(t.GetLayer())][0 if dy < 0.01 else 1 if dx < 0.01 else 2] += math.hypot(dx, dy)
    return lay


def wrong_way(h, v, d, name):
    """The wrong-way share (%) of a layer's copper: an *_Signal_H layer's vertical and diagonal, an *_Signal_V layer's
    horizontal and diagonal; None for the other layers (the outer two, planes, islands)."""
    tot = h + v + d or 1
    if name.endswith("_Signal_H"):
        return (v + d) / tot * 100
    if name.endswith("_Signal_V"):
        return (h + d) / tot * 100
    return None


def drc():
    tmp = os.path.join(PRJ, "route", "drc_report.json")
    subprocess.run([CLI, "pcb", "drc", "--format", "json", "--severity-all", "-o", tmp, PCB], capture_output=True)
    return json.load(open(tmp, encoding="utf-8"))


def main():
    j = drc()
    errs = collections.Counter(v["type"] for v in j["violations"] if v["severity"] == "error")
    unc = collections.Counter()
    unc_nets = collections.Counter()
    for u in j.get("unconnected_items", []):
        m = re.search(r"\[([^\]]*)\]", u["items"][0]["description"])
        n = NN.bare(m.group(1) if m else "")
        kind = "GND" if n == "GND" else "rail" if n in RAILS else "signal"
        unc[kind] += 1
        unc_nets[n] += 1
    b = load_board(PCB)
    lay = layer_dirs(b)                                         # H, V, diagonal mm
    vias = 0
    rail_min = {}
    rail_len = collections.Counter()
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            vias += 1
            continue
        L = math.hypot(TO(t.GetEnd().x - t.GetStart().x), TO(t.GetEnd().y - t.GetStart().y))
        n = NN.bare(t.GetNetname())
        if n in RAILS and n != "GND":
            w = TO(t.GetWidth())
            rail_min[n] = min(rail_min.get(n, 9), w)
            rail_len[n] += L
    fast = set(PL.NETCLASSES.get("HighSpeed", {}).get("nets", [])) | set(PL.NETCLASSES.get("USB90", {}).get("nets", []))
    fast_l8 = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetLayer() == pcbnew.B_Cu
               and NN.bare(t.GetNetname()) in fast and TO(t.GetLength()) > 2.5]
    lines = [f"# {BC.NAME} routed-board checkpoint", "",
             f"Board: `{os.path.basename(PCB)}`. Regenerate: `python pipeline/pcb.py <board dir> route`.", "",
             "## DRC", "", f"- errors: {dict(errs) or 'none'}",
             f"- unconnected: {dict(unc) or 'none'} (total {sum(unc.values())})", ""]
    if unc_nets:
        lines += ["Open connections by net (top 25): " + ", ".join(f"{n} {c}" for n, c in unc_nets.most_common(25)), ""]
    lines += ["## Layer directions (*_Signal_H horizontal, *_Signal_V vertical; wrong way = other direction + diagonal)", "",
              "| Layer | horizontal mm | vertical mm | diagonal mm | wrong way |", "|---|---|---|---|---|"]
    ok = True
    for name in sorted(lay):
        h, v, d = lay[name]
        w = wrong_way(h, v, d, name)
        if w is not None and w > WRONG_MAX:
            ok = False
        lines.append(f"| {name} | {h:.0f} | {v:.0f} | {d:.0f} | {'-' if w is None else f'{w:.0f} %'} |")
    lines += ["", f"Direction rule (<= {WRONG_MAX:.0f} % wrong way on every inner signal layer): **{'PASS' if ok else 'FAIL'}**", "",
              f"Fast nets on L8 (L7 island gaps; pad-to-via stubs <= 2.5 mm allowed): **{len(fast_l8)} segments "
              f"({'PASS' if not fast_l8 else 'FAIL: ' + ', '.join(sorted({NN.bare(t.GetNetname()) for t in fast_l8}))})**", "",
              f"## Vias: {vias}", "", "## Supply rail tracks (narrowest width, total length)", "",
              "| Rail | min width mm | track length mm |", "|---|---|---|"]
    for n in sorted(rail_min):
        lines.append(f"| {n} | {rail_min[n]:.2f} | {rail_len[n]:.0f} |")
    txt = "\n".join(lines) + "\n"
    open(OUT, "w", encoding="utf-8").write(txt)
    print(txt)


if __name__ == "__main__":
    main()
