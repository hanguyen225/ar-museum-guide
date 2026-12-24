#!/usr/bin/env python3
# ====================================================================================================
# FILE: renderer/tft_orient_test.py  -  finds the right orientation of the small screen
#
# The screen chip can be told to mirror and swap its picture in 8 ways. This program shows all of them with a number;
# the one that looks right is then used in tft_spi.py. Needed only once for a new screen.
# ====================================================================================================
"""Find the right orientation for this TFT module.

Shows 16 combinations (8 MADCTL settings x 2 window sizes), each for a few
seconds with a BIG number. Hold the screen the way the handheld will be held
(landscape) and note the number where: the picture fills the whole screen (no
noisy strip), the green arrow points UP, 'TOP' reads normally (not mirrored),
the RED box is top-left and the BLUE box bottom-right.

  python3 renderer/tft_orient_test.py            # cycle all 16
  python3 renderer/tft_orient_test.py --only 5   # keep showing number 5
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

# Let Python find the files in this folder
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# Our screen driver and the names of its orientation bits
from tft_spi import BGR, MV, MX, MY, TFT  # noqa: E402

# List of all combinations
COMBOS = []
# Both window sizes
for size in ((320, 240), (240, 320)):
    # mirror rows: no / yes
    for my in (0, MY):
        # mirror columns: no / yes
        for mx in (0, MX):
            # swap rows and columns: no / yes
            for mv in (0, MV):
                # add this combination (the bits are joined with "|")
                COMBOS.append((my | mx | mv | BGR, size))


# ----------------------------------------------------------------------------------------------------
# FUNCTION picture(w, h, n, mad): draws the test picture with the number n
# ----------------------------------------------------------------------------------------------------
def picture(w, h, n, mad):
    # Dark grey background
    img = np.full((h, w, 3), (40, 40, 40), np.uint8)
    # White frame
    cv2.rectangle(img, (0, 0), (w - 1, h - 1), (255, 255, 255), 3)
    # Red box at the top left
    cv2.rectangle(img, (6, 6), (60, 46), (0, 0, 255), -1)
    # with its name
    cv2.putText(img, "RED", (12, 33), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
    # Blue box at the bottom right
    cv2.rectangle(img, (w - 61, h - 47), (w - 7, h - 7), (255, 0, 0), -1)
    # with its name
    cv2.putText(img, "BLUE", (w - 57, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
    # Green arrow that points up
    cv2.arrowedLine(img, (w // 4, h - 40), (w // 4, 60), (0, 255, 0), 8, tipLength=0.25)
    # The word TOP
    cv2.putText(img, "TOP", (w // 2 - 30, 38), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
    # The big number
    cv2.putText(img, str(n), (w // 2 - 10, h // 2 + 45), cv2.FONT_HERSHEY_SIMPLEX, 3.5, (0, 255, 255), 8)
    # The setting in small letters
    cv2.putText(img, f"0x{mad:02X} {w}x{h}", (70, h - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1)
    # Return the picture
    return img


# THE PROGRAM. Options:
ap = argparse.ArgumentParser()
# show only one number
ap.add_argument("--only", type=int)
# seconds per picture
ap.add_argument("--seconds", type=float, default=4)
# show the normal setting of the driver
ap.add_argument("--current", action="store_true",
                help="show the landscape picture with the driver's default setting (TFT_MADCTL/TFT_SIZE/TFT_ROTATE)")
# Read the options
a = ap.parse_args()

# Only the current setting?
if a.current:
    # Start the screen normally
    t = TFT()
    # Show the test picture
    t.show(picture(320, 240, t.rot, t.madctl))
    # Print the setting
    print(f"current: MADCTL=0x{t.madctl:02X} window {t.w}x{t.h} software rotate {t.rot} flip '{t.flip}'")
    # End of the program
    sys.exit(0)

# Start the screen with the first combination and without any turn
tft = TFT(*COMBOS[0], rotate=0)
# and without mirroring
tft.flip = ""
# One number, or all
idx = [a.only] if a.only is not None else range(len(COMBOS))
# For each:
for n in idx:
    # the setting and the window size
    mad, (w, h) = COMBOS[n]
    # tell the screen
    tft.configure(mad, (w, h))
    # clear it
    tft.show(np.zeros((h, w, 3), np.uint8))   # clear the whole window first
    # show the test picture
    tft.show(picture(w, h, n, mad))
    # print the setting
    print(f"#{n:2d}: MADCTL=0x{mad:02X} window {w}x{h}", flush=True)
    # When showing all:
    if a.only is None:
        # wait before the next one
        time.sleep(a.seconds)

# speed check with the last setting
# Speed test: start the stopwatch
t0 = time.perf_counter()
# 30 times:
for i in range(30):
    # a picture in one colour
    tft.show(np.full((h, w, 3), (i * 8 % 256, 60, 200), np.uint8))
# Print the pictures per second
print(f"speed: {30 / (time.perf_counter() - t0):.1f} full frames/s")
# Show the last test picture again
tft.show(picture(w, h, idx[-1], mad))
