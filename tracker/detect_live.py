#!/usr/bin/env python3
"""Step 1 (WP1): live ArUco detection on the Pi camera, headless.

Grabs frames with Picamera2, detects ArUco markers, prints FPS and the IDs it
sees, and saves annotated frames to tests/detect/ so they can be checked
without a screen.

Examples:
  python3 tracker/detect_live.py --dict auto --seconds 10   # find which dictionary your prints use
  python3 tracker/detect_live.py --dict 4X4_50 --seconds 20
"""
import argparse
import os
import time

import cv2
import numpy as np
from picamera2 import Picamera2

# Dictionaries tried in --dict auto mode (the common ones people print).
CANDIDATES = ["4X4_50", "5X5_100", "6X6_250", "7X7_1000", "ARUCO_ORIGINAL", "APRILTAG_36h11"]


def make_detector(name):
    d = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, "DICT_" + name))
    p = cv2.aruco.DetectorParameters()
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX  # steadier corners → less pose jitter later
    return cv2.aruco.ArucoDetector(d, p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dict", default="4X4_50", help="dictionary name, or 'auto' to try the common ones")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--seconds", type=float, default=15)
    ap.add_argument("--rotate", type=int, default=180, choices=[0, 180], help="camera is mounted upside down")
    ap.add_argument("--save-every", type=float, default=2.0, help="save an annotated frame every N s")
    ap.add_argument("--out", default="tests/detect")
    a = ap.parse_args()

    names = CANDIDATES if a.dict == "auto" else [a.dict]
    detectors = {n: make_detector(n) for n in names}
    os.makedirs(a.out, exist_ok=True)

    cam = Picamera2()
    # "RGB888" in Picamera2 gives BGR byte order, which is what OpenCV expects.
    cam.configure(cam.create_video_configuration(main={"size": (a.width, a.height), "format": "RGB888"},
                                                 buffer_count=4))
    cam.start()
    time.sleep(1.0)  # let auto exposure settle

    seen = {}          # (dict, id) -> times detected
    frames = 0
    det_time = 0.0
    t0 = last_save = last_print = time.time()
    while time.time() - t0 < a.seconds:
        frame = cam.capture_array()
        if a.rotate == 180:
            frame = cv2.rotate(frame, cv2.ROTATE_180)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        t = time.perf_counter()
        hits = []
        for n, det in detectors.items():
            corners, ids, _ = det.detectMarkers(gray)
            if ids is not None:
                hits.append((n, corners, ids))
                for i in ids.flatten():
                    seen[(n, int(i))] = seen.get((n, int(i)), 0) + 1
        det_time += time.perf_counter() - t
        frames += 1

        now = time.time()
        if now - last_print >= 1.0:
            el = now - t0
            ids_now = ", ".join(f"{n}:{sorted(ids.flatten().tolist())}" for n, _, ids in hits) or "none"
            print(f"[{el:5.1f}s] fps={frames / el:5.1f} detect={1000 * det_time / frames:5.1f} ms/frame  markers: {ids_now}",
                  flush=True)
            last_print = now
        if now - last_save >= a.save_every:
            vis = frame.copy()
            for n, corners, ids in hits:
                cv2.aruco.drawDetectedMarkers(vis, corners, ids)
                for c, i in zip(corners, ids.flatten()):
                    x, y = c[0][0]
                    cv2.putText(vis, n, (int(x), int(y) - 22), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
            cv2.putText(vis, f"{frames / (now - t0):.1f} fps", (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            cv2.imwrite(os.path.join(a.out, f"frame_{int(now - t0):03d}s.jpg"), vis)
            last_save = now

    cam.stop()
    el = time.time() - t0
    print(f"\nSUMMARY: {frames} frames in {el:.1f}s = {frames / el:.1f} fps, "
          f"detection {1000 * det_time / max(frames, 1):.1f} ms/frame")
    if seen:
        for (n, i), c in sorted(seen.items(), key=lambda kv: -kv[1]):
            print(f"  {n:15s} id {i:4d}: seen in {c} frames ({100 * c / frames:.0f}%)")
    else:
        print("  no markers seen")


if __name__ == "__main__":
    main()
