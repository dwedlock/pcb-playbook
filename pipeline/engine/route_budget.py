"""Routing budget from the placement (gate A): will the signals fit, and does every IC have room to fan out?

Two estimates, both from pad positions alone, so they run the moment parts are placed (before any copper):

1. Wiring demand map (RUDY, rectangular uniform wire density): each signal net spreads its Steiner-corrected
   half-perimeter wire length evenly over its bounding box, split into a horizontal and a vertical part. The demand
   per mm2 is compared with what the signal layers carry in that direction (layers x ROUTE_UTIL / track pitch), less
   the room the fan-out vias take. A smoothed ratio above 1 is where an autorouter leaves opens.
2. Fan-out budget per IC (5 or more pads): every signal pad of the IC needs one via within FANOUT_MM of its pad
   outline (engineers fan out every IC first). Via sites are packed on a grid in the space no pad of any part uses
   (vias go through every layer), each site counted for the nearest IC only, and compared with the IC's signal pads.

The board-size answer: wire density scales as 1 / s when the placement is spread by a linear factor s (net boxes
grow by s, area by s squared), so the board needs about s = (95th percentile smoothed ratio) / 1.0 in each
direction, and the fan-out budget says which ICs need their neighbours moved away regardless.

    PCB_PROJECT=<board> python run.py route_budget <board.kicad_pcb> [--opens drc.json] [--out dir]

Writes <out>/route_budget.json and route_budget.png (demand ratio map, IC fan-out boxes coloured by budget, and the
open connections of a routing run when --opens is given). KiCad page coordinates (mm, y down) inside; the report
gives the board frame (x - origin, origin_y - y) the board's other reports use.
board.py: ROUTE_BUDGET {util, pitch, fanout_mm, site_pitch, outer_weight, ratio_limit, fanout_limit}."""
import argparse
import json
import math
import os

import numpy as np
import pcbnew
from PIL import Image, ImageDraw

import board_cfg as BC
import netnames as NN
from kio import load_board

TO = pcbnew.ToMM
CFG = dict(util=0.5, pitch=0.28, fanout_mm=2.5, site_pitch=0.65, outer_weight=0.3, ratio_limit=1.0,
           fanout_limit=1.3, cell=0.25, smooth_mm=3.0)
CFG.update(BC.get("ROUTE_BUDGET", {}) or {})


def power_nets():
    try:
        import placement as PL
        nc = PL.NETCLASSES
    except Exception:
        nc = {}
    s = set(nc.get("HighCurrent", {}).get("nets", [])) | set(nc.get("Power", {}).get("nets", []))
    return {NN.bare(n) for n in s} | {NN.bare(n) for n in BC.get("POWER_NETS_EXTRA", ())}


def steiner_q(n):
    """Wire length of a rectilinear Steiner tree over the half-perimeter of the box (Cheng's table, interpolated)."""
    t = [(1, 1.0), (3, 1.0), (4, 1.08), (5, 1.15), (6, 1.22), (8, 1.34), (10, 1.45), (15, 1.69), (20, 1.89),
         (30, 2.23), (50, 2.79)]
    for (a, qa), (b, qb) in zip(t, t[1:]):
        if n <= b:
            return qa + (qb - qa) * (n - a) / (b - a)
    return 2.79 + 0.02 * (n - 50)


def layers(b):
    """(H layers, V layers, outer layers) among the signal copper layers, by name (_H / _V); plane layers (GND, power)
    are left out, unless the name also says SIGNAL (a power layer that carries signals, such as L3_Power_Signal)."""
    h, v, o = [], [], []
    for lid in b.GetEnabledLayers().CuStack():
        nm = b.GetLayerName(lid)
        u = nm.upper()
        if lid in (pcbnew.F_Cu, pcbnew.B_Cu):
            o.append(nm)
        elif ("GND" in u or "POWER" in u or "PLANE" in u) and "SIGNAL" not in u:
            continue
        elif u.endswith("_H") or "_H_" in u or "SIGNAL_H" in u:
            h.append(nm)
        elif u.endswith("_V") or "_V_" in u or "SIGNAL_V" in u:
            v.append(nm)
        else:                                # an inner signal layer with no direction counts half each way
            h.append(nm + "?")
            v.append(nm + "?")
    return h, v, o


def box_filter(a, k):
    if k <= 1:
        return a
    c = np.cumsum(np.cumsum(np.pad(a, ((1, 0), (1, 0))), 0), 1)
    H, W = a.shape
    r = k // 2
    y0 = np.clip(np.arange(H) - r, 0, H)
    y1 = np.clip(np.arange(H) + r + 1, 0, H)
    x0 = np.clip(np.arange(W) - r, 0, W)
    x1 = np.clip(np.arange(W) + r + 1, 0, W)
    s = c[y1][:, x1] - c[y0][:, x1] - c[y1][:, x0] + c[y0][:, x0]
    n = (y1 - y0)[:, None] * (x1 - x0)[None, :]
    return s / n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pcb")
    ap.add_argument("--opens", help="a kicad-cli DRC json whose unconnected items are drawn on the map")
    ap.add_argument("--out", default=None)
    ap.add_argument("--scale", type=float, default=1.0, help="spread the placement about the board centre by s")
    ap.add_argument("--copper", action="store_true", help="gate B: tracks, vias and via keep-outs on the board also "
                    "take via sites (a through via cannot sit on any other copper on any layer)")
    a = ap.parse_args()
    b = load_board(a.pcb)
    out = a.out or os.path.join(os.environ.get("PCB_PROJECT", "."), "gateA")
    os.makedirs(out, exist_ok=True)
    bb = b.GetBoardEdgesBoundingBox()
    X0, Y0, X1, Y1 = TO(bb.GetX()), TO(bb.GetY()), TO(bb.GetRight()), TO(bb.GetBottom())
    cx, cy = (X0 + X1) / 2, (Y0 + Y1) / 2
    s = a.scale
    X0, X1, Y0, Y1 = cx + (X0 - cx) * s, cx + (X1 - cx) * s, cy + (Y0 - cy) * s, cy + (Y1 - cy) * s
    W, H = X1 - X0, Y1 - Y0
    C = CFG["cell"]
    nx, ny = int(math.ceil(W / C)), int(math.ceil(H / C))
    power = power_nets()
    hl, vl, ol = layers(b)
    def n_dir(ls):                                 # a directionless inner layer ("?") counts half each way
        return sum(0.5 if nm.endswith("?") else 1.0 for nm in ls)
    capH = (n_dir(hl) + CFG["outer_weight"] * len(ol) / 2) * CFG["util"] / CFG["pitch"]     # mm of wire per mm2
    capV = (n_dir(vl) + CFG["outer_weight"] * len(ol) / 2) * CFG["util"] / CFG["pitch"]

    def pos(p):
        q = p.GetPosition()
        return cx + (TO(q.x) - cx) * s, cy + (TO(q.y) - cy) * s

    def cells(x0, y0, x1, y1):
        i0 = max(0, int((x0 - X0) / C)); i1 = min(nx, max(i0 + 1, int(math.ceil((x1 - X0) / C))))
        j0 = max(0, int((y0 - Y0) / C)); j1 = min(ny, max(j0 + 1, int(math.ceil((y1 - Y0) / C))))
        return slice(j0, j1), slice(i0, i1)

    # parts, pads and nets
    nets, sigpads = {}, []
    ics = []
    for fp in b.GetFootprints():
        pads = list(fp.Pads())
        ref = fp.GetReference()
        sig = []
        for p in pads:
            raw = p.GetNetname()
            if not raw or raw.startswith("unconnected-"):
                continue
            n = NN.bare(raw)
            x, y = pos(p)
            nets.setdefault(n, []).append((x, y, ref))
            if n != "GND" and n not in power and p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN):
                sig.append((x, y, n))
        if len(pads) >= 5 and sig:
            xs = [pos(p)[0] for p in pads]
            ys = [pos(p)[1] for p in pads]
            ics.append(dict(ref=ref, pads=len(pads), sig=sig, box=(min(xs), min(ys), max(xs), max(ys)),
                            side="B" if fp.IsFlipped() else "F"))
        sigpads += sig

    # 1. demand
    dH = np.zeros((ny, nx))
    dV = np.zeros((ny, nx))
    total = 0.0
    nsig = 0
    for n, pts in nets.items():
        if n == "GND" or n in power or len(pts) < 2:
            continue
        refs = {r for _, _, r in pts}
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        q = steiner_q(len(pts))
        w, h = max(x1 - x0, C), max(y1 - y0, C)
        total += q * ((x1 - x0) + (y1 - y0))
        nsig += 1
        if len(refs) < 2 and (x1 - x0) + (y1 - y0) < 1.0:
            continue
        sl = cells(x0, y0, x1, y1)
        dH[sl] += q * (x1 - x0) / (w * h)
        dV[sl] += q * (y1 - y0) / (w * h)
    # fan-out vias take room on every inner layer: one via per IC signal pad, spread over the fan-out ring
    vb = np.zeros((ny, nx))
    va = (0.35 + 2 * 0.13) ** 2                                        # mm2 a signal via blocks on a layer
    for ic in ics:
        bx0, by0, bx1, by1 = ic["box"]
        f = CFG["fanout_mm"]
        sl = cells(bx0 - f, by0 - f, bx1 + f, by1 + f)
        area = (bx1 - bx0 + 2 * f) * (by1 - by0 + 2 * f)
        vb[sl] += len(ic["sig"]) * va / area
    vb = np.minimum(vb, 0.9)
    k = int(round(CFG["smooth_mm"] / C)) | 1
    rH = box_filter(dH, k) / (capH * (1 - box_filter(vb, k)))
    rV = box_filter(dV, k) / (capV * (1 - box_filter(vb, k)))
    r = np.maximum(rH, rV)

    # 2. fan-out budget: free via sites
    R = 0.05
    gx, gy = int(math.ceil(W / R)), int(math.ceil(H / R))
    im = Image.new("1", (gx, gy), 0)
    dr = ImageDraw.Draw(im)
    grow = 0.35 / 2 + 0.13
    for fp in b.GetFootprints():
        for p in fp.Pads():
            x, y = pos(p)
            bbp = p.GetBoundingBox()
            hw, hh = TO(bbp.GetWidth()) / 2 + grow, TO(bbp.GetHeight()) / 2 + grow
            dr.rectangle([(x - hw - X0) / R, (y - hh - Y0) / R, (x + hw - X0) / R, (y + hh - Y0) / R], fill=1)
    if a.copper:
        for t in b.GetTracks():
            if t.GetClass() == "PCB_VIA":
                q = t.GetPosition()
                x, y = cx + (TO(q.x) - cx) * s, cy + (TO(q.y) - cy) * s
                rr = TO(t.GetWidth(pcbnew.F_Cu)) / 2 + grow
                dr.ellipse([(x - rr - X0) / R, (y - rr - Y0) / R, (x + rr - X0) / R, (y + rr - Y0) / R], fill=1)
            else:
                p0, p1 = t.GetStart(), t.GetEnd()
                xa, ya = cx + (TO(p0.x) - cx) * s, cy + (TO(p0.y) - cy) * s
                xb, yb = cx + (TO(p1.x) - cx) * s, cy + (TO(p1.y) - cy) * s
                ww = TO(t.GetWidth()) + 2 * grow
                dr.line([((xa - X0) / R, (ya - Y0) / R), ((xb - X0) / R, (yb - Y0) / R)], fill=1,
                        width=max(1, int(round(ww / R))))
        for z in b.Zones():
            if z.GetIsRuleArea() and z.GetDoNotAllowVias():
                o = z.Outline()
                for k in range(o.OutlineCount()):
                    ch = o.Outline(k)
                    pts = [(((cx + (TO(ch.CPoint(j).x) - cx) * s) - X0) / R, ((cy + (TO(ch.CPoint(j).y) - cy) * s) - Y0) / R)
                           for j in range(ch.PointCount())]
                    if len(pts) > 2:
                        dr.polygon(pts, fill=1)
    edge = 0.5
    blocked = np.array(im, dtype=bool)
    m = int(edge / R)
    blocked[:m, :] = blocked[-m:, :] = True
    blocked[:, :m] = blocked[:, -m:] = True
    sp = CFG["site_pitch"]
    sites = []
    yy = Y0 + edge
    row = 0
    while yy < Y1 - edge:
        xx = X0 + edge + (sp / 2 if row % 2 else 0)
        while xx < X1 - edge:
            if not blocked[min(gy - 1, int((yy - Y0) / R)), min(gx - 1, int((xx - X0) / R))]:
                sites.append((xx, yy))
            xx += sp
        yy += sp * 0.866
        row += 1
    S = np.array(sites) if sites else np.zeros((0, 2))
    f = CFG["fanout_mm"]
    best = np.full(len(S), np.inf)
    owner = np.full(len(S), -1)
    for i, ic in enumerate(ics):
        bx0, by0, bx1, by1 = ic["box"]
        dx = np.maximum(0, np.maximum(bx0 - S[:, 0], S[:, 0] - bx1))
        dy = np.maximum(0, np.maximum(by0 - S[:, 1], S[:, 1] - by1))
        d = np.hypot(dx, dy)
        take = (d <= f) & (d < best)
        best[take] = d[take]
        owner[take] = i
    rows = []
    for i, ic in enumerate(ics):
        n_sites = int((owner == i).sum())
        need = len(ic["sig"])
        rows.append(dict(ref=ic["ref"], side=ic["side"], pads=ic["pads"], signal_pads=need, via_sites=n_sites,
                         budget=round(n_sites / need, 2) if need else None,
                         at=[round(((ic["box"][0] + ic["box"][2]) / 2) - X0, 1),
                             round(Y1 - (ic["box"][1] + ic["box"][3]) / 2, 1)]))
    rows.sort(key=lambda d: d["budget"] if d["budget"] is not None else 99)

    # opens of a routing run, for comparison
    opens = []
    if a.opens:
        d = json.load(open(a.opens, encoding="utf-8"))
        for u in d.get("unconnected_items", []):
            it = u["items"]
            if any("GND" in i["description"] for i in it):
                continue
            p = it[0]["pos"]
            opens.append((cx + (p["x"] - cx) * s, cy + (p["y"] - cy) * s))
    ro = [float(r[min(ny - 1, int((y - Y0) / C)), min(nx - 1, int((x - X0) / C))]) for x, y in opens]

    flat = r[np.isfinite(r)].ravel()
    p95, p99 = float(np.percentile(flat, 95)), float(np.percentile(flat, 99))
    over = float((flat > CFG["ratio_limit"]).mean())
    res = dict(board=[round(W, 1), round(H, 1)], scale=s, layers=dict(h=hl, v=vl, outer=ol),
               capacity_mm_per_mm2=dict(h=round(capH, 2), v=round(capV, 2)), config=CFG,
               signal_nets=nsig, signal_wire_mm=round(total), via_sites=len(S),
               ic_signal_pads=sum(len(i["sig"]) for i in ics),
               global_ratio=round(total / ((capH + capV) * W * H), 3),
               ratio_mean=round(float(flat.mean()), 3), ratio_p95=round(p95, 3), ratio_p99=round(p99, 3),
               ratio_max=round(float(flat.max()), 3), area_over_limit=round(over, 3),
               scale_needed=round(max(1.0, p95 / CFG["ratio_limit"]), 2),
               opens=len(opens), open_ratio_median=round(float(np.median(ro)), 3) if ro else None,
               opens_over_limit=sum(1 for v in ro if v > CFG["ratio_limit"]),
               fanout_short=[d for d in rows if d["budget"] is not None and d["budget"] < CFG["fanout_limit"]],
               fanout=rows)
    json.dump(res, open(os.path.join(out, "route_budget.json"), "w"), indent=1)

    # picture: ratio map (white 0, yellow 1, red 2+), IC boxes, opens
    PX = 0.1
    iw, ih = int(W / PX), int(H / PX)
    rr = np.clip(r, 0, 2)
    rgb = np.zeros(rr.shape + (3,), dtype=np.uint8)
    lo = np.clip(rr, 0, 1)
    hi = np.clip(rr - 1, 0, 1)
    rgb[..., 0] = 255
    rgb[..., 1] = (255 * (1 - 0.15 * lo) * (1 - hi)).astype(np.uint8)
    rgb[..., 2] = (255 * (1 - lo)).astype(np.uint8)
    pic = Image.fromarray(rgb, "RGB").resize((iw, ih), Image.NEAREST)
    dr = ImageDraw.Draw(pic)
    for x, y in S:
        dr.point(((x - X0) / PX, (y - Y0) / PX), fill=(170, 170, 170))
    for d, ic in zip(rows, sorted(ics, key=lambda i: [x["ref"] for x in rows].index(i["ref"]))):
        bx0, by0, bx1, by1 = ic["box"]
        bud = d["budget"] or 9
        col = (200, 0, 0) if bud < 1 else (230, 140, 0) if bud < CFG["fanout_limit"] else (0, 140, 0)
        dr.rectangle([(bx0 - X0) / PX, (by0 - Y0) / PX, (bx1 - X0) / PX, (by1 - Y0) / PX], outline=col, width=3)
        dr.text(((bx0 - X0) / PX, (by0 - Y0) / PX - 12), f"{d['ref']} {bud:.1f}", fill=col)
    for x, y in opens:
        px, py = (x - X0) / PX, (y - Y0) / PX
        dr.ellipse([px - 6, py - 6, px + 6, py + 6], outline=(0, 0, 255), width=2)
    pic.save(os.path.join(out, "route_budget.png"))
    print(f"route budget: board {W:.0f} x {H:.0f} mm (x{s}), {nsig} signal nets, {total / 1000:.1f} m of wire; "
          f"capacity H {capH:.1f} V {capV:.1f} mm/mm2; demand ratio mean {flat.mean():.2f} p95 {p95:.2f} "
          f"p99 {p99:.2f} max {flat.max():.2f}; {100 * over:.0f} % of the board over {CFG['ratio_limit']}")
    print(f"  fan-out: {len(S)} free via sites for {res['ic_signal_pads']} IC signal pads; "
          f"{len(res['fanout_short'])} ICs under {CFG['fanout_limit']} sites per pad: "
          + ", ".join(f"{d['ref']} {d['via_sites']}/{d['signal_pads']}" for d in res["fanout_short"][:20]))
    if opens:
        print(f"  {len(opens)} signal opens: median ratio there {res['open_ratio_median']}, "
              f"{res['opens_over_limit']} over the limit")
    print(f"  spread needed: about x{res['scale_needed']} linear for the 95th percentile ratio")


if __name__ == "__main__":
    main()
