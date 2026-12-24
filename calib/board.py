# ====================================================================================================
# FILE: calib/board.py  -  shared helpers: marker detector, the printed calibration sheet, reading and writing camera.yaml
#
# Used by: ar_tft.py (load_camera, detector), calibrate.py, capture_calib.py, content_preview.py, pose_live.py ...
# The calibration sheet has 5 x 7 markers of the family DICT_6X6_250.
# ====================================================================================================

"""Shared helpers for the printed 5x7 DICT_6X6_250 marker sheet (an ArUco GridBoard)."""
# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2
# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np

# hide GridBoard border warnings (the call moved in newer OpenCV versions)
# Try ...
try:
    # ... to show only errors, no warnings
    cv2.setLogLevel(2)
# This OpenCV version does not have the command:
except AttributeError:
    # try ...
    try:
        # ... the other name of the same command
        cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
    # Not there either:
    except AttributeError:
        # never mind
        pass

# Our marker family
DICT_NAME = "6X6_250"
# Markers per row, and rows, on the sheet
COLS, ROWS = 5, 7


# ----------------------------------------------------------------------------------------------------
# FUNCTION dictionary(): loads the marker family
# ----------------------------------------------------------------------------------------------------
def dictionary():
    # Get it from OpenCV by its name
    return cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, "DICT_" + DICT_NAME))


# ----------------------------------------------------------------------------------------------------
# FUNCTION detector(): the marker detector that all our programs use
# ----------------------------------------------------------------------------------------------------
def detector():
    # Standard settings
    p = cv2.aruco.DetectorParameters()
    # Corners more exact than one pixel
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    # Create and return it
    return cv2.aruco.ArucoDetector(dictionary(), p)


# ----------------------------------------------------------------------------------------------------
# FUNCTION board(marker_len, sep, first_id): description of the printed sheet
# marker_len = side of a marker, sep = gap between two markers (same unit)
# ----------------------------------------------------------------------------------------------------
def board(marker_len=1.0, sep=0.2, first_id=0):
    """GridBoard in any unit. Intrinsics only depend on the sep/marker ratio, not the unit."""
    # The IDs on the sheet: 35 numbers one after the other
    ids = np.arange(first_id, first_id + COLS * ROWS, dtype=np.int32)
    # Create and return the description
    return cv2.aruco.GridBoard((COLS, ROWS), marker_len, sep, dictionary(), ids)


# ----------------------------------------------------------------------------------------------------
# FUNCTION save_camera(path, K, dist, size, rms, extra): writes the calibration into a file
# ----------------------------------------------------------------------------------------------------
def save_camera(path, K, dist, size, rms, extra=None):
    # Open the file for writing
    fs = cv2.FileStorage(path, cv2.FILE_STORAGE_WRITE)
    # Picture width
    fs.write("image_width", size[0])
    # Picture height
    fs.write("image_height", size[1])
    # Camera matrix: focal lengths and picture centre
    fs.write("camera_matrix", K)
    # Distortion of the lens
    fs.write("dist_coeffs", dist)
    # Average error of the calibration in pixels
    fs.write("rms_px", float(rms))
    # Further values, if there are any
    for k, v in (extra or {}).items():
        # write them
        fs.write(k, v)
    # Close the file
    fs.release()


# ----------------------------------------------------------------------------------------------------
# FUNCTION load_camera(path): reads the calibration
# ----------------------------------------------------------------------------------------------------
def load_camera(path):
    # Open the file for reading
    fs = cv2.FileStorage(path, cv2.FILE_STORAGE_READ)
    # Camera matrix
    K = fs.getNode("camera_matrix").mat()
    # Distortion
    d = fs.getNode("dist_coeffs").mat()
    # Picture size
    size = (int(fs.getNode("image_width").real()), int(fs.getNode("image_height").real()))
    # Close the file
    fs.release()
    # Return all three
    return K, d, size
