"""Live camera preview window for setting up the camera over the board.

Keys: q or Esc closes, s saves a still to shots/preview.png.
"""
import os
import sys
import time

import deps
cv2 = deps.cv2()            # noqa: E402  OpenCV, or one line saying how to install it

index = int(sys.argv[1]) if len(sys.argv) > 1 else 0
here = os.path.dirname(os.path.abspath(__file__))
os.makedirs(os.path.join(here, "shots"), exist_ok=True)
cap = deps.open_camera(index)
cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
win = "Camera preview - fit the whole board inside the box (q to close)"
cv2.namedWindow(win, cv2.WINDOW_NORMAL)
cv2.resizeWindow(win, 1280, 720)
last_save = 0
while True:
    ok, frame = cap.read()
    if not ok:
        time.sleep(0.05)
        continue
    now = time.time()
    if now - last_save > 2:
        cv2.imwrite(os.path.join(here, "shots", "preview_latest.png"), frame)
        last_save = now
    view = frame.copy()
    h, w = view.shape[:2]
    # target box: board (65 x 84 mm) should fill most of the frame height
    m = int(h * 0.06)
    cv2.rectangle(view, (w // 2 - int((h - 2 * m) * 0.65), m), (w // 2 + int((h - 2 * m) * 0.65), h - m), (0, 255, 255), 2)
    cv2.line(view, (w // 2 - 30, h // 2), (w // 2 + 30, h // 2), (0, 255, 255), 2)
    cv2.line(view, (w // 2, h // 2 - 30), (w // 2, h // 2 + 30), (0, 255, 255), 2)
    sharp = cv2.Laplacian(cv2.cvtColor(frame[h // 4:3 * h // 4, w // 4:3 * w // 4], cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
    cv2.putText(view, f"sharpness {sharp:5.0f}  (higher is better)", (20, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 255), 2)
    cv2.imshow(win, view)
    k = cv2.waitKey(1) & 0xFF
    if k in (ord("q"), 27) or cv2.getWindowProperty(win, cv2.WND_PROP_VISIBLE) < 1:
        break
    if k == ord("s"):
        cv2.imwrite(os.path.join(here, "shots", "preview.png"), frame)
cap.release()
cv2.destroyAllWindows()
