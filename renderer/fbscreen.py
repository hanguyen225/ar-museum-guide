# ====================================================================================================
# FILE: renderer/fbscreen.py  -  OLD way to use the small screen, through a Linux driver ("framebuffer")
#
# Linux can show a screen as a file (/dev/fb0, /dev/fb1): what is written into it appears on the screen.
# The picture came out wrong with that driver, so we wrote our own (tft_spi.py). Only screen_test.py still uses this file.
# ====================================================================================================

"""Output to the small SPI TFT (ILI9341 via the fbtft driver) through its Linux framebuffer."""
# glob: finds files by a pattern such as *.png
import glob
# os: files, folders, paths and environment variables
import os

# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2
# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np


# ----------------------------------------------------------------------------------------------------
# FUNCTION find_tft(): searches for the small screen among all screens
# ----------------------------------------------------------------------------------------------------
def find_tft():
    """Return /dev/fbN of the ILI9341 panel, or None if the driver is not loaded."""
    # Every screen that Linux knows
    for d in sorted(glob.glob("/sys/class/graphics/fb*")):
        # Try ...
        try:
            # ... to read its name
            name = open(os.path.join(d, "name")).read().strip()
        # Not possible:
        except OSError:
            # next one
            continue
        # Is it our screen type?
        if "ili9341" in name.lower() or "fbtft" in name.lower():
            # Return its device file, for example /dev/fb1
            return "/dev/" + os.path.basename(d)
    # Not found
    return None


# Turn in degrees -> OpenCV command
_ROT = {0: None, 90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}


# ----------------------------------------------------------------------------------------------------
# CLASS FBScreen: the screen as a file
# ----------------------------------------------------------------------------------------------------
class FBScreen:
    """rotate: how much to turn our (landscape) images before writing them to the panel.

    The driver runs the panel in its native portrait mode (rotate=0 in config.txt),
    and the handheld holds it landscape, so images are turned in software.
    Default from env TFT_ROTATE, else 90.
    """

    # ------------------------------------------------------------------------------------------------
    # __init__(dev, rotate): opens it
    # ------------------------------------------------------------------------------------------------
    def __init__(self, dev=None, rotate=None):
        # Turn of our pictures: given value, environment variable, or 90
        self.rot = int(os.environ.get("TFT_ROTATE", 90)) if rotate is None else rotate
        # Given device, or search for it
        self.dev = dev or find_tft()
        # Nothing found:
        if not self.dev:
            # stop with an error
            raise RuntimeError("TFT framebuffer not found (is the fbtft overlay in config.txt?)")
        # Folder with information about this screen
        sysd = "/sys/class/graphics/" + os.path.basename(self.dev)
        # Its size, for example "240,320"
        self.w, self.h = map(int, open(sysd + "/virtual_size").read().strip().split(","))
        # Bits per pixel
        self.bpp = int(open(sysd + "/bits_per_pixel").read().strip())
        # We only know 16
        if self.bpp != 16:
            # otherwise stop
            raise RuntimeError(f"expected 16 bpp, got {self.bpp}")
        # Use the file like an array: writing into it changes the screen
        self.fb = np.memmap(self.dev, dtype=np.uint16, mode="r+", shape=(self.h, self.w))

    # ------------------------------------------------------------------------------------------------
    # show(bgr): shows a picture
    # ------------------------------------------------------------------------------------------------
    def show(self, bgr):
        """Turn, letterbox-resize a BGR image to the panel and write it as RGB565."""
        # Is a turn needed?
        if _ROT.get(self.rot) is not None:
            # Turn it
            bgr = cv2.rotate(bgr, _ROT[self.rot])
        # Its size
        ih, iw = bgr.shape[:2]
        # Scale so that it fits completely
        s = min(self.w / iw, self.h / ih)
        # New size
        nw, nh = int(iw * s), int(ih * s)
        # Change the size
        img = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_AREA)
        # Does it fill the whole screen? If not:
        if (nw, nh) != (self.w, self.h):
            # black background
            canvas = np.zeros((self.h, self.w, 3), np.uint8)
            # position in the middle
            y, x = (self.h - nh) // 2, (self.w - nw) // 2
            # copy the picture in
            canvas[y:y + nh, x:x + nw] = img
            # use the result
            img = canvas
        # Convert to 16-bit colours and write it into the screen
        self.fb[:] = cv2.cvtColor(img, cv2.COLOR_BGR2BGR565).view(np.uint16).reshape(self.h, self.w)
