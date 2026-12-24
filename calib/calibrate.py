#!/usr/bin/env python3
# ====================================================================================================
# FILE: calib/calibrate.py  -  CALIBRATES THE CAMERA with the pictures taken by capture_calib.py
#
# Result: calib/camera.yaml with the focal lengths, the picture centre and the distortion of the lens. Without these
# numbers we could not calculate how far away a marker is.
# How it works: the sheet with 35 markers is flat and its layout is known. OpenCV searches for the camera numbers that
# explain all pictures best. "Reprojection error" = average distance in pixels between calculated and seen corners.
# ====================================================================================================
"""Step 2: calibrate the camera from the saved views of the marker sheet.

The real gap/marker ratio of the printed sheet is unknown until measured, so
by default it is found by a search: the ratio with the lowest reprojection
error wins. Pass --sep-ratio if you measured it (gap_mm / marker_mm).
Writes calib/camera.yaml.
"""
# argparse: reads the options typed after the program name, such as --seconds 30
import argparse
# glob: finds files by a pattern such as *.png
import glob
# os: files, folders, paths and environment variables
import os
# sys: things about the running Python itself (program arguments, import path, exit)
import sys

# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2
# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np

# Let Python find board.py
sys.path.insert(0, os.path.dirname(__file__))
# Sheet description, detector, save function
import board as B  # noqa: E402


# ----------------------------------------------------------------------------------------------------
# FUNCTION collect(images, det): finds the markers in all pictures
# Out: the usable pictures with their corners, and the picture size
# ----------------------------------------------------------------------------------------------------
def collect(images, det):
    # List of usable pictures
    views = []
    # For every file:
    for f in images:
        # load it as a grey picture
        img = cv2.imread(f, cv2.IMREAD_GRAYSCALE)
        # find the markers
        corners, ids, _ = det.detectMarkers(img)
        # At least 6 markers, and no ID twice?
        if ids is not None and len(ids) >= 6 and len(set(ids.ravel().tolist())) == len(ids):
            # use this picture
            views.append((f, corners, ids))
    # Return them, and the size as (width, height)
    return views, img.shape[::-1]


# ----------------------------------------------------------------------------------------------------
# FUNCTION run(views, size, sep, first_id, flags): one calibration with the assumed gap `sep`
# ----------------------------------------------------------------------------------------------------
def run(views, size, sep, first_id=0, flags=0):
    # The sheet with markers of size 1
    b = B.board(1.0, sep, first_id)
    # Lists: real points on the sheet, and the same points in the pictures
    objs, imgs = [], []
    # For every picture:
    for _, corners, ids in views:
        # pair the found corners with their places on the sheet
        o, i = b.matchImagePoints(corners, ids)
        # at least 24 points?
        if o is not None and len(o) >= 24:
            # use the real points
            objs.append(o.astype(np.float32))
            # and the picture points
            imgs.append(i.astype(np.float32))
    # OpenCV calculates the camera numbers
    rms, K, d, rv, tv = cv2.calibrateCamera(objs, imgs, size, None, None, flags=flags)
    # Return everything: error, matrix, distortion, points, position of the sheet in each picture
    return rms, K, d, objs, imgs, rv, tv


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Options:
    ap = argparse.ArgumentParser()
    # the pictures
    ap.add_argument("--images", default="calib/images/*.png")
    # gap / marker size, if it was measured
    ap.add_argument("--sep-ratio", type=float, default=None)
    # file for the result
    ap.add_argument("--out", default="calib/camera.yaml")
    # also calculate the third distortion number
    ap.add_argument("--full-model", action="store_true",
                    help="also fit k3 (default: k3 fixed at 0, safer when views do not reach the image edges)")
    # Read the options
    a = ap.parse_args()

    # Marker detector
    det = B.detector()
    # All picture files in order
    files = sorted(glob.glob(a.images))
    # Find the markers in them
    views, size = collect(files, det)
    # Print how many are usable
    print(f"{len(views)} usable views of {len(files)} images, size {size}")

    # The two missing ids (0, 1) are likely just off-image; check id layout by fit quality.
    # The gap was not measured:
    if a.sep_ratio is None:
        # best result so far: none
        best = None
        # try all ratios from 0.05 to 0.60
        for r in np.arange(0.05, 0.61, 0.01):
            # calibrate and look only at the error
            rms = run(views, size, r)[0]
            # better than before?
            if best is None or rms < best[0]:
                # remember it
                best = (rms, r)
        # refine
        # Then search around the best one in smaller steps
        for r in np.arange(best[1] - 0.01, best[1] + 0.01, 0.001):
            # calibrate again
            rms = run(views, size, r)[0]
            # better?
            if rms < best[0]:
                # remember it
                best = (rms, r)
        # The best ratio
        sep = float(best[1])
        # Print it
        print(f"best gap/marker ratio = {sep:.3f}")
    # The gap was measured:
    else:
        # use this value
        sep = a.sep_ratio

    # Keep the third distortion number at 0 unless the full model is wanted
    flags = 0 if a.full_model else cv2.CALIB_FIX_K3
    # The final calibration
    rms, K, d, objs, imgs, rv, tv = run(views, size, sep, flags=flags)
    # per-view error, to spot bad views
    # Error of every single picture
    errs = []
    # For every picture:
    for o, i, r, t in zip(objs, imgs, rv, tv):
        # calculate where the points should be
        p, _ = cv2.projectPoints(o, r, t, K, d)
        # and how far they are from the seen ones on average
        errs.append(float(np.sqrt(np.mean(np.sum((p.reshape(-1, 2) - i.reshape(-1, 2)) ** 2, 1)))))
    # Angle of view from the matrix and the size of the camera chip
    fovx, fovy, *_ = cv2.calibrationMatrixValues(K, size, 3.76, 2.74)  # OV5647 sensor ~3.76x2.74 mm
    # Print the total error,
    print(f"RMS reprojection error: {rms:.3f} px")
    # the camera numbers,
    print(f"fx={K[0,0]:.1f} fy={K[1,1]:.1f} cx={K[0,2]:.1f} cy={K[1,2]:.1f}  FOV {fovx:.1f}x{fovy:.1f} deg")
    # and the distortion
    print(f"dist (k1 k2 p1 p2 k3) = {np.round(d.ravel(), 4).tolist()}")
    # how far the distortion model moves the image corners: a big number = over-fitted model
    # Width and height
    w, h = size
    # The four corners of the picture
    corner = np.array([[[0, 0]], [[w - 1, 0]], [[0, h - 1]], [[w - 1, h - 1]]], np.float32)
    # Where would they be without distortion?
    und = cv2.undistortPoints(corner, K, d, P=K)
    # Print by how many pixels they move (a big number would be suspicious)
    print("distortion at image corners: " + ", ".join(f"{v:.1f}" for v in np.linalg.norm(und - corner, axis=2).ravel())
          + " px")
    # Print the error of every picture
    print("per-view error px: " + ", ".join(f"{e:.2f}" for e in errs))
    # Save the result
    B.save_camera(a.out, K, d, size, rms, {"sep_ratio": sep, "views": len(objs)})
    # Tell the user
    print(f"saved {a.out}")


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
