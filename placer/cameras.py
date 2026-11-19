"""List the cameras this computer can open and save a still from each, to tell them apart.

usage: python cameras.py [--max 6]

Writes shots/camera_<n>.jpg for each camera that gives a picture and
shots/cameras.jpg with all of them side by side. Then start the placer with
the board camera and the bag camera by number:

  python placer.py --board myboard --camera 0 --bag-camera 1

Close the placer (and any other program using a camera) first: only one
program can hold a camera.
"""
import argparse
import os
import time

import deps
cv2 = deps.cv2()            # noqa: E402  OpenCV, or one line saying how to install it
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def grab(index):
    cap = deps.open_camera(index)
    if not cap.isOpened():
        return None
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
    frame = None
    t0 = time.time()
    while time.time() - t0 < 2.0:          # let exposure settle
        ok, f = cap.read()
        if ok:
            frame = f
    cap.release()
    return frame


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=6, help="highest camera number to try, minus one")
    a = ap.parse_args()
    out = os.path.join(HERE, "shots")
    os.makedirs(out, exist_ok=True)
    tiles = []
    for i in range(a.max):
        f = grab(i)
        if f is None:
            continue
        h, w = f.shape[:2]
        path = os.path.join(out, f"camera_{i}.jpg")
        cv2.imwrite(path, f, [cv2.IMWRITE_JPEG_QUALITY, 85])
        print(f"camera {i}: {w} x {h}  -> {path}")
        t = cv2.resize(f, (480, int(480 * h / w)))
        cv2.putText(t, f"camera {i}", (10, 36), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 0), 5, cv2.LINE_AA)
        cv2.putText(t, f"camera {i}", (10, 36), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 255, 255), 2, cv2.LINE_AA)
        tiles.append(t)
    if not tiles:
        print("no camera gave a picture (is another program using it?)")
        return
    th = max(t.shape[0] for t in tiles)
    tiles = [cv2.copyMakeBorder(t, 0, th - t.shape[0], 0, 4, cv2.BORDER_CONSTANT) for t in tiles]
    cv2.imwrite(os.path.join(out, "cameras.jpg"), np.hstack(tiles))
    print(f"all: {os.path.join(out, 'cameras.jpg')}")


if __name__ == "__main__":
    main()
