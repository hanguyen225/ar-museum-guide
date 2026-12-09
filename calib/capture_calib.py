#!/usr/bin/env python3
"""Step 2: collect calibration views of the marker sheet automatically.

Runs headless. Saves a frame only when it is sharp, shows enough markers, and
looks different enough (position / size / tilt) from the views already saved.
Move the sheet (or the camera) slowly while it runs: near, far, corners of the
image, tilted left/right/up/down.
"""
import argparse
import os
import sys
import time

import cv2
import numpy as np
from picamera2 import Picamera2

sys.path.insert(0, os.path.dirname(__file__))
import board as B  # noqa: E402


def descriptor(corners, w, h):
    pts = np.concatenate([c.reshape(-1, 2) for c in corners])
    cx, cy = pts.mean(0)
    hull = cv2.convexHull(pts.astype(np.float32))
    area = cv2.contourArea(hull)
    # tilt cue: ratio of mean marker side lengths left vs right and top vs bottom
    sides = np.array([[np.linalg.norm(c[0][1] - c[0][0]), np.linalg.norm(c[0][2] - c[0][1])] for c in corners])
    xs = np.array([c[0][:, 0].mean() for c in corners])
    ys = np.array([c[0][:, 1].mean() for c in corners])
    tx = np.polyfit(xs, sides.mean(1), 1)[0] * w / max(sides.mean(), 1) if len(set(xs.round())) > 1 else 0
    ty = np.polyfit(ys, sides.mean(1), 1)[0] * h / max(sides.mean(), 1) if len(set(ys.round())) > 1 else 0
    return np.array([cx / w, cy / h, np.sqrt(area / (w * h)), 0.5 * tx, 0.5 * ty])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="calib/images")
    ap.add_argument("--target", type=int, default=25)
    ap.add_argument("--minutes", type=float, default=4)
    ap.add_argument("--min-markers", type=int, default=10)
    ap.add_argument("--min-dist", type=float, default=0.12)
    ap.add_argument("--min-sharp", type=float, default=60)
    ap.add_argument("--rotate", type=int, default=180, choices=[0, 180])
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    det = B.detector()
    cam = Picamera2()
    cam.configure(cam.create_video_configuration(main={"size": (640, 480), "format": "RGB888"}, buffer_count=4))
    cam.start()
    time.sleep(1.0)

    saved = []
    t0 = time.time()
    last_note = 0
    while len(saved) < a.target and time.time() - t0 < a.minutes * 60:
        frame = cam.capture_array()
        if a.rotate == 180:
            frame = cv2.rotate(frame, cv2.ROTATE_180)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        corners, ids, _ = det.detectMarkers(gray)
        n = 0 if ids is None else len(ids)
        sharp = cv2.Laplacian(gray, cv2.CV_64F).var()
        dup = n != len(set(ids.ravel().tolist())) if n else False  # two sheets in view → skip
        if n >= a.min_markers and sharp >= a.min_sharp and not dup:
            d = descriptor(corners, 640, 480)
            dist = min((np.linalg.norm(d - s) for s in saved), default=9)
            if dist >= a.min_dist:
                saved.append(d)
                name = os.path.join(a.out, f"calib_{len(saved):02d}.png")
                cv2.imwrite(name, frame)  # PNG: no compression artefacts on corners
                print(f"[{time.time() - t0:5.1f}s] saved {name}: {n} markers, sharp={sharp:.0f}, "
                      f"pos=({d[0]:.2f},{d[1]:.2f}) size={d[2]:.2f} tilt=({d[3]:+.2f},{d[4]:+.2f})", flush=True)
        if time.time() - last_note > 10:
            print(f"[{time.time() - t0:5.1f}s] {len(saved)}/{a.target} views, now {n} markers, sharp={sharp:.0f}"
                  + (" (DUPLICATE IDS: two sheets?)" if dup else ""),
                  flush=True)
            last_note = time.time()
    cam.stop()
    print(f"DONE: {len(saved)} views in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
