#!/usr/bin/env python3
# ====================================================================================================
# FILE: tracker/pose_live.py  -  camera test for the marker position: distance, and how much it shakes
#
# Finds markers, calculates their position, smooths it, saves pictures with axes and a wire box, and prints at the end
# how much the position shakes with and without smoothing. The guide itself does not use this file.
# ====================================================================================================
"""Step 2 (WP1): live marker pose on the Pi, headless.

Detects DICT_6X6_250 markers, estimates each marker's 3D pose, smooths it, and
draws 3D axes plus a wireframe box standing on the marker (a stand-in for the
exhibit outline). Saves annotated frames and reports distance and jitter
(raw vs smoothed) for the markers it sees.

  python3 tracker/pose_live.py --marker-mm 50 --seconds 15
"""
# argparse: reads the options typed after the program name, such as --seconds 30
import argparse
# os: files, folders, paths and environment variables
import os
# sys: things about the running Python itself (program arguments, import path, exit)
import sys
# time: clocks and waiting
import time

# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2
# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np
# Camera library
from picamera2 import Picamera2

# Folder of this file
HERE = os.path.dirname(os.path.abspath(__file__))
# Let Python find the files in this folder ...
sys.path.insert(0, HERE)
# ... and in calib
sys.path.insert(0, os.path.join(HERE, "..", "calib"))
# Calibration and detector settings
import board as B  # noqa: E402
# Position calculation and smoothing
from pose import PoseFilter, solve_marker  # noqa: E402


# ----------------------------------------------------------------------------------------------------
# FUNCTION draw_box(img, rvec, tvec, K, d, s, color): draws a wire box that stands on the marker
# ----------------------------------------------------------------------------------------------------
def draw_box(img, rvec, tvec, K, d, s, color=(0, 200, 255)):
    """Wireframe box s x s x s standing on the marker (z towards the camera)."""
    # Half of the side
    h = s / 2
    # The 4 corners on the marker
    base = [[-h, -h, 0], [h, -h, 0], [h, h, 0], [-h, h, 0]]
    # The 4 corners above it
    top = [[x, y, s] for x, y, _ in base]
    # Calculate where these 8 points are in the picture
    pts, _ = cv2.projectPoints(np.float32(base + top), rvec, tvec, K, d)
    # Whole pixel numbers
    p = pts.reshape(-1, 2).astype(int)
    # Four times:
    for i in range(4):
        # an edge at the bottom
        cv2.line(img, tuple(p[i]), tuple(p[(i + 1) % 4]), color, 2)
        # an edge at the top
        cv2.line(img, tuple(p[i + 4]), tuple(p[(i + 1) % 4 + 4]), color, 2)
        # an edge that connects both
        cv2.line(img, tuple(p[i]), tuple(p[i + 4]), color, 2)


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Options:
    ap = argparse.ArgumentParser()
    # file with the camera calibration
    ap.add_argument("--camera", default=os.path.join(HERE, "..", "calib", "camera.yaml"))
    # size of the printed marker in millimetres
    ap.add_argument("--marker-mm", type=float, default=float(os.environ.get("AR_MARKER_MM", 50)),
                    help="printed marker side length (black square)")
    # running time
    ap.add_argument("--seconds", type=float, default=15)
    # the camera is mounted upside down
    ap.add_argument("--rotate", type=int, default=180, choices=[0, 180])
    # seconds between two saved pictures
    ap.add_argument("--save-every", type=float, default=3.0)
    # folder for the pictures
    ap.add_argument("--out", default="tests/pose")
    # how many markers are drawn at most
    ap.add_argument("--max-draw", type=int, default=6, help="draw at most N markers (keeps frames readable)")
    # Read the options
    a = ap.parse_args()

    # Load the calibration
    K, dist, _ = B.load_camera(a.camera)
    # Millimetres -> metres
    size = a.marker_mm / 1000.0
    # Marker detector
    det = B.detector()
    # Smoothing
    filt = PoseFilter()
    # Create the folder for the pictures
    os.makedirs(a.out, exist_ok=True)

    # Open the camera
    cam = Picamera2()
    # Set size, colour format, buffers
    cam.configure(cam.create_video_configuration(main={"size": (640, 480), "format": "RGB888"}, buffer_count=4))
    # Start it
    cam.start()
    # Wait one second for the automatic brightness
    time.sleep(1.0)

    # All positions of each marker: measured, and smoothed
    raw_hist, smooth_hist = {}, {}
    # Counter, time for detection, time for the position
    frames, t_det, t_pose = 0, 0.0, 0.0
    # Start time and times of the last save and print
    t0 = last_save = last_print = time.monotonic()
    # Until the time is over:
    while time.monotonic() - t0 < a.seconds:
        # get the next picture
        frame = cam.capture_array()
        # Upside down?
        if a.rotate == 180:
            # turn it
            frame = cv2.rotate(frame, cv2.ROTATE_180)
        # Grey picture
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # Start the stopwatch
        t = time.perf_counter()
        # Find the markers
        corners, ids, _ = det.detectMarkers(gray)
        # Add the time
        t_det += time.perf_counter() - t
        # Start the stopwatch again
        t = time.perf_counter()
        # At least one found?
        if ids is not None:
            # Table: ID -> corners
            uniq = {}
            # For every marker:
            for c, i in zip(corners, ids.ravel()):
                # add its corners
                uniq.setdefault(int(i), []).append(c)
            # For every ID:
            for i, cs in uniq.items():
                # the same ID twice in the picture:
                if len(cs) > 1:  # same id twice in view (two sheets) → ambiguous, skip
                    # we cannot know which one is right, leave it out
                    continue
                # Calculate the position
                r = solve_marker(cs[0], K, dist, size)
                # Did not work:
                if r is None:
                    # next one
                    continue
                # Rotation and position
                rv, tv = r
                # Smooth them
                srv, stv = filt.update(i, rv, tv)
                # Remember the measured position
                raw_hist.setdefault(i, []).append(tv.copy())
                # and the smoothed one
                smooth_hist.setdefault(i, []).append(np.array(stv))
        # Add the time
        t_pose += time.perf_counter() - t
        # Count the picture
        frames += 1

        # Current time
        now = time.monotonic()
        # Once per second:
        if now - last_print >= 1.0:
            # markers that are visible now
            act = filt.active()
            # their distances in centimetres as text
            dists = ", ".join(f"{i}:{100 * np.linalg.norm(p[1]):.0f}cm" for i, p in sorted(act.items())[:6])
            # print speed, times and distances
            print(f"[{now - t0:5.1f}s] fps={frames / (now - t0):5.1f} detect={1000 * t_det / frames:4.1f}ms "
                  f"pose={1000 * t_pose / frames:4.1f}ms  {len(act)} markers  {dists}", flush=True)
            # remember the time
            last_print = now
        # Time to save a picture?
        if now - last_save >= a.save_every:
            # Work on a copy
            vis = frame.copy()
            # The nearest markers, not more than --max-draw
            act = sorted(filt.active().items(), key=lambda kv: kv[1][1][2])[:a.max_draw]  # nearest first
            # For each:
            for i, (rv, tv, age) in act:
                # draw its three axes
                cv2.drawFrameAxes(vis, K, dist, rv, tv, size * 0.8, 2)
                # draw the box
                draw_box(vis, rv, tv, K, dist, size)
                # Where is its middle in the picture?
                p, _ = cv2.projectPoints(np.zeros((1, 3)), rv, tv, K, dist)
                # Whole pixel numbers
                x, y = p.ravel().astype(int)
                # Write ID and distance next to it
                cv2.putText(vis, f"id{i} {100 * np.linalg.norm(tv):.0f}cm", (x + 6, y - 6),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 2)
            # Write the pictures per second into the corner
            cv2.putText(vis, f"{frames / (now - t0):.1f} fps", (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            # Save the picture
            cv2.imwrite(os.path.join(a.out, f"pose_{int(now - t0):03d}s.jpg"), vis)
            # Remember the time
            last_save = now

    # Stop the camera
    cam.stop()
    # Total time
    el = time.monotonic() - t0
    # Print the summary
    print(f"\nSUMMARY: {frames} frames, {frames / el:.1f} fps, detect {1000 * t_det / frames:.1f} ms, "
          f"pose+filter {1000 * t_pose / frames:.1f} ms per frame")
    # Heading for the shaking
    print("Jitter while still (std of position, mm), raw → smoothed, markers seen in >80% of frames:")
    # Rows of the table
    rows = []
    # For every marker:
    for i, hs in raw_hist.items():
        # seen in less than 80 % of the pictures:
        if len(hs) < 0.8 * frames:
            # leave it out
            continue
        # Shaking of the measured position in mm (standard deviation)
        r = np.std(np.array(hs), 0) * 1000
        # Shaking of the smoothed one, without the first 5 values
        s = np.std(np.array(smooth_hist[i])[5:], 0) * 1000
        # Add a row: ID, distance in cm, both values
        rows.append((i, np.linalg.norm(np.mean(hs, 0)) * 100, r, s))
    # Print the first 10 rows
    for i, dcm, r, s in sorted(rows)[:10]:
        # shaking in x, y and z, before and after
        print(f"  id {i:3d} at {dcm:5.1f} cm: x/y/z {r[0]:.2f}/{r[1]:.2f}/{r[2]:.2f} → {s[0]:.2f}/{s[1]:.2f}/{s[2]:.2f}")
    # If there was at least one:
    if rows:
        # average before
        R = np.mean([np.linalg.norm(r) for *_, r, _ in rows])
        # average after
        S = np.mean([np.linalg.norm(s) for *_, s in rows])
        # print the improvement in percent
        print(f"  mean jitter {R:.2f} mm → {S:.2f} mm ({100 * (1 - S / R):.0f}% less)")


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
