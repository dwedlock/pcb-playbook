"""Reconstruct the BL5340PA (453-00076/-00068) land pattern from the datasheet figure (raster, 904x682 px).

Ezurio's official DXF/Altium footprint needs a login, so this measures the pad squares in the datasheet's
Figure 15 instead. Output: pcb/mother_hat/ref/bl5340pa_pads.json (mm, module centre = origin, y down)
plus an annotated PNG for eyeballing. Verify against Ezurio's DXF with verify_bl5340pa_fp.py.
"""
import json
import os

import cv2
import numpy as np
import paths

REF = paths.REF
IMG = os.path.join(REF, "img", "bl5340pa_p62_img-002.png")

# Module outline in the figure (light-blue rectangle) and its real size.
X0_PX, Y0_PX, X1_PX, Y1_PX = 86.0, 218.0, 808.0, 562.0
W_MM, H_MM = 21.0, 10.0

# Approximate pad centres (px) read off the figure, used only to attach pad NUMBERS to detected squares.
APPROX = {
    39: (100, 233), 40: (128, 233), 41: (155, 233), 43: (183, 233), 45: (210, 233), 47: (238, 233),
    49: (266, 233), 51: (293, 233), 53: (321, 233), 55: (348, 233), 57: (376, 233), 59: (403, 233),
    97: (455, 233), 92: (498, 233), 88: (541, 233), 83: (609, 233),
    38: (100, 265), 37: (100, 293), 42: (168, 293), 44: (198, 293), 46: (225, 293), 48: (253, 293),
    50: (281, 293), 52: (308, 293), 54: (336, 293), 56: (363, 293), 58: (390, 293),
    35: (100, 320), 36: (163, 320),
    63: (211, 332), 64: (266, 332), 65: (321, 332), 66: (403, 332), 96: (455, 325), 91: (498, 325),
    87: (541, 325), 82: (609, 325),
    33: (100, 347), 34: (163, 347), 31: (100, 375), 32: (163, 375), 29: (100, 402), 30: (163, 402),
    27: (100, 430), 28: (163, 430), 25: (100, 458), 26: (163, 458), 23: (100, 485), 22: (100, 513),
    21: (100, 541),
    73: (211, 388), 74: (266, 388), 75: (321, 388), 67: (403, 388), 95: (455, 388), 90: (498, 388),
    86: (541, 388), 81: (609, 388), 62: (211, 443), 61: (266, 443), 60: (321, 443), 68: (403, 453),
    94: (455, 453), 85: (541, 453), 80: (609, 453),
    24: (170, 485), 18: (198, 485), 16: (225, 485), 14: (253, 485), 12: (281, 485), 10: (308, 485),
    8: (336, 485), 6: (363, 485), 4: (390, 485), 93: (455, 500), 89: (498, 500), 84: (541, 500),
    20: (128, 545), 19: (156, 545), 17: (183, 545), 15: (211, 545), 13: (238, 545), 11: (266, 545),
    9: (293, 545), 7: (321, 545), 5: (348, 545), 3: (376, 545), 2: (403, 545), 1: (430, 545),
    69: (476, 545), 70: (520, 545), 71: (565, 545), 79: (638, 545), 78: (682, 545), 77: (726, 545),
    76: (770, 545), 72: (660, 518),
}


def detect(img):
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    _, bw = cv2.threshold(g, 140, 255, cv2.THRESH_BINARY_INV)
    cnts, _ = cv2.findContours(bw, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    found = []
    for c in cnts:
        x, y, w, h = cv2.boundingRect(c)
        if 17 <= w <= 26 and 17 <= h <= 26 and abs(w - h) <= 2:
            if len(cv2.approxPolyDP(c, 2.0, True)) == 4:
                found.append((x + w / 2, y + h / 2, w, h))
    # outline squares yield inner + outer contours: merge those within 4 px
    merged = []
    for f in sorted(found):
        for m in merged:
            if abs(m[0] - f[0]) < 4 and abs(m[1] - f[1]) < 4:
                m[4].append(f)
                break
        else:
            merged.append([f[0], f[1], f[2], f[3], [f]])
    out = []
    for m in merged:
        fs = m[4]
        outer = max(fs, key=lambda t: t[2])
        out.append((outer[0], outer[1], outer[2], outer[3]))
    return out


def main():
    img = cv2.imread(IMG)
    sq = detect(img)
    pxmm_x = (X1_PX - X0_PX) / W_MM
    pxmm_y = (Y1_PX - Y0_PX) / H_MM
    print(f"detected squares: {len(sq)}   scale {pxmm_x:.3f} / {pxmm_y:.3f} px/mm   pad approx size "
          f"{np.median([s[2] for s in sq]) / pxmm_x:.2f} mm")
    pads, used = {}, set()
    for num, (ax, ay) in APPROX.items():
        best, bd = None, 1e9
        for i, (cx, cy, w, h) in enumerate(sq):
            d = ((cx - ax) ** 2 + (cy - ay) ** 2) ** 0.5
            if d < bd:
                best, bd = i, d
        if bd > 14 or best in used:
            print(f"  pad {num}: no unique square near ({ax},{ay})  nearest {bd:.1f} px")
            continue
        used.add(best)
        cx, cy, w, h = sq[best]
        pads[num] = dict(x=round((cx - X0_PX) / pxmm_x - W_MM / 2, 3), y=round((cy - Y0_PX) / pxmm_y - H_MM / 2, 3),
                         w_mm=round(w / pxmm_x, 3), h_mm=round(h / pxmm_y, 3))
    left = [i for i in range(len(sq)) if i not in used]
    print("pads matched:", len(pads), " unmatched squares:", [(round(sq[i][0]), round(sq[i][1])) for i in left])
    json.dump(pads, open(os.path.join(REF, "bl5340pa_pads.json"), "w"), indent=1, sort_keys=True)
    ann = img.copy()
    for num, p in pads.items():
        cx = p["x"] * pxmm_x + X0_PX + W_MM / 2 * pxmm_x
        cy = p["y"] * pxmm_y + Y0_PX + H_MM / 2 * pxmm_y
        cv2.circle(ann, (int(cx), int(cy)), 3, (0, 0, 255), -1)
    cv2.imwrite(os.path.join(REF, "img", "bl5340pa_pads_annotated.png"), ann)


if __name__ == "__main__":
    main()
