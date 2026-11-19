"""Scan -> highlight -> Loaded / Skip, with no cameras: a drawn board and a made-up bag label.

usage: python test_scan.py BOARD [out.png]

BOARD is a name under boards/ (see prepare.py). Makes a Code 128 label of a
BOM line's part number, feeds it to the bag scanner as a still, and checks that
the scan picks that line, that Loaded and Skip move on, and that progress
counts. Writes the window to out.png. Nothing is written to the board's own
state file.
"""
import argparse
import os
import sys
import tempfile
import time

import deps
cv2 = deps.cv2()            # noqa: E402  OpenCV, or one line saying how to install it
import numpy as np

import placer


def label_image(code):
    import zxingcpp
    bc = np.array(zxingcpp.write_barcode(zxingcpp.BarcodeFormat.Code128, code, 0, 0))
    bc = np.repeat(np.repeat(bc, 2, axis=1), 3, axis=0)       # whole-number scaling keeps the bars readable
    h, w = bc.shape
    lab = np.full((h + 140, w + 120, 3), 255, np.uint8)
    lab[40:40 + h, 60:60 + w] = cv2.cvtColor(bc, cv2.COLOR_GRAY2BGR)
    cv2.putText(lab, code, (60, h + 100), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2)
    bag = np.full((1080, 1920, 3), (90, 110, 130), np.uint8)
    y, x = (1080 - lab.shape[0]) // 2, (1920 - lab.shape[1]) // 2
    bag[y:y + lab.shape[0], x:x + lab.shape[1]] = lab
    return bag


def main():
    board = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else None
    tmp = tempfile.mkdtemp()
    probe = placer.App(argparse.Namespace(board=board, camera="none", bag_camera="none",
                                          state=os.path.join(tmp, "probe.json")))
    i, ln = next((i, ln) for i, ln in enumerate(probe.index.lines)
                 if len(probe.todo(i)) >= 3 and any(len(a) >= 6 for a in ln["aliases"]))
    code = max(ln["aliases"], key=len)
    bag = os.path.join(tmp, "bag.png")
    cv2.imwrite(bag, label_image(code))
    app = placer.App(argparse.Namespace(board=board, camera="none", bag_camera=bag,
                                        state=os.path.join(tmp, "state.json")))
    app.scanner.start()
    t0 = time.time()
    while app.line != i and time.time() - t0 < 5:
        time.sleep(0.1)
    app.scanner.running = False
    assert app.line == i, f"scanning {code} did not pick line {i} ({ln['value']})"
    todo = app.todo(i)
    assert app.focus == todo[0], (app.focus, todo)
    print(f"scan {code}: {ln['value']} -> {', '.join(todo)}")
    first = app.focus
    app.do("placed")
    assert first in app.placed and app.focus == todo[1], (app.placed, app.focus)
    second = app.focus
    app.do("skip")
    assert second in app.skipped and app.focus == todo[2], (app.skipped, app.focus)
    app.do("placed")                      # load the third spot, then take it back
    app.do("undo")
    assert app.placed == [first], app.placed
    print(f"Loaded {first}, skipped {second}, undo ok; focus now {app.focus}")

    # Undo on a spot picked with Find clears that spot, not the last one loaded
    app.do("placed")                      # load the third again: it is now the last loaded
    third = app.placed[-1]
    app.set_line(i, first)                # Find the first
    assert app.undo_target() == first, app.undo_target()
    app.do("undo")
    assert first not in app.placed and third in app.placed, app.placed
    app.set_line(i, second)               # a skipped spot can be taken back too
    app.do("undo")
    assert second not in app.skipped, app.skipped
    print(f"Undo on a found spot: cleared {first} (kept {third}), then the skip on {second}")

    # --record writes the window at each scan / Loaded / Skip
    rec = placer.App(argparse.Namespace(board=board, camera="none", bag_camera="none", record=True,
                                        state=os.path.join(tmp, "rec.json")))
    rec.record = os.path.join(tmp, "session")
    os.makedirs(rec.record)
    rec.scanned((i, code, 100), code)
    rec.do("placed")
    frame, H, cc, status = rec.board_view()
    rec.write_record(rec.render(frame, H, cc, status))
    saved = os.listdir(rec.record)
    assert any("scan_" in f and f.endswith("_window.jpg") for f in saved), saved
    print(f"--record saved {saved[0]}")

    # phone photos: a new picture in the bag folder scans once; a picture with no label says so
    drop = os.path.join(tmp, "phone")
    os.makedirs(drop)
    cv2.imwrite(os.path.join(drop, "old.jpg"), label_image(code))          # there before start: ignored
    ph = placer.App(argparse.Namespace(board=board, camera="none", bag_camera="none", bag_folder=drop,
                                       state=os.path.join(tmp, "phone.json")))
    ph.photos.start()
    ph.scanner.start()
    time.sleep(1.5)
    assert ph.line == 0, "a photo already in the folder at start was scanned"
    cv2.imwrite(os.path.join(drop, "blank.jpg"), np.full((600, 800, 3), 200, np.uint8))
    t0 = time.time()
    while "no barcode" not in ph.banner[0] and time.time() - t0 < 5:
        time.sleep(0.1)
    assert "no barcode" in ph.banner[0], ph.banner
    cv2.imwrite(os.path.join(drop, "IMG_0001.jpg"), label_image(code))
    t0 = time.time()
    while ph.line != i and time.time() - t0 < 6:
        time.sleep(0.1)
    ph.scanner.running = ph.photos.running = False
    assert ph.line == i and ph.focus == todo[0], (ph.line, ph.focus)
    print(f"phone photo IMG_0001.jpg -> {ln['value']}, focus {ph.focus}; blank photo -> no barcode message")
    if out:
        frame, H, cc, status = app.board_view()
        cv2.imwrite(out, app.render(frame, H, cc, status))
        print(out)
    print("ok")


if __name__ == "__main__":
    main()
