"""Print a sheet of bag labels (Code 128) for the demo board's parts, to try scanning without real parts.

usage: python examples/demo_board/make_labels.py        (after make_model.py)

Writes labels.png next to this script. Print it, or show it on another screen, and photograph a label with your
phone into the --bag-folder: the placer lights up that part's spots.
"""
import json
import os

import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import deps                 # noqa: E402
cv2 = deps.cv2()            # noqa: E402
import numpy as np          # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def label(mpn, value, refs):
    import zxingcpp
    bc = np.array(zxingcpp.write_barcode(zxingcpp.BarcodeFormat.Code128, mpn, 0, 0))
    bc = np.repeat(np.repeat(bc, 3, axis=1), 4, axis=0)        # whole-number scaling keeps the bars readable
    h, w = bc.shape
    img = np.full((h + 150, max(w, 700) + 80, 3), 255, np.uint8)
    img[40:40 + h, 40:40 + w] = cv2.cvtColor(bc, cv2.COLOR_GRAY2BGR)
    for i, s in enumerate((mpn, f"{value}   ({', '.join(refs)})")):
        cv2.putText(img, s, (40, h + 80 + 40 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2, cv2.LINE_AA)
    cv2.rectangle(img, (5, 5), (img.shape[1] - 6, img.shape[0] - 6), (160, 160, 160), 2)
    return img


def main():
    model = json.load(open(os.path.join(HERE, "model.json"), encoding="utf-8"))
    lines = {}
    for p in model["parts"]:
        lines.setdefault((p["props"]["MPN"], p["value"]), []).append(p["ref"])
    tiles = [label(mpn, value, refs) for (mpn, value), refs in lines.items()]
    w = max(t.shape[1] for t in tiles)
    tiles = [cv2.copyMakeBorder(t, 10, 10, 0, w - t.shape[1], cv2.BORDER_CONSTANT, value=(255, 255, 255)) for t in tiles]
    path = os.path.join(HERE, "labels.png")
    cv2.imwrite(path, np.vstack(tiles))
    print(f"{path}: {len(tiles)} labels")


if __name__ == "__main__":
    main()
