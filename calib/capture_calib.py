#!/usr/bin/env python3
# ====================================================================================================
# FILE: calib/capture_calib.py  -  takes the PICTURES for the camera calibration by itself
#
# Hold the printed marker sheet in front of the camera and move it slowly. The program saves a picture only if it is
# sharp, shows enough markers and looks different from the pictures it already has. The small screen shows the progress
# and a hint what to do next. Afterwards run calibrate.py.
# ====================================================================================================
"""Step 2: collect calibration views of the marker sheet automatically.

Shows the live view on the TFT (markers outlined, "12/25" counter, green flash on each
saved view; --no-screen for headless). Saves a frame only when it is sharp, shows enough markers, and
looks different enough (position / size / tilt) from the views already saved.
Move the sheet (or the camera) slowly while it runs: near, far, corners of the
image, tilted left/right/up/down.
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

# Let Python find board.py ...
sys.path.insert(0, os.path.dirname(__file__))
# ... and the screen driver
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "renderer"))
# Sheet description and detector
import board as B  # noqa: E402

# Hints on the screen, one after the other
HINTS = ["move closer", "move further away", "tilt left", "tilt right", "tilt up", "tilt down",
         "sheet in a corner", "rotate the Pi a bit"]


# ----------------------------------------------------------------------------------------------------
# FUNCTION screen_view(frame, cam_rotate): camera picture -> picture for the small screen
# ----------------------------------------------------------------------------------------------------
def screen_view(frame, cam_rotate):
    """Same picture as the viewport: turn, crop the middle 4:3 part, 320x240."""
    # Turn in degrees -> OpenCV command
    turn = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}.get(cam_rotate)
    # If a turn is needed:
    if turn is not None:
        # turn it
        frame = cv2.rotate(frame, turn)
    # Height and width
    h, w = frame.shape[:2]
    # Height of the part with the shape 4:3
    ch = min(h, w * 3 // 4)
    # Its first row, so that the part is in the middle
    y0 = (h - ch) // 2
    # Cut it out and make it 320x240
    return cv2.resize(frame[y0:y0 + ch], (320, 240), interpolation=cv2.INTER_AREA)


# ----------------------------------------------------------------------------------------------------
# FUNCTION descriptor(corners, w, h): describes a view of the sheet with 5 numbers, to compare two views
# ----------------------------------------------------------------------------------------------------
def descriptor(corners, w, h):
    # All corner points in one list
    pts = np.concatenate([c.reshape(-1, 2) for c in corners])
    # Their middle
    cx, cy = pts.mean(0)
    # The outline around all points
    hull = cv2.convexHull(pts.astype(np.float32))
    # Its area
    area = cv2.contourArea(hull)
    # tilt cue: ratio of mean marker side lengths left vs right and top vs bottom
    # Two side lengths of every marker
    sides = np.array([[np.linalg.norm(c[0][1] - c[0][0]), np.linalg.norm(c[0][2] - c[0][1])] for c in corners])
    # Middle of every marker, x
    xs = np.array([c[0][:, 0].mean() for c in corners])
    # Middle of every marker, y
    ys = np.array([c[0][:, 1].mean() for c in corners])
    # Do markers get bigger from left to right? That means: the sheet is tilted sideways
    tx = np.polyfit(xs, sides.mean(1), 1)[0] * w / max(sides.mean(), 1) if len(set(xs.round())) > 1 else 0
    # Do they get bigger from top to bottom? Tilted forwards or backwards
    ty = np.polyfit(ys, sides.mean(1), 1)[0] * h / max(sides.mean(), 1) if len(set(ys.round())) > 1 else 0
    # The 5 numbers: middle x, middle y, size, tilt sideways, tilt up / down
    return np.array([cx / w, cy / h, np.sqrt(area / (w * h)), 0.5 * tx, 0.5 * ty])


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Options:
    ap = argparse.ArgumentParser()
    # folder for the pictures
    ap.add_argument("--out", default="calib/images")
    # how many pictures are wanted
    ap.add_argument("--target", type=int, default=25)
    # stop after so many minutes
    ap.add_argument("--minutes", type=float, default=4)
    # markers that must be visible at least
    ap.add_argument("--min-markers", type=int, default=10)
    # how different a new view must be
    ap.add_argument("--min-dist", type=float, default=0.12)
    # how sharp a picture must be
    ap.add_argument("--min-sharp", type=float, default=60)
    # the camera is mounted upside down
    ap.add_argument("--rotate", type=int, default=180, choices=[0, 180])
    # without the small screen
    ap.add_argument("--no-screen", action="store_true", help="headless, no TFT feedback")
    # turn of the picture on the screen only
    ap.add_argument("--cam-rotate", type=int, default=int(os.environ.get("CAM_ROTATE", 90)), choices=[0, 90, 180, 270],
                    help="screen only: same turn as the viewport")
    # Read the options
    a = ap.parse_args()

    # No screen yet
    tft = None
    # Is the screen wanted?
    if not a.no_screen:
        # Load the driver only now
        from tft_spi import TFTProcess
        # Start it
        tft = TFTProcess()
    # Until when the green frame is shown
    flash_until = 0.0

    # Create the folder
    os.makedirs(a.out, exist_ok=True)
    # Marker detector
    det = B.detector()
    # Open the camera
    cam = Picamera2()
    # Set size, colour format, buffers
    cam.configure(cam.create_video_configuration(main={"size": (640, 480), "format": "RGB888"}, buffer_count=4))
    # Start it
    cam.start()
    # Wait one second for the automatic brightness
    time.sleep(1.0)

    # Descriptions of the saved views
    saved = []
    # Start time
    t0 = time.monotonic()
    # Time of the last message
    last_note = 0
    # Until there are enough pictures or the time is over:
    while len(saved) < a.target and time.monotonic() - t0 < a.minutes * 60:
        # get the next picture
        frame = cam.capture_array()
        # Upside down?
        if a.rotate == 180:
            # turn it
            frame = cv2.rotate(frame, cv2.ROTATE_180)
        # Grey picture
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        # Find the markers
        corners, ids, _ = det.detectMarkers(gray)
        # How many?
        n = 0 if ids is None else len(ids)
        # Sharpness: a sharp picture has many strong edges
        sharp = cv2.Laplacian(gray, cv2.CV_64F).var()
        # Is an ID there twice? Then two sheets are visible
        dup = n != len(set(ids.ravel().tolist())) if n else False  # two sheets in view → skip
        # Good enough?
        ok = n >= a.min_markers and sharp >= a.min_sharp and not dup
        # Then:
        if ok:
            # describe this view
            d = descriptor(corners, 640, 480)
            # how different is it from the most similar saved one?
            dist = min((np.linalg.norm(d - s) for s in saved), default=9)
            # Different enough:
            if dist >= a.min_dist:
                # remember it
                saved.append(d)
                # show the green frame for 0.4 seconds
                flash_until = time.monotonic() + 0.4
                # file name with a number
                name = os.path.join(a.out, f"calib_{len(saved):02d}.png")
                # save the picture
                cv2.imwrite(name, frame)  # PNG: no compression artefacts on corners
                # tell the user
                print(f"[{time.monotonic() - t0:5.1f}s] saved {name}: {n} markers, sharp={sharp:.0f}, "
                      f"pos=({d[0]:.2f},{d[1]:.2f}) size={d[2]:.2f} tilt=({d[3]:+.2f},{d[4]:+.2f})", flush=True)
        # If the small screen is used:
        if tft is not None:
            # work on a copy
            shown = frame.copy()
            # markers found?
            if n:
                # draw their outlines
                cv2.aruco.drawDetectedMarkers(shown, corners)
            # Make the picture for the screen
            v = screen_view(shown, a.cam_rotate)
            # Just saved one?
            if time.monotonic() < flash_until:
                # draw a green frame
                cv2.rectangle(v, (0, 0), (319, 239), (0, 255, 0), 8)
            # Make the top 34 rows darker
            v[:34] = (v[:34] * 0.3).astype(v.dtype)
            # Write the progress there
            cv2.putText(v, f"CALIBRATION {len(saved)}/{a.target}", (6, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                        (0, 255, 0), 1, cv2.LINE_AA)
            # Two sheets visible:
            if dup:
                # red warning
                tip, col = "two sheets in view!", (0, 0, 255)
            # Not enough markers:
            elif n < a.min_markers:
                # ask for more
                tip, col = f"show more of the sheet ({n} markers)", (0, 200, 255)
            # Not sharp:
            elif sharp < a.min_sharp:
                # ask to hold still
                tip, col = "hold still / too blurry", (0, 200, 255)
            # Everything fine:
            else:
                # show the next hint
                tip, col = "next: " + HINTS[len(saved) % len(HINTS)], (255, 255, 255)
            # Write the hint
            cv2.putText(v, tip, (6, 29), cv2.FONT_HERSHEY_SIMPLEX, 0.42, col, 1, cv2.LINE_AA)
            # Send the picture to the screen, or skip it if the screen is busy
            tft.show(v, block=False)
        # Every 10 seconds:
        if time.monotonic() - last_note > 10:
            # print the progress in the terminal
            print(f"[{time.monotonic() - t0:5.1f}s] {len(saved)}/{a.target} views, now {n} markers, sharp={sharp:.0f}"
                  + (" (DUPLICATE IDS: two sheets?)" if dup else ""),
                  flush=True)
            # remember the time
            last_note = time.monotonic()
    # Stop the camera
    cam.stop()
    # If the small screen was used:
    if tft is not None:
        # black picture
        v = np.zeros((240, 320, 3), np.uint8)
        # with the number of pictures
        cv2.putText(v, f"DONE: {len(saved)} views", (40, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
        # and a note
        cv2.putText(v, "calculating...", (80, 150), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
        # Show it
        tft.show(v)
        # Give it time to arrive
        time.sleep(0.3)
        # Close the screen
        tft.close()
    # Print the result
    print(f"DONE: {len(saved)} views in {time.monotonic() - t0:.0f}s")


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
