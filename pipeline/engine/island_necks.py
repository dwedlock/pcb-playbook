"""Gate B check: power islands keep their width (the owner 2026-10-19 on cs_core: "power islands must fill and keep full
width"; 2026-10-31 on cs_probe: the TVS D4's four GND vias sat in a row across the PT_VOUT island on L5, their
clearances overlapped, and the island's far end hung on two 0.35 to 0.7 mm necks. The fill was one piece, so DRC and
the power gate both passed it).

For every island on the inner power layer (stack()["power"]; one zone piece per rail, GND and the background fill
stack()["power_fill"] left out), the island's own current items (its net's vias and through-hole pads touching the
piece) are grouped by the fill's erosion at a growing width w (0.10, 0.15, ... mm): the island's neck is the first w
at which those items fall into two or more groups, i.e. the narrowest copper that some of them reach the rest through.
A neck under board.ISLAND_NECK_MM (default 1.0 mm) fails, with its place, the items on the cut-off side and the other
nets' vias and pads round it (usually the cause: a fan-out via row, a signal via between two pads, an island tail).

board.ISLAND_NECK_ACCEPT = [(net, x, y, "reason")] (board frame mm, within 1 mm) accepts a neck: only on the owner's
decision, never added by an agent to get a gate through.

Writes gateB/island_necks.json (gate_b_record check "island_necks") and gateB/island_necks.png (a tile per neck).
Run with KiCad's python:  run.py island_necks [board.kicad_pcb]"""
import json
import math
import os
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import board_cfg as BC                                         # noqa: E402
import netnames as NN                                          # noqa: E402
import power_patch as PP                                       # noqa: E402
import power_stage as PS                                       # noqa: E402
from kio import load_board                                     # noqa: E402

TO, MM = pcbnew.ToMM, pcbnew.FromMM
NECK_MM = 1.0          # board.ISLAND_NECK_MM overrides
STEP = 0.05            # mm: erosion width step
W0 = 0.10              # mm: first erosion width
NEAR = 1.0             # mm: items round a neck listed as its likely cause (plus half the neck)
ACCEPT_R = 1.0         # mm: an ISLAND_NECK_ACCEPT entry covers a neck this close
ERR = MM(0.005)


def frame(x, y):
    """KiCad page mm -> board frame mm (origin bottom-left, y up)."""
    return round(x - PS.BX0, 3), round(PS.BY0 + PS.H - y, 3)


def _eroded(piece, w):
    e = pcbnew.SHAPE_POLY_SET(piece)
    e.Unfracture()                     # a filled zone is stored fractured (holes slit open): erode the true shape
    e.Deflate(MM(w / 2), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, ERR)
    return e


def _groups(piece, items, w):
    """(eroded set, {eroded outline index: [items]}): each item joins the eroded part it sits in or nearest to."""
    e = _eroded(piece, w)
    g = {}
    if e.OutlineCount() == 0:
        return e, g
    for it in items:
        pos = it["pos"]
        k = min(range(e.OutlineCount()),
                key=lambda i: 0 if e.Outline(i).PointInside(pos) else e.Outline(i).SquaredDistance(pos))
        g.setdefault(k, []).append(it)
    return e, g


def _closest(a, b):
    """Closest points of two SHAPE_LINE_CHAINs (mm): each one's vertices against every segment of the other (long
    straight edges have vertices only at their ends), as the pair's midpoint and distance."""
    best = None
    for p, q in ((a, b), (b, a)):
        for i in range(p.PointCount()):
            v = p.CPoint(i)
            for j in range(q.PointCount()):              # every segment, the closing one too
                sg = pcbnew.SEG(q.CPoint(j), q.CPoint((j + 1) % q.PointCount()))
                n = sg.NearestPoint(v)
                d = (v - n).EuclideanNorm()
                if best is None or d < best[0]:
                    best = (d, (TO(v.x) + TO(n.x)) / 2, (TO(v.y) + TO(n.y)) / 2)
    return best[1], best[2], TO(best[0])


def islands(b):
    """[(bare net, piece SHAPE_POLY_SET)] of the power layer's islands."""
    st = PP.stack()
    pw = st.get("power")
    if pw is None:
        return []
    skip = {"GND", NN.bare(st.get("power_fill") or "")} | {NN.bare(n) for n in BC.get("ISLAND_NECK_SKIP", ())}
    out = []
    for z in b.Zones():
        if z.GetIsRuleArea() or not z.IsOnLayer(pw) or not z.GetNetname() or NN.bare(z.GetNetname()) in skip:
            continue
        fp = z.GetFilledPolysList(pw)
        for i in range(fp.OutlineCount()):
            one = pcbnew.SHAPE_POLY_SET()
            one.AddOutline(fp.Outline(i))
            for h in range(fp.HoleCount(i)):
                one.AddHole(fp.Hole(i, h))
            out.append((NN.bare(z.GetNetname()), one))
    return out


def items_of(b, pw):
    """Every via and every through-hole pad on the power layer: dict(net, name, pos, r mm)."""
    out = []
    for v in b.GetTracks():
        if v.GetClass() == "PCB_VIA":
            out.append(dict(net=NN.bare(v.GetNetname()), name=f"via {TO(v.GetWidth(pcbnew.F_Cu)):.2f}/{TO(v.GetDrill()):.2f}",
                            pos=v.GetPosition(), r=TO(v.GetWidth(pcbnew.F_Cu)) / 2))
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.HasHole() and p.IsOnLayer(pw):
                s = p.GetSize(pw)
                out.append(dict(net=NN.bare(p.GetNetname()), name=f"{fp.GetReference()}.{p.GetNumber()}",
                                pos=p.GetPosition(), r=TO(max(s.x, s.y)) / 2))
    return out


def find_necks(b, limit):
    st = PP.stack()
    pw = st.get("power")
    if pw is None:                    # no power plane layer (NAV54L's 4-layer io4 stack): no islands to neck
        return [], 0
    allit = items_of(b, pw)
    necks, checked = [], 0
    for net, piece in islands(b):
        own = [it for it in allit if it["net"] == net and piece.Collide(it["pos"], MM(it["r"]))]
        if len(own) < 2:
            continue
        checked += 1
        w = W0
        while w < limit - 1e-9:
            e, g = _groups(piece, own, w)
            if not g:
                break                                     # the whole island is narrower than w: a strip, see below
            if len(g) > 1:
                parts = sorted(g.items(), key=lambda kv: len(kv[1]))
                k_cut, cut = parts[0]
                # the neck next to the cut-off side: its nearest other eroded part, with items or not
                x, y, _ = min((_closest(e.Outline(k_cut), e.Outline(k)) for k in range(e.OutlineCount()) if k != k_cut),
                              key=lambda t: t[2])
                r = w / 2 + NEAR
                cause = sorted({it["name"] + f" {it['net']} at {frame(TO(it['pos'].x), TO(it['pos'].y))}" for it in allit if it["net"] != net and
                                math.hypot(TO(it["pos"].x) - x, TO(it["pos"].y) - y) < r + it["r"]})
                necks.append(dict(net=net, neck_mm=round(w, 2), x=frame(x, y)[0], y=frame(x, y)[1], kx=round(x, 3),
                                  ky=round(y, 3), cut_off=[f"{it['name']} at {frame(TO(it['pos'].x), TO(it['pos'].y))}"
                                                           for it in cut],
                                  items=len(own), near=cause))
                break
            w = round(w + STEP, 3)
        else:
            continue
        if not g and w < limit:                           # every item lost at once: the island is a strip under limit
            cx = sum(TO(it["pos"].x) for it in own) / len(own)
            cy = sum(TO(it["pos"].y) for it in own) / len(own)
            necks.append(dict(net=net, neck_mm=round(w, 2), x=frame(cx, cy)[0], y=frame(cx, cy)[1], kx=round(cx, 3),
                              ky=round(cy, 3), cut_off=["the whole island (a strip narrower than the limit)"],
                              items=len(own), near=[]))
    return necks, checked


def accepted(n):
    for e in BC.get("ISLAND_NECK_ACCEPT", ()):
        net, x, y, why = e
        if NN.bare(net) == n["net"] and math.hypot(x - n["x"], y - n["y"]) <= ACCEPT_R:
            return why
    return None


def draw(b, necks, path, R=3.0, K=60):
    """One tile per neck: the power layer round it, the island's net red, other islands pale, its vias yellow, GND
    green, other nets blue, the neck circled."""
    pw = PP.stack().get("power")
    if not necks or pw is None:       # nothing to draw (and no power layer on io4 boards: items_of would crash)
        return False
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return False
    allit = items_of(b, pw)
    tiles = []
    for n in necks:
        x, y = n["kx"], n["ky"]
        im = Image.new("RGB", (int(2 * R * K), int(2 * R * K) + 18), "white")
        d = ImageDraw.Draw(im)

        def T(px, py):
            return (px - x + R) * K, (py - y + R) * K + 18
        for z in b.Zones():
            if z.GetIsRuleArea() or not z.IsOnLayer(pw):
                continue
            fp = z.GetFilledPolysList(pw)
            col = (200, 80, 80) if NN.bare(z.GetNetname()) == n["net"] else (228, 210, 210)
            for i in range(fp.OutlineCount()):
                o = fp.Outline(i)
                d.polygon([T(TO(o.CPoint(k).x), TO(o.CPoint(k).y)) for k in range(o.PointCount())], fill=col)
                for h in range(fp.HoleCount(i)):
                    o = fp.Hole(i, h)
                    d.polygon([T(TO(o.CPoint(k).x), TO(o.CPoint(k).y)) for k in range(o.PointCount())], fill="white")
        for it in allit:
            vx, vy, r = TO(it["pos"].x), TO(it["pos"].y), it["r"]
            if abs(vx - x) < R + 1 and abs(vy - y) < R + 1:
                c = (40, 160, 40) if it["net"] == "GND" else (230, 200, 0) if it["net"] == n["net"] else (60, 90, 220)
                d.ellipse([T(vx - r, vy - r), T(vx + r, vy + r)], fill=c, outline="black")
        q = max(n["neck_mm"], 0.4)
        d.ellipse([T(x - q, y - q), T(x + q, y + q)], outline=(0, 0, 0), width=3)
        d.text((4, 3), f"{n['net']} neck {n['neck_mm']} mm at ({n['x']}, {n['y']})", fill="black")
        tiles.append(im)
    if not tiles:
        return False
    cols = min(3, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    w, h = tiles[0].size
    out = Image.new("RGB", (cols * (w + 8), rows * (h + 8)), (150, 150, 150))
    for i, t in enumerate(tiles):
        out.paste(t, ((i % cols) * (w + 8), (i // cols) * (h + 8)))
    out.save(path)
    return True


def main(path):
    import canon
    b = load_board(path)
    limit = float(BC.get("ISLAND_NECK_MM", NECK_MM))
    necks, checked = find_necks(b, limit)
    fails = []
    for n in necks:
        why = accepted(n)
        n["accepted"] = why
        if not why:
            fails.append(n)
    od = os.environ.get("ISLAND_NECK_OUT") or os.path.join(PS.PRJ, "gateB")
    os.makedirs(od, exist_ok=True)
    png = os.path.join(od, "island_necks.png")
    if os.path.exists(png):
        os.remove(png)
    drawn = draw(b, necks, png)
    out = dict(board=PP.BOARD, approval_sha256=canon.approval_hash(path), ok=not fails, limit_mm=limit,
               islands_checked=checked, necks=[{k: v for k, v in n.items() if k not in ("kx", "ky")} for n in necks],
               failed=len(fails), accepted=len(necks) - len(fails), map="island_necks.png" if drawn else None)
    open(os.path.join(od, "island_necks.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(out, indent=1) + "\n")
    print(f"island necks: {checked} islands checked, limit {limit} mm: "
          + ("PASS" if not fails else f"FAIL {len(fails)}") + (f" ({len(necks) - len(fails)} accepted)" if len(necks) > len(fails) else ""))
    for n in necks:
        print(f"  {n['net']}: neck {n['neck_mm']} mm at ({n['x']}, {n['y']}) board mm"
              + (f" ACCEPTED: {n['accepted']}" if n["accepted"] else "")
              + f"; cut off: {n['cut_off'][:3]}; near: {n['near'][:6]}")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(PS.PRJ, f"{PP.BOARD}.kicad_pcb")))
