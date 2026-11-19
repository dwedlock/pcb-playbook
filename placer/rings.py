"""Lock the board model onto a camera frame using its drilled holes.

H maps board millimetres (KiCad top view, y down) to camera pixels.

Every drilled feature (mounting holes, through-hole pads such as a 40-pin
header) is a copper ring on solder mask. In an R - B image copper is high and
teal or green mask is low, whatever the hole centre shows (dark mat, white
bench, a pin) and whether SMD pads are tinned or covered in flux. A ring
template is matched near where the current H puts each hole and a homography
is fitted to all of them (refine_holes). Tracking re-runs that every frame.

First lock (bootstrap): rough poses from copper-coloured rings (lock) and from
the green board outline in 4 rotations (silhouette_starts); for each, the
mounting holes are searched widely, a similarity RANSAC keeps the consistent
ones, then refine_holes must find enough holes spread over the board.
sane() rejects poses that are not a board seen roughly from above.

What did not work, so it is not repeated: an intensity template of the board
(flux glare and tinned pads beat it), and a dark-hole template (it locks onto
the gaps between header pads).
"""
import itertools
import math

import deps
cv2 = deps.cv2()            # noqa: E402  OpenCV, or one line saying how to install it
import numpy as np

COPPER_LO1, COPPER_HI1 = (0, 45, 70), (28, 255, 255)
COPPER_LO2, COPPER_HI2 = (165, 45, 70), (180, 255, 255)


def detect_rings(frame, scale=0.5, debug=None):
    """Copper rings in the frame: list of (x, y, outer_d, inner_d) in full-res px."""
    small = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale != 1 else frame
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    cu = cv2.inRange(hsv, COPPER_LO1, COPPER_HI1) | cv2.inRange(hsv, COPPER_LO2, COPPER_HI2)
    cu = cv2.morphologyEx(cu, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    if debug is not None:
        debug["copper"] = cu
    contours, hier = cv2.findContours(cu, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    rings = []
    if hier is None:
        return rings
    hier = hier[0]
    for i, c in enumerate(contours):
        if hier[i][3] != -1:
            continue                      # holes are handled with their parent
        area = cv2.contourArea(c)
        if area < 12:
            continue
        (x, y), r = cv2.minEnclosingCircle(c)
        if r < 2.5 or area / (math.pi * r * r) < 0.6:
            continue
        child = hier[i][2]
        best = None
        while child != -1:
            cc = contours[child]
            ca = cv2.contourArea(cc)
            (xi, yi), ri = cv2.minEnclosingCircle(cc)
            if ca > 3 and math.hypot(xi - x, yi - y) < 0.3 * r and 0.3 < ri / r < 0.85 \
                    and ca / (math.pi * ri * ri + 1e-9) > 0.5:
                if best is None or ca > best[0]:
                    best = (ca, xi, yi, ri)
            child = hier[child][0]
        if best is None:
            continue
        _, xi, yi, ri = best
        rings.append(((x + xi) / 2 / scale, (y + yi) / 2 / scale, 2 * r / scale, 2 * ri / scale))
    return rings


def model_rings(model):
    """Mounting holes and top-visible through-hole round pads: (x, y, outer_d, kind)."""
    out = [(h["x"], h["y"], h["pad_d"], "hole") for h in model["holes"]]
    for p in model["parts"]:
        if p["ref"].startswith("H"):
            continue
        for pad in p["pads"]:
            if pad["type"] == "thru_hole" and pad["drill"] and abs(pad["w"] - pad["h"]) < 1e-6:
                out.append((pad["x"], pad["y"], pad["w"], "pad"))
    return out


def similarity(p1, p2, q1, q2):
    """2x3 similarity mapping p1->q1, p2->q2 (no mirror)."""
    a = complex(*p2) - complex(*p1)
    b = complex(*q2) - complex(*q1)
    if abs(a) < 1e-9:
        return None
    z = b / a
    t = complex(*q1) - z * complex(*p1)
    return np.array([[z.real, -z.imag, t.real], [z.imag, z.real, t.imag], [0, 0, 1]])


def project(H, pts):
    p = np.float32(pts).reshape(-1, 1, 2)
    return cv2.perspectiveTransform(p, H).reshape(-1, 2)


def match(H, mrings, det, tol_mm=0.9, dtol=0.35):
    """Pair model rings with detections near their projection under H."""
    if not det:
        return []
    dpts = np.float32([[d[0], d[1]] for d in det])
    proj = project(H, [[m[0], m[1]] for m in mrings])
    out = []
    used = set()
    for k, m in enumerate(mrings):
        x, y = m[0], m[1]
        p = project(H, [[x, y], [x + 1, y]])
        ppm = float(np.linalg.norm(p[1] - p[0]))
        dist = np.linalg.norm(dpts - proj[k], axis=1)
        j = int(np.argmin(dist))
        if j in used or dist[j] > tol_mm * ppm:
            continue
        if abs(det[j][2] / ppm - m[2]) > dtol * m[2]:
            continue
        used.add(j)
        out.append((k, j, float(dist[j] / ppm)))
    return out


def fit(mrings, det, pairs):
    src = np.float32([[mrings[k][0], mrings[k][1]] for k, _, _ in pairs])
    dst = np.float32([[det[j][0], det[j][1]] for _, j, _ in pairs])
    if len(pairs) >= 6:
        H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
        if H is not None:
            return H
    if len(pairs) >= 3:
        A, _ = cv2.estimateAffine2D(src, dst)
        if A is not None:
            return np.vstack([A, [0, 0, 1]])
    return None


def lock(model, frame, H_prev=None, debug=None):
    """Returns (H, info) or (None, info). info: holes/pads matched, rms mm."""
    det = detect_rings(frame, debug=debug)
    mrings = model_rings(model)
    holes = [i for i, m in enumerate(mrings) if m[3] == "hole"]
    best = None

    def evaluate(H0):
        pairs = match(H0, mrings, det)
        if len(pairs) < 3:
            return None
        H1 = fit(mrings, det, pairs)
        if H1 is None:
            return None
        pairs = match(H1, mrings, det, tol_mm=0.6)
        nh = sum(1 for k, _, _ in pairs if mrings[k][3] == "hole")
        if nh < 2 or len(pairs) < 4:
            return None
        H2 = fit(mrings, det, pairs)
        if H2 is None:
            H2 = H1
        pairs = match(H2, mrings, det, tol_mm=0.5)
        nh = sum(1 for k, _, _ in pairs if mrings[k][3] == "hole")
        rms = math.sqrt(sum(e * e for _, _, e in pairs) / max(len(pairs), 1))
        return (nh * 10 + len(pairs) - rms, H2, {"holes": nh, "pads": len(pairs) - nh, "rms_mm": rms,
                                                   "rings_seen": len(det)})

    if H_prev is not None:
        r = evaluate(H_prev)
        if r and r[2]["holes"] >= 3:
            return r[1], r[2]
    if not holes:      # a board with no mounting hole in its model: nothing to start from (bootstrap tries the outline)
        return None, {"holes": 0, "pads": 0, "rms_mm": None, "rings_seen": len(det)}
    # RANSAC over pairs of detections that could be mounting holes
    hole_d = mrings[holes[0]][2]
    big = sorted(range(len(det)), key=lambda j: -det[j][2])[:12]
    for i, j in itertools.permutations(big, 2):
        di, dj = det[i], det[j]
        if abs(di[2] - dj[2]) > 0.3 * max(di[2], dj[2]):
            continue
        dd = math.hypot(dj[0] - di[0], dj[1] - di[1])
        for a, b in itertools.permutations(holes, 2):
            ma, mb = mrings[a], mrings[b]
            md = math.hypot(mb[0] - ma[0], mb[1] - ma[1])
            ppm = dd / md
            if not (4.0 < ppm < 60.0) or abs(di[2] / ppm - hole_d) > 0.3 * hole_d:
                continue
            H0 = similarity((ma[0], ma[1]), (mb[0], mb[1]), (di[0], di[1]), (dj[0], dj[1]))
            if H0 is None:
                continue
            r = evaluate(H0)
            if r and (best is None or r[0] > best[0]):
                best = r
    if best is None:
        return None, {"holes": 0, "pads": 0, "rms_mm": None, "rings_seen": len(det)}
    return best[1], best[2]


def through_holes(model):
    """Every round drilled feature visible from the top: (x, y, drill_d, outer_d, kind)."""
    out = [(h["x"], h["y"], h["d"], h["pad_d"], "hole") for h in model["holes"]]
    for p in model["parts"]:
        if p["ref"].startswith("H"):
            continue
        for pad in p["pads"]:
            if pad["type"] == "thru_hole" and pad["drill"] and pad["drill"] >= 0.6:
                out.append((pad["x"], pad["y"], pad["drill"], max(pad["w"], pad["h"]), "pad"))
    return out


def _ring_template(r_in, r_out):
    """Copper pad around a hole on solder mask, in the R - B image.

    Returns (template, centre, mask); the hole itself is masked out.
    """
    n = int(2 * (r_out + max(3.0, 0.4 * r_out))) | 1
    c = n // 2
    t = np.full((n, n), -40, np.float32)
    cv2.circle(t, (c, c), int(round(r_out)), 90, -1, cv2.LINE_AA)
    m = np.full((n, n), 255, np.uint8)
    cv2.circle(m, (c, c), int(round(r_in * 0.9)), 0, -1)
    t = cv2.GaussianBlur(t, (0, 0), 0.8)
    return t, c, m


def copper_image(frame):
    """R - B as float32: copper high, teal mask low."""
    b, _, r = cv2.split(frame)
    return r.astype(np.float32) - b.astype(np.float32)


def refine_holes(frame, H, model, search_mm=1.2, min_score=0.55, gray=None, use=("hole", "pad")):
    """Re-measure every drilled hole near where H puts it; fit a new H.

    Returns (H, info) with info: points used, holes used, rms_mm; H is None
    when too few holes were found.
    """
    if gray is None:
        gray = copper_image(frame)
    if H is None or not np.all(np.isfinite(H)):
        return None, {"points": 0, "holes": 0, "rms_mm": None, "full": False}
    gh, gw = gray.shape
    feats = through_holes(model)
    src, dst, kinds, scores = [], [], [], []
    cache = {}
    for x, y, drill, outer, kind in feats:
        if kind not in use:
            continue
        p = project(H, [[x, y], [x + 1, y], [x, y + 1]])
        ppm = float((np.linalg.norm(p[1] - p[0]) + np.linalg.norm(p[2] - p[0])) / 2)
        r = drill / 2 * ppm
        if not np.isfinite(r) or r < 2.0 or r > 80:
            continue
        ro = max(outer / 2 * ppm, r + 1.5)
        key = (round(r * 2) / 2, round(ro * 2) / 2)
        if key not in cache:
            cache[key] = _ring_template(*key)
        t, c, tm = cache[key]
        half = int(search_mm * ppm + t.shape[0] / 2 + 2)
        cx, cy = int(round(p[0][0])), int(round(p[0][1]))
        x0, y0, x1, y1 = cx - half, cy - half, cx + half + 1, cy + half + 1
        if x0 < 0 or y0 < 0 or x1 > gw or y1 > gh:
            continue
        patch = gray[y0:y1, x0:x1]
        res = cv2.matchTemplate(patch, t, cv2.TM_CCOEFF_NORMED, mask=tm)
        res = np.nan_to_num(res, nan=0.0, posinf=0.0, neginf=0.0)
        _, mx, _, loc = cv2.minMaxLoc(res)
        if mx < min_score:
            continue
        lx, ly = loc
        dx = dy = 0.0
        if 0 < lx < res.shape[1] - 1:
            a, b, cc = res[ly, lx - 1], res[ly, lx], res[ly, lx + 1]
            den = a - 2 * b + cc
            dx = 0.5 * (a - cc) / den if abs(den) > 1e-6 else 0.0
        if 0 < ly < res.shape[0] - 1:
            a, b, cc = res[ly - 1, lx], res[ly, lx], res[ly + 1, lx]
            den = a - 2 * b + cc
            dy = 0.5 * (a - cc) / den if abs(den) > 1e-6 else 0.0
        src.append([x, y])
        dst.append([x0 + lx + dx + c, y0 + ly + dy + c])
        kinds.append(kind)
        scores.append(mx)
    info = {"points": len(src), "holes": kinds.count("hole"), "rms_mm": None, "full": False}
    if len(src) < 3:
        return None, info
    src, dst = np.float32(src), np.float32(dst)
    kinds = np.array(kinds)
    spread = np.ptp(src[:, 0]) >= 30 and np.ptp(src[:, 1]) >= 20
    Hn = None
    if spread and len(src) >= 8:
        Hr, inl = cv2.findHomography(src, dst, cv2.RANSAC, 3.0)
        if Hr is not None:
            inl = inl.ravel().astype(bool)
            if np.ptp(src[inl][:, 0]) >= 30 and np.ptp(src[inl][:, 1]) >= 20:
                Hn, _ = cv2.findHomography(src[inl], dst[inl], 0)
                info["full"] = True
    if Hn is None:
        # too few or too bunched (e.g. only the header): correct the old pose
        # by a similarity instead of fitting a new perspective
        pred = project(H, src)
        A, inl = cv2.estimateAffinePartial2D(pred, dst, method=cv2.RANSAC, ransacReprojThreshold=3.0)
        if A is None:
            return None, info
        inl = inl.ravel().astype(bool)
        Hn = np.vstack([A, [0, 0, 1]]) @ H
    if Hn is None or not sane(Hn, model):
        return None, info
    Hn = Hn / Hn[2, 2]
    err = np.linalg.norm(project(Hn, src[inl]) - dst[inl], axis=1)
    ppm = float(np.linalg.norm(project(Hn, [[40, 50], [41, 50]])[1] - project(Hn, [[40, 50]])[0]))
    info.update({"points": int(inl.sum()), "holes": int((kinds[inl] == "hole").sum()),
                 "rms_mm": float(np.sqrt((err ** 2).mean()) / ppm)})
    return Hn, info


def sane(H, model):
    """The board must look like a board seen from roughly above."""
    x0, y0, x1, y1 = model["bbox"]
    c = project(H, [[x0, y0], [x1, y0], [x1, y1], [x0, y1]])
    if not cv2.isContourConvex(np.float32(c).reshape(-1, 1, 2)):
        return False
    e = [np.linalg.norm(c[(i + 1) % 4] - c[i]) for i in range(4)]
    if min(e) < 1:
        return False
    if not (0.8 < e[0] / e[2] < 1.25 and 0.8 < e[1] / e[3] < 1.25):
        return False
    ppm = (e[0] / (x1 - x0) + e[1] / (y1 - y0)) / 2
    if not (3 < ppm < 80):
        return False
    for i in range(4):
        a = c[(i + 1) % 4] - c[i]
        b = c[(i + 3) % 4] - c[i]
        cosang = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))
        if abs(cosang) > 0.35:
            return False
    # no mirror image: board x then y must turn the same way as on screen
    v1, v2 = c[1] - c[0], c[3] - c[0]
    return float(v1[0] * v2[1] - v1[1] * v2[0]) > 0


def silhouette_starts(model, frame):
    """Rough poses from the green board's outline: 4 rotations of its min-area box."""
    small = cv2.resize(frame, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    green = cv2.inRange(hsv, (35, 40, 30), (110, 255, 255))
    green = cv2.morphologyEx(green, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    green = cv2.morphologyEx(green, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(green)
    if n < 2:
        return []
    # pads and the header split the mask into pieces: keep the big pieces,
    # bridge the gaps, then take the largest region
    big = 1 + np.nonzero(stats[1:, cv2.CC_STAT_AREA] >= max(150, 0.08 * stats[1:, cv2.CC_STAT_AREA].max()))[0]
    keep = np.isin(lab, big).astype(np.uint8) * 255
    keep = cv2.morphologyEx(keep, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21)))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(keep)
    if n < 2:
        return []
    i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[i, cv2.CC_STAT_AREA] < 400:
        return []
    ys, xs = np.nonzero(lab == i)
    (cx, cy), (rw, rh), ang = cv2.minAreaRect(np.float32(np.column_stack([xs, ys])) * 4)
    x0, y0, x1, y1 = model["bbox"]
    bw, bh = x1 - x0, y1 - y0
    bc = np.array([(x0 + x1) / 2, (y0 + y1) / 2, 1.0])
    out = []
    for k in range(4):
        a = math.radians(ang + 90 * k)
        # board x runs along the box side at angle a
        sx = (rw if k % 2 == 0 else rh) / bw
        sy = (rh if k % 2 == 0 else rw) / bh
        for s in sorted({round((sx + sy) / 2, 3), round(sx, 3), round(sy, 3)}):
            c, si = math.cos(a), math.sin(a)
            M = np.array([[c * s, -si * s, 0], [si * s, c * s, 0], [0, 0, 1]])
            t = np.array([cx, cy, 1.0]) - M @ bc
            M[0, 2], M[1, 2] = t[0], t[1]
            out.append(M)
    return out


def fit_points(src, dst):
    src, dst = np.float32(src), np.float32(dst)
    if len(src) < 3:
        return None, None
    A, inl = cv2.estimateAffine2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=6.0)
    if A is None:
        return None, None
    return np.vstack([A, [0, 0, 1]]), inl


def bootstrap(model, frame, gray=None):
    """First lock from nothing. Returns (H, info) or (None, info)."""
    if gray is None:
        gray = copper_image(frame)
    starts = []
    H0, rinfo = lock(model, frame)
    if H0 is not None:
        starts.append(H0)
    starts += silhouette_starts(model, frame)
    best = (None, {"points": 0, "holes": 0, "rms_mm": None, "rings_seen": rinfo["rings_seen"]})
    for H in starts:
        # stage A: find the mounting holes with a wide search (a few
        # candidate spots each), then the similarity most of them agree on
        cands = []
        for hi, h in enumerate(model["holes"]):
            for q in _measure(gray, H, {"holes": [h]}, search_mm=4.5, peaks=3):
                cands.append((hi, (h["x"], h["y"]), q))
        Ha = _similarity_ransac(cands, H)
        if Ha is None or not sane(Ha, model):
            continue
        # stage B: every drilled hole, then homography
        Hb = Ha
        info = None
        for _ in range(3):
            Hn, info = refine_holes(frame, Hb, model, gray=gray)
            if Hn is None:
                break
            Hb = Hn
        if info and info["rms_mm"] is not None and info["points"] >= 20 and info["rms_mm"] < 0.2                 and info["full"] and (info["holes"] >= 2 or info["points"] >= 30):
            if best[0] is None or info["points"] > best[1]["points"]:
                info["rings_seen"] = rinfo["rings_seen"]
                best = (Hb, info)
            if info["points"] >= 30:
                break
    return best


def _measure(gray, H, sub, search_mm=6.0, min_score=0.45, peaks=1):
    """Centres of the holes in a mini model (just 'holes'), in camera px."""
    gh, gw = gray.shape
    out = []
    for h in sub["holes"]:
        x, y, drill = h["x"], h["y"], h["d"]
        p = project(H, [[x, y], [x + 1, y], [x, y + 1]])
        ppm = float((np.linalg.norm(p[1] - p[0]) + np.linalg.norm(p[2] - p[0])) / 2)
        r = drill / 2 * ppm
        if not np.isfinite(r) or r < 2.0 or r > 80:
            continue
        t, c, tm = _ring_template(round(r * 2) / 2, round(max(h["pad_d"] / 2 * ppm, r + 1.5) * 2) / 2)
        half = int(search_mm * ppm + t.shape[0] / 2 + 2)
        cx, cy = int(round(p[0][0])), int(round(p[0][1]))
        x0, y0 = max(0, cx - half), max(0, cy - half)
        x1, y1 = min(gw, cx + half + 1), min(gh, cy + half + 1)
        if x1 - x0 <= t.shape[1] or y1 - y0 <= t.shape[0]:
            continue
        res = cv2.matchTemplate(gray[y0:y1, x0:x1], t, cv2.TM_CCOEFF_NORMED, mask=tm)
        res = np.nan_to_num(res, nan=0.0, posinf=0.0, neginf=0.0)
        for _ in range(peaks):
            _, mx, _, loc = cv2.minMaxLoc(res)
            if mx < min_score:
                break
            out.append([x0 + loc[0] + c, y0 + loc[1] + c])
            cv2.circle(res, loc, int(max(3, 1.2 * r)), 0, -1)
    return out


def _similarity_ransac(cands, H_start, tol_mm=0.8):
    """cands: (hole index, board xy, camera xy). Best similarity with >= 3 holes."""
    p = project(H_start, [[0, 0], [1, 0]])
    ppm = float(np.linalg.norm(p[1] - p[0]))
    tol = tol_mm * ppm
    best = None
    for a, b in itertools.combinations(range(len(cands)), 2):
        if cands[a][0] == cands[b][0]:
            continue
        M = similarity(cands[a][1], cands[b][1], cands[a][2], cands[b][2])
        if M is None:
            continue
        s = math.hypot(M[0, 0], M[1, 0])
        if not (0.7 * ppm < s < 1.4 * ppm):
            continue
        hits = {}
        for hi, bxy, q in cands:
            e = float(np.linalg.norm(project(M, [bxy])[0] - np.float32(q)))
            if e < tol and (hi not in hits or e < hits[hi][0]):
                hits[hi] = (e, bxy, q)
        if len(hits) >= 3:
            score = len(hits) - sum(v[0] for v in hits.values()) / (tol * len(hits))
            if best is None or score > best[0]:
                best = (score, hits)
    if best is None:
        return None
    hits = best[1]
    src = np.float32([v[1] for v in hits.values()])
    dst = np.float32([v[2] for v in hits.values()])
    A, _ = cv2.estimateAffinePartial2D(src, dst)
    if A is None:
        return None
    return np.vstack([A, [0, 0, 1]])
