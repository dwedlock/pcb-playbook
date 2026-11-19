"""Before/after pictures of the parts a gate A re-open moved, for the owner's re-approval (KiCad's Python + Pillow).

Compares two boards footprint by footprint (matched by reference), groups the moved parts into areas, and draws each
area twice, the approved copy on the left and the new one on the right: courtyards, pads coloured by net, the
ratsnest (shortest pad-to-pad tree per net, ground left out) and the references. Moved parts are outlined in red.
Writes one PNG per area into <out dir> and prints the list of moved parts.

    python render_moves.py <approved.kicad_pcb> <new.kicad_pcb> <out dir> [--gap 6] [--scale 30]
"""
import argparse
import os
import zlib

import pcbnew
from PIL import Image, ImageDraw

T = pcbnew.ToMM
SKIP = {"GND"}


def parts(b):
    out = {}
    for fp in b.GetFootprints():
        out[fp.GetReference()] = fp
    return out


def pose(fp):
    return T(fp.GetPosition().x), T(fp.GetPosition().y), round(fp.GetOrientationDegrees() % 360, 1), fp.IsFlipped()


def courtyard(fp):
    lay = pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd
    poly = fp.GetCourtyard(lay)
    pts = []
    if poly.OutlineCount():
        o = poly.Outline(0)
        pts = [(T(o.CPoint(k).x), T(o.CPoint(k).y)) for k in range(o.PointCount())]
    if len(pts) < 3:
        bb = fp.GetBoundingBox(False)
        pts = [(T(bb.GetLeft()), T(bb.GetTop())), (T(bb.GetRight()), T(bb.GetTop())),
               (T(bb.GetRight()), T(bb.GetBottom())), (T(bb.GetLeft()), T(bb.GetBottom()))]
    return pts


def moved(a, b, tol=0.01):
    out = []
    for r, fa in a.items():
        fb = b.get(r)
        if fb is None:
            continue
        xa, ya, ra, sa = pose(fa)
        xb, yb, rb, sb = pose(fb)
        if ((xa - xb) ** 2 + (ya - yb) ** 2) ** .5 > tol or abs((ra - rb + 180) % 360 - 180) > 0.1 or sa != sb:
            out.append(r)
    return out


def areas(refs, a, b, gap):
    """Union moved parts whose old or new courtyards come within `gap` mm; one box per group."""
    box = {}
    for r in refs:
        pts = courtyard(a[r]) + courtyard(b[r])
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        box[r] = [min(xs), min(ys), max(xs), max(ys)]
    parent = {r: r for r in refs}

    def find(r):
        while parent[r] != r:
            parent[r] = parent[parent[r]]
            r = parent[r]
        return r
    for i, r in enumerate(refs):
        for s in refs[i + 1:]:
            p, q = box[r], box[s]
            if p[0] - gap < q[2] and q[0] - gap < p[2] and p[1] - gap < q[3] and q[1] - gap < p[3]:
                parent[find(r)] = find(s)
    groups = {}
    for r in refs:
        groups.setdefault(find(r), []).append(r)
    out = []
    for g in groups.values():
        x0 = min(box[r][0] for r in g) - 2; y0 = min(box[r][1] for r in g) - 2
        x1 = max(box[r][2] for r in g) + 2; y1 = max(box[r][3] for r in g) + 2
        out.append((sorted(g), (x0, y0, x1, y1)))
    return sorted(out, key=lambda t: (t[1][1], t[1][0]))


def col(net):
    h = zlib.crc32(net.encode())
    return (60 + h % 150, 60 + (h >> 8) % 150, 60 + (h >> 16) % 150)


def mst(b, nets):
    pads = {}
    for fp in b.GetFootprints():
        for p in fp.Pads():
            n = p.GetNetname()
            if n in nets:
                pads.setdefault(n, []).append((T(p.GetPosition().x), T(p.GetPosition().y)))
    segs = []
    for n, pts in pads.items():
        inn, rest = [pts[0]], pts[1:]
        while rest:
            d, a, r = min(((u[0] - v[0]) ** 2 + (u[1] - v[1]) ** 2, u, v) for u in inn for v in rest)
            segs.append((n, a, r))
            inn.append(r); rest.remove(r)
    return segs


def panel(b, box, hot, nets, title, s):
    x0, y0, x1, y1 = box
    im = Image.new("RGB", (int((x1 - x0) * s), int((y1 - y0) * s) + 22), "white")
    d = ImageDraw.Draw(im)
    P = lambda x, y: ((x - x0) * s, (y - y0) * s + 22)
    for fp in b.GetFootprints():
        pts = courtyard(fp)
        if max(p[0] for p in pts) < x0 or min(p[0] for p in pts) > x1 or max(p[1] for p in pts) < y0 \
                or min(p[1] for p in pts) > y1:
            continue
        r = fp.GetReference()
        d.polygon([P(*p) for p in pts], outline=(220, 30, 30) if r in hot else (170, 170, 170),
                  width=3 if r in hot else 1)
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            n = p.GetNetname()
            fill = (150, 150, 150) if n == "GND" else col(n) if n else (230, 230, 230)
            d.rectangle([P(T(bb.GetLeft()), T(bb.GetTop())), P(T(bb.GetRight()), T(bb.GetBottom()))],
                        fill=fill, outline=(0, 0, 0))
        cx, cy = P(T(fp.GetPosition().x), T(fp.GetPosition().y))
        d.text((cx - 3 * len(r), cy - 5), r, fill=(200, 0, 0) if r in hot else (0, 0, 0))
    for n, a, c in mst(b, nets):
        d.line([P(*a), P(*c)], fill=(30, 90, 220), width=2)
    d.rectangle([0, 0, im.size[0], 21], fill=(255, 255, 255))
    d.text((4, 5), title, fill=(0, 0, 0))
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("old"); ap.add_argument("new"); ap.add_argument("out")
    ap.add_argument("--gap", type=float, default=6.0)
    ap.add_argument("--scale", type=float, default=30.0)
    ap.add_argument("--prefix", default="moves")
    a_ = ap.parse_args()
    A, B = pcbnew.LoadBoard(a_.old), pcbnew.LoadBoard(a_.new)
    pa, pb = parts(A), parts(B)
    refs = sorted(moved(pa, pb))
    os.makedirs(a_.out, exist_ok=True)
    for r in refs:
        xa, ya, ra, _ = pose(pa[r]); xb, yb, rb, _ = pose(pb[r])
        print(f"{r:6s} {pb[r].GetValue()[:20]:20s} {((xa - xb) ** 2 + (ya - yb) ** 2) ** .5:5.2f} mm  rot {ra:g} -> {rb:g}")
    print(len(refs), "of", len(pb), "parts moved")
    for i, (g, box) in enumerate(areas(refs, pa, pb, a_.gap), 1):
        nets = {p.GetNetname() for r in g for p in pb[r].Pads()} - SKIP - {""}
        nets = {n for n in nets if not n.startswith("unconnected")}
        L = panel(A, box, set(g), nets, f"approved  ({len(g)} parts move)", a_.scale)
        R = panel(B, box, set(g), nets, "new", a_.scale)
        im = Image.new("RGB", (L.size[0] + R.size[0] + 12, L.size[1]), (90, 90, 90))
        im.paste(L, (0, 0)); im.paste(R, (L.size[0] + 12, 0))
        f = os.path.join(a_.out, f"{a_.prefix}_{i}.png")
        im.save(f)
        print(f"area {i}: x {box[0]:.1f}-{box[2]:.1f} y {box[1]:.1f}-{box[3]:.1f} (KiCad mm): {' '.join(g)} -> {f}")


if __name__ == "__main__":
    main()
