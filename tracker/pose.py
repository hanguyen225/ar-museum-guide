"""WP1: marker pose estimation + smoothing (shared by the test script and, later, the renderer)."""
import time

import cv2
import numpy as np


def marker_object_points(size):
    """Corners of a marker of side `size` in its own frame (z=0), in ArUco corner order."""
    h = size / 2
    return np.array([[-h, h, 0], [h, h, 0], [h, -h, 0], [-h, -h, 0]], np.float32)


def solve_marker(corners, K, dist, size):
    ok, rvec, tvec = cv2.solvePnP(marker_object_points(size), corners.reshape(4, 2), K, dist,
                                  flags=cv2.SOLVEPNP_IPPE_SQUARE)
    return (rvec.ravel(), tvec.ravel()) if ok else None


def _quat(rvec):
    a = np.linalg.norm(rvec)
    if a < 1e-9:
        return np.array([1.0, 0, 0, 0])
    ax = rvec / a
    return np.concatenate([[np.cos(a / 2)], ax * np.sin(a / 2)])


def _rvec(q):
    q = q / np.linalg.norm(q)
    if q[0] < 0:
        q = -q
    a = 2 * np.arccos(np.clip(q[0], -1, 1))
    s = np.sqrt(max(1 - q[0] ** 2, 1e-12))
    return q[1:] / s * a


class PoseFilter:
    """Per-marker smoothing: exponential filter on position, normalized-lerp on rotation.

    Also keeps the last pose for `hold_s` seconds after the marker is lost, so the
    overlay does not blink when the marker is blocked for a moment.
    """

    def __init__(self, alpha=0.35, hold_s=0.3, flip_deg=60):
        self.alpha, self.hold_s, self.flip = alpha, hold_s, np.radians(flip_deg)
        self.state = {}  # id -> (quat, tvec, last_seen)

    def update(self, mid, rvec, tvec, now=None):
        now = time.monotonic() if now is None else now
        q = _quat(rvec)
        if mid in self.state:
            q0, t0, _ = self.state[mid]
            if np.dot(q, q0) < 0:
                q = -q
            # big sudden jump in rotation = probably the IPPE ambiguity flip: damp it harder
            ang = 2 * np.arccos(np.clip(abs(np.dot(q, q0)), -1, 1))
            a = self.alpha * (0.2 if ang > self.flip else 1.0)
            q = (1 - a) * q0 + a * q
            q /= np.linalg.norm(q)
            tvec = (1 - self.alpha) * t0 + self.alpha * tvec
        self.state[mid] = (q, np.asarray(tvec, float), now)
        return _rvec(q), tvec

    def active(self, now=None):
        """Poses still valid (seen now or within hold time): {id: (rvec, tvec, age_s)}."""
        now = time.monotonic() if now is None else now
        out = {}
        for mid, (q, t, seen) in list(self.state.items()):
            age = now - seen
            if age <= self.hold_s:
                out[mid] = (_rvec(q), t, age)
            elif age > 5:
                del self.state[mid]
        return out
