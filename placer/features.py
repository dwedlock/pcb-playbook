"""Track the board by matching image features against a registered keyframe.

A keyframe is a camera frame whose board homography is known (from the
copper rings or from clicked holes). Each new frame is matched to it with
SIFT; RANSAC gives the frame-to-keyframe homography, so the board pose
follows the board when it is moved, rotated or partly covered by a hand.
"""
import deps
cv2 = deps.cv2()            # noqa: E402  OpenCV, or one line saying how to install it
import numpy as np

from rings import project


class Keyframe:
    def __init__(self, frame, H, model, scale=0.5, sift=None):
        self.scale = scale
        self.H = H
        self.sift = sift or cv2.SIFT_create(nfeatures=4000, contrastThreshold=0.02)
        g = cv2.cvtColor(cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        mask = np.zeros(g.shape, np.uint8)
        S = np.diag([scale, scale, 1.0])
        for pl in model["outline"]:
            pts = project(S @ H, pl)
            cv2.polylines(mask, [np.int32(np.round(pts))], False, 255, 2)
        # fill the board: flood from outside, invert
        ff = mask.copy()
        cv2.floodFill(ff, np.zeros((g.shape[0] + 2, g.shape[1] + 2), np.uint8), (0, 0), 128)
        inside = np.where(ff == 128, 0, 255).astype(np.uint8)
        if inside.mean() > 250:          # board corner touches (0, 0): fall back to the hull
            x0, y0, x1, y1 = model["bbox"]
            hull = project(S @ H, [[x0, y0], [x1, y0], [x1, y1], [x0, y1]])
            inside = np.zeros(g.shape, np.uint8)
            cv2.fillPoly(inside, [np.int32(hull)], 255)
        inside = cv2.erode(inside, np.ones((5, 5), np.uint8))
        self.kp, self.des = self.sift.detectAndCompute(g, inside)
        self.pts = np.float32([k.pt for k in self.kp]) / scale if self.kp else np.zeros((0, 2), np.float32)
        self.matcher = cv2.FlannBasedMatcher({"algorithm": 1, "trees": 4}, {"checks": 48})

    def __len__(self):
        return len(self.kp)

    def track(self, frame):
        """Returns (H, inliers) for the frame, or (None, inliers)."""
        if self.des is None or len(self.kp) < 20:
            return None, 0
        g = cv2.cvtColor(cv2.resize(frame, None, fx=self.scale, fy=self.scale, interpolation=cv2.INTER_AREA),
                         cv2.COLOR_BGR2GRAY)
        kp, des = self.sift.detectAndCompute(g, None)
        if des is None or len(kp) < 20:
            return None, 0
        pairs = self.matcher.knnMatch(self.des, des, k=2)
        good = [m for m, n in (p for p in pairs if len(p) == 2) if m.distance < 0.75 * n.distance]
        if len(good) < 15:
            return None, len(good)
        src = self.pts[[m.queryIdx for m in good]]
        dst = np.float32([kp[m.trainIdx].pt for m in good]) / self.scale
        M, inl = cv2.findHomography(src, dst, cv2.RANSAC, 4.0, maxIters=3000, confidence=0.999)
        if M is None:
            return None, 0
        n = int(inl.sum())
        if n < 15:
            return None, n
        H = M @ self.H
        return H / H[2, 2], n
