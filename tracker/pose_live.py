#!/usr/bin/env python3
"""Step 2 (WP1): live marker pose on the Pi, headless.

Detects DICT_6X6_250 markers, estimates each marker's 3D pose, smooths it, and
draws 3D axes plus a wireframe box standing on the marker (a stand-in for the
exhibit outline). Saves annotated frames and reports distance and jitter
(raw vs smoothed) for the markers it sees.

  python3 tracker/pose_live.py --marker-mm 30 --seconds 15
"""
import argparse
import os
import sys
import time

import cv2
import numpy as np
from picamera2 import Picamera2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "calib"))
import board as B  # noqa: E402
from pose import PoseFilter, solve_marker  # noqa: E402


def draw_box(img, rvec, tvec, K, d, s, color=(0, 200, 255)):
    """Wireframe box s x s x s standing on the marker (z towards the camera)."""
    h = s / 2
    base = [[-h, -h, 0], [h, -h, 0], [h, h, 0], [-h, h, 0]]
    top = [[x, y, s] for x, y, _ in base]
    pts, _ = cv2.projectPoints(np.float32(base + top), rvec, tvec, K, d)
    p = pts.reshape(-1, 2).astype(int)
    for i in range(4):
        cv2.line(img, tuple(p[i]), tuple(p[(i + 1) % 4]), color, 2)
        cv2.line(img, tuple(p[i + 4]), tuple(p[(i + 1) % 4 + 4]), color, 2)
        cv2.line(img, tuple(p[i]), tuple(p[i + 4]), color, 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", default=os.path.join(HERE, "..", "calib", "camera.yaml"))
    ap.add_argument("--marker-mm", type=float, default=30, help="printed marker side length (black square)")
    ap.add_argument("--seconds", type=float, default=15)
    ap.add_argument("--rotate", type=int, default=180, choices=[0, 180])
    ap.add_argument("--save-every", type=float, default=3.0)
    ap.add_argument("--out", default="tests/pose")
    ap.add_argument("--max-draw", type=int, default=6, help="draw at most N markers (keeps frames readable)")
    a = ap.parse_args()

    K, dist, _ = B.load_camera(a.camera)
    size = a.marker_mm / 1000.0
    det = B.detector()
    filt = PoseFilter()
    os.makedirs(a.out, exist_ok=True)

    cam = Picamera2()
    cam.configure(cam.create_video_configuration(main={"size": (640, 480), "format": "RGB888"}, buffer_count=4))
    cam.start()
    time.sleep(1.0)

    raw_hist, smooth_hist = {}, {}
    frames, t_det, t_pose = 0, 0.0, 0.0
    t0 = last_save = last_print = time.time()
    while time.time() - t0 < a.seconds:
        frame = cam.capture_array()
        if a.rotate == 180:
            frame = cv2.rotate(frame, cv2.ROTATE_180)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        t = time.perf_counter()
        corners, ids, _ = det.detectMarkers(gray)
        t_det += time.perf_counter() - t
        t = time.perf_counter()
        if ids is not None:
            uniq = {}
            for c, i in zip(corners, ids.ravel()):
                uniq.setdefault(int(i), []).append(c)
            for i, cs in uniq.items():
                if len(cs) > 1:  # same id twice in view (two sheets) → ambiguous, skip
                    continue
                r = solve_marker(cs[0], K, dist, size)
                if r is None:
                    continue
                rv, tv = r
                srv, stv = filt.update(i, rv, tv)
                raw_hist.setdefault(i, []).append(tv.copy())
                smooth_hist.setdefault(i, []).append(np.array(stv))
        t_pose += time.perf_counter() - t
        frames += 1

        now = time.time()
        if now - last_print >= 1.0:
            act = filt.active()
            dists = ", ".join(f"{i}:{100 * np.linalg.norm(p[1]):.0f}cm" for i, p in sorted(act.items())[:6])
            print(f"[{now - t0:5.1f}s] fps={frames / (now - t0):5.1f} detect={1000 * t_det / frames:4.1f}ms "
                  f"pose={1000 * t_pose / frames:4.1f}ms  {len(act)} markers  {dists}", flush=True)
            last_print = now
        if now - last_save >= a.save_every:
            vis = frame.copy()
            act = sorted(filt.active().items(), key=lambda kv: kv[1][1][2])[:a.max_draw]  # nearest first
            for i, (rv, tv, age) in act:
                cv2.drawFrameAxes(vis, K, dist, rv, tv, size * 0.8, 2)
                draw_box(vis, rv, tv, K, dist, size)
                p, _ = cv2.projectPoints(np.zeros((1, 3)), rv, tv, K, dist)
                x, y = p.ravel().astype(int)
                cv2.putText(vis, f"id{i} {100 * np.linalg.norm(tv):.0f}cm", (x + 6, y - 6),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 2)
            cv2.putText(vis, f"{frames / (now - t0):.1f} fps", (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            cv2.imwrite(os.path.join(a.out, f"pose_{int(now - t0):03d}s.jpg"), vis)
            last_save = now

    cam.stop()
    el = time.time() - t0
    print(f"\nSUMMARY: {frames} frames, {frames / el:.1f} fps, detect {1000 * t_det / frames:.1f} ms, "
          f"pose+filter {1000 * t_pose / frames:.1f} ms per frame")
    print("Jitter while still (std of position, mm), raw → smoothed, markers seen in >80% of frames:")
    rows = []
    for i, hs in raw_hist.items():
        if len(hs) < 0.8 * frames:
            continue
        r = np.std(np.array(hs), 0) * 1000
        s = np.std(np.array(smooth_hist[i])[5:], 0) * 1000
        rows.append((i, np.linalg.norm(np.mean(hs, 0)) * 100, r, s))
    for i, dcm, r, s in sorted(rows)[:10]:
        print(f"  id {i:3d} at {dcm:5.1f} cm: x/y/z {r[0]:.2f}/{r[1]:.2f}/{r[2]:.2f} → {s[0]:.2f}/{s[1]:.2f}/{s[2]:.2f}")
    if rows:
        R = np.mean([np.linalg.norm(r) for *_, r, _ in rows])
        S = np.mean([np.linalg.norm(s) for *_, s in rows])
        print(f"  mean jitter {R:.2f} mm → {S:.2f} mm ({100 * (1 - S / R):.0f}% less)")


if __name__ == "__main__":
    main()
