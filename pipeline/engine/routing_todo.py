"""The open connections left after the routing pipeline, for the owner to finish by hand in KiCad (the owner 2026-10-11: "I can
finish any links that you haven't"). Reads KiCad's DRC of the routed board and writes ROUTING_TODO.md: every unconnected
pair with net, both ends (part.pad or track/via), board-frame position (mm, origin bottom-left, y up - as in the gate
renders) and length, grouped into 15 mm board areas, plus the DRC errors to clear. Run with any python after DRC
(route_report.py writes route/drc_report.json)."""
import collections
import json
import math
import os
import re
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import netnames as NN  # noqa: E402
import placement as PL  # noqa: E402

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DRC = os.path.join(PRJ, "route", "drc_report.json")
OUT = os.path.join(PRJ, "ROUTING_TODO.md")
BX0, BY0, H = 20.0, 20.0, PL.H          # was 76.0 (the 90 x 76 board)
CELL = 15.0


def end(item):
    d = item["description"]
    m = re.search(r"Pad (\S+) \[[^\]]*\] of (\S+) on (\S+)", d)
    if m:
        return f"{m.group(2)}.{m.group(1)} ({m.group(3).split('_')[0]})"
    m = re.search(r"^Zone '([^']*)'", d)
    if m:
        return f"pour/plane {m.group(1)}"
    m = re.search(r"^(Track|Via) \[[^\]]*\] on (\S+)", d)
    return f"{m.group(1).lower()} ({m.group(2).split('_')[0]})" if m else d[:40]


def main():
    j = json.load(open(DRC, encoding="utf-8"))
    rows = []
    for u in j.get("unconnected_items", []):
        its = u["items"]
        net = NN.bare((re.search(r"\[([^\]]*)\]", its[0]["description"]) or [None, "?"])[1])
        (ax, ay), (cx, cy) = [(i["pos"]["x"] - BX0, H - (i["pos"]["y"] - BY0)) for i in its[:2]] if len(its) > 1 else \
            [(its[0]["pos"]["x"] - BX0, H - (its[0]["pos"]["y"] - BY0))] * 2
        rows.append(dict(net=net, a=end(its[0]), b=end(its[1]) if len(its) > 1 else "-", ax=ax, ay=ay, cx=cx, cy=cy,
                         L=math.hypot(cx - ax, cy - ay)))
    areas = collections.defaultdict(list)
    for r in rows:
        mx, my = (r["ax"] + r["cx"]) / 2, (r["ay"] + r["cy"]) / 2
        areas[(int(mx // CELL), int(my // CELL))].append(r)
    errs = [v for v in j["violations"] if v["severity"] == "error"]
    import board_cfg as BC
    out = [f"# {BC.NAME}: connections left for hand routing", "",
           f"{len(rows)} open connections, {len(errs)} DRC errors (from the last pipeline run). Positions are board mm, "
           "origin bottom-left, y up (KiCad shows them as X = 20 + x, Y = 96 - y).", "",
           "After routing them in KiCad: save, then `python pipeline/pcb.py <board dir> capture` (or tell Claude "
           "\"capture\") so the next pipeline run keeps your copper.", "",
           "Rows between two 'pour/plane' ends are pour islands not tied to their plane (the position shown is the zone's "
           "anchor, not the island): a stitching via or a short track from the island to its plane fixes each; KiCad "
           "highlights them with the ratsnest.", ""]
    for (ix, iy) in sorted(areas, key=lambda k: (-k[1], k[0])):
        rs = sorted(areas[(ix, iy)], key=lambda r: (r["net"], r["L"]))
        out += [f"## Area x {ix * CELL:.0f}-{(ix + 1) * CELL:.0f}, y {iy * CELL:.0f}-{(iy + 1) * CELL:.0f} mm ({len(rs)})", "",
                "| net | from | to | from (x,y) | length mm |", "|---|---|---|---|---|"]
        out += [f"| {r['net']} | {r['a']} | {r['b']} | {r['ax']:.1f}, {r['ay']:.1f} | {r['L']:.1f} |" for r in rs]
        out.append("")
    out += ["## DRC errors", "", "| type | items | at (x,y) |", "|---|---|---|"]
    for v in errs:
        p = v["items"][0]["pos"]
        out.append(f"| {v['type']} | {' / '.join(i['description'][:45] for i in v['items'])} | "
                   f"{p['x'] - BX0:.1f}, {H - (p['y'] - BY0):.1f} |")
    open(OUT, "w", encoding="utf-8").write("\n".join(out) + "\n")
    print(f"wrote {OUT}: {len(rows)} open, {len(errs)} DRC errors, {len(areas)} areas")


if __name__ == "__main__":
    main()
