"""The two outside packages, asked for in one place so a missing one says what to do.

    import deps
    cv2 = deps.cv2()            # OpenCV, or one line naming the install command (no traceback)
    cap = deps.open_camera(0)   # the camera, opened the way this operating system wants
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
INSTALL = "python -m pip install -r requirements.txt   (in this folder; README.md, 'Install')"


class Missing(SystemExit):
    """A package from requirements.txt is not installed."""


def cv2():
    try:
        import cv2 as m
    except ImportError:
        raise Missing(f"this needs OpenCV (opencv-python), which is not installed: {INSTALL}") from None
    return m


def zxingcpp():
    try:
        import zxingcpp as m
    except ImportError:
        raise Missing(f"this needs the barcode reader (zxing-cpp), which is not installed: {INSTALL}") from None
    return m


def open_camera(index):
    """cv2.VideoCapture for a camera number. DirectShow on Windows (it opens fast and honours the MJPG request);
    the system's own backend elsewhere, where DirectShow does not exist and the old call never opened a camera."""
    c = cv2()
    return c.VideoCapture(index, c.CAP_DSHOW) if os.name == "nt" else c.VideoCapture(index)
