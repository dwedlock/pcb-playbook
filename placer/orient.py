"""Find the part being placed and say how to turn it.

The board is kept as a reference image in board coordinates (top view, a
fixed number of pixels per mm). Anything that differs from it now and has
about the size of the part's body is taken as the part: its box gives the
angle, and a pin-1 cue on the part (the u-blox logo, a dot, a diode band)
says which corner is pin 1. Comparing that with the footprint's pin 1 gives
"turn it 90 degrees clockwise" and the like.
"""
import math
import re
import time

import deps
cv2 = deps.cv2()            # noqa: E402  OpenCV, or one line saying how to install it
import numpy as np

from rings import project

PPM = 12.0          # reference image pixels per board mm
MARGIN = 4.0        # mm around the board outline


def _board_matrix(model):
    x0, y0, _, _ = model["bbox"]
    return np.array([[PPM, 0, (MARGIN - x0) * PPM], [0, PPM, (MARGIN - y0) * PPM], [0, 0, 1]], np.float64)


class BoardRef:
    """What the board looks like without whatever is being placed now."""

    def __init__(self, model, absorb_after=5.0):
        self.model = model
        self.S = _board_matrix(model)
        x0, y0, x1, y1 = model["bbox"]
        self.size = (int((x1 - x0 + 2 * MARGIN) * PPM), int((y1 - y0 + 2 * MARGIN) * PPM))
        self.ref = None
        self.prev = None
        self.still_since = None
        self.absorb_after = absorb_after
        self.frozen = None          # (x0, y0, x1, y1) in ref px: keep "before" there
        mask = np.zeros(self.size[::-1], np.uint8)
        for pl in model["outline"]:
            cv2.polylines(mask, [np.int32(np.round(project(self.S, pl)))], False, 255, 2)
        ff = mask.copy()
        cv2.floodFill(ff, np.zeros((mask.shape[0] + 2, mask.shape[1] + 2), np.uint8), (0, 0), 128)
        self.board = np.where(ff == 128, 0, 255).astype(np.uint8)
        self.near = cv2.dilate(self.board, np.ones((int(3 * PPM),) * 2, np.uint8))

    def warp(self, frame, H):
        M = H @ np.linalg.inv(self.S)
        return cv2.warpPerspective(frame, M, self.size, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                   borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0)).astype(np.float32)

    def update(self, W, now=None):
        """Feed a warped frame; pixels that stay unchanged for a while join the reference."""
        now = now or time.time()
        if self.ref is None:
            self.ref = W.copy()
            self.prev = W
            self.still_since = np.full(W.shape[:2], now, np.float64)
            return
        d = np.abs(cv2.GaussianBlur(W, (5, 5), 0) - cv2.GaussianBlur(self.prev, (5, 5), 0)).max(axis=2)
        moving = d > 18
        self.still_since[moving] = now
        absorb = (now - self.still_since) > self.absorb_after
        if self.frozen is not None:
            x0, y0, x1, y1 = self.frozen
            absorb[y0:y1, x0:x1] = False
        a = absorb[..., None]
        self.ref = np.where(a, 0.7 * self.ref + 0.3 * W, self.ref)
        self.prev = W

    def freeze(self, part):
        """Keep the 'before' look of this part's spot while it is being placed."""
        if part is None:
            self.frozen = None
            return
        xs = [q[0] for pl in part["courtyard"] for q in pl] or [part["x"]]
        ys = [q[1] for pl in part["courtyard"] for q in pl] or [part["y"]]
        pad = 3.0
        c = project(self.S, [[min(xs) - pad, min(ys) - pad], [max(xs) + pad, max(ys) + pad]])
        x0, y0 = np.maximum(0, np.floor(c[0])).astype(int)
        x1, y1 = np.minimum(self.size, np.ceil(c[1])).astype(int)
        self.frozen = (x0, y0, x1, y1)

    def changed(self, W):
        """Mask of what is new on (or just over) the board."""
        if self.ref is None:
            return None
        m = self.board > 0
        # exposure can change when a hand comes in: match brightness first
        g_now = np.median(W[m], axis=0)
        g_ref = np.median(self.ref[m], axis=0)
        gain = np.where(g_now > 1, g_ref / np.maximum(g_now, 1), 1.0)
        Wn = W * gain
        d = np.abs(cv2.GaussianBlur(Wn, (0, 0), 4) - cv2.GaussianBlur(self.ref, (0, 0), 4)).max(axis=2)
        out = ((d > 55) & (self.near > 0)).astype(np.uint8) * 255
        return out


def body_size(part):
    """Body (fab outline) width and height in mm, in the footprint's own frame."""
    pts = [q for pl in part["fab"] for q in pl] or [q for pl in part["courtyard"] for q in pl]
    if not pts:
        return None
    a = np.float32(pts)
    # undo the footprint rotation so w/h are the part's own axes
    t = math.radians(part["rot"])
    c, s = math.cos(t), math.sin(t)
    d = a - np.float32([part["x"], part["y"]])
    lx = d[:, 0] * c - d[:, 1] * s
    ly = d[:, 0] * s + d[:, 1] * c
    return float(np.ptp(lx)), float(np.ptp(ly))


def pin1_pad(part):
    for name in ("1", "A1"):
        for p in part["pads"]:
            if p["num"] == name:
                return p
    return None


def cue_for(part, line):
    """Which pin-1 cue to look for on this part."""
    ref = part["ref"]
    prefix = re.sub(r"\d+$", "", ref)
    mpn = (line or {}).get("mpn", "").upper()
    if "SAM-M10Q" in mpn or "SAM-M8Q" in mpn or part["footprint"].startswith("ublox_"):
        return "red_logo"
    npads = len({p["num"] for p in part["pads"] if p["num"]})
    if prefix in ("R", "C", "FB", "L", "F") or npads < 2:
        return "none"
    if prefix == "D" and npads == 2:
        return "band"
    return "dot"


def find_body(changed, part, near_xy=None):
    """Best candidate from find_bodies, or None."""
    c = find_bodies(changed, part, near_xy)
    return c[0] if c else None


def find_bodies(changed, part, near_xy=None):
    """Best place for the part's body in the changed mask (ref px).

    The mask is eroded to a core (tweezers, fingertips at the edge and
    speckle are thinner than the part), the core gives centre and angle, and
    the box is the body size from the footprint. Returns (rect, core) or None.
    """
    bs = body_size(part)
    if bs is None:
        return None
    bw, bh = bs[0] * PPM, bs[1] * PPM
    small = min(bw, bh)
    if small < 10:
        return None                      # too small to see reliably at this scale
    m = cv2.morphologyEx(changed, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    e = max(3, int(0.3 * small)) | 1
    core = cv2.erode(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (e, e)))
    contours, _ = cv2.findContours(core, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    want = (max(1.0, bw - e), max(1.0, bh - e))
    cands = []
    for c in contours:
        area = cv2.contourArea(c)
        if area < 0.25 * want[0] * want[1]:
            continue
        rect = cv2.minAreaRect(c)
        (cx, cy), (w, h), ang = rect
        lo, hi = sorted((w, h))
        wlo, whi = sorted(want)
        if not (0.5 * wlo < lo < 1.8 * wlo + 4 and 0.5 * whi < hi < 1.8 * whi + 4):
            continue
        err = abs(lo - wlo) / wlo + abs(hi - whi) / whi
        if near_xy is not None:
            err += 0.02 * math.hypot(cx - near_xy[0], cy - near_xy[1]) / PPM
        cands.append((err, rect, c))
    out = []
    for err, rect, c in sorted(cands, key=lambda t: t[0])[:4]:
        (cx, cy), (w, h), ang = rect
        # put the known body size on the core's axes
        if (w >= h) == (bw >= bh):
            body = ((cx, cy), (bw, bh), ang)
        else:
            body = ((cx, cy), (bh, bw), ang)
        out.append((body, c))
    return out


def _corners(rect):
    return cv2.boxPoints(rect)


def find_pin1(W, rect, contour, cue):
    """Pin-1 corner (ref px) and a confidence 0..1, or (None, 0)."""
    box = _corners(rect)
    (cx, cy), (w, h), _ = rect
    mask = np.zeros(W.shape[:2], np.uint8)
    cv2.fillPoly(mask, [np.int32(box)], 255)
    if cue == "red_logo":
        hsv = cv2.cvtColor(np.clip(W, 0, 255).astype(np.uint8), cv2.COLOR_BGR2HSV)
        red = (cv2.inRange(hsv, (0, 140, 110), (4, 255, 255)) | cv2.inRange(hsv, (172, 140, 110), (180, 255, 255)))
        inner = np.zeros_like(mask)
        cv2.fillPoly(inner, [np.int32((box - [cx, cy]) * 0.8 + [cx, cy])], 255)
        red &= inner
        n = int((red > 0).sum())
        if n < 0.002 * w * h:
            return None, 0.0
        ys, xs = np.nonzero(red)
        p = np.array([xs.mean(), ys.mean()])
        d = np.linalg.norm(box - p, axis=1)
        order = np.argsort(d)
        conf = float(min(1.0, (d[order[1]] - d[order[0]]) / (0.3 * min(w, h) + 1e-6)))
        return box[order[0]], conf
    if cue == "dot":
        g = cv2.cvtColor(np.clip(W, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
        r = max(2, int(0.08 * min(w, h)))
        k = 2 * r + 1
        disk = cv2.blur(g, (k, k))
        ring = cv2.blur(g, (3 * k, 3 * k))
        contrast = np.abs(disk - ring)
        inner = cv2.erode(mask, np.ones((max(3, r), max(3, r)), np.uint8))
        scores = []
        for corner in box:
            q = np.zeros_like(mask)
            mid = (corner + np.array([cx, cy])) / 2
            cv2.circle(q, (int(mid[0]), int(mid[1])), int(0.3 * min(w, h)), 255, -1)
            sel = (q > 0) & (inner > 0)
            scores.append(float(contrast[sel].max()) if sel.any() else 0.0)
        order = np.argsort(scores)[::-1]
        if scores[order[0]] < 12:
            return None, 0.0
        conf = float(min(1.0, (scores[order[0]] / max(scores[order[1]], 1e-6) - 1) / 0.6))
        return box[order[0]], conf
    if cue == "band":
        g = cv2.cvtColor(np.clip(W, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
        # the long axis ends: compare the outer fifth at each end
        e = box[1] - box[0]
        f = box[2] - box[1]
        long_ab = (box[0], box[1], box[2], box[3]) if np.linalg.norm(e) >= np.linalg.norm(f) else \
            (box[1], box[2], box[3], box[0])
        a0, a1, b1, b0 = [np.float32(v) for v in long_ab]   # a0->a1 is a long side, b0->b1 the other
        ends = []
        for t0, t1 in ((0.0, 0.22), (0.78, 1.0)):
            poly = np.int32([a0 + (a1 - a0) * t0, a0 + (a1 - a0) * t1, b0 + (b1 - b0) * t1, b0 + (b1 - b0) * t0])
            mm = np.zeros(g.shape, np.uint8)
            cv2.fillPoly(mm, [poly], 255)
            ends.append((float(g[mm > 0].mean()) if (mm > 0).any() else 0.0, poly.mean(axis=0)))
        diff = ends[0][0] - ends[1][0]
        if abs(diff) < 15:
            return None, 0.0
        brighter = ends[0][1] if diff > 0 else ends[1][1]
        return np.float32(brighter), float(min(1.0, abs(diff) / 40))
    return None, 0.0


def advise(part, rect, pin1_ref_px, S, cue):
    """Turn and offset advice. Angles are as seen on a non-mirrored top view."""
    Sinv = np.linalg.inv(S)
    (cx, cy), (w, h), _ = rect
    center_mm = project(Sinv, [[cx, cy]])[0]
    target = np.array([part["x"], part["y"]])
    offset_mm = center_mm - target
    p1 = pin1_pad(part)
    out = {"center_mm": center_mm.tolist(), "offset_mm": offset_mm.tolist(),
           "dist_mm": float(np.linalg.norm(offset_mm)), "cue": cue}
    box_mm = project(Sinv, _corners(rect))
    out["box_mm"] = box_mm.tolist()
    # body axis angle in board mm (y down: + is clockwise on screen)
    e = box_mm[1] - box_mm[0]
    body_ang = math.degrees(math.atan2(e[1], e[0]))
    want_ang = -part["rot"]          # KiCad rot is anticlockwise on screen
    sym = 90.0 if abs(w - h) < 0.15 * max(w, h) else 180.0
    fine = (want_ang - body_ang + sym / 2) % sym - sym / 2
    out["fine_deg"] = float(fine)
    if pin1_ref_px is not None and p1 is not None:
        pin_mm = project(Sinv, [pin1_ref_px])[0]
        v_have = pin_mm - center_mm
        v_want = np.array([p1["x"], p1["y"]]) - target
        turn = math.degrees(math.atan2(v_want[1], v_want[0]) - math.atan2(v_have[1], v_have[0]))
        turn = (turn + 180) % 360 - 180
        out["turn_deg"] = float(turn)
        out["pin1_mm"] = pin_mm.tolist()
    elif cue == "none":
        out["turn_deg"] = float(fine)
    return out


def describe(adv):
    """Plain words for the advice dict: (turn advice, position advice)."""
    if adv is None:
        return "", ""
    words = []
    t = adv.get("turn_deg")
    if t is None:
        words.append("Can't see the pin 1 mark: check it by eye.")
        if abs(adv["fine_deg"]) >= 8:
            words.append(f"Straighten it {abs(adv['fine_deg']):.0f} deg {'clockwise' if adv['fine_deg'] > 0 else 'anticlockwise'}.")
    elif abs(t) < 8:
        words.append("Square to the pads." if adv["cue"] == "none" else "Pin 1 is the right way round.")
    else:
        way = "clockwise" if t > 0 else "anticlockwise"
        a = abs(t)
        if abs(a - 90) < 12:
            words.append(f"Turn it a quarter turn {way}.")
        elif abs(a - 180) < 12:
            words.append("Turn it half a turn.")
        else:
            words.append(f"Turn it about {int(round(a / 5) * 5)} deg {way}.")
    d = adv["dist_mm"]
    if d < 0.5:
        where = "Centred on the spot."
    elif d < 8:
        where = f"{d:.1f} mm off centre: slide it along the arrow."
    else:
        where = "Not on its spot yet."
    return " ".join(words), where


def looks_like_board(W, rect, limit=0.35):
    """True when the box is mostly bare solder mask: a 'ghost' left by a part just lifted."""
    box = np.int32(cv2.boxPoints(rect))
    mask = np.zeros(W.shape[:2], np.uint8)
    cv2.fillPoly(mask, [box], 255)
    hsv = cv2.cvtColor(np.clip(W, 0, 255).astype(np.uint8), cv2.COLOR_BGR2HSV)
    green = cv2.inRange(hsv, (75, 25, 30), (110, 255, 255))
    n = int((mask > 0).sum())
    return n > 0 and float(((green > 0) & (mask > 0)).sum()) / n > limit
