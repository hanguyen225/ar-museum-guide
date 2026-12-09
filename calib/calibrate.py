#!/usr/bin/env python3
"""Step 2: calibrate the camera from the saved views of the marker sheet.

The real gap/marker ratio of the printed sheet is unknown until measured, so
by default it is found by a search: the ratio with the lowest reprojection
error wins. Pass --sep-ratio if you measured it (gap_mm / marker_mm).
Writes calib/camera.yaml.
"""
import argparse
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import board as B  # noqa: E402


def collect(images, det):
    views = []
    for f in images:
        img = cv2.imread(f, cv2.IMREAD_GRAYSCALE)
        corners, ids, _ = det.detectMarkers(img)
        if ids is not None and len(ids) >= 6 and len(set(ids.ravel().tolist())) == len(ids):
            views.append((f, corners, ids))
    return views, img.shape[::-1]


def run(views, size, sep, first_id=0, flags=0):
    b = B.board(1.0, sep, first_id)
    objs, imgs = [], []
    for _, corners, ids in views:
        o, i = b.matchImagePoints(corners, ids)
        if o is not None and len(o) >= 24:
            objs.append(o.astype(np.float32))
            imgs.append(i.astype(np.float32))
    rms, K, d, rv, tv = cv2.calibrateCamera(objs, imgs, size, None, None, flags=flags)
    return rms, K, d, objs, imgs, rv, tv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", default="calib/images/*.png")
    ap.add_argument("--sep-ratio", type=float, default=None)
    ap.add_argument("--out", default="calib/camera.yaml")
    a = ap.parse_args()

    det = B.detector()
    files = sorted(glob.glob(a.images))
    views, size = collect(files, det)
    print(f"{len(views)} usable views of {len(files)} images, size {size}")

    # The two missing ids (0, 1) are likely just off-image; check id layout by fit quality.
    if a.sep_ratio is None:
        best = None
        for r in np.arange(0.05, 0.61, 0.01):
            rms = run(views, size, r)[0]
            if best is None or rms < best[0]:
                best = (rms, r)
        # refine
        for r in np.arange(best[1] - 0.01, best[1] + 0.01, 0.001):
            rms = run(views, size, r)[0]
            if rms < best[0]:
                best = (rms, r)
        sep = float(best[1])
        print(f"best gap/marker ratio = {sep:.3f}")
    else:
        sep = a.sep_ratio

    rms, K, d, objs, imgs, rv, tv = run(views, size, sep)
    # per-view error, to spot bad views
    errs = []
    for o, i, r, t in zip(objs, imgs, rv, tv):
        p, _ = cv2.projectPoints(o, r, t, K, d)
        errs.append(float(np.sqrt(np.mean(np.sum((p.reshape(-1, 2) - i.reshape(-1, 2)) ** 2, 1)))))
    fovx, fovy, *_ = cv2.calibrationMatrixValues(K, size, 3.76, 2.74)  # OV5647 sensor ~3.76x2.74 mm
    print(f"RMS reprojection error: {rms:.3f} px")
    print(f"fx={K[0,0]:.1f} fy={K[1,1]:.1f} cx={K[0,2]:.1f} cy={K[1,2]:.1f}  FOV {fovx:.1f}x{fovy:.1f} deg")
    print(f"dist (k1 k2 p1 p2 k3) = {np.round(d.ravel(), 4).tolist()}")
    print("per-view error px: " + ", ".join(f"{e:.2f}" for e in errs))
    B.save_camera(a.out, K, d, size, rms, {"sep_ratio": sep, "views": len(objs)})
    print(f"saved {a.out}")


if __name__ == "__main__":
    main()
