"""Bench placement helper: camera over the board, scan a packet, see where it goes.

Two cameras: one looks down at the board, the other (the bag camera) reads the
barcode on a component packet. Scan a bag and the window highlights every
place that part goes on the board, marks pin 1 (or the cathode), and shows a
magnified view of the spot you're on. Press Loaded when the part is down, or
Skip when that spot cannot be loaded now.

Keys (in the window)
  Space   Loaded: mark the highlighted spot loaded and move to the next
  Tab     Skip: leave this spot (orange) and move to the next
  n / p   next / previous BOM line      u   undo the last loaded
  /       type a ref or part number, Enter to jump (e.g. C42, 10k, TPS62)
  d       board view: camera / drawing
  l       re-lock the board automatically   m   lock by clicking holes
  r       rotate the view 90 degrees        z   whole camera / board only
  a       show all loaded parts
  f       autofocus on/off   [ ]  focus nearer / farther (autofocus off)
  g       focus the camera on the board        q, Esc  quit
The buttons along the bottom do the same as the keys.
Click a part on the board to see what goes there.

usage: python placer.py --board mother_hat [--camera 0] [--bag-camera 1]   (after prepare.py; see README.md)
  --camera none        no board camera: a drawing of the board instead
  --bag-camera none    no bag camera: barcodes are read on the board camera
  Either one can also be a still image (for trying the window without a camera).
  python cameras.py lists the cameras and saves a still from each.
"""
import argparse
import json
import math
import os
import re
import sys
import threading
import time

import deps
cv2 = deps.cv2()            # noqa: E402  OpenCV, or one line saying how to install it
import numpy as np

from bom_index import BomIndex
from check_model import board_drawing
import orient
import rings
from features import Keyframe
from rings import project

HERE = os.path.dirname(os.path.abspath(__file__))
CW, CH = 1600, 980          # canvas
PW = 420                     # right panel width
VW, VH = CW - PW, CH - 150   # camera view area
INSET = 380
BAG_W, BAG_H = 396, 223      # bag camera preview, top of the right panel

YELLOW = (0, 230, 255)
GREEN = (60, 220, 60)
MAGENTA = (255, 60, 255)
RED = (40, 40, 255)
CYAN = (255, 230, 0)
WHITE = (255, 255, 255)
GREY = (150, 150, 150)
ORANGE = (0, 140, 255)
FONT = cv2.FONT_HERSHEY_SIMPLEX


def ppm_at(H, x, y):
    """Camera pixels per board mm near (x, y)."""
    p = project(H, [[x, y], [x + 1, y], [x, y + 1]])
    return float((np.linalg.norm(p[1] - p[0]) + np.linalg.norm(p[2] - p[0])) / 2)


def text(img, s, org, scale=0.6, color=WHITE, thick=1, bg=True):
    if bg:
        (w, h), b = cv2.getTextSize(s, FONT, scale, thick)
        x, y = int(org[0]), int(org[1])
        cv2.rectangle(img, (x - 2, y - h - 3), (x + w + 2, y + b + 1), (0, 0, 0), -1)
    cv2.putText(img, s, (int(org[0]), int(org[1])), FONT, scale, color, thick, cv2.LINE_AA)


def wrap(s, width):
    out, line = [], ""
    for word in s.split():
        if len(line) + len(word) + 1 > width:
            out.append(line)
            line = word
        else:
            line = (line + " " + word).strip()
    if line:
        out.append(line)
    return out


class Camera(threading.Thread):
    def __init__(self, index):
        super().__init__(daemon=True)
        self.index = index
        self.cap = deps.open_camera(index)
        if not self.cap.isOpened():
            sys.exit(f"camera {index} did not open: run python cameras.py to see which numbers work, "
                     "and close any other program using it")
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
        self.frame = None
        self.stamp = 0.0
        self.lock = threading.Lock()
        self.running = True
        self.autofocus = True
        self.focus = 30
        self.pending = []
        self.sweep_roi = None
        self.sweep_msg = ""
        self.sweep_done = 0.0
        self.focus_saved = False         # True once a fixed focus is known (from a sweep or the state file)

    def set_focus(self, auto=None, step=0, value=None):
        if value is not None:
            with self.lock:
                self.autofocus, self.focus = False, int(value)
                self.pending.append((False, self.focus))
            self.focus_saved = True
            return
        with self.lock:
            if auto is not None:
                self.autofocus = auto
            if step:
                self.autofocus = False
                self.focus = int(min(255, max(0, self.focus + step)))
            self.pending.append((self.autofocus, self.focus))

    def request_sweep(self, roi):
        """Find the sharpest fixed focus for the camera-pixel box roi."""
        with self.lock:
            self.sweep_roi = roi

    def _grab(self, settle):
        t0 = time.time()
        f = None
        while time.time() - t0 < settle:
            ok, fr = self.cap.read()
            if ok:
                f = fr
                with self.lock:
                    self.frame, self.stamp = fr, time.time()
        return f

    def _sweep(self, roi):
        # The C920's sharp zone on a board 25-30 cm away is narrow (2026-10-16: sharpness 780 at 20,
        # 300 at 10, 100 at 30, flat above 50), so: coarse steps until well past the peak, then
        # the steps either side (the C920 moves in steps of 5: 21-24 read back as 20). Autofocus hunts
        # on a PCB; a fixed setting comes back exactly.
        x0, y0, x1, y1 = [int(v) for v in roi]
        self.cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)
        scores = {}

        def measure(fv):
            self.cap.set(cv2.CAP_PROP_FOCUS, fv)
            self._grab(0.3)                      # the lens moves; drop the frames from before
            vals = []
            for _ in range(2):
                f = self._grab(0.12)
                if f is None:
                    continue
                g = cv2.cvtColor(f[max(0, y0):y1, max(0, x0):x1], cv2.COLOR_BGR2GRAY)
                if g.size:
                    vals.append(float(cv2.Laplacian(g, cv2.CV_64F).var()))
            scores[fv] = float(np.mean(vals)) if vals else 0.0
            return scores[fv]

        values = list(range(0, 251, 10))
        low = 0
        for i, fv in enumerate(values):
            self.sweep_msg = f"Focusing on the board... {fv}/250"
            v = measure(fv)
            top = max(scores.values())
            low = low + 1 if v < 0.2 * top and fv > max(scores, key=scores.get) else 0
            if low >= 3:                         # well past the peak
                break
        best = max(scores, key=scores.get)
        for fv in (best - 5, best + 5):
            if 0 <= fv <= 250 and fv not in scores:
                self.sweep_msg = f"Focusing on the board... fine tune {fv}"
                measure(fv)
        best = max(scores, key=scores.get)
        self.cap.set(cv2.CAP_PROP_FOCUS, best)
        self._grab(0.3)
        spread = max(scores.values()) / max(min(scores.values()), 1e-6)
        with self.lock:
            self.focus, self.autofocus = best, False
        if spread < 1.15:
            self.sweep_msg = "The camera ignored the focus commands: press f for autofocus"
        else:
            self.sweep_msg = f"Focus fixed on the board (setting {best}, kept for next time). f = autofocus."
            self.focus_saved = True
        self.sweep_done = time.time()

    def run(self):
        self.sweep_done = 0.0
        while self.running:
            with self.lock:
                roi, self.sweep_roi = self.sweep_roi, None
            if roi is not None:
                self._sweep(roi)
                continue
            with self.lock:
                pend, self.pending = self.pending, []
            for auto, focus in pend[-1:]:
                self.cap.set(cv2.CAP_PROP_AUTOFOCUS, 1 if auto else 0)
                if not auto:
                    self.cap.set(cv2.CAP_PROP_FOCUS, focus)
            ok, f = self.cap.read()
            if ok:
                with self.lock:
                    self.frame, self.stamp = f, time.time()
            else:
                time.sleep(0.02)
        self.cap.release()

    def latest(self):
        with self.lock:
            return self.frame, self.stamp


class StillSource:
    """A still image standing in for a camera (trying the window, tests)."""

    def __init__(self, path):
        self.index = os.path.basename(path)
        self.frame = cv2.imread(path)
        if self.frame is None:
            sys.exit(f"{path}: not an image")
        self.autofocus = True
        self.focus = 30
        self.running = True
        self.sweep_msg = ""
        self.sweep_done = 0.0
        self.focus_saved = False

    def request_sweep(self, roi):
        pass

    def set_focus(self, auto=None, step=0, value=None):
        pass

    def latest(self):
        return self.frame, time.time()

    def start(self):
        pass


def open_source(spec):
    """--camera / --bag-camera value: a camera number, an image file, or none."""
    if spec is None or str(spec).lower() in ("none", "off", "-1", ""):
        return None
    spec = str(spec)
    if spec.isdigit():
        return Camera(int(spec))
    if os.path.isfile(spec):
        return StillSource(spec)
    sys.exit(f"{spec}: give a camera number (see python cameras.py), an image file, or none")


class Tracker(threading.Thread):
    """Keeps H (board mm -> camera px) locked to the board.

    Each tick re-measures the drilled holes (mounting holes and header pads)
    near where the last H puts them. If the board moved too far for that,
    SIFT features against a keyframe find it again, and the holes are then
    re-measured from there. From nothing, the copper mounting-hole rings
    give the first lock.
    """

    def __init__(self, cam, model, H=None):
        super().__init__(daemon=True)
        self.cam, self.model = cam, model
        self.H = H
        self.quality = None
        self.kf = None
        self.kf_time = 0.0
        self.fails = 0
        self.want_auto = False
        self.manual_H = None
        self.running = True
        self.lock = threading.Lock()
        self.status = "starting"

    def get(self):
        with self.lock:
            return self.H, self.quality, self.status

    def request_auto(self):
        self.want_auto = True

    def set_manual(self, H):
        self.manual_H = H

    def _refine(self, frame, H0, gray):
        H = H0
        info = None
        for _ in range(2):
            Hn, info = rings.refine_holes(frame, H, self.model, gray=gray)
            if Hn is None:
                return None, info
            H = Hn
        ok = info["rms_mm"] is not None and info["rms_mm"] < 0.2 and info["points"] >= 8
        return (H if ok else None), info

    def _accept(self, frame, H, info, how):
        with self.lock:
            self.H = H
            self.quality = info
            self.fails = 0
            self.status = f"locked ({how}: {info['points']} holes measured, fit {info['rms_mm']:.2f} mm)"
        now = time.time()
        if self.kf is None or (now - self.kf_time > 15 and info["points"] >= 25):
            self.kf = Keyframe(frame, H, self.model)
            self.kf_time = now

    def run(self):
        last_boot = 0.0
        while self.running:
            frame, _ = self.cam.latest()
            if frame is None:
                time.sleep(0.1)
                continue
            gray = rings.copper_image(frame)
            if self.manual_H is not None:
                H0, self.manual_H = self.manual_H, None
                Hn, info = self._refine(frame, H0, gray)
                if Hn is not None:
                    self.kf = None
                    self._accept(frame, Hn, info, "from your clicks")
                else:
                    with self.lock:
                        self.H, self.status = H0, "locked from your clicks only (holes not re-measured)"
                    self.kf = Keyframe(frame, H0, self.model)
                    self.kf_time = time.time()
                continue
            if self.want_auto:
                self.want_auto = False
                self.kf = None
                with self.lock:
                    self.H = None
            H = self.H
            if H is not None:
                Hn, info = self._refine(frame, H, gray)
                if Hn is not None:
                    self._accept(frame, Hn, info, "holes")
                    time.sleep(0.15)
                    continue
                if self.kf is not None:
                    Hf, n = self.kf.track(frame)
                    if Hf is not None:
                        Hn, info = self._refine(frame, Hf, gray)
                        if Hn is not None:
                            self._accept(frame, Hn, info, "moved")
                            continue
                        if n >= 40:
                            with self.lock:
                                self.H = Hf
                                self.status = f"tracking by image features ({n} matches), holes covered?"
                            time.sleep(0.15)
                            continue
                self.fails += 1
                with self.lock:
                    if self.fails > 4:
                        self.status = "lost the board: hands in the way? It re-locks by itself, or press l"
                time.sleep(0.2)
                if self.fails < 10:
                    continue
            if time.time() - last_boot < 1.5:
                time.sleep(0.1)
                continue
            last_boot = time.time()
            with self.lock:
                if self.H is None:
                    self.status = "looking for the board's mounting holes..."
            Hb, binfo = rings.bootstrap(self.model, frame, gray)
            if Hb is not None:
                Hn, info = self._refine(frame, Hb, gray)
                if Hn is not None:
                    self.kf = None
                    self._accept(frame, Hn, info, "found")
                    continue
            with self.lock:
                if self.H is None:
                    self.status = "board not found yet: keep the whole board in view, or press m to click its holes"


class Inspector(threading.Thread):
    """Watches the focused spot: finds the part being placed and how it is turned."""

    def __init__(self, cam, tracker, model, get_focus):
        super().__init__(daemon=True)
        self.cam, self.tracker, self.model, self.get_focus = cam, tracker, model, get_focus
        self.ref = orient.BoardRef(model)
        self.result = None           # (time, ref, advice dict)
        self.running = True
        self.frozen_for = None

    def run(self):
        while self.running:
            time.sleep(0.35)
            frame, _ = self.cam.latest()
            H, _, status = self.tracker.get()
            if frame is None or H is None or not status.startswith("locked"):
                continue
            part, line = self.get_focus()
            fref = part["ref"] if part else None
            if fref != self.frozen_for:
                self.ref.freeze(part)
                self.frozen_for = fref
                self.result = None
            try:
                W = self.ref.warp(frame, H)
                ch = self.ref.changed(W)
                self.ref.update(W)
                if part is None or ch is None:
                    continue
                cue = orient.cue_for(part, line)
                target = project(self.ref.S, [[part["x"], part["y"]]])[0]
                cands = orient.find_bodies(ch, part, near_xy=target)
                if not cands:
                    continue
                # a part that was just lifted leaves a part-sized "ghost" for a
                # few seconds: prefer the candidate whose pin-1 mark shows
                pick = None
                cands = [c for c in cands if not orient.looks_like_board(W, c[0])]
                if not cands:
                    continue
                for rect, core in cands:
                    p1, conf = orient.find_pin1(W, rect, core, cue)
                    if conf >= 0.3:
                        pick = (rect, p1)
                        break
                if pick is None:
                    pick = (cands[0][0], None)
                adv = orient.advise(part, pick[0], pick[1], self.ref.S, cue)
                if adv["dist_mm"] >= 8:
                    # not this part: something else changed on the board (a hand, a mounting hole's
                    # glare); 2026-10-16 gave "turn it 35 deg" for a hole 40 mm away
                    continue
                self.result = (time.time(), fref, adv)
            except Exception as e:          # keep the window alive whatever happens
                self.result = None
                print("inspector:", e, flush=True)


PHOTO_EXT = (".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff")


class PhotoFolder(threading.Thread):
    """Bag photos from a phone: each new picture in a folder is scanned once.

    Point it at the folder the phone's photos sync to (OneDrive camera upload, Phone Link,
    a shared folder). Pictures already there at start are left alone.
    """
    oneshot = True

    def __init__(self, folder):
        super().__init__(daemon=True)
        if not os.path.isdir(folder):
            sys.exit(f"--bag-folder {folder}: no such folder")
        self.folder = folder
        self.index = os.path.basename(os.path.normpath(folder))
        self.running = True
        self.lock = threading.Lock()
        self.frame, self.stamp, self.name = None, 0.0, ""
        self.msg = ("", 0.0)
        self.known = {e.name for e in os.scandir(folder)}

    def run(self):
        sizes = {}
        while self.running:
            try:
                new = [e for e in os.scandir(self.folder) if e.is_file() and e.name not in self.known]
            except OSError:
                new = []
            for e in sorted(new, key=lambda e: e.stat().st_mtime):
                low = e.name.lower()
                if not low.endswith(PHOTO_EXT):
                    if low.endswith((".heic", ".heif")):
                        self.msg = (f"{e.name}: HEIC photos can't be read. iPhone: Settings > Camera > Formats > "
                                    "Most Compatible", time.time())
                    self.known.add(e.name)
                    continue
                size = e.stat().st_size
                if sizes.get(e.name) != size or size == 0:      # still syncing: wait for the size to settle
                    sizes[e.name] = size
                    continue
                img = cv2.imdecode(np.fromfile(e.path, np.uint8), cv2.IMREAD_COLOR)
                self.known.add(e.name)
                if img is None:
                    self.msg = (f"{e.name}: not a picture it can read", time.time())
                    continue
                with self.lock:
                    self.frame, self.stamp, self.name = img, time.time(), e.name
            time.sleep(0.5)

    def latest(self):
        with self.lock:
            return self.frame, self.stamp


class Scanner(threading.Thread):
    """Reads packet barcodes from one or more sources (bag camera, board camera, phone photo folder)."""

    def __init__(self, sources, index, on_match, on_miss=None):
        super().__init__(daemon=True)
        self.sources = [s for s in sources if s is not None]
        self.index, self.on_match, self.on_miss = index, on_match, on_miss
        self.running = True
        self.reads = []          # (time, text, format, line or None)
        self.boxes = {}          # source -> (time, [(4 corner points in its px, matched)])
        self.last_match = 0.0
        self.prev = {}           # live source -> BOM lines seen in its last frame
        self.done = {}           # one-shot source -> stamp of the last photo read
        try:
            import zxingcpp
            self.zx = zxingcpp
        except ImportError:
            self.zx = None

    @staticmethod
    def _rescues(gray):
        """Cleaned-up copies of a phone photo for a Data Matrix the plain read missed: (image, scale).
        A glare band and smudged thermal print on a DigiKey label (2026-10-16, the CL10B105 bag) read
        only after one of these."""
        half = cv2.resize(gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        yield cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(gray)[::2, ::2].copy(), 0.5
        th = cv2.adaptiveThreshold(cv2.GaussianBlur(gray, (5, 5), 0), 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                   cv2.THRESH_BINARY, 101, 10)
        th = cv2.morphologyEx(th, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        yield cv2.resize(th, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA), 0.5
        yield cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(half), 0.5
        for s in (0.33, 0.25):
            yield cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_AREA), s

    def _decode(self, gray, oneshot):
        """[(barcode, scale)]; a photo with nothing on the BOM gets the clean-up retries."""
        try:
            res = [(r, 1.0) for r in self.zx.read_barcodes(gray)]
        except Exception:
            res = []
        if oneshot and not any(self.index.match(r.text) for r, _ in res):
            for im, s in self._rescues(gray):
                try:
                    more = [(r, s) for r in self.zx.read_barcodes(im) if self.index.match(r.text)]
                except Exception:
                    more = []
                if more:
                    return res + more
        return res

    def _read(self, src, frame, oneshot):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        res = self._decode(gray, oneshot)
        now = time.time()
        seen = set()
        boxes = []
        fired = False
        for r, sc in res:
            txt = r.text
            m = self.index.match(txt)
            fmt = str(r.format).split(".")[-1]
            self.reads.append((now, txt, fmt, m))
            try:
                q = r.position
                boxes.append(([(p.x / sc, p.y / sc) for p in (q.top_left, q.top_right, q.bottom_right, q.bottom_left)],
                              bool(m)))
            except AttributeError:
                pass
            if m:
                seen.add(m[0])
                self.last_match = now
                # a live camera fires once per appearance; each photo fires once (the same bag again is fine)
                if not fired and (oneshot or m[0] not in self.prev.get(src, set())):
                    self.on_match(m, txt)
                    fired = oneshot
        if boxes or oneshot:
            self.boxes[src] = (now, boxes)
        if oneshot and not seen and self.on_miss:
            self.on_miss(src, bool(res))
        self.reads = [x for x in self.reads if now - x[0] < 6][-12:]
        self.prev[src] = seen

    def run(self):
        if self.zx is None:
            return
        while self.running:
            for src in self.sources:
                frame, stamp = src.latest()
                if frame is None:
                    continue
                oneshot = getattr(src, "oneshot", False)
                if oneshot:
                    if self.done.get(src) == stamp:
                        continue
                    self.done[src] = stamp
                self._read(src, frame, oneshot)
            time.sleep(0.12)


def pin1(part):
    pads = [p for p in part["pads"] if p["num"]]
    for name in ("1", "A1"):
        for p in pads:
            if p["num"] == name:
                return p
    nums = [p for p in pads if p["num"].isdigit()]
    return min(nums, key=lambda p: int(p["num"])) if nums else None


def polarity(part):
    """(kind, instruction) for the part's orientation."""
    ref, fp = part["ref"], part["footprint"]
    prefix = re.sub(r"\d+$", "", ref)
    npads = len({p["num"] for p in part["pads"] if p["num"]})
    if prefix in ("R", "C", "FB", "L", "F") and not re.search(r"CP_|Polarized|Tantal", fp):
        return "none", "No polarity: either way round."
    if fp.startswith("ublox_"):
        return "pin1", "Pin 1 is the corner by the red u-blox logo on the label: put that corner on the red ring."
    if prefix == "D" and npads == 2:
        return "cathode", "Cathode (band or green mark) to the K end."
    if prefix == "J":
        return "pin1", "Match the connector body to the outline; pin 1 is the red dot."
    return "pin1", "Pin 1 (dot or notch on the part) to the red dot."


class App:
    def __init__(self, args, cam=None):
        bdir = args.board if os.path.isdir(args.board) else os.path.join(HERE, "boards", args.board)
        self.board_name = os.path.basename(os.path.normpath(bdir))
        self.shots = os.path.join(bdir, "shots")
        os.makedirs(self.shots, exist_ok=True)
        self.model = json.load(open(os.path.join(bdir, "model.json")))
        self.model["holes"].sort(key=lambda h: int(re.sub(r"\D", "", h["ref"]) or 0))
        self.index = BomIndex(os.path.join(bdir, "index.json"))
        self.parts = {p["ref"]: p for p in self.model["parts"]}
        self.state_path = getattr(args, "state", None) or os.path.join(bdir, "state.json")
        st = {}
        if os.path.exists(self.state_path):
            try:
                st = json.load(open(self.state_path, encoding="utf-8-sig"))
            except ValueError:
                st = {}
        self.placed = list(st.get("placed", []))
        self.skipped = list(st.get("skipped", []))
        self.focused_once = False
        self.saved_at = 0.0
        # --record: a picture of the window at each scan, Loaded and Skip (how-to guides, checking later)
        self.record = None
        if getattr(args, "record", False):
            self.record = os.path.join(bdir, "session", time.strftime("%Y-%m-%d_%H%M"))
            os.makedirs(self.record, exist_ok=True)
        self.to_record = []          # event names waiting for the next drawn frame
        self.buttons = []
        self.rot = int(st.get("rot", 0))
        self.zoom_board = bool(st.get("zoom_board", True))
        H = np.array(st["H"]) if st.get("H") else None
        self.line = int(st.get("line", 0)) % len(self.index.lines)
        self.focus = None
        self.banner = ("", 0.0)
        self.typing = None
        self.show_all = False
        self.manual = None          # list of camera points while clicking holes
        self.roi = None
        self.D = None
        self.H_view = None           # board mm -> pixels of the board image on screen now
        self.flash = 0.0             # time of the last scan, for the pulse on the board
        self.drawing, self.drawing_H = board_drawing(self.model)
        # board camera (None: the drawing only) and bag camera (None: read barcodes on the board camera)
        self.cam = cam if cam is not None else open_source(getattr(args, "camera", "0"))
        self.bag = open_source(getattr(args, "bag_camera", None))
        self.view = "camera" if self.cam is not None else "drawing"
        if self.cam is not None and st.get("focus") is not None:
            # a fixed focus found earlier: no autofocus hunting, no sweep at start (g sweeps again)
            self.cam.set_focus(value=st["focus"])
            self.focused_once = True
        self.started = time.time()
        self.tracker = Tracker(self.cam, self.model, H) if self.cam is not None else None
        self.inspector = Inspector(self.cam, self.tracker, self.model, self.focus_part) if self.cam is not None else None
        folder = getattr(args, "bag_folder", None)
        self.photos = PhotoFolder(folder) if folder else None
        srcs = [s for s in (self.bag or self.cam, self.photos) if s is not None]
        self.scanner = Scanner(srcs, self.index, self.scanned, self.photo_miss) if srcs else None
        self.total = sum(1 for ln in self.index.lines for r in ln["refs"] if r in self.parts and r not in ln["dnp"])
        self.pick_focus()

    # ----- state -----
    def save(self):
        H = self.tracker.get()[0] if self.tracker else None
        st = {"placed": self.placed, "skipped": self.skipped, "rot": self.rot, "zoom_board": self.zoom_board,
              "line": self.line, "H": H.tolist() if H is not None else None,
              "focus": self.cam.focus if self.cam is not None and not self.cam.autofocus else None}
        self.saved_at = time.time()
        tmp = self.state_path + ".tmp"
        json.dump(st, open(tmp, "w"), indent=1)
        os.replace(tmp, self.state_path)

    def cur(self):
        return self.index.lines[self.line]

    def refs(self):
        return [r for r in self.cur()["refs"] if r in self.parts]

    def focus_part(self):
        if not self.focus or self.focus not in self.parts:
            return None, None
        if self.focus in self.placed:
            return None, None
        return self.parts[self.focus], self.cur()

    def check(self):
        """Fresh inspector advice for the focused ref, or None."""
        if self.inspector is None or self.view != "camera":
            return None
        r = self.inspector.result
        if r is None or r[1] != self.focus or time.time() - r[0] > 1.5:
            return None
        return r[2]

    def draw_check(self, img, Hx, adv, scale=1.0):
        """Found body (cyan), its pin 1 (red ring) and a curved arrow for the turn."""
        box = np.int32(np.round(project(Hx, adv["box_mm"])))
        cv2.polylines(img, [box], True, (255, 255, 0), 2, cv2.LINE_AA)
        c = project(Hx, [adv["center_mm"]])[0]
        if "pin1_mm" in adv:
            q = project(Hx, [adv["pin1_mm"]])[0]
            cv2.circle(img, (int(q[0]), int(q[1])), int(8 * scale), RED, 2, cv2.LINE_AA)
        t = adv.get("turn_deg")
        if t is not None and abs(t) >= 8:
            ref_pt = project(Hx, [adv["pin1_mm"]])[0] if "pin1_mm" in adv else project(Hx, [adv["box_mm"][0]])[0]
            a0 = math.degrees(math.atan2(ref_pt[1] - c[1], ref_pt[0] - c[0]))
            rad = int(np.linalg.norm(ref_pt - c) * 1.25)
            a1 = a0 + t
            cv2.ellipse(img, (int(c[0]), int(c[1])), (rad, rad), 0, min(a0, a1), max(a0, a1), ORANGE, 3, cv2.LINE_AA)
            e = c + rad * np.array([math.cos(math.radians(a1)), math.sin(math.radians(a1))])
            tang = np.array([-math.sin(math.radians(a1)), math.cos(math.radians(a1))]) * (1 if t > 0 else -1)
            s0 = e - tang * max(12, rad * 0.25)
            cv2.arrowedLine(img, (int(s0[0]), int(s0[1])), (int(e[0]), int(e[1])), ORANGE, 3, cv2.LINE_AA,
                            tipLength=0.6)
        if adv["dist_mm"] >= 0.5 and adv["dist_mm"] < 8 and self.focus:
            p = self.parts[self.focus]
            tgt = project(Hx, [[p["x"], p["y"]]])[0]
            cv2.arrowedLine(img, (int(c[0]), int(c[1])), (int(tgt[0]), int(tgt[1])), (255, 255, 0), 2,
                            cv2.LINE_AA, tipLength=0.25)

    def pick_focus(self, after=None):
        refs = self.refs()
        todo = [r for r in refs if r not in self.placed and r not in self.cur()["dnp"]]
        todo = [r for r in todo if r not in self.skipped] or todo      # skipped spots last
        if after in refs:
            i = refs.index(after)
            rest = [r for r in refs[i + 1:] + refs[:i + 1] if r in todo]
            self.focus = rest[0] if rest else after
        else:
            self.focus = todo[0] if todo else (refs[0] if refs else None)

    def set_line(self, i, ref=None):
        self.line = i % len(self.index.lines)
        if ref:
            self.focus = ref
        else:
            self.pick_focus()
        self.save()

    def todo(self, i):
        ln = self.index.lines[i]
        return [r for r in ln["refs"] if r in self.parts and r not in self.placed and r not in ln["dnp"]]

    def next_part(self, step=1):
        n = len(self.index.lines)
        for k in range(1, n + 1):
            i = (self.line + step * k) % n
            if self.todo(i):
                self.set_line(i)
                return
        self.banner = ("Every part is placed", time.time())

    def skip_spot(self):
        """Leave the highlighted spot for later and go to the next one."""
        r = self.focus
        refs = self.refs()
        if not r or r not in refs:
            return
        if r not in self.placed and r not in self.skipped:
            self.skipped.append(r)
            self.note(f"skipped_{r}")
        todo = [x for x in self.todo(self.line) if x != r and x not in self.skipped]
        if not todo:
            self.banner = (f"Skipped {r}. No other spots for this part: scan the next bag.", time.time())
            self.save()
            return
        self.banner = (f"Skipped {r} (orange).", time.time())
        i = refs.index(r)
        later = [x for x in refs[i + 1:] + refs[:i] if x in todo]
        self.focus = later[0]
        self.save()

    def focus_board(self):
        if self.tracker is None:
            return
        H, _, _ = self.tracker.get()
        fh, fw = 1080, 1920
        if H is not None:
            x0, y0, x1, y1 = self.model["bbox"]
            c = project(H, [[x0, y0], [x1, y0], [x1, y1], [x0, y1]])
            roi = (max(0, c[:, 0].min()), max(0, c[:, 1].min()), min(fw, c[:, 0].max()), min(fh, c[:, 1].max()))
        else:
            roi = (fw * 0.25, fh * 0.25, fw * 0.75, fh * 0.75)
        self.cam.request_sweep(roi)
        self.focused_once = True

    def scanned(self, m, txt):
        i, alias, _ = m
        ln = self.index.lines[i]
        self.set_line(i)
        self.flash = time.time()
        self.note(f"scan_{ln['refs'][0] if ln['refs'] else i}")
        todo = self.todo(i)
        if todo:
            self.banner = (f"Scanned {alias}: {ln['value']} -> {len(todo)} to load: {', '.join(todo)}", time.time())
        else:
            self.banner = (f"Scanned {alias}: {ln['value']}: every spot is already loaded", time.time())

    def note(self, event):
        if self.record:
            self.to_record.append(event)

    def write_record(self, canvas):
        """Save the window (and the raw camera frames) for the events since the last frame."""
        events, self.to_record = self.to_record, []
        if not events or not self.record:
            return
        stem = os.path.join(self.record, time.strftime("%H%M%S") + "_" + "+".join(events)[:60])
        cv2.imwrite(stem + "_window.jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, 88])
        if self.cam is not None and self.view == "camera":
            raw, _ = self.cam.latest()
            if raw is not None:
                cv2.imwrite(stem + "_board.jpg", raw, [cv2.IMWRITE_JPEG_QUALITY, 90])
        for src in (self.bag, self.photos):
            if src is not None and any(e.startswith("scan_") for e in events):
                img, _ = src.latest()
                if img is not None:
                    cv2.imwrite(stem + "_bag.jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
                    break

    def undo_target(self):
        """The spot Undo acts on: the highlighted one if it is marked (loaded or skipped), else the last
        loaded. The button names it, so Undo never takes back a part the person did not mean
        (2026-10-16: twice it took back the last IC when C1 was meant; Find C1 then Undo does that)."""
        if self.focus and (self.focus in self.placed or self.focus in self.skipped):
            return self.focus
        return self.placed[-1] if self.placed else None

    def photo_miss(self, src, any_code):
        name = getattr(src, "name", "photo")
        if any_code:
            self.banner = (f"{name}: barcodes read, but none is on this board's BOM", time.time())
        else:
            self.banner = (f"{name}: no barcode found. Closer and sharper, the whole label in the photo.", time.time())

    def mark_loaded(self):
        r = self.focus
        if not r:
            return
        if r in self.placed:
            self.banner = (f"{r} is already loaded (Undo takes it back)", time.time())
            return
        if r in self.cur()["dnp"]:
            self.banner = (f"{r} is not fitted on this board", time.time())
            return
        self.placed.append(r)
        self.note(f"loaded_{r}")
        if r in self.skipped:
            self.skipped.remove(r)
        self.pick_focus(after=r)
        if not self.todo(self.line):
            self.banner = ("All spots for this part are loaded. Scan the next bag.", time.time())
        else:
            self.banner = (f"{r} loaded. Next: {self.focus}", time.time())
        self.save()

    # ----- geometry -----
    def view_transform(self, frame, H):
        fh, fw = frame.shape[:2]
        if self.zoom_board and H is not None:
            x0, y0, x1, y1 = self.model["bbox"]
            m = 6
            pts = project(H, [[x0 - m, y0 - m], [x1 + m, y0 - m], [x1 + m, y1 + m], [x0 - m, y1 + m]])
            roi = np.array([pts[:, 0].min(), pts[:, 1].min(), pts[:, 0].max(), pts[:, 1].max()])
        else:
            roi = np.array([0, 0, fw, fh], float)
        if self.roi is None or np.max(np.abs(roi - self.roi)) > 0.04 * max(roi[2] - roi[0], roi[3] - roi[1]):
            self.roi = roi
        x0, y0, x1, y1 = self.roi
        c = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
        rw, rh = x1 - x0, y1 - y0
        if self.rot % 180:
            rw, rh = rh, rw
        s = min(VW / rw, VH / rh)
        a = math.radians(self.rot)
        R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        T1 = np.array([[1, 0, -c[0]], [0, 1, -c[1]], [0, 0, 1]])
        S = np.diag([s, s, 1.0])
        T2 = np.array([[1, 0, VW / 2], [0, 1, VH / 2], [0, 0, 1]])
        return T2 @ S @ R @ T1

    def part_at(self, board_xy):
        bx, by = board_xy
        best = None
        for p in self.model["parts"]:
            if p["side"] != "top" or not p["pads"] or re.match(r"(TP|H)\d", p["ref"]):
                continue
            polys = p["courtyard"] or []
            for pl in polys:
                if len(pl) < 3:
                    continue
                if cv2.pointPolygonTest(np.float32(pl), (bx, by), False) >= 0:
                    xs = [q[0] for q in pl]
                    ys = [q[1] for q in pl]
                    area = (max(xs) - min(xs)) * (max(ys) - min(ys))
                    if best is None or area < best[0]:
                        best = (area, p["ref"])
        return best[1] if best else None

    # ----- drawing -----
    def part_polys(self, part):
        polys = [pl for pl in part["courtyard"] if len(pl) >= 2]
        if not polys:
            pts = []
            for pad in part["pads"]:
                pts += cv2.boxPoints(((pad["x"], pad["y"]), (pad["w"], pad["h"]), -pad["rot"])).tolist()
            if pts:
                x, y, w, h = cv2.boundingRect(np.float32(pts))
                polys = [[[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]]]
        return polys

    def draw_part(self, img, Hx, part, color, thick, detail):
        for pl in self.part_polys(part):
            cv2.polylines(img, [np.int32(np.round(project(Hx, pl)))], False, color, thick, cv2.LINE_AA)
        if not detail:
            return
        kind, _ = polarity(part)
        for pl in part["fab"]:
            cv2.polylines(img, [np.int32(np.round(project(Hx, pl)))], False, WHITE, 1, cv2.LINE_AA)
        for pad in part["pads"]:
            box = cv2.boxPoints(((pad["x"], pad["y"]), (pad["w"], pad["h"]), -pad["rot"]))
            cv2.polylines(img, [np.int32(np.round(project(Hx, box)))], True, (200, 200, 0), 1, cv2.LINE_AA)
        if kind == "none":
            return
        p1 = pin1(part)
        if not p1:
            return
        c = project(Hx, [[p1["x"], p1["y"]]])[0]
        ppm = ppm_at(Hx, p1["x"], p1["y"])
        r = max(4, int(min(p1["w"], p1["h"]) * ppm * 0.5))
        cv2.circle(img, (int(c[0]), int(c[1])), r, RED, 2, cv2.LINE_AA)
        cv2.circle(img, (int(c[0]), int(c[1])), max(2, r // 4), RED, -1, cv2.LINE_AA)
        # label pushed out from the part centre
        pc = project(Hx, [[part["x"], part["y"]]])[0]
        d = c - pc
        n = np.linalg.norm(d)
        d = d / n if n > 1e-3 else np.array([0.0, -1.0])
        lab = "K" if kind == "cathode" else "1"
        lp = c + d * (r + 14)
        text(img, lab, (lp[0] - 6, lp[1] + 6), 0.7 if detail == 2 else 0.5, RED, 2)

    def render(self, frame, H, cc, status):
        canvas = np.zeros((CH, CW, 3), np.uint8)
        D = self.view_transform(frame, H)
        view = cv2.warpAffine(frame, D[:2], (VW, VH), flags=cv2.INTER_AREA if D[0, 0] ** 2 + D[0, 1] ** 2 < 1 else cv2.INTER_LINEAR)
        Hd = D @ H if H is not None else None
        self.H_view = H
        ln = self.cur()
        refs = self.refs()
        if Hd is not None:
            # fill the spots still to load so they stand out: magenta for the one to do now
            fill = view.copy()
            for r in refs:
                if r in ln["dnp"] or r in self.placed:
                    continue
                col = MAGENTA if r == self.focus else (ORANGE if r in self.skipped else YELLOW)
                for pl in self.part_polys(self.parts[r]):
                    if len(pl) >= 3:
                        cv2.fillPoly(fill, [np.int32(np.round(project(Hd, pl)))], col, cv2.LINE_AA)
            cv2.addWeighted(fill, 0.4, view, 0.6, 0, view)
            for pl in self.model["outline"]:
                cv2.polylines(view, [np.int32(np.round(project(Hd, pl)))], False, CYAN, 1, cv2.LINE_AA)
            age = time.time() - self.flash
            if age < 2.5 and self.focus in self.parts:
                # a shrinking ring after each scan, so the eye finds the spot
                p = self.parts[self.focus]
                c = project(Hd, [[p["x"], p["y"]]])[0]
                rad = int(30 + 160 * (1 - age / 2.5) * (0.6 + 0.4 * abs(math.sin(age * 6))))
                cv2.circle(view, (int(c[0]), int(c[1])), rad, MAGENTA, 4, cv2.LINE_AA)
            if self.show_all:
                for r in self.placed:
                    if r in self.parts:
                        self.draw_part(view, Hd, self.parts[r], (0, 140, 0), 1, False)
            for r in refs:
                p = self.parts[r]
                if r in ln["dnp"]:
                    col, th = GREY, 1
                elif r in self.placed:
                    col, th = GREEN, 2
                elif r in self.skipped:
                    col, th = ORANGE, 2
                else:
                    col, th = YELLOW, 2
                if r == self.focus:
                    col = MAGENTA if r not in self.placed else GREEN
                    th = 3
                self.draw_part(view, Hd, p, col, th, 1 if r == self.focus else 0)
                c = project(Hd, [[p["x"], p["y"]]])[0]
                inside = 0 <= c[0] < VW and 0 <= c[1] < VH
                if inside:
                    text(view, r, (c[0] + 10, c[1] - 10), 0.5, col, 1)
                elif r == self.focus:
                    e = np.clip(c, 30, [VW - 30, VH - 30])
                    cv2.arrowedLine(view, (int(VW / 2), int(VH / 2)), (int(e[0]), int(e[1])), MAGENTA, 3, tipLength=0.05)
                    text(view, f"{r} is off camera", (e[0] - 60, e[1]), 0.6, MAGENTA, 1)
            adv = self.check()
            if adv is not None and self.manual is None:
                self.draw_check(view, Hd, adv)
        if self.manual is not None:
            holes = self.model["holes"]
            k = len(self.manual)
            if k < len(holes):
                text(view, f"Click hole {holes[k]['ref']} (see map at right), or press s to skip it. Esc cancels.",
                     (10, 30), 0.7, YELLOW, 2)
            for i, (q, _) in enumerate(self.manual):
                if q is not None:
                    v = D @ np.array([q[0], q[1], 1.0])
                    cv2.circle(view, (int(v[0]), int(v[1])), 8, YELLOW, 2)
        canvas[:VH, :VW] = view
        self.D = D
        self.draw_panel(canvas, frame, H)
        # bottom bar: status, messages, buttons
        y = VH + 18
        col = GREEN if status.startswith("locked") else (GREY if self.view == "drawing" else YELLOW)
        text(canvas, "Board: " + status, (10, y), 0.55, col, 1, bg=False)
        loaded = sum(1 for r in self.placed if r in self.index.by_ref)
        prog = f"Loaded {loaded}/{self.total}   Skipped {len(self.skipped)}"
        (pw, _), _ = cv2.getTextSize(prog, FONT, 0.6, 2)
        text(canvas, prog, (VW - pw - 10, y), 0.6, GREEN if loaded >= self.total else WHITE, 2, bg=False)
        cam_msg = ""
        if self.cam is not None and (time.time() - getattr(self.cam, "sweep_done", 0) < 8 or
                                     self.cam.sweep_msg.startswith("Focusing")):
            cam_msg = self.cam.sweep_msg
        if self.photos is not None and self.photos.msg[1] > self.banner[1]:
            self.banner = self.photos.msg
        msg, t0 = self.banner
        line2 = ""
        if self.typing is not None:
            line2 = "Find: " + self.typing + "_   (Enter to jump, Esc to cancel)"
        elif cam_msg:
            line2 = cam_msg
        elif msg and time.time() - t0 < 6:
            line2 = msg
        elif self.scanner is not None:
            reads = [r for r in self.scanner.reads if time.time() - r[0] < 3]
            if reads:
                shown = []
                for _, txt, fmt, m in reads[-3:]:
                    t = re.sub(r"[\x00-\x1f\u2400-\u241f]", "|", txt)
                    t = t.encode("ascii", "replace").decode()
                    shown.append(f"{fmt}: {t[:34]}" + ("" if m else " (not in BOM)"))
                line2 = "Read  " + "   ".join(shown)
            elif self.scanner.zx is None:
                line2 = "Barcode reader not installed (zxing-cpp)"
        if line2:
            text(canvas, line2[:130], (10, y + 24), 0.55, YELLOW, 1, bg=False)
        self.draw_buttons(canvas, VH + 56)
        return canvas

    # (label, key, action, relative width, fill colour)
    BUTTONS = [("Loaded", "Space", "placed", 2.2, (40, 120, 40)), ("Skip", "Tab", "skip", 1.6, (20, 90, 170)),
               ("Next part", "n", "next", 1, None), ("Back", "p", "back", 1, None), ("Undo", "u", "undo", 1, None),
               ("Find", "/", "find", 1, None), ("Board view", "d", "view", 1, None),
               ("Focus", "g", "focus", 1, None), ("Re-lock", "l", "relock", 1, None)]

    def draw_buttons(self, canvas, y0):
        self.buttons = []
        gap = 8
        unit = (VW - 10 - gap * (len(self.BUTTONS) - 1)) / sum(b[3] for b in self.BUTTONS)
        h = 72
        x0 = 10
        for label, keyname, action, rel, fill in self.BUTTONS:
            w = int(unit * rel)
            off = (action in ("focus", "relock") and self.view != "camera") or (action == "view" and self.cam is None)
            if action == "view":
                label = "Drawing" if self.view == "camera" else "Camera"
            if action == "undo":
                tgt = self.undo_target()
                label = f"Undo {tgt}" if tgt else "Undo"
                off = off or tgt is None
            big = rel > 1
            cv2.rectangle(canvas, (x0, y0), (x0 + w, y0 + h), (35, 35, 35) if off else (fill or (60, 60, 60)), -1)
            cv2.rectangle(canvas, (x0, y0), (x0 + w, y0 + h), (200, 200, 200) if big else (140, 140, 140), 2 if big else 1)
            sc, th = (1.1, 3) if big else (0.6, 2)
            (tw, tth), _ = cv2.getTextSize(label, FONT, sc, th)
            if tw > w - 10:
                sc *= (w - 10) / tw
                (tw, tth), _ = cv2.getTextSize(label, FONT, sc, th)
            cv2.putText(canvas, label, (x0 + (w - tw) // 2, y0 + (40 if big else 32)), FONT, sc,
                        (90, 90, 90) if off else WHITE, th, cv2.LINE_AA)
            (kw, _), _ = cv2.getTextSize(keyname, FONT, 0.45, 1)
            cv2.putText(canvas, keyname, (x0 + (w - kw) // 2, y0 + 62), FONT, 0.45, GREY, 1, cv2.LINE_AA)
            if not off:
                self.buttons.append(((x0, y0, x0 + w, y0 + h), action))
            x0 += w + gap

    def do(self, action):
        if action == "placed":
            self.mark_loaded()
        elif action == "view":
            if self.cam is not None:
                self.view = "drawing" if self.view == "camera" else "camera"
                self.roi = None
        elif action == "skip":
            self.skip_spot()
        elif action == "next":
            self.next_part(1)
        elif action == "back":
            self.set_line(self.line - 1)
        elif action == "undo":
            r = self.undo_target()
            if r:
                for marks in (self.placed, self.skipped):
                    if r in marks:
                        marks.remove(r)
                if r in self.index.by_ref:
                    self.set_line(self.index.by_ref[r], r)
                self.banner = (f"Took back {r}: it is to do again", time.time())
                self.save()
        elif action == "find":
            self.typing = ""
        elif action == "focus":
            self.focus_board()
        elif action == "relock" and self.tracker is not None:
            self.tracker.request_auto()
            self.roi = None

    def draw_bag(self, canvas, x, y):
        """Bag preview: the bag camera live, or the latest phone photo for a few seconds after it
        arrives. Green boxes on labels that match the BOM, red on the rest."""
        cv2.rectangle(canvas, (x - 2, y - 2), (x + BAG_W + 2, y + BAG_H + 2), (80, 80, 80), 1)
        now = time.time()
        src, label, keep = None, "", 1.0
        if self.photos is not None and self.photos.stamp and (self.bag is None or now - self.photos.stamp < 8):
            src, label, keep = self.photos, "Phone photo: " + self.photos.name[-30:], 8.0
        elif self.bag is not None:
            src, label = self.bag, "Bag camera: hold the label here"
        if src is None:
            if self.photos is not None:
                msg = ["Bag photos: take a photo of", "the label; it arrives in", self.photos.folder[-34:]]
            elif self.scanner:
                msg = ["No bag camera:", "barcodes are read on the", "board camera"]
            else:
                msg = ["No camera for bags:", "use Find (/) to pick a part"]
            for i, s in enumerate(msg):
                text(canvas, s, (x + 20, y + 60 + 30 * i), 0.6, GREY, 1, bg=False)
            return
        frame, _ = src.latest()
        if frame is None:
            text(canvas, "Waiting for the bag camera...", (x + 20, y + BAG_H // 2), 0.6, YELLOW, 1, bg=False)
            return
        fh, fw = frame.shape[:2]
        s = min(BAG_W / fw, BAG_H / fh)
        w, h = int(fw * s), int(fh * s)
        ox, oy = x + (BAG_W - w) // 2, y + (BAG_H - h) // 2
        canvas[oy:oy + h, ox:ox + w] = cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)
        t, boxes = self.scanner.boxes.get(src, (0.0, [])) if self.scanner else (0.0, [])
        if now - t < keep:
            for pts, ok in boxes:
                q = np.int32([[ox + px * s, oy + py * s] for px, py in pts])
                cv2.polylines(canvas, [q], True, GREEN if ok else RED, 2, cv2.LINE_AA)
        if self.scanner and now - self.scanner.last_match < keep:
            cv2.rectangle(canvas, (x - 2, y - 2), (x + BAG_W + 2, y + BAG_H + 2), GREEN, 3)
        text(canvas, label, (x + 4, y + BAG_H - 8), 0.45, WHITE, 1)

    def draw_panel(self, canvas, frame, H):
        x = VW + 12
        ln = self.cur()
        refs = self.refs()
        self.draw_bag(canvas, x, 12)
        y = 12 + BAG_H + 30
        text(canvas, f"Part {self.line + 1}/{len(self.index.lines)}: {ln['value']}", (x, y), 0.7, YELLOW, 2, bg=False)
        y += 26
        for s in wrap(f"{ln['mpn']}  {ln['maker']}", 44)[:2]:
            text(canvas, s, (x, y), 0.5, WHITE, 1, bg=False)
            y += 20
        text(canvas, ln["footprint"][:46], (x, y), 0.45, GREY, 1, bg=False)
        y += 26
        # refs grid
        col = 0
        for r in refs:
            mark = "x" if r in self.placed else ("-" if r in ln["dnp"] else (">" if r in self.skipped else " "))
            c = GREEN if r in self.placed else (GREY if r in ln["dnp"] else (MAGENTA if r == self.focus else
                                                                           (ORANGE if r in self.skipped else WHITE)))
            text(canvas, f"[{mark}]{r}", (x + col * 80, y), 0.5, c, 2 if r == self.focus else 1, bg=False)
            col += 1
            if col == 5:
                col, y = 0, y + 22
        if col:
            y += 22
        done = sum(1 for r in refs if r in self.placed)
        need = sum(1 for r in refs if r not in ln["dnp"])
        text(canvas, f"{done}/{need} loaded for this part",(x, y), 0.5, GREEN if done >= need else WHITE, 1, bg=False)
        y += 26
        if self.focus:
            p = self.parts[self.focus]
            kind, instr = polarity(p)
            text(canvas, f"{self.focus}", (x, y), 0.65, MAGENTA, 2, bg=False)
            y += 22
            for s in wrap(instr, 46):
                text(canvas, s, (x, y), 0.5, RED if kind != "none" else WHITE, 1, bg=False)
                y += 20
            adv = self.check()
            if adv is not None:
                turn, where = orient.describe(adv)
                ok = turn.startswith(("Pin 1 is the right", "Square"))
                for s in wrap("Seen: " + turn, 44):
                    text(canvas, s, (x, y), 0.55, GREEN if ok else ORANGE, 2, bg=False)
                    y += 22
                text(canvas, where, (x, y), 0.5, GREEN if where.startswith("Centred") else WHITE, 1, bg=False)
                y += 22
            note = ln["dnp"].get(self.focus) or ln["notes"].get(self.focus, "")
            for s in wrap(note, 50)[:3]:
                text(canvas, s, (x, y), 0.42, GREY, 1, bg=False)
                y += 18
        # inset
        iy = CH - INSET - 14
        cv2.rectangle(canvas, (x - 2, iy - 2), (x + INSET + 2, iy + INSET + 2), (80, 80, 80), 1)
        if self.manual is not None:
            self.draw_hole_map(canvas, x, iy)
            return
        if H is None or not self.focus:
            text(canvas, "Board not locked yet", (x + 20, iy + INSET // 2), 0.6, YELLOW, 1)
            return
        p = self.parts[self.focus]
        xs = [q[0] for pl in self.part_polys(p) for q in pl]
        ys = [q[1] for pl in self.part_polys(p) for q in pl]
        span = max(5.0, 2.4 * max(max(xs) - min(xs), max(ys) - min(ys)))
        c = project(H, [[p["x"], p["y"]]])[0]
        ppm = ppm_at(H, p["x"], p["y"])
        z = INSET / (span * ppm)
        a = math.radians(self.rot)
        R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        A = np.array([[1, 0, INSET / 2], [0, 1, INSET / 2], [0, 0, 1]]) @ np.diag([z, z, 1]) @ R @ \
            np.array([[1, 0, -c[0]], [0, 1, -c[1]], [0, 0, 1]])
        inset = cv2.warpAffine(frame, A[:2], (INSET, INSET), flags=cv2.INTER_CUBIC)
        Hz = A @ H
        # neighbours faintly, then the part itself
        for r in self.refs():
            if r != self.focus:
                self.draw_part(inset, Hz, self.parts[r], YELLOW if r not in self.placed else GREEN, 1, 0)
        col = GREEN if self.focus in self.placed else MAGENTA
        self.draw_part(inset, Hz, p, col, 2, 2)
        adv = self.check()
        if adv is not None:
            self.draw_check(inset, Hz, adv, scale=1.5)
        text(inset, f"{self.focus}  x{z:.1f}", (6, 20), 0.55, col, 1)
        canvas[iy:iy + INSET, x:x + INSET] = inset

    def draw_hole_map(self, canvas, x, iy):
        x0, y0, x1, y1 = self.model["bbox"]
        s = (INSET - 40) / max(x1 - x0, y1 - y0)
        a = math.radians(self.rot)
        R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        M = np.array([[1, 0, x + INSET / 2], [0, 1, iy + INSET / 2], [0, 0, 1]]) @ np.diag([s, s, 1]) @ R @ \
            np.array([[1, 0, -(x0 + x1) / 2], [0, 1, -(y0 + y1) / 2], [0, 0, 1]])
        for pl in self.model["outline"]:
            cv2.polylines(canvas, [np.int32(project(M, pl))], False, CYAN, 1, cv2.LINE_AA)
        j4 = self.parts.get("J4")
        if j4:
            self.draw_part(canvas, M, j4, GREY, 1, 0)
        k = len(self.manual)
        for i, h in enumerate(self.model["holes"]):
            c = project(M, [[h["x"], h["y"]]])[0]
            colr = YELLOW if i == k else (GREEN if i < k and self.manual[i][0] is not None else GREY)
            cv2.circle(canvas, (int(c[0]), int(c[1])), 9, colr, 2 if i == k else 1, cv2.LINE_AA)
            text(canvas, h["ref"], (c[0] + 10, c[1] + 5), 0.5, colr, 1)
        text(canvas, "40-pin header shown grey", (x + 6, iy + INSET - 8), 0.45, GREY, 1)

    # ----- input -----
    def on_mouse(self, event, mx, my, flags, _):
        if event != cv2.EVENT_LBUTTONDOWN:
            return
        for (x0, y0, x1, y1), action in self.buttons:
            if x0 <= mx <= x1 and y0 <= my <= y1:
                if self.manual is None:
                    self.do(action)
                return
        if self.D is None or mx >= VW or my >= VH:
            return
        cam = np.linalg.inv(self.D) @ np.array([mx, my, 1.0])
        cam = cam[:2] / cam[2]
        if self.manual is not None:
            self.manual.append((cam.tolist(), self.model["holes"][len(self.manual)]))
            self.finish_manual()
            return
        H = self.H_view
        if H is None:
            return
        b = np.linalg.inv(H) @ np.array([cam[0], cam[1], 1.0])
        ref = self.part_at((b[0] / b[2], b[1] / b[2]))
        if ref and ref in self.index.by_ref:
            self.set_line(self.index.by_ref[ref], ref)
            self.banner = (f"{ref}: {self.cur()['value']}", time.time())
        elif ref:
            self.banner = (f"{ref} is not a part to place", time.time())

    def finish_manual(self, force=False):
        holes = self.model["holes"]
        if len(self.manual) < len(holes) and not force:
            return
        got = [(q, h) for q, h in self.manual if q is not None]
        self.manual = None
        if len(got) < 3:
            self.banner = ("Need at least 3 holes to lock by hand", time.time())
            return
        src = np.float32([[h["x"], h["y"]] for _, h in got])
        dst = np.float32([q for q, _ in got])
        H = None
        if len(got) >= 4:
            H, _ = cv2.findHomography(src, dst, 0)
        if H is None or abs(np.linalg.det(H[:2, :2])) < 1e-6:
            A, _ = cv2.estimateAffine2D(src, dst)
            H = np.vstack([A, [0, 0, 1]])
        self.tracker.set_manual(H)
        self.roi = None
        self.banner = ("Locked from the holes you clicked", time.time())

    def key(self, k):
        if k < 0:
            return True
        if self.typing is not None:
            if k in (13, 10):
                hit = self.index.search(self.typing)
                if hit:
                    self.set_line(hit[0], hit[1])
                else:
                    self.banner = (f"Nothing matches '{self.typing}'", time.time())
                self.typing = None
            elif k == 27:
                self.typing = None
            elif k == 8:
                self.typing = self.typing[:-1]
            elif 32 <= (k & 0xFF) < 127:
                self.typing += chr(k & 0xFF)
            return True
        if self.manual is not None:
            if k == 27:
                self.manual = None
            elif k == ord("s"):
                self.manual.append((None, self.model["holes"][len(self.manual)]))
                self.finish_manual()
            return True
        c = chr(k & 0xFF) if 0 <= (k & 0xFF) < 128 else ""
        if c in ("q",) or k == 27:
            return False
        if c == " ":
            self.do("placed")
        elif k == 9:
            self.do("skip")
        elif c == "n":
            self.do("next")
        elif c == "p":
            self.do("back")
        elif c == "/":
            self.do("find")
        elif c == "l":
            self.do("relock")
        elif c == "g":
            self.do("focus")
        elif c == "d":
            self.do("view")
        elif c == "m" and self.tracker is not None and self.view == "camera":
            self.manual = []
        elif c == "r":
            self.rot = (self.rot + 90) % 360
            self.save()
        elif c == "z":
            self.zoom_board = not self.zoom_board
            self.roi = None
            self.save()
        elif c == "a":
            self.show_all = not self.show_all
        elif c == "u":
            self.do("undo")
        elif self.cam is None:
            pass
        elif c == "f":
            self.cam.set_focus(auto=not self.cam.autofocus)
            self.banner = ("Autofocus " + ("on" if self.cam.autofocus else f"off (focus {self.cam.focus})"), time.time())
        elif c and c in "[]":
            self.cam.set_focus(step=-5 if c == "[" else 5)
            self.banner = (f"Focus {self.cam.focus} (kept for next time)", time.time())
            self.save()
        return True

    def board_view(self):
        """(frame, H board mm -> frame px, quality, status) for the board picture shown now."""
        if self.view == "drawing" or self.cam is None:
            why = "drawing (no board camera)" if self.cam is None else "drawing (d shows the camera)"
            return self.drawing, self.drawing_H, None, why
        frame, _ = self.cam.latest()
        H, cc, status = self.tracker.get()
        return frame, H, cc, status

    def threads(self):
        return [t for t in (self.cam, self.bag, self.photos, self.tracker, self.scanner, self.inspector)
                if t is not None]

    def run(self):
        for t in self.threads():
            t.start()
        win = f"PCB Playbook placer - {self.board_name}"
        cv2.namedWindow(win, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(win, CW, CH)
        cv2.setMouseCallback(win, self.on_mouse)
        last_shot = 0
        while True:
            frame, H, cc, status = self.board_view()
            if frame is None:
                blank = np.zeros((CH, CW, 3), np.uint8)
                text(blank, "Waiting for the board camera... (d shows the drawing)", (40, 60), 1.0, YELLOW, 2)
                cv2.imshow(win, blank)
                k = cv2.waitKeyEx(50)
                if k in (ord("q"), 27):
                    break
                if k == ord("d"):
                    self.do("view")
                continue
            if self.cam is not None and not self.focused_once and self.view == "camera" and (
                    status.startswith("locked") or time.time() - self.started > 3):
                # focus first: a blurred board may never lock. Board area once locked, else the middle
                self.focus_board()
            if self.cam is not None and self.cam.focus_saved and self.cam.sweep_done > self.saved_at:
                self.save()
            canvas = self.render(frame, H, cc, status)
            cv2.imshow(win, canvas)
            self.write_record(canvas)
            if time.time() - last_shot > 3:
                # snapshots let a remote helper (or Claude) see what the bench sees
                cv2.imwrite(os.path.join(self.shots, "placer_latest.jpg"), canvas, [cv2.IMWRITE_JPEG_QUALITY, 85])
                if self.cam is not None:
                    raw, _ = self.cam.latest()
                    if raw is not None:
                        cv2.imwrite(os.path.join(self.shots, "raw_latest.png"), raw)
                if self.bag is not None:
                    bag, _ = self.bag.latest()
                    if bag is not None:
                        cv2.imwrite(os.path.join(self.shots, "bag_latest.jpg"), bag, [cv2.IMWRITE_JPEG_QUALITY, 85])
                last_shot = time.time()
            k = cv2.waitKeyEx(15)
            if not self.key(k):
                break
            if cv2.getWindowProperty(win, cv2.WND_PROP_VISIBLE) < 1:
                break
        self.save()
        for t in self.threads():
            t.running = False
        time.sleep(0.3)
        cv2.destroyAllWindows()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True, help="name under boards/ or a folder with model.json + index.json")
    ap.add_argument("--camera", default="0", help="board camera: number, image file, or none (drawing only)")
    ap.add_argument("--bag-camera", default="none",
                    help="camera for packet barcodes: number, image file, or none (read them on the board camera)")
    ap.add_argument("--record", action="store_true",
                    help="save the window at each scan, Loaded and Skip to boards/<name>/session/ (for how-to guides)")
    ap.add_argument("--bag-folder",
                    help="folder that phone photos arrive in: each new photo of a bag label scans like the bag camera")
    a = ap.parse_args()
    if a.camera == a.bag_camera and str(a.camera).isdigit():
        sys.exit("--camera and --bag-camera are the same camera: run python cameras.py to tell them apart")
    App(a).run()


if __name__ == "__main__":
    main()
