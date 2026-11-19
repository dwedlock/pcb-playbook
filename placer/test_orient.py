"""Try the part finder on two stills: an empty-board reference and a frame with the part.

usage: python test_orient.py BOARD ref_still.png part_still.png REF out_prefix

ref_still shows the board without the part, part_still with it (the board
may have moved between them).
"""
import json
import sys

import deps
cv2 = deps.cv2()            # noqa: E402  OpenCV, or one line saying how to install it
import numpy as np

import orient
import rings
from bom_index import BomIndex

import os

bdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "boards", sys.argv[1])
model = json.load(open(os.path.join(bdir, "model.json")))
index = BomIndex(os.path.join(bdir, "index.json"))
ref_img, now_img, refname, out = cv2.imread(sys.argv[2]), cv2.imread(sys.argv[3]), sys.argv[4], sys.argv[5]
part = [p for p in model["parts"] if p["ref"] == refname][0]
line = index.lines[index.by_ref[refname]]
Ha, ia = rings.bootstrap(model, ref_img)
Hb, ib = rings.bootstrap(model, now_img)
print("locks", ia, ib)
br = orient.BoardRef(model)
br.update(br.warp(ref_img, Ha))
W = br.warp(now_img, Hb)
ch = br.changed(W)
cv2.imwrite(out + "_changed.png", ch)
cue = orient.cue_for(part, line)
found = orient.find_body(ch, part)
print("cue", cue, "found", found[0] if found else None)
vis = np.clip(W, 0, 255).astype(np.uint8).copy()
if found:
    rect, cont = found
    p1, conf = orient.find_pin1(W, rect, cont, cue)
    print("pin1", p1, "conf", conf)
    adv = orient.advise(part, rect, p1, br.S, cue)
    print(adv)
    print(orient.describe(adv))
    cv2.polylines(vis, [np.int32(cv2.boxPoints(rect))], True, (255, 255, 0), 2)
    if p1 is not None:
        cv2.circle(vis, (int(p1[0]), int(p1[1])), 10, (0, 0, 255), 3)
# target footprint and pin 1
for pl in part["courtyard"]:
    cv2.polylines(vis, [np.int32(rings.project(br.S, pl))], False, (255, 0, 255), 2)
pp = orient.pin1_pad(part)
c = rings.project(br.S, [[pp["x"], pp["y"]]])[0]
cv2.circle(vis, (int(c[0]), int(c[1])), 8, (0, 0, 255), -1)
cv2.imwrite(out + "_vis.png", vis)
