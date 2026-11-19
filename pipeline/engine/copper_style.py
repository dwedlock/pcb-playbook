"""Copper style gate (the owner, 2026-10-14: L6 power looked messy although DRC, the power gate and the layer rules all passed).
Reads the .kicad_pcb as text (no KiCad needed), so it runs in the cloud and on the PC alike.

    python copper_style.py <board.kicad_pcb> [--layers F.Cu,B.Cu] [--tracks-only B.Cu] [--nets REGEX]
                           [--escape 0.5] [--step 0.3] [--stair 4] [--neck 1.0] [--kinds angle,stair] [--json OUT]
                           [--quiet]

Checked copper: tracks and zones of the supply rails (check_layer_rules.supply_matcher: power net classes plus the rail
name pattern; ground is left out) on --layers ("all": every copper layer of the board), or of the nets matching --nets
instead (--nets . is every net, ground included). FAIL items (exit 1; --kinds keeps only those kinds as FAIL and lists
the rest as notes, so the finish stage can hold every track to H/V/45 without the rail-only width and zone rules):
  angle      a track segment longer than --escape mm that is not horizontal, vertical or 45 degrees: more than 0.5 degree
             off, and its far end more than 0.05 mm off the straight 0/45/90 line (so a long trunk must be truly straight,
             and a short link a few microns off a pad centre passes);
  stair      a staircase: --stair or more consecutive segments of one run, each shorter than --step mm (a router's grid
             steps standing in for a straight line);
  width      a width step inside a run: two segments of different width meeting at a point that is not a via, pad or
             branch, both longer than --neck mm (a pad neck is short, so it passes);
  zone_edge  a zone outline edge longer than --escape mm that is off 0/45/90 degrees the same way;
  duplicate  on a --tracks-only layer: a track lying inside a zone of its own net (the same copper laid twice).
NOTE items (no exit code): tracks inside their own net's zone on the other layers, arcs, and each net's widths per layer.
Positions print in the board frame the gate records use: mm from the outline's lower-left corner, y up."""
import argparse
import json
import math
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_layer_rules as CLR              # noqa: E402
import netnames as NN                         # noqa: E402
import sexp                                   # noqa: E402

ANG_TOL = 0.5          # degrees off the 45-degree grid before a segment or edge counts as off-angle ...
LAT_TOL = 0.05         # ... and mm its far end sits off the straight line (both must be exceeded)
SNAP = 1e-3            # mm: endpoints closer than this are one node


def off_grid(a, b):
    """Degrees between segment a-b and the nearest multiple of 45."""
    ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 45.0
    return min(ang, 45.0 - ang)


def skewed(a, b, escape):
    """True for a segment or edge longer than escape whose direction is visibly off the 0/45/90 grid."""
    d = off_grid(a, b)
    return math.dist(a, b) > escape and d > ANG_TOL and math.dist(a, b) * math.sin(math.radians(d)) > LAT_TOL


def key(p):
    return (round(p[0] / SNAP), round(p[1] / SNAP))


def inside(p, poly):
    """Ray casting; points on an edge count as inside."""
    x, y = p
    n, hit = len(poly), False
    for i in range(n):
        (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % n]
        if min(x0, x1) - SNAP <= x <= max(x0, x1) + SNAP and min(y0, y1) - SNAP <= y <= max(y0, y1) + SNAP:
            cross = (x1 - x0) * (y - y0) - (y1 - y0) * (x - x0)
            if abs(cross) <= SNAP * max(1.0, math.dist((x0, y0), (x1, y1))):
                return True
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            hit = not hit
    return hit


class Copper:
    """Tracks, vias, pads and zones of a .kicad_pcb, with canonical layers and net names (check_layer_rules.Board)."""

    def __init__(self, path):
        self.b = CLR.Board(path)
        t = self.b.tree
        self.tracks, self.arcs, self.vias, self.zones, self.pads = [], [], [], [], defaultdict(set)
        for s in sexp.find(t, "segment"):
            lay = self.b.alias.get(str(sexp.first(s, "layer")[1]))
            if lay:
                self.tracks.append(dict(layer=lay, net=self.b._net(s), a=self.b._xy(s, "start"), b=self.b._xy(s, "end"),
                                        w=float(sexp.first(s, "width")[1])))
        for s in sexp.find(t, "arc"):
            lay = self.b.alias.get(str(sexp.first(s, "layer")[1]))
            if lay and sexp.first(s, "mid") is not None:
                self.arcs.append(dict(layer=lay, net=self.b._net(s), a=self.b._xy(s, "start")))
        for v in sexp.find(t, "via"):
            self.vias.append(dict(net=self.b._net(v), at=self.b._xy(v, "at")))
        for z in sexp.find(t, "zone"):
            if sexp.first(z, "keepout") or sexp.first(z, "rule_area"):
                continue
            net = str(sexp.first(z, "net_name")[1]) if sexp.first(z, "net_name") else self.b._net(z)
            lay = sexp.first(z, "layer") or sexp.first(z, "layers")
            layers = [self.b.alias[str(x)] for x in (lay[1:] if lay else []) if str(x) in self.b.alias]
            poly = sexp.first(z, "polygon")
            pts = CLR.Board._pts(poly) if poly else []
            name = sexp.first(z, "name")
            for l in layers:
                self.zones.append(dict(layer=l, net=net, pts=pts, name=str(name[1]) if name else ""))
        for fp in sexp.find(t, "footprint"):
            at = sexp.first(fp, "at")
            ox, oy = float(at[1]), float(at[2])
            rot = math.radians(float(at[3])) if len(at) > 3 else 0.0
            c, s = math.cos(rot), math.sin(rot)
            for pad in sexp.find(fp, "pad"):
                pa = sexp.first(pad, "at")
                if pa is None:
                    continue
                px, py = float(pa[1]), float(pa[2])
                self.pads[self.b._net(pad)].add(key((ox + px * c + py * s, oy - px * s + py * c)))
        edges = [CLR.Board._xy(g, k) for g in self.b.tree if isinstance(g, list) and g and str(g[0]).startswith("gr_")
                 and sexp.first(g, "layer") and str(sexp.first(g, "layer")[1]) == "Edge.Cuts" for k in ("start", "end")]
        edges = [p for p in edges if p]
        self.x0 = min(p[0] for p in edges) if edges else 0.0
        self.y1 = max(p[1] for p in edges) if edges else 0.0

    def frame(self, p):
        return [round(p[0] - self.x0, 2), round(self.y1 - p[1], 2)]


def runs(segs, stops):
    """Runs of segments joined end to end through points where exactly two segments meet and no via or pad sits."""
    at = defaultdict(list)
    for i, s in enumerate(segs):
        at[key(s["a"])].append(i)
        at[key(s["b"])].append(i)
    through = lambda k: len(at[k]) == 2 and k not in stops
    seen, out = set(), []
    for i in range(len(segs)):
        if i in seen:
            continue
        run, seen_here = [i], {i}
        for end in ("b", "a"):                                  # grow from both ends of segment i
            cur, k = i, key(segs[i][end])
            while through(k):
                nxt = next(j for j in at[k] if j != cur)
                if nxt in seen_here:
                    break
                seen_here.add(nxt)
                run.append(nxt) if end == "b" else run.insert(0, nxt)
                far = "b" if key(segs[nxt]["a"]) == k else "a"
                cur, k = nxt, key(segs[nxt][far])
        seen |= seen_here
        out.append(run)
    return out


KINDS = ("angle", "stair", "width", "zone_edge", "duplicate")


def check(path, layers=("F.Cu", "B.Cu"), tracks_only=("B.Cu",), nets=None, escape=0.5, step=0.3, stair=4, neck=1.0,
          kinds=KINDS):
    cu = Copper(path)
    if "all" in layers:
        layers = tuple(cu.b.copper)
    LNAME = {c: f"L{i + 1}" for i, c in enumerate(cu.b.copper)}      # from the board's own stack (2 or 6 layers)
    supply = CLR.supply_matcher(cu.b)
    want = (lambda n: re.search(nets, NN.bare(n)) is not None) if nets else supply
    rep = dict(board=os.path.basename(path), layers=[LNAME.get(l, l) for l in layers],
               tracks_only=[LNAME.get(l, l) for l in tracks_only],
               limits=dict(escape=escape, step=step, stair=stair, neck=neck, ang_tol=ANG_TOL, lat_tol=LAT_TOL),
               fail=defaultdict(list), note=defaultdict(list), widths={})
    seg_len = lambda s: math.dist(s["a"], s["b"])
    mid = lambda s: ((s["a"][0] + s["b"][0]) / 2, (s["a"][1] + s["b"][1]) / 2)
    groups = defaultdict(list)
    for s in cu.tracks:
        if s["layer"] in layers and want(s["net"]) and seg_len(s) > SNAP:
            groups[(s["layer"], s["net"])].append(s)
    for (layer, net), segs in sorted(groups.items()):
        tag = dict(layer=LNAME.get(layer, layer), net=NN.bare(net))
        rep["widths"].setdefault(tag["layer"], {})[tag["net"]] = sorted({round(s["w"], 3) for s in segs})
        for s in segs:
            if skewed(s["a"], s["b"], escape):
                rep["fail"]["angle"].append(dict(tag, at=cu.frame(s["a"]), to=cu.frame(s["b"]),
                                                 len=round(seg_len(s), 2), w=s["w"], off_deg=round(off_grid(s["a"], s["b"]), 1)))
        stops = {key(v["at"]) for v in cu.vias if v["net"] == net} | cu.pads.get(net, set())
        for run in runs(segs, stops):
            short = 0
            for n, i in enumerate(run + [None]):
                if i is not None and seg_len(segs[i]) < step:
                    short += 1
                    continue
                if short >= stair:
                    first = segs[run[n - short]]
                    rep["fail"]["stair"].append(dict(tag, at=cu.frame(first["a"]), segments=short,
                                                     len=round(sum(seg_len(segs[j]) for j in run[n - short:n]), 2)))
                short = 0
            for i, j in zip(run, run[1:]):
                p, q = segs[i], segs[j]
                if abs(p["w"] - q["w"]) > 1e-4 and seg_len(p) > neck and seg_len(q) > neck:
                    shared = {key(p["a"]), key(p["b"])} & {key(q["a"]), key(q["b"])}
                    pt = p["a"] if key(p["a"]) in shared else p["b"]
                    rep["fail"]["width"].append(dict(tag, at=cu.frame(pt), widths=[p["w"], q["w"]]))
        own = [z for z in cu.zones if z["layer"] == layer and z["net"] == net and len(z["pts"]) >= 3]
        dup = [s for s in segs if any(all(inside(p, z["pts"]) for p in (s["a"], s["b"], mid(s))) for z in own)]
        if dup:
            item = dict(tag, segments=len(dup), len=round(sum(seg_len(s) for s in dup), 1), at=cu.frame(dup[0]["a"]))
            rep["fail" if layer in tracks_only else "note"]["duplicate"].append(item)
    for z in cu.zones:
        if z["layer"] in layers and want(z["net"]) and len(z["pts"]) >= 3:
            pts = z["pts"]
            bad = [(a, b) for a, b in zip(pts, pts[1:] + pts[:1]) if skewed(a, b, escape)]
            if bad:
                rep["fail"]["zone_edge"].append(dict(layer=LNAME.get(z["layer"], z["layer"]), net=NN.bare(z["net"]),
                                                     zone=z["name"], edges=len(bad), at=cu.frame(bad[0][0]),
                                                     longest=round(max(math.dist(a, b) for a, b in bad), 1)))
    arcs = [a for a in cu.arcs if a["layer"] in layers and want(a["net"])]
    if arcs:
        rep["note"]["arc"].append(dict(count=len(arcs)))
    for kind in [k for k in rep["fail"] if k not in kinds]:
        rep["note"][kind] += rep["fail"].pop(kind)
    rep["fail"], rep["note"] = dict(rep["fail"]), dict(rep["note"])
    rep["kinds"] = list(kinds)
    rep["result"] = "FAIL" if any(rep["fail"].values()) else "PASS"
    return rep


def summary(rep):
    lines = [f"COPPER STYLE {rep['result']}: {rep['board']}, layers {','.join(rep['layers'])}, "
             f"tracks only on {','.join(rep['tracks_only']) or 'none'}"]
    for kind in rep.get("kinds", KINDS):
        items = rep["fail"].get(kind, [])
        per = defaultdict(int)
        for it in items:
            per[f"{it['layer']} {it['net']}"] += 1
        lines.append(f"  {kind:<9} {len(items):>4}" + ("  (" + ", ".join(f"{k} {v}" for k, v in sorted(per.items())) + ")"
                                                       if per else ""))
    for kind, items in rep["note"].items():
        lines.append(f"  note {kind}: " + (f"{len(items)}, first " if len(items) > 6 else "") +
                     "; ".join(f"{it.get('layer', '')} {it.get('net', '')} "
                               f"{it.get('len', it.get('count', ''))}".strip() for it in items[:6]))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("board")
    ap.add_argument("--layers", default="F.Cu,B.Cu")
    ap.add_argument("--tracks-only", default="B.Cu", help="layers where a rail is laid as tracks only ('' for none)")
    ap.add_argument("--nets", help="regex on the bare net name, instead of the supply rails")
    ap.add_argument("--escape", type=float, default=0.5)
    ap.add_argument("--step", type=float, default=0.3)
    ap.add_argument("--stair", type=int, default=4)
    ap.add_argument("--neck", type=float, default=1.0)
    ap.add_argument("--kinds", default=",".join(KINDS), help="the item kinds that FAIL; the rest are notes")
    ap.add_argument("--json")
    ap.add_argument("--quiet", action="store_true", help="summary only, no item list")
    a = ap.parse_args(argv)
    split = lambda s: tuple(x for x in s.split(",") if x)
    rep = check(a.board, split(a.layers), split(a.tracks_only), a.nets, a.escape, a.step, a.stair, a.neck, split(a.kinds))
    print(summary(rep))
    if not a.quiet:
        for kind, items in rep["fail"].items():
            for it in items:
                print(f"  {kind}: " + ", ".join(f"{k}={v}" for k, v in it.items()))
    if a.json:
        import canon                          # the gate B record ties this report to the board it checked (pipeline)
        rep = dict(rep, board=os.environ.get("PCB_LIB") or os.path.splitext(os.path.basename(a.board))[0],
                   approval_sha256=canon.approval_hash(a.board),
                   args=dict(layers=a.layers, tracks_only=a.tracks_only, nets=a.nets, escape=a.escape, step=a.step,
                             stair=a.stair, neck=a.neck, kinds=a.kinds))
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rep, f, indent=1)
    return 1 if rep["result"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
