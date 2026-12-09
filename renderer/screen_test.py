#!/usr/bin/env python3
"""Test the 2.8" SPI TFT: colour bars, speed, then an orientation picture that stays on screen.

  python3 renderer/screen_test.py                 # default rotation (TFT_ROTATE or 90)
  TFT_ROTATE=270 python3 renderer/screen_test.py  # try another rotation
"""
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fbscreen import FBScreen  # noqa: E402

W, H = 320, 240  # our images are landscape; FBScreen turns them for the panel
scr = FBScreen()
print(f"panel {scr.dev}: {scr.w}x{scr.h}, {scr.bpp} bpp, software rotation {scr.rot}")

cols = [(255, 255, 255), (0, 255, 255), (255, 255, 0), (0, 255, 0), (255, 0, 255), (0, 0, 255), (255, 0, 0), (0, 0, 0)]
img = np.zeros((H, W, 3), np.uint8)
bw = W // len(cols)
for k, c in enumerate(cols):
    img[:, k * bw:(k + 1) * bw] = c
scr.show(img)
print("colour bars 3 s: white, yellow, cyan, green, magenta, RED, BLUE, black (left → right)")
time.sleep(3)

n, t0 = 60, time.perf_counter()
for i in range(n):
    scr.show(np.full((H, W, 3), (i * 4 % 256, 80, 255 - i * 4 % 256), np.uint8))
dt = time.perf_counter() - t0
print(f"{n} frames in {dt:.2f}s → {n / dt:.1f} fps into the framebuffer")

# orientation picture: arrow up, "TOP" at the top, RED box top-left, BLUE box bottom-right
img = np.full((H, W, 3), (40, 40, 40), np.uint8)
cv2.rectangle(img, (0, 0), (W - 1, H - 1), (255, 255, 255), 3)
cv2.rectangle(img, (6, 6), (56, 46), (0, 0, 255), -1)
cv2.putText(img, "RED", (12, 33), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
cv2.rectangle(img, (W - 57, H - 47), (W - 7, H - 7), (255, 0, 0), -1)
cv2.putText(img, "BLUE", (W - 54, H - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 2)
cv2.arrowedLine(img, (W // 2, 200), (W // 2, 60), (0, 255, 0), 8, tipLength=0.3)
cv2.putText(img, "TOP", (W // 2 - 30, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
cv2.putText(img, f"rot={scr.rot}", (10, H - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
scr.show(img)
print("orientation picture on screen: green arrow should point up, 'TOP' at the top, RED box top-left")
