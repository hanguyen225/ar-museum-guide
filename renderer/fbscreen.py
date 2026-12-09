"""Output to the small SPI TFT (ILI9341 via the fbtft driver) through its Linux framebuffer."""
import glob
import os

import cv2
import numpy as np


def find_tft():
    """Return /dev/fbN of the ILI9341 panel, or None if the driver is not loaded."""
    for d in sorted(glob.glob("/sys/class/graphics/fb*")):
        try:
            name = open(os.path.join(d, "name")).read().strip()
        except OSError:
            continue
        if "ili9341" in name.lower() or "fbtft" in name.lower():
            return "/dev/" + os.path.basename(d)
    return None


_ROT = {0: None, 90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}


class FBScreen:
    """rotate: how much to turn our (landscape) images before writing them to the panel.

    The driver runs the panel in its native portrait mode (rotate=0 in config.txt),
    and the handheld holds it landscape, so images are turned in software.
    Default from env TFT_ROTATE, else 90.
    """

    def __init__(self, dev=None, rotate=None):
        self.rot = int(os.environ.get("TFT_ROTATE", 90)) if rotate is None else rotate
        self.dev = dev or find_tft()
        if not self.dev:
            raise RuntimeError("TFT framebuffer not found (is the fbtft overlay in config.txt?)")
        sysd = "/sys/class/graphics/" + os.path.basename(self.dev)
        self.w, self.h = map(int, open(sysd + "/virtual_size").read().strip().split(","))
        self.bpp = int(open(sysd + "/bits_per_pixel").read().strip())
        if self.bpp != 16:
            raise RuntimeError(f"expected 16 bpp, got {self.bpp}")
        self.fb = np.memmap(self.dev, dtype=np.uint16, mode="r+", shape=(self.h, self.w))

    def show(self, bgr):
        """Turn, letterbox-resize a BGR image to the panel and write it as RGB565."""
        if _ROT.get(self.rot) is not None:
            bgr = cv2.rotate(bgr, _ROT[self.rot])
        ih, iw = bgr.shape[:2]
        s = min(self.w / iw, self.h / ih)
        nw, nh = int(iw * s), int(ih * s)
        img = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_AREA)
        if (nw, nh) != (self.w, self.h):
            canvas = np.zeros((self.h, self.w, 3), np.uint8)
            y, x = (self.h - nh) // 2, (self.w - nw) // 2
            canvas[y:y + nh, x:x + nw] = img
            img = canvas
        self.fb[:] = cv2.cvtColor(img, cv2.COLOR_BGR2BGR565).view(np.uint16).reshape(self.h, self.w)
