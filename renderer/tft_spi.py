"""User-space driver for the 2.8" ILI9341 SPI TFT (replaces the fbtft kernel driver).

Why: with fbtft, every `rotate` value showed this module's picture transposed
with an undrawn strip, because the driver's MADCTL/window pairing does not
match this glass. Driving it ourselves lets us pick MADCTL and the address
window freely (and change them at run time).

Needs in config.txt only `dtparam=spi=on` (gives /dev/spidev0.0), no fbtft line.
Wiring: CS=CE0 (GPIO8), DC=GPIO24, RESET=GPIO25, MOSI/SCK = SPI0.
"""
import mmap
import os
import struct
import time

import cv2
import numpy as np
import spidev

DC, RST = 24, 25
MY, MX, MV, BGR = 0x80, 0x40, 0x20, 0x08

INIT = [
    (0xEF, [0x03, 0x80, 0x02]), (0xCF, [0x00, 0xC1, 0x30]), (0xED, [0x64, 0x03, 0x12, 0x81]),
    (0xE8, [0x85, 0x00, 0x78]), (0xCB, [0x39, 0x2C, 0x00, 0x34, 0x02]), (0xF7, [0x20]),
    (0xEA, [0x00, 0x00]), (0xC0, [0x23]), (0xC1, [0x10]), (0xC5, [0x3E, 0x28]), (0xC7, [0x86]),
    (0x37, [0x00]), (0x3A, [0x55]),                     # 16-bit pixels
    (0xB1, [0x00, 0x18]), (0xB6, [0x08, 0x82, 0x27]), (0xF2, [0x00]), (0x26, [0x01]),
    (0xE0, [0x0F, 0x31, 0x2B, 0x0C, 0x0E, 0x08, 0x4E, 0xF1, 0x37, 0x07, 0x10, 0x03, 0x0E, 0x09, 0x00]),
    (0xE1, [0x00, 0x0E, 0x14, 0x03, 0x11, 0x07, 0x31, 0xC1, 0x48, 0x08, 0x0F, 0x0C, 0x31, 0x36, 0x0F]),
]


class _GPIO:
    """Tiny GPIO access through /dev/gpiomem (user `pi` is in group gpio)."""

    def __init__(self):
        self.m = mmap.mmap(os.open("/dev/gpiomem", os.O_RDWR | os.O_SYNC), 4096)

    def output(self, pin):
        off, sh = (pin // 10) * 4, (pin % 10) * 3
        v = struct.unpack_from("<I", self.m, off)[0]
        struct.pack_into("<I", self.m, off, (v & ~(7 << sh)) | (1 << sh))

    def set(self, pin, val):
        struct.pack_into("<I", self.m, 0x1C if val else 0x28, 1 << pin)


class TFT:
    def __init__(self, madctl=None, size=None, speed_hz=None, rotate=None):
        """madctl/size: panel orientation register and logical (w, h).

        Defaults come from env TFT_MADCTL (e.g. 0x28) and TFT_SIZE (e.g. 320x240),
        found with renderer/tft_orient_test.py. rotate: extra software turn (0/90/180/270).
        """
        # Found on this module (2026-12-09): window 240x320 with MV set fills the glass;
        # 0xE8 was mirrored and had R/B swapped -> 0x60 (MX|MV, RGB order). Landscape via software turn.
        madctl = int(os.environ.get("TFT_MADCTL", "0x60"), 0) if madctl is None else madctl
        if size is None:
            size = tuple(int(x) for x in os.environ.get("TFT_SIZE", "240x320").split("x"))
        self.rot = int(os.environ.get("TFT_ROTATE", 90)) if rotate is None else rotate
        # 0x60 + rotate 90 came out flipped top-to-bottom on this module -> flip input vertically.
        # TFT_FLIP: "v" (default), "h", "vh" or "" (none); applied to our landscape image first.
        self.flip = os.environ.get("TFT_FLIP", "v")
        self.gpio = _GPIO()
        for p in (DC, RST):
            self.gpio.output(p)
        self.spi = spidev.SpiDev()
        self.spi.open(0, 0)
        # 62.5 MHz (core 500 MHz / 8): measured 48.9 full frames/s at 320x240 (20.5 ms/frame)
        self.spi.max_speed_hz = int(os.environ.get("TFT_SPI_HZ", 62_500_000)) if speed_hz is None else speed_hz
        self.spi.mode = 0
        self.reset()
        self.configure(madctl, size)

    def _cmd(self, c, data=None):
        self.gpio.set(DC, 0)
        self.spi.writebytes([c])
        if data:
            self.gpio.set(DC, 1)
            self.spi.writebytes2(bytes(data))

    def reset(self):
        self.gpio.set(RST, 1); time.sleep(0.01)
        self.gpio.set(RST, 0); time.sleep(0.02)
        self.gpio.set(RST, 1); time.sleep(0.15)
        self._cmd(0x01); time.sleep(0.15)               # software reset
        for c, d in INIT:
            self._cmd(c, d)
        self._cmd(0x11); time.sleep(0.12)               # sleep out
        self._cmd(0x29)                                  # display on

    def configure(self, madctl, size):
        self.madctl, (self.w, self.h) = madctl, size
        self._cmd(0x36, [madctl])
        self._cmd(0x2A, [0, 0, (self.w - 1) >> 8, (self.w - 1) & 0xFF])
        self._cmd(0x2B, [0, 0, (self.h - 1) >> 8, (self.h - 1) & 0xFF])

    def show(self, bgr):
        """Write a BGR image (any size; letterboxed to w x h)."""
        if self.flip == "v" and self.rot == 90:
            bgr = cv2.transpose(bgr)            # flip-v then rotate-90-cw == transpose (one pass)
        elif self.flip:
            bgr = cv2.flip(bgr, {"v": 0, "h": 1, "vh": -1, "hv": -1}[self.flip])
        if self.rot and not (self.flip == "v" and self.rot == 90):
            bgr = cv2.rotate(bgr, {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180,
                                   270: cv2.ROTATE_90_COUNTERCLOCKWISE}[self.rot])
        ih, iw = bgr.shape[:2]
        if (iw, ih) != (self.w, self.h):
            s = min(self.w / iw, self.h / ih)
            nw, nh = int(iw * s), int(ih * s)
            canvas = np.zeros((self.h, self.w, 3), np.uint8)
            y, x = (self.h - nh) // 2, (self.w - nw) // 2
            canvas[y:y + nh, x:x + nw] = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_AREA)
            bgr = canvas
        b, g, r = (bgr[..., k].astype(np.uint16) for k in range(3))
        px = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)   # RGB565
        self._cmd(0x2C)                                       # memory write
        self.gpio.set(DC, 1)
        self.spi.writebytes2(px.astype(">u2").tobytes())      # big-endian on the wire

    def write565(self, data):
        """Send ready-made big-endian RGB565 bytes for the whole window."""
        self._cmd(0x2C)
        self.gpio.set(DC, 1)
        self.spi.writebytes2(data)

    def show_gl(self, rgba_bottom_up):
        """Fast path for the OpenGL read-back (RGBA, rows bottom-up, landscape 320x240).

        For this module (MADCTL 0x60, window 240x320, flip v + rotate 90) the panel needs the
        transpose of the top-down image, and transpose(top-down) == rot90cw(bottom-up):
        one cv2.rotate, one cv2.cvtColor, one byte swap. No flip, no BGR step.
        """
        if not (self.flip == "v" and self.rot == 90 and (self.w, self.h) == (240, 320)):
            return self.show(cv2.cvtColor(rgba_bottom_up[::-1], cv2.COLOR_RGBA2BGR))
        img = cv2.rotate(rgba_bottom_up, cv2.ROTATE_90_CLOCKWISE)
        px = cv2.cvtColor(img, cv2.COLOR_RGBA2BGR565).view(np.uint16)
        self.write565(px.byteswap().tobytes())

    def close(self):
        self.spi.close()


def gl_to_panel565(rgba_bottom_up):
    """GPU read-back (RGBA, bottom-up, 320x240) -> big-endian RGB565 bytes in this module's
    panel order (MADCTL 0x60, window 240x320): transpose(top-down) == rot90cw(bottom-up)."""
    img = cv2.rotate(rgba_bottom_up, cv2.ROTATE_90_CLOCKWISE)
    return cv2.cvtColor(img, cv2.COLOR_RGBA2BGR565).view(np.uint16).byteswap().tobytes()


def bgr_to_panel565(bgr):
    """Top-down BGR 320x240 -> panel bytes for this module: transpose == flip-v + rotate-90."""
    if bgr.shape[:2] != (240, 320):
        bgr = cv2.resize(bgr, (320, 240), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(cv2.transpose(bgr), cv2.COLOR_BGR2BGR565).view(np.uint16).byteswap().tobytes()


def _display_proc(conn, core, parent_end=None, parent_pid=None):
    if parent_end is not None:
        parent_end.close()                   # else the pipe never reports EOF when the parent dies
    if core is not None:
        os.sched_setaffinity(0, {core})      # own core: SPI chunks are not delayed by the others
    tft = TFT()
    n, t_wait, t_write = 0, 0.0, 0.0
    while True:
        try:
            conn.send(b"ready")
            t = time.perf_counter()
            while not conn.poll(1.0):            # parent killed without EOF (e.g. SIGKILL)? stop too
                if parent_pid and os.getppid() != parent_pid:
                    raise EOFError
            data = conn.recv_bytes()
        except (EOFError, OSError):
            break
        t_wait += time.perf_counter() - t
        if not data:
            break
        t = time.perf_counter()
        tft.write565(data)
        t_write += time.perf_counter() - t
        n += 1
    if n and os.environ.get("TFT_STATS"):
        print(f"[display process] {n} frames: waiting for frame {1e3 * t_wait / n:.1f} ms, "
              f"SPI write {1e3 * t_write / n:.1f} ms per frame", flush=True)
    tft.close()


class TFTProcess:
    """The SPI output in its own process.

    Why: in one process, Python's GIL made the 20 ms SPI write take 30-200 ms whenever the
    camera/tracker threads were busy (measured). In a separate process the transfer of
    frame N runs in parallel with rendering frame N+1. Hand-off: the display process says
    'ready', the main process sends the next frame (150 KB over a pipe, < 1 ms).
    """

    def __init__(self, core=3):
        """core: CPU core reserved for the display process (the caller is moved off it)."""
        import multiprocessing as mp
        ctx = mp.get_context("fork")              # fork before the camera/GL are created
        self.conn, child = ctx.Pipe()
        self.proc = ctx.Process(target=_display_proc, args=(child, core, self.conn, os.getpid()), daemon=True)
        self.proc.start()
        child.close()                             # parent keeps only its own end
        if core is not None:
            others = set(range(os.cpu_count())) - {core}
            os.sched_setaffinity(0, others)       # main process + its threads use the other cores
        self.sent = 0

    def show(self, bgr, block=True):
        """Send a top-down BGR 320x240 image (camera picture, OSD...)."""
        if not block and not self.conn.poll():
            return False
        data = bgr_to_panel565(bgr)               # convert before waiting: overlaps with the SPI write
        self.conn.recv()
        self.conn.send_bytes(data)
        self.sent += 1
        return True

    def show_gl(self, rgba_bottom_up, block=True):
        """Send a frame. block=False drops the frame if the display is still busy."""
        if not block and not self.conn.poll():
            return False
        data = gl_to_panel565(rgba_bottom_up)
        self.conn.recv()                          # wait for 'ready'
        self.conn.send_bytes(data)
        self.sent += 1
        return True

    def close(self):
        try:
            self.conn.recv()
            self.conn.send_bytes(b"")
        except (EOFError, OSError):
            pass
        self.proc.join(timeout=2)
