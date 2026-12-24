#!/usr/bin/env python3
# ====================================================================================================
# FILE: tracker/detect_live.py  -  first camera test: are ArUco markers found, and which kind are they?
#
# Prints the pictures per second and the marker IDs it sees. Every few seconds it saves a picture with the found
# markers drawn in. No screen needed. The guide itself does not use this file.
# "Dictionary" = a family of markers. 6X6_250 means 6x6 squares inside, 250 different markers. Ours is this one.
# ====================================================================================================
"""Step 1 (WP1): live ArUco detection on the Pi camera, headless.

Grabs frames with Picamera2, detects ArUco markers, prints FPS and the IDs it
sees, and saves annotated frames to tests/detect/ so they can be checked
without a screen.

Examples:
  python3 tracker/detect_live.py --dict auto --seconds 10   # find which dictionary your prints use
  python3 tracker/detect_live.py --dict 4X4_50 --seconds 20
"""
# argparse: reads the options typed after the program name, such as --seconds 30
import argparse
# os: files, folders, paths and environment variables
import os
# time: clocks and waiting
import time

# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2
# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np
# Camera library
from picamera2 import Picamera2

# Dictionaries tried in --dict auto mode (the common ones people print).
# Marker families that are tried with --dict auto
CANDIDATES = ["4X4_50", "5X5_100", "6X6_250", "7X7_1000", "ARUCO_ORIGINAL", "APRILTAG_36h11"]


# ----------------------------------------------------------------------------------------------------
# FUNCTION make_detector(name): creates a marker detector for one family
# ----------------------------------------------------------------------------------------------------
def make_detector(name):
    # Load the family (the patterns of all its markers)
    d = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, "DICT_" + name))
    # Standard settings
    p = cv2.aruco.DetectorParameters()
    # Find the corners more exactly than one pixel, so the position is steadier
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX  # steadier corners → less pose jitter later
    # Return the detector
    return cv2.aruco.ArucoDetector(d, p)


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Options:
    ap = argparse.ArgumentParser()
    # marker family, or auto
    ap.add_argument("--dict", default="4X4_50", help="dictionary name, or 'auto' to try the common ones")
    # picture width
    ap.add_argument("--width", type=int, default=640)
    # picture height
    ap.add_argument("--height", type=int, default=480)
    # running time
    ap.add_argument("--seconds", type=float, default=15)
    # the camera is mounted upside down
    ap.add_argument("--rotate", type=int, default=180, choices=[0, 180], help="camera is mounted upside down")
    # seconds between two saved pictures
    ap.add_argument("--save-every", type=float, default=2.0, help="save an annotated frame every N s")
    # folder for the pictures
    ap.add_argument("--out", default="tests/detect")
    # Read the options
    a = ap.parse_args()

    # Families to try: all common ones, or only the given one
    names = CANDIDATES if a.dict == "auto" else [a.dict]
    # One detector for each
    detectors = {n: make_detector(n) for n in names}
    # Create the folder for the pictures
    os.makedirs(a.out, exist_ok=True)

    # Open the camera
    cam = Picamera2()
    # "RGB888" in Picamera2 gives BGR byte order, which is what OpenCV expects.
    # Set picture size, colour format and 4 picture buffers
    cam.configure(cam.create_video_configuration(main={"size": (a.width, a.height), "format": "RGB888"},
                                                 buffer_count=4))
    # Start it
    cam.start()
    # Wait one second for the automatic brightness
    time.sleep(1.0)  # let auto exposure settle

    # Table: how often was each marker seen?
    seen = {}          # (dict, id) -> times detected
    # Number of pictures
    frames = 0
    # Total time of the detection
    det_time = 0.0
    # Start time, time of the last saved picture and of the last print
    t0 = last_save = last_print = time.monotonic()
    # Until the time is over:
    while time.monotonic() - t0 < a.seconds:
        # get the next picture
        frame = cam.capture_array()
        # Upside down?
        if a.rotate == 180:
            # turn it
            frame = cv2.rotate(frame, cv2.ROTATE_180)
        # Grey picture; colours are not needed to find markers
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # Start the stopwatch
        t = time.perf_counter()
        # Found markers of this picture
        hits = []
        # For every family:
        for n, det in detectors.items():
            # search the picture; result = corners and IDs
            corners, ids, _ = det.detectMarkers(gray)
            # Something found?
            if ids is not None:
                # remember it
                hits.append((n, corners, ids))
                # For every found marker:
                for i in ids.flatten():
                    # count it
                    seen[(n, int(i))] = seen.get((n, int(i)), 0) + 1
        # Add the detection time
        det_time += time.perf_counter() - t
        # Count the picture
        frames += 1

        # Current time
        now = time.monotonic()
        # Once per second:
        if now - last_print >= 1.0:
            # time since the start
            el = now - t0
            # the found IDs as text, or "none"
            ids_now = ", ".join(f"{n}:{sorted(ids.flatten().tolist())}" for n, _, ids in hits) or "none"
            # print pictures per second, detection time and IDs
            print(f"[{el:5.1f}s] fps={frames / el:5.1f} detect={1000 * det_time / frames:5.1f} ms/frame  markers: {ids_now}",
                  flush=True)
            # remember the time
            last_print = now
        # Is it time to save a picture?
        if now - last_save >= a.save_every:
            # Work on a copy
            vis = frame.copy()
            # For every found group:
            for n, corners, ids in hits:
                # draw the outlines
                cv2.aruco.drawDetectedMarkers(vis, corners, ids)
                # For every marker:
                for c, i in zip(corners, ids.flatten()):
                    # its first corner
                    x, y = c[0][0]
                    # write the name of the family next to it
                    cv2.putText(vis, n, (int(x), int(y) - 22), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
            # Write the pictures per second into the corner
            cv2.putText(vis, f"{frames / (now - t0):.1f} fps", (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            # Save the picture
            cv2.imwrite(os.path.join(a.out, f"frame_{int(now - t0):03d}s.jpg"), vis)
            # Remember the time
            last_save = now

    # Stop the camera
    cam.stop()
    # Total time
    el = time.monotonic() - t0
    # Print the summary
    print(f"\nSUMMARY: {frames} frames in {el:.1f}s = {frames / el:.1f} fps, "
          f"detection {1000 * det_time / max(frames, 1):.1f} ms/frame")
    # If markers were seen:
    if seen:
        # the most frequent first
        for (n, i), c in sorted(seen.items(), key=lambda kv: -kv[1]):
            # print how often each was seen
            print(f"  {n:15s} id {i:4d}: seen in {c} frames ({100 * c / frames:.0f}%)")
    # Otherwise:
    else:
        # say so
        print("  no markers seen")


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
