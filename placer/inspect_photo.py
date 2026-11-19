"""inspect_photo.py: check a photo of an assembled board against its model, part by part.

The arrival check before anything is powered (the playbook's docs/10-arrival-inspection.md): one photo of the
whole board, straight down, the board filling the frame. This locks the board model onto the photo with the same
drilled-hole lock the placer uses (rings.py), straightens the photo into board millimetres, and cuts out every part
twice, side by side: the photo as it is, and the photo with the part's pads, outline and pin 1 drawn on it. A
reviewer (a person or Claude) then looks down the contact sheets for parts that are missing, turned, shifted,
standing on end or bridged, instead of searching the whole photo.

    python inspect_photo.py --board B photo.jpg                     every top-side part
    python inspect_photo.py --board B photo.jpg --refs U5,Q1,Q2     only these parts
    python inspect_photo.py --board B photo.jpg --arrival ARRIVAL   the parts an arrival pack (arrival.json) lists:
                                                                    polarised parts, bridge spots, photo windows
    python inspect_photo.py --board B photo.jpg --side bottom       a photo of the bottom (mirrored to the top view)

Writes boards/B/inspect/<photo name>/: lock.jpg (the model on the photo: check it sits on the board),
straight.jpg (the board straightened, `--ppm` pixels per mm), straight_marked.jpg (with every part's outline and pin 1),
sheet_NN.jpg (12 parts per contact sheet) and parts.json (which part is on which sheet, and the photo's pixels per mm
at that part). Phone photos lock at about 12 px/mm (the image is scaled down for the lock and the result scaled back),
so any phone or webcam that sees the whole board works; detail in the sheets is the photo's own.
"""
import argparse
import json
import math
import os
import sys

import deps
cv2 = deps.cv2()            # noqa: E402  OpenCV, or one line saying how to install it
import numpy as np

import rings

HERE = os.path.dirname(os.path.abspath(__file__))
LOCK_PPM = 12.0          # what rings.bootstrap is tuned for (a 1080p webcam over a HAT-sized board)


def load(board):
    bdir = board if os.path.isdir(board) else os.path.join(HERE, "boards", board)
    with open(os.path.join(bdir, "model.json")) as f:
        return bdir, json.load(f)


def lock_photo(model, photo):
    """H (board mm -> photo px) by locking on a scaled-down copy at a few scales. (H, info, scale) or (None, info, 0)."""
    x0, y0, x1, y1 = model["bbox"]
    long_mm = max(x1 - x0, y1 - y0)
    h, w = photo.shape[:2]
    last = {}
    for fill in (0.75, 0.6, 0.9, 0.45):         # guesses at how much of the frame the board fills
        px_per_mm = fill * max(h, w) / long_mm
        s = min(1.0, LOCK_PPM / px_per_mm)
        small = cv2.resize(photo, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else photo
        H, info = rings.bootstrap(model, small)
        last = info
        if H is not None:
            S = np.diag([1.0 / s, 1.0 / s, 1.0])
            return S @ H, info, s
    return None, last, 0


def straighten(photo, H, model, ppm, margin=2.0):
    """The photo resampled into board mm (top view, y down) at ppm. Returns (image, T) with T: board mm -> image px."""
    x0, y0, x1, y1 = model["bbox"]
    T = np.array([[ppm, 0, (margin - x0) * ppm], [0, ppm, (margin - y0) * ppm], [0, 0, 1]], float)
    size = (int((x1 - x0 + 2 * margin) * ppm), int((y1 - y0 + 2 * margin) * ppm))
    M = H @ np.linalg.inv(T)                    # straight px -> photo px
    img = cv2.warpPerspective(photo, M, size, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                              borderValue=(30, 30, 30))
    return img, T


def local_ppm(H, x, y):
    """Photo pixels per mm at a board point (how much detail the photo has there)."""
    p = rings.project(H, [[x, y], [x + 1, y], [x, y + 1]])
    return float((np.linalg.norm(p[1] - p[0]) + np.linalg.norm(p[2] - p[0])) / 2)


def part_box(part):
    pts = [q for pl in (part.get("courtyard") or []) for q in pl]
    if not pts:
        for pad in part["pads"]:
            r = math.hypot(pad["w"], pad["h"]) / 2
            pts += [[pad["x"] - r, pad["y"] - r], [pad["x"] + r, pad["y"] + r]]
    if not pts:
        return part["x"] - 1, part["y"] - 1, part["x"] + 1, part["y"] + 1
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def draw_part(img, T, part, colour=(255, 0, 255)):
    P = lambda pts: np.int32(np.round(rings.project(T, pts)))   # noqa: E731
    for pl in part.get("courtyard") or []:
        cv2.polylines(img, [P(pl)], False, colour, 1, cv2.LINE_AA)
    pin1 = None
    for pad in part["pads"]:
        box = cv2.boxPoints(((pad["x"], pad["y"]), (pad["w"], pad["h"]), -pad.get("rot", 0)))
        cv2.polylines(img, [P(box)], True, (0, 220, 255), 1, cv2.LINE_AA)
        if pad.get("num") in ("1", "A1") and pin1 is None:
            pin1 = pad
    nums = {pad.get("num") for pad in part["pads"] if pad.get("num")}
    polar = len(nums) >= 3 or part["ref"].startswith(("D", "LED"))   # no pin 1 mark on a resistor or capacitor
    if pin1 is not None and polar:
        c = P([[pin1["x"], pin1["y"]]])[0]
        r = max(4, int(0.25 * T[0, 0]))
        cv2.circle(img, (int(c[0]), int(c[1])), r, (0, 0, 255), 2, cv2.LINE_AA)
    return pin1 is not None


def pick_refs(model, a):
    parts = [p for p in model["parts"] if p["side"] == a.side and p["pads"]]
    if a.refs:
        want = {r.strip() for r in a.refs.split(",") if r.strip()}
        return [p for p in parts if p["ref"] in want]
    if a.arrival:
        with open(a.arrival) as f:
            arr = json.load(f)
        want = {x["ref"] for x in arr.get("polarity", [])}
        for s in arr.get("bridge_spots", []):
            want |= set(s["refs"])
        for w in arr.get("windows", []):
            want |= set(w["refs"])
        want -= set(arr.get("absent", []))
        return [p for p in parts if p["ref"] in want]
    return [p for p in parts if not p["ref"].startswith(("TP", "H", "MH", "FID"))]


def natural(s):
    import re
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("photo")
    ap.add_argument("--board", required=True)
    ap.add_argument("--side", choices=("top", "bottom"), default="top")
    ap.add_argument("--refs")
    ap.add_argument("--arrival", help="an arrival pack's arrival.json: check the parts it lists")
    ap.add_argument("--ppm", type=float, default=0, help="straightened pixels per mm (default: the photo's own)")
    ap.add_argument("--out")
    a = ap.parse_args()
    bdir, model = load(a.board)
    photo = cv2.imread(a.photo, cv2.IMREAD_COLOR)
    if photo is None:
        sys.exit(f"cannot read {a.photo}")
    if a.side == "bottom":
        photo = cv2.flip(photo, 1)              # seen from below, mirrored: the drilled holes match the top view
    H, info, s = lock_photo(model, photo)
    name = os.path.splitext(os.path.basename(a.photo))[0]
    out = a.out or os.path.join(bdir, "inspect", name + ("_bottom" if a.side == "bottom" else ""))
    os.makedirs(out, exist_ok=True)
    if H is None:
        print(f"no lock on {a.photo}: {info}. Show the whole board, straight down, with its mounting holes and "
              f"through-hole pins in view; even light, no glare.")
        sys.exit(2)
    x0, y0, x1, y1 = model["bbox"]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    ppm_photo = local_ppm(H, cx, cy)
    ppm = a.ppm or min(60.0, max(10.0, round(ppm_photo)))
    print(f"locked: {info.get('points')} holes, fit {info.get('rms_mm', 0):.3f} mm, photo {ppm_photo:.1f} px/mm "
          f"(locked at scale {s:.2f})")
    lock = photo.copy()
    for pl in model["outline"]:
        cv2.polylines(lock, [np.int32(rings.project(H, pl))], False, (0, 255, 255), 3, cv2.LINE_AA)
    for x, y, d, o, kind in rings.through_holes(model):
        c = rings.project(H, [[x, y]])[0]
        cv2.circle(lock, (int(c[0]), int(c[1])), max(6, int(o / 2 * ppm_photo)), (0, 0, 255), 2)
    k = 1600 / max(lock.shape[:2])
    cv2.imwrite(os.path.join(out, "lock.jpg"), cv2.resize(lock, None, fx=k, fy=k) if k < 1 else lock)
    straight, T = straighten(photo, H, model, ppm)
    marked = straight.copy()
    parts = pick_refs(model, a)
    for p in parts:
        draw_part(marked, T, p)
    cv2.imwrite(os.path.join(out, "straight.jpg"), straight, [cv2.IMWRITE_JPEG_QUALITY, 92])
    cv2.imwrite(os.path.join(out, "straight_marked.jpg"), marked, [cv2.IMWRITE_JPEG_QUALITY, 92])
    # contact sheets: each part twice (photo | photo with the model), 4 x 3 per sheet
    cell = 320
    tiles, index = [], []
    for p in sorted(parts, key=lambda p: natural(p["ref"])):
        bx = part_box(p)
        pad = max(1.0, 0.25 * max(bx[2] - bx[0], bx[3] - bx[1]))
        (u0, v0), (u1, v1) = rings.project(T, [[bx[0] - pad, bx[1] - pad], [bx[2] + pad, bx[3] + pad]])
        u0, v0, u1, v1 = int(max(0, u0)), int(max(0, v0)), int(min(straight.shape[1], u1)), \
            int(min(straight.shape[0], v1))
        if u1 - u0 < 4 or v1 - v0 < 4:
            continue
        half = cell // 2

        own = straight[v0:v1, u0:u1].copy()       # this part alone drawn on its own crop
        draw_part(own, np.array([[1, 0, -u0], [0, 1, -v0], [0, 0, 1]], float) @ T, p)

        def fit(img, cropped=False):
            c = img if cropped else img[v0:v1, u0:u1]
            if a.side == "bottom":
                c = cv2.flip(c, 1)              # back to how the bottom looks from below
            f = min((half - 4) / c.shape[1], (cell - 40) / c.shape[0])
            c = cv2.resize(c, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC if f > 1 else cv2.INTER_AREA)
            tile = np.full((cell - 36, half, 3), 24, np.uint8)
            y, x = (tile.shape[0] - c.shape[0]) // 2, (half - c.shape[1]) // 2
            tile[y:y + c.shape[0], x:x + c.shape[1]] = c
            return tile
        t = np.full((cell, cell, 3), 24, np.uint8)
        t[36:, :half] = fit(straight)
        t[36:, half:] = fit(own, cropped=True)
        here = local_ppm(H, p["x"], p["y"])
        cv2.putText(t, f"{p['ref']} {p['value'][:18]}", (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1,
                    cv2.LINE_AA)
        cv2.putText(t, f"{here:.0f} px/mm", (6, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (170, 170, 170), 1, cv2.LINE_AA)
        tiles.append(t)
        index.append(dict(ref=p["ref"], value=p["value"], px_per_mm=round(here, 1)))
    per = 12
    for si in range(0, len(tiles), per):
        group = tiles[si:si + per] + [np.full((cell, cell, 3), 24, np.uint8)] * (-len(tiles[si:si + per]) % 4)
        rows = [np.hstack(group[r:r + 4]) for r in range(0, len(group), 4)]
        sheet = np.vstack(rows)
        n = si // per + 1
        cv2.imwrite(os.path.join(out, f"sheet_{n:02d}.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 92])
        for it in index[si:si + per]:
            it["sheet"] = n
    with open(os.path.join(out, "parts.json"), "w") as f:
        json.dump(dict(photo=os.path.basename(a.photo), side=a.side, lock=info, photo_px_per_mm=round(ppm_photo, 1),
                       straight_px_per_mm=ppm, parts=index), f, indent=1, default=str)
    print(f"{len(index)} parts on {math.ceil(len(index) / per)} sheets in {out}")
    small = [it["ref"] for it in index if it["px_per_mm"] < 25]
    if small:
        print(f"note: under 25 px/mm at {len(small)} parts: fine enough for presence and ICs, not for 0402 polarity "
              f"or bridges; take close-ups of those")


if __name__ == "__main__":
    main()
