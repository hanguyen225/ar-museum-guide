# ====================================================================================================
# FILE: tracker/pose.py  -  WHERE IS THE MARKER? Position and rotation of a marker in space, and smoothing
#
# Input: the 4 corners of a marker in the picture (pixels). Output: "pose" = rotation (rvec) and position (tvec).
#   rvec  3 numbers: the direction is the axis, the length is the angle in radians
#   tvec  3 numbers in metres: right, down, away from the camera
# Parts: solve_marker = calculates the pose, PoseFilter = removes the shaking and keeps a lost marker for a moment
# Used by: ar_tft.py (thread Tracker), ar_live.py, pose_live.py
# ====================================================================================================

"""WP1: marker pose estimation + smoothing (shared by the test script and, later, the renderer)."""
# time: clocks and waiting
import time

# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2
# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np


# ----------------------------------------------------------------------------------------------------
# FUNCTION marker_object_points(size): the 4 corners of a real marker, measured from its middle
# size = side length in metres. Order: top left, top right, bottom right, bottom left.
# ----------------------------------------------------------------------------------------------------
def marker_object_points(size):
    """Corners of a marker of side `size` in its own frame (z=0), in ArUco corner order."""
    # Half of the side
    h = size / 2
    # The corners; the third number is 0 because the marker is flat
    return np.array([[-h, h, 0], [h, h, 0], [h, -h, 0], [-h, -h, 0]], np.float32)


# ----------------------------------------------------------------------------------------------------
# FUNCTION solve_marker(corners, K, dist, size): pose of one marker
# corners = its corners in the picture, K and dist = calibration of the camera, size = real side length
# ----------------------------------------------------------------------------------------------------
def solve_marker(corners, K, dist, size):
    # solvePnP: "where must a square of this real size be, so that the camera sees it exactly like this?"
    # IPPE_SQUARE is the fast and exact method for squares.
    ok, rvec, tvec = cv2.solvePnP(marker_object_points(size), corners.reshape(4, 2), K, dist,
                                  flags=cv2.SOLVEPNP_IPPE_SQUARE)
    # Return rotation and position, or None if it did not work
    return (rvec.ravel(), tvec.ravel()) if ok else None


# ----------------------------------------------------------------------------------------------------
# FUNCTION _quat(rvec): rotation as a quaternion (4 numbers). Two quaternions can be mixed easily, two rvecs cannot.
# ----------------------------------------------------------------------------------------------------
def _quat(rvec):
    # The angle = length of rvec
    a = np.linalg.norm(rvec)
    # No rotation at all?
    if a < 1e-9:
        # Then the "do nothing" quaternion
        return np.array([1.0, 0, 0, 0])
    # The axis, 1 long
    ax = rvec / a
    # Formula: cosine of half the angle, then axis x sine of half the angle
    return np.concatenate([[np.cos(a / 2)], ax * np.sin(a / 2)])


# ----------------------------------------------------------------------------------------------------
# FUNCTION _rvec(q): the way back, quaternion -> rvec
# ----------------------------------------------------------------------------------------------------
def _rvec(q):
    # Make it 1 long
    q = q / np.linalg.norm(q)
    # q and -q are the same rotation; choose the one with the smaller angle
    if q[0] < 0:
        # change the sign
        q = -q
    # The angle (clip avoids an error caused by rounding)
    a = 2 * np.arccos(np.clip(q[0], -1, 1))
    # Length of the axis part, never 0
    s = np.sqrt(max(1 - q[0] ** 2, 1e-12))
    # Axis x angle
    return q[1:] / s * a


# ----------------------------------------------------------------------------------------------------
# CLASS PoseFilter: makes the pose of every marker steady
# ----------------------------------------------------------------------------------------------------
class PoseFilter:
    """Per-marker smoothing: exponential filter on position, normalized-lerp on rotation.

    Also keeps the last pose for `hold_s` seconds after the marker is lost, so the
    overlay does not blink when the marker is blocked for a moment.
    """

    # ------------------------------------------------------------------------------------------------
    # __init__(alpha, hold_s, flip_deg)
    # alpha = how much of the new value is used (small = steadier but slower), hold_s = seconds a lost marker stays,
    # flip_deg = a bigger sudden turn than this is probably an error
    # ------------------------------------------------------------------------------------------------
    def __init__(self, alpha=0.35, hold_s=0.3, flip_deg=60):
        # Remember the settings
        self.alpha, self.hold_s, self.flip = alpha, hold_s, np.radians(flip_deg)
        # Table: marker ID -> (rotation, position, last time seen)
        self.state = {}  # id -> (quat, tvec, last_seen)

    # ------------------------------------------------------------------------------------------------
    # update(mid, rvec, tvec, now): a new measurement of the marker mid. Returns the smoothed pose.
    # ------------------------------------------------------------------------------------------------
    def update(self, mid, rvec, tvec, now=None):
        # Current time, unless one was given
        now = time.monotonic() if now is None else now
        # New rotation as a quaternion
        q = _quat(rvec)
        # Do we already know this marker?
        if mid in self.state:
            # Its last smoothed values
            q0, t0, _ = self.state[mid]
            # Same half of the quaternions? (q and -q are the same rotation)
            if np.dot(q, q0) < 0:
                # if not, change the sign
                q = -q
            # big sudden jump in rotation = probably the IPPE ambiguity flip: damp it harder
            # Angle between the old and the new rotation
            ang = 2 * np.arccos(np.clip(abs(np.dot(q, q0)), -1, 1))
            # Normal case: use alpha. Very big sudden turn: use only one fifth of it
            a = self.alpha * (0.2 if ang > self.flip else 1.0)
            # Mix old and new rotation
            q = (1 - a) * q0 + a * q
            # and make it 1 long again
            q /= np.linalg.norm(q)
            # Mix old and new position
            tvec = (1 - self.alpha) * t0 + self.alpha * tvec
        # Remember the result and the time
        self.state[mid] = (q, np.asarray(tvec, float), now)
        # Return it
        return _rvec(q), tvec

    # ------------------------------------------------------------------------------------------------
    # active(now): all markers that are visible, or were visible a moment ago
    # ------------------------------------------------------------------------------------------------
    def active(self, now=None):
        """Poses still valid (seen now or within hold time): {id: (rvec, tvec, age_s)}."""
        # Current time, unless one was given
        now = time.monotonic() if now is None else now
        # Result table
        out = {}
        # For every known marker:
        for mid, (q, t, seen) in list(self.state.items()):
            # seconds since it was seen last
            age = now - seen
            # Not longer than hold_s?
            if age <= self.hold_s:
                # still valid
                out[mid] = (_rvec(q), t, age)
            # Gone for more than 5 seconds:
            elif age > 5:
                # forget it
                del self.state[mid]
        # Return the table
        return out
