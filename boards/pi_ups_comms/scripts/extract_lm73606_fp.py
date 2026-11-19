"""LM73606 (RNP0030A, WQFN 30, 4 x 6 mm, wettable flanks) land pattern from TI's vector 'EXAMPLE BOARD LAYOUT' page
(15X scale drawing), and the paste from the 'EXAMPLE STENCIL DESIGN' page.

Pad outlines are the blue paths. The package centre is the centre of the pad extents (symmetric drawing).
Numbering (top view, pin 1 top left): left column top->bottom 1-11, bottom row left->right 12-15,
right column bottom->top 16-26, top row right->left 27-30, exposed pad 31.
"""
import json
import os
import re
import subprocess

import numpy as np

import extract_lm61495_fp as svgp
from extract_lm61495_fp import assemble_loops, blue_paths
from fpgen import FP
import paths

REF = paths.REF
PT_PER_MM_15X = 72 / 25.4 * 15
PT_PER_MM_20X = 72 / 25.4 * 20
EP = (2.2, 4.6)                      # exposed pad, TI example board layout (solder mask defined at the copper edge)
RED = re.compile(r"rgb\(100%, 0%, 0%\)")


def ep_paste(page=53):
    """The exposed pad's stencil openings (red outlines, 20X drawing): [(cx, cy, w, h)] in mm about the package centre."""
    svg = os.path.join(REF, f"lm73606_p{page}.svg")
    subprocess.run(["pdftocairo", "-svg", "-f", str(page), "-l", str(page), os.path.join(REF, "LM73606.pdf"), svg],
                   check=True)
    blue = svgp.BLUE
    svgp.BLUE = RED
    try:
        loops = [p / PT_PER_MM_20X for p in assemble_loops(blue_paths(svg)) if len(p) >= 4]
    finally:
        svgp.BLUE = blue
    allp = np.vstack(loops)
    cx = (allp[:, 0].min() + allp[:, 0].max()) / 2
    cy = (allp[:, 1].min() + allp[:, 1].max()) / 2
    out = []
    for p in loops:
        x0, x1 = p[:, 0].min() - cx, p[:, 0].max() - cx
        y0, y1 = p[:, 1].min() - cy, p[:, 1].max() - cy
        if x0 > -EP[0] / 2 - 0.01 and x1 < EP[0] / 2 + 0.01 and y0 > -EP[1] / 2 - 0.01 and y1 < EP[1] / 2 + 0.01:
            out.append((round((x0 + x1) / 2, 3), round((y0 + y1) / 2, 3), round(x1 - x0, 3), round(y1 - y0, 3)))
    print("exposed pad stencil openings:", len(out), "coverage", round(sum(w * h for *_, w, h in out) / (EP[0] * EP[1]), 3))
    if len(out) != 8:
        raise SystemExit("expected TI's 8 exposed-pad stencil openings - inspect the SVG")
    return sorted(out, key=lambda o: (o[1], o[0]))


def main(page=52):
    svg = os.path.join(REF, f"lm73606_p{page}.svg")
    subprocess.run(["pdftocairo", "-svg", "-f", str(page), "-l", str(page), os.path.join(REF, "LM73606.pdf"), svg],
                   check=True)
    polys = [p for p in assemble_loops(blue_paths(svg)) if len(p) >= 4]
    print("closed outlines found:", len(polys))
    pads = []
    for p in polys:
        w = (p[:, 0].max() - p[:, 0].min()) / PT_PER_MM_15X
        h = (p[:, 1].max() - p[:, 1].min()) / PT_PER_MM_15X
        cyy = (p[:, 1].max() + p[:, 1].min()) / 2 / PT_PER_MM_15X
        closed = abs(p[0] - p[-1]).max() < 0.4
        # signal pads (0.25 x 0.6 / 0.75 x 0.25) and the exposed pad; the 0.2 mm via marks and the legend are dropped
        if closed and min(w, h) >= 0.23 and max(w, h) >= 0.5 and max(w, h) <= 5 and cyy < 12:
            pads.append(p)
    print("candidate pad outlines:", len(pads))
    allp = np.vstack(pads)
    cx = (allp[:, 0].min() + allp[:, 0].max()) / 2
    cy = (allp[:, 1].min() + allp[:, 1].max()) / 2
    mm = [np.column_stack(((p[:, 0] - cx) / PT_PER_MM_15X, (p[:, 1] - cy) / PT_PER_MM_15X)) for p in pads]

    def box(q):
        return (q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max())

    def ctr(q):
        x0, y0, x1, y1 = box(q)
        return ((x0 + x1) / 2, (y0 + y1) / 2)

    def size(q):
        x0, y0, x1, y1 = box(q)
        return (x1 - x0, y1 - y0)
    ep = [q for q in mm if size(q)[0] > 1.5]
    sig = [q for q in mm if size(q)[0] <= 1.5]
    left = sorted([q for q in sig if ctr(q)[0] < -1.2], key=lambda q: ctr(q)[1])      # SVG y is down: top first
    right = sorted([q for q in sig if ctr(q)[0] > 1.2], key=lambda q: -ctr(q)[1])     # bottom first
    bottom = sorted([q for q in sig if abs(ctr(q)[0]) <= 1.2 and ctr(q)[1] > 0], key=lambda q: ctr(q)[0])
    top = sorted([q for q in sig if abs(ctr(q)[0]) <= 1.2 and ctr(q)[1] < 0], key=lambda q: -ctr(q)[0])
    print("left", len(left), "bottom", len(bottom), "right", len(right), "top", len(top), "ep", len(ep))
    if not (len(left) == 11 and len(bottom) == 4 and len(right) == 11 and len(top) == 4 and len(ep) == 1):
        raise SystemExit("pad classification failed - inspect the SVG")
    if abs(size(ep[0])[0] - EP[0]) > 0.02 or abs(size(ep[0])[1] - EP[1]) > 0.02 or max(map(abs, ctr(ep[0]))) > 0.02:
        raise SystemExit(f"exposed pad {size(ep[0])} at {ctr(ep[0])} is not the expected {EP} at the centre")
    order = {}
    for base, col in ((1, left), (12, bottom), (16, right), (27, top)):
        for i, q in enumerate(col):
            order[str(base + i)] = q
    json.dump({k: [round(v, 4) for v in box(q)] for k, q in order.items()} | {"31": [round(v, 4) for v in box(ep[0])]},
              open(os.path.join(REF, "lm73606_pads.json"), "w"))
    f = FP("LM73606_RNP0030A_WQFN-30", "TI LM73606/LM73605 WQFN 30 (RNP0030A, 4 x 6 mm, wettable flanks) land pattern "
           "from TI example board layout and stencil", "https://www.ti.com/lit/ds/symlink/lm73606.pdf",
           ref_at=(0, -4.3), val_at=(0, 4.3))
    for n in sorted(order, key=int):
        x0, y0, x1, y1 = box(order[n])
        f.pad(n, round((x0 + x1) / 2, 3), round((y0 + y1) / 2, 3), round(x1 - x0, 3), round(y1 - y0, 3),
              shape="roundrect", rratio=0.2)
    # exposed pad: copper and mask full size, paste in TI's eight stencil openings
    f.pad("31", 0, 0, EP[0], EP[1], layers=("F.Cu", "F.Mask"))
    for x, y, w, h in ep_paste():
        f.pad("31", x, y, w, h, layers=("F.Paste",))
    f.rect(-2.0, -3.0, 2.0, 3.0, "F.Fab", 0.1)
    f.line(-2.0, -3.0, -2.0, 3.0, "F.Fab", 0.1)
    f.line(-1.3, -3.1, -2.1, -3.1, "F.SilkS"); f.line(1.3, -3.1, 2.1, -3.1, "F.SilkS")
    f.line(-1.3, 3.1, -2.1, 3.1, "F.SilkS"); f.line(1.3, 3.1, 2.1, 3.1, "F.SilkS")
    f.circle(-2.55, -3.25, 0.2, "F.SilkS", 0.12, fill=True)
    f.courtyard(-2.5, -3.5, 2.5, 3.5)
    print("wrote", f.write())
    for n in sorted(order, key=int):
        q = order[n]
        print(f"  pad {n:>2}: centre ({ctr(q)[0]:6.3f},{ctr(q)[1]:6.3f}) size {size(q)[0]:.3f} x {size(q)[1]:.3f}")
    print(f"  pad 31: centre ({ctr(ep[0])[0]:6.3f},{ctr(ep[0])[1]:6.3f}) size {size(ep[0])[0]:.3f} x {size(ep[0])[1]:.3f}")


if __name__ == "__main__":
    main()
