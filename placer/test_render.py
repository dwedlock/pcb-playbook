"""Render the placer window from a still image (no camera) to check the drawing.

usage: python test_render.py BOARD still.png out.png [REF[:rot] ...]

BOARD is a name under boards/ (see prepare.py). Writes out_<REF>.png per ref,
with the view turned by rot degrees. Nothing is written to the board's own
state file.
"""
import argparse
import os
import sys
import tempfile
import time

import deps
cv2 = deps.cv2()            # noqa: E402  OpenCV, or one line saying how to install it

import placer
import rings


class StillCam:
    def __init__(self, img):
        self.frame = img
        self.autofocus = True
        self.focus = 30
        self.running = True
        self.sweep_msg = ""

    def request_sweep(self, roi):
        pass

    def latest(self):
        return self.frame, time.time()

    def start(self):
        pass


def main():
    board, still, out = sys.argv[1], cv2.imread(sys.argv[2]), sys.argv[3]
    refs = sys.argv[4:]
    args = argparse.Namespace(camera=0, board=board,
                              state=os.path.join(tempfile.gettempdir(), "placer_test_state.json"))
    app = placer.App(args, cam=StillCam(still))
    t = time.time()
    H, info = rings.bootstrap(app.model, still)
    if H is None:
        sys.exit(f"board not found in the still: {info}")
    H, info = app.tracker._refine(still, H, rings.copper_image(still))
    print(f"locked {info} in {time.time() - t:.2f} s")
    app.tracker._accept(still, H, info, "test")
    H, quality, status = app.tracker.get()
    for ref in refs or [app.focus]:
        rot = 0
        if ":" in ref:
            ref, rot = ref.split(":")
        app.rot = int(rot)
        app.roi = None
        app.set_line(app.index.by_ref[ref], ref)
        name = out.replace(".png", f"_{ref}.png")
        cv2.imwrite(name, app.render(still, H, quality, status))
        print(name)


if __name__ == "__main__":
    main()
