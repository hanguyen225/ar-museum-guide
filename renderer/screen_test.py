#!/usr/bin/env python3
# ====================================================================================================
# FILE: renderer/screen_test.py  -  first test of the small screen: colour bars, speed, orientation picture
# Uses the OLD driver (fbscreen.py). For the current driver there is tft_orient_test.py.
# This file has no functions: the lines run from top to bottom.
# ====================================================================================================
"""Test the 2.8" SPI TFT: colour bars, speed, then an orientation picture that stays on screen.

  python3 renderer/screen_test.py                 # default rotation (TFT_ROTATE or 90)
  TFT_ROTATE=270 python3 renderer/screen_test.py  # try another rotation
"""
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
# The old screen driver
from fbscreen import FBScreen  # noqa: E402

# Our pictures are wide
W, H = 320, 240  # our images are landscape; FBScreen turns them for the panel
# Open the screen
scr = FBScreen()
# Print what was found
print(f"panel {scr.dev}: {scr.w}x{scr.h}, {scr.bpp} bpp, software rotation {scr.rot}")

# Eight colours (blue, green, red values)
cols = [(255, 255, 255), (0, 255, 255), (255, 255, 0), (0, 255, 0), (255, 0, 255), (0, 0, 255), (255, 0, 0), (0, 0, 0)]
# A black picture
img = np.zeros((H, W, 3), np.uint8)
# Width of one bar
bw = W // len(cols)
# For each colour:
for k, c in enumerate(cols):
    # fill its bar
    img[:, k * bw:(k + 1) * bw] = c
# Show it
scr.show(img)
# Tell the user what should be visible
print("colour bars 3 s: white, yellow, cyan, green, magenta, RED, BLUE, black (left → right)")
# Leave it for 3 seconds
time.sleep(3)

# Speed test: 60 pictures, start the stopwatch
n, t0 = 60, time.perf_counter()
# For each:
for i in range(n):
    # show a picture in one colour that changes a little every time
    scr.show(np.full((H, W, 3), (i * 4 % 256, 80, 255 - i * 4 % 256), np.uint8))
# Time used
dt = time.perf_counter() - t0
# Print the pictures per second
print(f"{n} frames in {dt:.2f}s → {n / dt:.1f} fps into the framebuffer")

# orientation picture: arrow up, "TOP" at the top, RED box top-left, BLUE box bottom-right
# Orientation picture: dark grey background
img = np.full((H, W, 3), (40, 40, 40), np.uint8)
# white frame at the edge
cv2.rectangle(img, (0, 0), (W - 1, H - 1), (255, 255, 255), 3)
# red box at the top left
cv2.rectangle(img, (6, 6), (56, 46), (0, 0, 255), -1)
# with the word RED
cv2.putText(img, "RED", (12, 33), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
# blue box at the bottom right
cv2.rectangle(img, (W - 57, H - 47), (W - 7, H - 7), (255, 0, 0), -1)
# with the word BLUE
cv2.putText(img, "BLUE", (W - 54, H - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 2)
# green arrow that points up
cv2.arrowedLine(img, (W // 2, 200), (W // 2, 60), (0, 255, 0), 8, tipLength=0.3)
# the word TOP
cv2.putText(img, "TOP", (W // 2 - 30, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
# the current turn in degrees
cv2.putText(img, f"rot={scr.rot}", (10, H - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
# Show it
scr.show(img)
# Tell the user how it must look
print("orientation picture on screen: green arrow should point up, 'TOP' at the top, RED box top-left")
