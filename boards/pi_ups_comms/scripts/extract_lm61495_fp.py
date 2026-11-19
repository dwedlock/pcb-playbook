"""LM61495 (RPH0016A/B, VQFN-HR 16) land pattern from TI's vector 'EXAMPLE BOARD LAYOUT' page (20X scale drawing).

Pad outlines are the blue paths. The package centre is the centre of the pad extents (symmetric drawing).
Numbering: left column top->bottom 1-6, bottom-centre left->right 7-9, right column bottom->top 10-15, top-centre 16.
"""
import json
import os
import re
import subprocess
import xml.etree.ElementTree as ET

import numpy as np

from fpgen import FP
import paths

REF = paths.REF
PT_PER_MM_20X = 72 / 25.4 * 20


def mat(tr):
    m = np.eye(3)
    for name, args in re.findall(r"(\w+)\(([^)]*)\)", tr or ""):
        v = [float(x) for x in re.split(r"[ ,]+", args.strip())]
        if name == "matrix":
            a, b, c, d, e, f = v
            m = m @ np.array([[a, c, e], [b, d, f], [0, 0, 1]])
        elif name == "translate":
            m = m @ np.array([[1, 0, v[0]], [0, 1, v[1] if len(v) > 1 else 0], [0, 0, 1]])
        elif name == "scale":
            m = m @ np.array([[v[0], 0, 0], [0, v[1] if len(v) > 1 else v[0], 0], [0, 0, 1]])
    return m


def path_pts(d):
    toks = re.findall(r"[MLCZHVmlczhv]|-?\d+\.?\d*(?:e-?\d+)?", d)
    pts, i, cmd = [], 0, None
    cur = (0.0, 0.0)
    while i < len(toks):
        if re.match(r"[A-Za-z]", toks[i]):
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                continue
        if cmd in "ML":
            cur = (float(toks[i]), float(toks[i + 1])); i += 2
        elif cmd == "C":
            cur = (float(toks[i + 4]), float(toks[i + 5])); i += 6
        elif cmd == "H":
            cur = (float(toks[i]), cur[1]); i += 1
        elif cmd == "V":
            cur = (cur[0], float(toks[i])); i += 1
        else:
            raise SystemExit(f"unsupported path command {cmd}")
        pts.append(cur)
    return pts


BLUE = re.compile(r"rgb\(0%, (50|49\.\d+)%, 100%\)")


def blue_paths(svg_file):
    tree = ET.parse(svg_file)
    out = []

    def walk(el, m):
        m = m @ mat(el.get("transform"))
        if el.tag.endswith("path") and BLUE.search(el.get("style", "") + el.get("stroke", "")):
            pts = np.array([m @ np.array([x, y, 1.0]) for x, y in path_pts(el.get("d"))])[:, :2]
            out.append(pts)
        for ch in el:
            walk(ch, m)
    walk(tree.getroot(), np.eye(3))
    return out


def assemble_loops(chains, tol=0.4):
    """Join short segments (each SVG path is a piece of an outline) into closed loops of points."""
    chains = [list(map(tuple, c)) for c in chains if len(c) >= 2]
    loops = []

    def near(a, b):
        return abs(a[0] - b[0]) < tol and abs(a[1] - b[1]) < tol
    while chains:
        cur = chains.pop()
        grew = True
        while grew:
            grew = False
            for i, c in enumerate(chains):
                if near(cur[-1], c[0]):
                    cur += c[1:]
                elif near(cur[-1], c[-1]):
                    cur += c[::-1][1:]
                elif near(cur[0], c[-1]):
                    cur = c[:-1] + cur
                elif near(cur[0], c[0]):
                    cur = c[::-1][:-1] + cur
                else:
                    continue
                chains.pop(i)
                grew = True
                break
        loops.append(np.array(cur))
    return loops


def main(page=62):
    svg = os.path.join(REF, f"lm61495_p{page}.svg")
    subprocess.run(["pdftocairo", "-svg", "-f", str(page), "-l", str(page), os.path.join(REF, "LM61495.pdf"), svg], check=True)
    polys = [p for p in assemble_loops(blue_paths(svg)) if len(p) >= 4]
    print("closed outlines found:", len(polys))
    # keep the 16 pad outlines: closed shapes >= 0.2 mm in both directions, above the legend/dimension marks
    pads = []
    for p in polys:
        w = (p[:, 0].max() - p[:, 0].min()) / PT_PER_MM_20X
        h = (p[:, 1].max() - p[:, 1].min()) / PT_PER_MM_20X
        cyy = (p[:, 1].max() + p[:, 1].min()) / 2 / PT_PER_MM_20X
        closed = abs(p[0] - p[-1]).max() < 0.4
        if closed and w >= 0.2 and h >= 0.2 and w <= 1.7 and h <= 3.2 and cyy < 8.5:
            pads.append(p)
    print("candidate pad outlines:", len(pads))
    allp = np.vstack(pads)
    cx = (allp[:, 0].min() + allp[:, 0].max()) / 2
    cy = (allp[:, 1].min() + allp[:, 1].max()) / 2
    mm = [np.column_stack(((p[:, 0] - cx) / PT_PER_MM_20X, (p[:, 1] - cy) / PT_PER_MM_20X)) for p in pads]

    def ctr(p):
        return ((p[:, 0].min() + p[:, 0].max()) / 2, (p[:, 1].min() + p[:, 1].max()) / 2)
    def hgt(q):
        return q[:, 1].max() - q[:, 1].min()
    left = sorted([q for q in mm if ctr(q)[0] < -0.9], key=lambda q: ctr(q)[1])      # SVG y is down: top first
    right = sorted([q for q in mm if ctr(q)[0] > 0.9], key=lambda q: -ctr(q)[1])     # bottom first
    top16 = [q for q in mm if abs(ctr(q)[0]) <= 0.9 and hgt(q) > 2.5]
    bottom = sorted([q for q in mm if abs(ctr(q)[0]) <= 0.9 and hgt(q) <= 2.5], key=lambda q: ctr(q)[0])
    print("left", len(left), "bottom", len(bottom), "right", len(right), "top16", len(top16))
    if not (len(left) == 6 and len(bottom) == 3 and len(right) == 6 and len(top16) == 1):
        raise SystemExit("pad classification failed - inspect the SVG")
    order = {}
    for i, q in enumerate(left):
        order[str(i + 1)] = q
    for i, q in enumerate(bottom):
        order[str(7 + i)] = q
    for i, q in enumerate(right):
        order[str(10 + i)] = q
    order["16"] = top16[0]
    json.dump({k: v.round(4).tolist() for k, v in order.items()}, open(os.path.join(REF, "lm61495_pads.json"), "w"))
    f = FP("LM61495_RPH0016A_VQFN-HR-16", "TI LM61495/LM61480/LM62460 VQFN-HR 16 (RPH0016A) land pattern from TI example board layout",
           "https://www.ti.com/lit/ds/symlink/lm61495.pdf", ref_at=(0, -3.6), val_at=(0, 3.6))
    for n in sorted(order, key=int):
        q = order[n]
        # drop near-duplicate points, keep polygon order
        pts = [tuple(q[0])]
        for x, y in q[1:]:
            if abs(x - pts[-1][0]) > 1e-3 or abs(y - pts[-1][1]) > 1e-3:
                pts.append((x, y))
        if len(pts) > 1 and abs(pts[0][0] - pts[-1][0]) < 1e-3 and abs(pts[0][1] - pts[-1][1]) < 1e-3:
            pts.pop()
        f.poly_pad(n, [(round(x, 3), round(y, 3)) for x, y in pts])
    f.rect(-1.75, -2.25, 1.75, 2.25, "F.Fab", 0.1)
    f.line(-1.75, -2.25, 1.75, -2.25, "F.SilkS"); f.line(-1.75, 2.25, 1.75, 2.25, "F.SilkS")
    f.circle(-2.6, -2.4, 0.2, "F.SilkS", 0.12, fill=True)
    f.courtyard(-2.6, -2.7, 2.6, 2.7)
    print("wrote", f.write())
    for n in sorted(order, key=int):
        q = order[n]
        print(f"  pad {n:>2}: centre ({ctr(q)[0]:6.3f},{ctr(q)[1]:6.3f}) size {q[:,0].max()-q[:,0].min():.3f} x {q[:,1].max()-q[:,1].min():.3f}")


if __name__ == "__main__":
    main()
