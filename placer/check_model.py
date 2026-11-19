"""Check a prepared board before using it at the bench.

Prints what the placer will have to work with, flags problems, and draws the
model as a top view (boards/<name>/model_check.png) to compare by eye with
the CAD tool's 3D or top render: outline, pads, drilled holes (red),
mounting holes, part boxes and refs, pin 1 (red dot).

usage: python check_model.py BOARD [--still frame.png]
  --still  also try to lock onto a camera still and save model_lock.png
"""
import argparse
import json
import os
import sys

import deps
cv2 = deps.cv2()            # noqa: E402  OpenCV, or one line saying how to install it
import numpy as np

import rings
from bom_index import BomIndex

HERE = os.path.dirname(os.path.abspath(__file__))


def problems(model, index):
    out = []
    for key in ("outline", "bbox", "holes", "parts"):
        if key not in model:
            out.append(f"model.json has no '{key}'")
    if out:
        return out
    x0, y0, x1, y1 = model["bbox"]
    if not (5 < x1 - x0 < 1000 and 5 < y1 - y0 < 1000):
        out.append(f"board size {x1 - x0:.1f} x {y1 - y0:.1f} mm looks wrong (units?)")
    th = rings.through_holes(model)
    holes = [h for h in th if h[4] == "hole"]
    if len(holes) < 3 and len(th) < 12:
        out.append(f"only {len(holes)} mounting holes and {len(th)} drilled pads: the camera lock needs drilled "
                   "holes spread over the board (3+ mounting holes, or a header). Add holes, or lock by clicking (m).")
    if th:
        xs = [h[0] for h in th]
        ys = [h[1] for h in th]
        if np.ptp(xs) < 30 or np.ptp(ys) < 20:
            out.append("drilled holes are bunched in one area: the lock may tilt away from them")
    for p in model["parts"]:
        if not (x0 - 20 <= p["x"] <= x1 + 20 and y0 - 20 <= p["y"] <= y1 + 20):
            out.append(f"{p['ref']} at ({p['x']}, {p['y']}) is off the board: y sign or origin wrong?")
            break
    nobox = [p["ref"] for p in model["parts"] if not p["courtyard"] and not p["pads"] and not p["ref"].startswith("_")]
    if nobox:
        out.append(f"{len(nobox)} parts have no pads or outline, so no box: {', '.join(nobox[:8])}")
    if index is not None:
        lines = [ln for ln in index.lines]
        nopn = [ln for ln in lines if not ln["aliases"]]
        if nopn:
            out.append(f"{len(nopn)} BOM lines have no part number (barcodes can't find them; Find works): "
                       + ", ".join(ln["refs"][0] for ln in nopn[:8]))
    return out


def draw(model, ppm=10):
    x0, y0, x1, y1 = model["bbox"]
    m = 3
    S = np.array([[ppm, 0, (m - x0) * ppm], [0, ppm, (m - y0) * ppm], [0, 0, 1]], float)
    w, h = int((x1 - x0 + 2 * m) * ppm), int((y1 - y0 + 2 * m) * ppm)
    img = np.full((h, w, 3), (40, 90, 30), np.uint8)
    P = lambda pts: np.int32(np.round(rings.project(S, pts)))   # noqa: E731
    for pl in model["outline"]:
        cv2.polylines(img, [P(pl)], False, (0, 255, 255), 2, cv2.LINE_AA)
    for part in model["parts"]:
        if part["side"] != "top":
            continue
        for pad in part["pads"]:
            box = cv2.boxPoints(((pad["x"], pad["y"]), (pad["w"], pad["h"]), -pad.get("rot", 0)))
            cv2.fillPoly(img, [P(box)], (200, 200, 200))
        for pl in part["courtyard"]:
            cv2.polylines(img, [P(pl)], False, (255, 0, 255), 1, cv2.LINE_AA)
        p1 = [q for q in part["pads"] if q.get("num") in ("1", "A1")]
        if p1:
            c = P([[p1[0]["x"], p1[0]["y"]]])[0]
            cv2.circle(img, (int(c[0]), int(c[1])), max(2, ppm // 4), (0, 0, 255), -1)
        if part["ref"] and not part["ref"].startswith("_"):
            c = P([[part["x"], part["y"]]])[0]
            cv2.putText(img, part["ref"], (int(c[0]) + 3, int(c[1]) - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.3,
                        (255, 255, 255), 1, cv2.LINE_AA)
    for x, y, d, o, kind in rings.through_holes(model):
        c = P([[x, y]])[0]
        cv2.circle(img, (int(c[0]), int(c[1])), int(o / 2 * ppm), (0, 120, 255), 1, cv2.LINE_AA)
        cv2.circle(img, (int(c[0]), int(c[1])), max(1, int(d / 2 * ppm)), (0, 0, 255) if kind == "pad" else (255, 0, 0), -1)
    return img


def board_drawing(model, ppm=25):
    """Plain top view for the placer when there is no board camera: (image, H board mm -> image px)."""
    x0, y0, x1, y1 = model["bbox"]
    m = 6
    S = np.array([[ppm, 0, (m - x0) * ppm], [0, ppm, (m - y0) * ppm], [0, 0, 1]], float)
    w, h = int((x1 - x0 + 2 * m) * ppm), int((y1 - y0 + 2 * m) * ppm)
    img = np.full((h, w, 3), (28, 28, 28), np.uint8)
    P = lambda pts: np.int32(np.round(rings.project(S, pts)))   # noqa: E731
    outline = [P(pl) for pl in model["outline"] if len(pl) >= 3]
    if outline:
        board = max(outline, key=lambda c: cv2.contourArea(c.reshape(-1, 1, 2)))
        cv2.fillPoly(img, [board], (40, 85, 30))
    else:
        cv2.rectangle(img, tuple(P([[x0, y0]])[0]), tuple(P([[x1, y1]])[0]), (40, 85, 30), -1)
    for part in model["parts"]:
        if part["side"] != "top":
            continue
        for pl in part.get("fab") or []:
            cv2.polylines(img, [P(pl)], False, (95, 125, 90), 1, cv2.LINE_AA)
        for pad in part["pads"]:
            box = cv2.boxPoints(((pad["x"], pad["y"]), (pad["w"], pad["h"]), -pad.get("rot", 0)))
            cv2.fillPoly(img, [P(box)], (110, 185, 215))
    for x, y, d, o, kind in rings.through_holes(model):
        c = P([[x, y]])[0]
        cv2.circle(img, (int(c[0]), int(c[1])), int(o / 2 * ppm), (110, 185, 215), -1, cv2.LINE_AA)
        cv2.circle(img, (int(c[0]), int(c[1])), max(1, int(d / 2 * ppm)), (20, 20, 20), -1, cv2.LINE_AA)
    for pl in model["outline"]:
        cv2.polylines(img, [P(pl)], False, (0, 200, 230), 2, cv2.LINE_AA)
    return img, S


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("board")
    ap.add_argument("--still")
    a = ap.parse_args()
    bdir = a.board if os.path.isdir(a.board) else os.path.join(HERE, "boards", a.board)
    model = json.load(open(os.path.join(bdir, "model.json")))
    ipath = os.path.join(bdir, "index.json")
    index = BomIndex(ipath) if os.path.exists(ipath) else None
    x0, y0, x1, y1 = model["bbox"]
    th = rings.through_holes(model)
    print(f"board {x1 - x0:.1f} x {y1 - y0:.1f} mm, {len(model['parts'])} parts "
          f"({sum(1 for p in model['parts'] if p['side'] == 'top')} on top), "
          f"{len(model['holes'])} mounting holes, {len(th)} drilled holes for the lock")
    if index is not None:
        print(f"{len(index.lines)} BOM lines to place, "
              f"{sum(1 for ln in index.lines if ln['aliases'])} findable by barcode")
    found = problems(model, index)
    for f in found:
        print("PROBLEM:", f)
    out = os.path.join(bdir, "model_check.png")
    cv2.imwrite(out, draw(model))
    print("top view:", out)
    if a.still:
        frame = cv2.imread(a.still)
        H, info = rings.bootstrap(model, frame)
        print("lock on still:", info)
        if H is not None:
            for pl in model["outline"]:
                cv2.polylines(frame, [np.int32(rings.project(H, pl))], False, (0, 255, 255), 2, cv2.LINE_AA)
            for x, y, d, o, kind in th:
                c = rings.project(H, [[x, y]])[0]
                cv2.circle(frame, (int(c[0]), int(c[1])), 6, (0, 0, 255), 2)
            cv2.imwrite(os.path.join(bdir, "model_lock.png"), frame)
            print("lock view:", os.path.join(bdir, "model_lock.png"))
        else:
            found.append("could not lock onto the still")
    sys.exit(1 if found and any(f.startswith(("model.json", "board size", "only", "could not")) for f in found) else 0)


if __name__ == "__main__":
    main()
