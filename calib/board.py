"""Shared helpers for the printed 5x7 DICT_6X6_250 marker sheet (an ArUco GridBoard)."""
import cv2
import numpy as np

# hide GridBoard border warnings (the call moved in newer OpenCV versions)
try:
    cv2.setLogLevel(2)
except AttributeError:
    try:
        cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
    except AttributeError:
        pass

DICT_NAME = "6X6_250"
COLS, ROWS = 5, 7


def dictionary():
    return cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, "DICT_" + DICT_NAME))


def detector():
    p = cv2.aruco.DetectorParameters()
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    return cv2.aruco.ArucoDetector(dictionary(), p)


def board(marker_len=1.0, sep=0.2, first_id=0):
    """GridBoard in any unit. Intrinsics only depend on the sep/marker ratio, not the unit."""
    ids = np.arange(first_id, first_id + COLS * ROWS, dtype=np.int32)
    return cv2.aruco.GridBoard((COLS, ROWS), marker_len, sep, dictionary(), ids)


def save_camera(path, K, dist, size, rms, extra=None):
    fs = cv2.FileStorage(path, cv2.FILE_STORAGE_WRITE)
    fs.write("image_width", size[0])
    fs.write("image_height", size[1])
    fs.write("camera_matrix", K)
    fs.write("dist_coeffs", dist)
    fs.write("rms_px", float(rms))
    for k, v in (extra or {}).items():
        fs.write(k, v)
    fs.release()


def load_camera(path):
    fs = cv2.FileStorage(path, cv2.FILE_STORAGE_READ)
    K = fs.getNode("camera_matrix").mat()
    d = fs.getNode("dist_coeffs").mat()
    size = (int(fs.getNode("image_width").real()), int(fs.getNode("image_height").real()))
    fs.release()
    return K, d, size
