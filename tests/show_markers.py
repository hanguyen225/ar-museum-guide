#!/usr/bin/env python3
# ====================================================================================================
# FILE: tests/show_markers.py  -  shows markers on a PC monitor, to test the guide without printing anything
# ====================================================================================================
"""Show ArUco markers full screen on a PC monitor, for testing the guide without printing.

Point the Pi camera at the monitor. A schedule lets tests cover "marker appears / disappears":

  python tests/show_markers.py --ids 10 --seconds 20
  python tests/show_markers.py --schedule "10:8,-:3,10:5,11:8"   # id:seconds, "-" = blank screen
  python tests/show_markers.py --ids 10,11,12 --seconds 30        # several side by side

Esc or q closes the window early.
"""
# argparse: reads the options typed after the program name, such as --seconds 30
import argparse
# time: clocks and waiting
import time

# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2
# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np

# Our marker family
DICT = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_6X6_250)


# ----------------------------------------------------------------------------------------------------
# FUNCTION frame_for(ids, W, H, frac): a white picture with the markers side by side
# frac = size of a marker compared with the height of the screen
# ----------------------------------------------------------------------------------------------------
def frame_for(ids, W, H, frac):
    # White picture
    img = np.full((H, W), 255, np.uint8)
    # No marker wanted:
    if not ids:
        # leave it white
        return img
    # Number of markers
    n = len(ids)
    # Their size, so that all fit
    side = int(min(H * frac, W * frac / n))
    # Gaps between them
    gap = (W - n * side) // (n + 1)
    # For every marker:
    for k, i in enumerate(ids):
        # create its picture
        m = cv2.aruco.generateImageMarker(DICT, i, side, borderBits=1)
        # its place from the left
        x = gap + k * (side + gap)
        # in the middle of the height
        y = (H - side) // 2
        # copy it in
        img[y:y + side, x:x + side] = m
        # write its ID below
        cv2.putText(img, f"id {i}", (x, y + side + 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, 120, 2)
    # Return the picture
    return img


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Options:
    ap = argparse.ArgumentParser()
    # markers to show
    ap.add_argument("--ids", default="10")
    # for how long
    ap.add_argument("--seconds", type=float, default=20)
    # or a list of steps
    ap.add_argument("--schedule", default="", help="id[+id..]:seconds,... ; '-' = blank")
    # size of the markers
    ap.add_argument("--size", type=float, default=0.6, help="marker side as a fraction of the screen height")
    # width of the monitor
    ap.add_argument("--width", type=int, default=1920)
    # height of the monitor
    ap.add_argument("--height", type=int, default=1080)
    # Read the options
    a = ap.parse_args()

    # A list of steps was given:
    if a.schedule:
        # empty list
        steps = []
        # for every step, for example "10:8":
        for part in a.schedule.split(","):
            # split it into marker and seconds
            what, secs = part.split(":")
            # "-" = no marker, "10+11" = two markers
            ids = [] if what == "-" else [int(x) for x in what.split("+")]
            # add the step
            steps.append((ids, float(secs)))
    # Otherwise:
    else:
        # only one step
        steps = [([int(x) for x in a.ids.split(",")], a.seconds)]

    # Name of the window
    win = "markers"
    # Create it
    cv2.namedWindow(win, cv2.WND_PROP_FULLSCREEN)
    # Full screen
    cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    # In front of all other windows
    cv2.setWindowProperty(win, cv2.WND_PROP_TOPMOST, 1)
    # For every step:
    for ids, secs in steps:
        # make the picture
        img = frame_for(ids, a.width, a.height, a.size)
        # print what is shown
        print(f"{time.strftime('%H:%M:%S')} showing {ids or 'blank'} for {secs:g} s", flush=True)
        # until when?
        t_end = time.time() + secs
        # Until then:
        while time.time() < t_end:
            # show the picture
            cv2.imshow(win, img)
            # Esc or q pressed?
            if cv2.waitKey(50) & 0xFF in (27, ord("q")):
                # end
                return
    # Close the window
    cv2.destroyAllWindows()


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
