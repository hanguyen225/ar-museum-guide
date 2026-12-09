#!/usr/bin/env python3
"""Find the right orientation for this TFT module.

Shows 16 combinations (8 MADCTL settings x 2 window sizes), each for a few
seconds with a BIG number. Hold the screen the way the handheld will be held
(landscape) and note the number where: the picture fills the whole screen (no
noisy strip), the green arrow points UP, 'TOP' reads normally (not mirrored),
the RED box is top-left and the BLUE box bottom-right.

  python3 renderer/tft_orient_test.py            # cycle all 16
  python3 renderer/tft_orient_test.py --only 5   # keep showing number 5
"""
import argparse
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tft_spi import BGR, MV, MX, MY, TFT  # noqa: E402

COMBOS = []
for size in ((320, 240), (240, 320)):
    for my in (0, MY):
        for mx in (0, MX):
            for mv in (0, MV):
                COMBOS.append((my | mx | mv | BGR, size))


def picture(w, h, n, mad):
    img = np.full((h, w, 3), (40, 40, 40), np.uint8)
    cv2.rectangle(img, (0, 0), (w - 1, h - 1), (255, 255, 255), 3)
    cv2.rectangle(img, (6, 6), (60, 46), (0, 0, 255), -1)
    cv2.putText(img, "RED", (12, 33), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
    cv2.rectangle(img, (w - 61, h - 47), (w - 7, h - 7), (255, 0, 0), -1)
    cv2.putText(img, "BLUE", (w - 57, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
    cv2.arrowedLine(img, (w // 4, h - 40), (w // 4, 60), (0, 255, 0), 8, tipLength=0.25)
    cv2.putText(img, "TOP", (w // 2 - 30, 38), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
    cv2.putText(img, str(n), (w // 2 - 10, h // 2 + 45), cv2.FONT_HERSHEY_SIMPLEX, 3.5, (0, 255, 255), 8)
    cv2.putText(img, f"0x{mad:02X} {w}x{h}", (70, h - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1)
    return img


ap = argparse.ArgumentParser()
ap.add_argument("--only", type=int)
ap.add_argument("--seconds", type=float, default=4)
ap.add_argument("--current", action="store_true",
                help="show the landscape picture with the driver's default setting (TFT_MADCTL/TFT_SIZE/TFT_ROTATE)")
a = ap.parse_args()

if a.current:
    t = TFT()
    t.show(picture(320, 240, t.rot, t.madctl))
    print(f"current: MADCTL=0x{t.madctl:02X} window {t.w}x{t.h} software rotate {t.rot} flip '{t.flip}'")
    sys.exit(0)

tft = TFT(*COMBOS[0], rotate=0)
tft.flip = ""
idx = [a.only] if a.only is not None else range(len(COMBOS))
for n in idx:
    mad, (w, h) = COMBOS[n]
    tft.configure(mad, (w, h))
    tft.show(np.zeros((h, w, 3), np.uint8))   # clear the whole window first
    tft.show(picture(w, h, n, mad))
    print(f"#{n:2d}: MADCTL=0x{mad:02X} window {w}x{h}", flush=True)
    if a.only is None:
        time.sleep(a.seconds)

# speed check with the last setting
t0 = time.perf_counter()
for i in range(30):
    tft.show(np.full((h, w, 3), (i * 8 % 256, 60, 200), np.uint8))
print(f"speed: {30 / (time.perf_counter() - t0):.1f} full frames/s")
tft.show(picture(w, h, idx[-1], mad))
