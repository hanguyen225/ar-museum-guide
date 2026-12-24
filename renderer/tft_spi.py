# ====================================================================================================
# FILE: renderer/tft_spi.py  -  OUR DRIVER FOR THE SMALL SCREEN (2.8 inch, chip ILI9341, connected by SPI)
#
# SPI is a simple serial connection: one clock wire, one data wire. A second wire, DC, tells the screen if the next
# bytes are a command (0) or data (1). One picture = 320 x 240 pixels x 2 bytes = 153,600 bytes, about 20 ms.
#
# Parts:
#   _GPIO             switches single pins on and off
#   TFT               talks to the screen: start, setup, send a picture
#   gl_to_panel565, bgr_to_panel565   change a picture into the byte format of the screen
#   _display_proc     the separate process that only sends pictures
#   TFTProcess        used by the main program: starts that process and hands pictures over
# Used by: ar_tft.py, viewport.py, calib/capture_calib.py, tft_orient_test.py, content_preview.py
# ====================================================================================================

"""User-space driver for the 2.8" ILI9341 SPI TFT (replaces the fbtft kernel driver).

Why: with fbtft, every `rotate` value showed this module's picture transposed
with an undrawn strip, because the driver's MADCTL/window pairing does not
match this glass. Driving it ourselves lets us pick MADCTL and the address
window freely (and change them at run time).

Needs in config.txt only `dtparam=spi=on` (gives /dev/spidev0.0), no fbtft line.
Wiring: CS=CE0 (GPIO8), DC=GPIO24, RESET=GPIO25, MOSI/SCK = SPI0.
"""
# mmap: maps a device or file into memory so it can be used like an array
import mmap
# os: files, folders, paths and environment variables
import os
# struct: packs numbers into raw bytes and back
import struct
# time: clocks and waiting
import time

# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2
# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np
# spidev: Python access to the SPI connection
import spidev

# settings.conf (SCREEN_ROTATE)
import settings

# GPIO numbers of the wires DC (command / data) and RST (reset)
DC, RST = 24, 25
# Bits of the screen's "orientation" register: mirror rows, mirror columns, swap rows and columns, colour order
MY, MX, MV, BGR = 0x80, 0x40, 0x20, 0x08

# The start-up commands of the screen: (command number, data bytes). Taken from the usual ILI9341 setup:
INIT = [
    # internal voltages and timing (values of the manufacturer)
    (0xEF, [0x03, 0x80, 0x02]), (0xCF, [0x00, 0xC1, 0x30]), (0xED, [0x64, 0x03, 0x12, 0x81]),
    # more voltages and timing
    (0xE8, [0x85, 0x00, 0x78]), (0xCB, [0x39, 0x2C, 0x00, 0x34, 0x02]), (0xF7, [0x20]),
    # power control, contrast voltage (0xC5, 0xC7)
    (0xEA, [0x00, 0x00]), (0xC0, [0x23]), (0xC1, [0x10]), (0xC5, [0x3E, 0x28]), (0xC7, [0x86]),
    # scroll start at 0; 0x3A = colour format with 16 bits per pixel
    (0x37, [0x00]), (0x3A, [0x55]),                     # 16-bit pixels
    # frame rate of the panel, display function, gamma settings
    (0xB1, [0x00, 0x18]), (0xB6, [0x08, 0x82, 0x27]), (0xF2, [0x00]), (0x26, [0x01]),
    # gamma curve for bright values: how brightness steps are spread
    (0xE0, [0x0F, 0x31, 0x2B, 0x0C, 0x0E, 0x08, 0x4E, 0xF1, 0x37, 0x07, 0x10, 0x03, 0x0E, 0x09, 0x00]),
    # gamma curve for dark values
    (0xE1, [0x00, 0x0E, 0x14, 0x03, 0x11, 0x07, 0x31, 0xC1, 0x48, 0x08, 0x0F, 0x0C, 0x31, 0x36, 0x0F]),
]


# ----------------------------------------------------------------------------------------------------
# CLASS _GPIO: switches pins through the chip registers (no sudo needed)
# ----------------------------------------------------------------------------------------------------
class _GPIO:
    """Tiny GPIO access through /dev/gpiomem (user `pi` is in group gpio)."""

    # ------------------------------------------------------------------------------------------------
    # __init__(): opens the registers
    # ------------------------------------------------------------------------------------------------
    def __init__(self):
        # Map the GPIO registers (4096 bytes) into our memory
        self.m = mmap.mmap(os.open("/dev/gpiomem", os.O_RDWR | os.O_SYNC), 4096)

    # ------------------------------------------------------------------------------------------------
    # output(pin): makes a pin an output
    # ------------------------------------------------------------------------------------------------
    def output(self, pin):
        # Which register (10 pins each) and which 3 bits belong to this pin?
        off, sh = (pin // 10) * 4, (pin % 10) * 3
        # Read the register
        v = struct.unpack_from("<I", self.m, off)[0]
        # Set the 3 bits to 001 = output, keep the others
        struct.pack_into("<I", self.m, off, (v & ~(7 << sh)) | (1 << sh))

    # ------------------------------------------------------------------------------------------------
    # set(pin, val): switches a pin on (1) or off (0)
    # ------------------------------------------------------------------------------------------------
    def set(self, pin, val):
        # There is one register for "on" (0x1C) and one for "off" (0x28); writing a 1 at the position of the pin does it
        struct.pack_into("<I", self.m, 0x1C if val else 0x28, 1 << pin)


# ----------------------------------------------------------------------------------------------------
# CLASS TFT: the screen itself
# ----------------------------------------------------------------------------------------------------
class TFT:
    # ------------------------------------------------------------------------------------------------
    # __init__(madctl, size, speed_hz, rotate): connects and starts the screen
    # ------------------------------------------------------------------------------------------------
    def __init__(self, madctl=None, size=None, speed_hz=None, rotate=None):
        """madctl/size: panel orientation register and logical (w, h).

        Defaults come from env TFT_MADCTL (e.g. 0x28) and TFT_SIZE (e.g. 320x240),
        found with renderer/tft_orient_test.py. rotate: extra software turn (0/90/180/270).
        """
        # Found on this module (2026-12-09): window 240x320 with MV set fills the glass;
        # 0xE8 was mirrored and had R/B swapped -> 0x60 (MX|MV, RGB order). Landscape via software turn.
        # Is this the raw orientation test? (it gives its own madctl)
        raw = madctl is not None
        # Orientation register: 0x60 fits our module, or the environment variable, or the given value
        madctl = int(os.environ.get("TFT_MADCTL", "0x60"), 0) if madctl is None else madctl
        # Size of the picture memory:
        if size is None:
            # 240 x 320, because the panel itself is upright
            size = tuple(int(x) for x in os.environ.get("TFT_SIZE", "240x320").split("x"))
        # How our wide picture is turned for the upright panel: 90 degrees
        self.rot = int(os.environ.get("TFT_ROTATE", 90)) if rotate is None else rotate
        # 0x60 + rotate 90 came out flipped top-to-bottom on this module -> flip input vertically.
        # TFT_FLIP: "v" (default), "h", "vh" or "" (none); applied to our landscape image first.
        # Our module also needs a mirrored picture ("v" = top and bottom swapped)
        self.flip = os.environ.get("TFT_FLIP", "v")
        # settings.conf SCREEN_ROTATE = 180: whole picture upside down (not for the raw orientation test)
        # True if settings.conf says SCREEN_ROTATE = 180
        self.turn180 = not raw and settings.get("SCREEN_ROTATE") == 180
        # Access to the pins
        self.gpio = _GPIO()
        # The two control wires ...
        for p in (DC, RST):
            # ... are outputs
            self.gpio.output(p)
        # Create the SPI connection
        self.spi = spidev.SpiDev()
        # Open bus 0, device 0
        self.spi.open(0, 0)
        # SPI clock = core 500 MHz / even divider. 83.3 MHz (/6): 15.7 ms per 320x240 frame -> ~60 fps with the
        # CPU at full clock (performance governor). 62.5 MHz (/8): 20.5 ms. 125 MHz (/4): untested on the panel.
        # The ILI9341 is rated for 10 MHz; this module showed a clean picture at 83.3 MHz.
        # Clock speed: environment variable TFT_SPI_HZ (62.5 MHz in display_start.sh) or 83.4 MHz
        self.spi.max_speed_hz = int(os.environ.get("TFT_SPI_HZ", 83_400_000)) if speed_hz is None else speed_hz
        # SPI mode 0 = the kind of clock signal the screen expects
        self.spi.mode = 0
        # Restart the screen
        self.reset()
        # Set orientation and picture size
        self.configure(madctl, size)

    # ------------------------------------------------------------------------------------------------
    # _cmd(c, data): sends one command, and its data bytes if there are any
    # ------------------------------------------------------------------------------------------------
    def _cmd(self, c, data=None):
        # DC = 0: "a command follows"
        self.gpio.set(DC, 0)
        # Send the command byte
        self.spi.writebytes([c])
        # If there is data:
        if data:
            # DC = 1: "data follows"
            self.gpio.set(DC, 1)
            # send it
            self.spi.writebytes2(bytes(data))

    # ------------------------------------------------------------------------------------------------
    # reset(): restarts the screen and sends the start-up commands
    # ------------------------------------------------------------------------------------------------
    def reset(self):
        # Reset wire high ...
        self.gpio.set(RST, 1); time.sleep(0.01)
        # ... low for 20 ms (this resets the chip) ...
        self.gpio.set(RST, 0); time.sleep(0.02)
        # ... high again, and wait until it is awake
        self.gpio.set(RST, 1); time.sleep(0.15)
        # The same once more as a command
        self._cmd(0x01); time.sleep(0.15)               # software reset
        # All start-up commands from the table INIT:
        for c, d in INIT:
            # send them
            self._cmd(c, d)
        # "Wake up", then wait 120 ms as the data sheet demands
        self._cmd(0x11); time.sleep(0.12)               # sleep out
        # "Picture on"
        self._cmd(0x29)                                  # display on

    # ------------------------------------------------------------------------------------------------
    # refresh(): sends the setup again while running (once per second)
    # If the screen was reset by a short power problem it would stay white; this brings it back within a second.
    # ------------------------------------------------------------------------------------------------
    def refresh(self):
        """Re-send the setup (no reset, no picture change) so a panel that was reset by a power dip,
        a glitch on the RESET wire or static comes back by itself instead of staying WHITE.
        On a panel that is fine this changes nothing: same register values, and "sleep out" is
        ignored when already awake (ILI9341 datasheet). About 100 bytes, < 0.1 ms of SPI."""
        # All start-up commands ...
        for c, d in INIT:
            # ... again
            self._cmd(c, d)
        # "Wake up" (does nothing if it is awake)
        self._cmd(0x11); time.sleep(0.005)              # sleep out (no-op when awake)
        # "Picture on"
        self._cmd(0x29)                                  # display on
        # Orientation and size again
        self.configure(self.madctl, (self.w, self.h))

    # ------------------------------------------------------------------------------------------------
    # configure(madctl, size): tells the screen its orientation and which area we will fill
    # ------------------------------------------------------------------------------------------------
    def configure(self, madctl, size):
        # Remember the values
        self.madctl, (self.w, self.h) = madctl, size
        # Command 0x36 = orientation
        self._cmd(0x36, [madctl])
        # Command 0x2A = first and last column (each number is split into two bytes)
        self._cmd(0x2A, [0, 0, (self.w - 1) >> 8, (self.w - 1) & 0xFF])
        # Command 0x2B = first and last row
        self._cmd(0x2B, [0, 0, (self.h - 1) >> 8, (self.h - 1) & 0xFF])

    # ------------------------------------------------------------------------------------------------
    # show(bgr): shows any OpenCV picture (slower way, used by test programs)
    # ------------------------------------------------------------------------------------------------
    def show(self, bgr):
        """Write a BGR image (any size; letterboxed to w x h)."""
        # Our module needs "mirror, then turn by 90 degrees" ...
        if self.flip == "v" and self.rot == 90:
            # ... which is the same as swapping rows and columns: one step instead of two
            bgr = cv2.transpose(bgr)            # flip-v then rotate-90-cw == transpose (one pass)
        # Another mirror setting:
        elif self.flip:
            # mirror it
            bgr = cv2.flip(bgr, {"v": 0, "h": 1, "vh": -1, "hv": -1}[self.flip])
        # Another turn setting:
        if self.rot and not (self.flip == "v" and self.rot == 90):
            # turn it
            bgr = cv2.rotate(bgr, {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180,
                                   270: cv2.ROTATE_90_COUNTERCLOCKWISE}[self.rot])
        # Size of the picture now
        ih, iw = bgr.shape[:2]
        # Does it fit exactly? If not:
        if (iw, ih) != (self.w, self.h):
            # scale factor so that it fits completely
            s = min(self.w / iw, self.h / ih)
            # new size
            nw, nh = int(iw * s), int(ih * s)
            # a black picture with the size of the screen
            canvas = np.zeros((self.h, self.w, 3), np.uint8)
            # position, so that ours is in the middle
            y, x = (self.h - nh) // 2, (self.w - nw) // 2
            # shrink our picture and copy it in
            canvas[y:y + nh, x:x + nw] = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_AREA)
            # use this one
            bgr = canvas
        # Upside down?
        if self.turn180:
            # Reverse rows and columns
            bgr = bgr[::-1, ::-1]
        # Split into blue, green and red, as 16-bit numbers
        b, g, r = (bgr[..., k].astype(np.uint16) for k in range(3))
        # Pack one pixel into 16 bits: 5 bits red, 6 bits green, 5 bits blue ("RGB565")
        px = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)   # RGB565
        # Command "picture data follows"
        self._cmd(0x2C)                                       # memory write
        # DC = 1: data
        self.gpio.set(DC, 1)
        # Send it, high byte first
        self.spi.writebytes2(px.astype(">u2").tobytes())      # big-endian on the wire

    # ------------------------------------------------------------------------------------------------
    # write565(data): sends a picture that is already in the format of the screen (fast way)
    # ------------------------------------------------------------------------------------------------
    def write565(self, data):
        """Send ready-made big-endian RGB565 bytes for the whole window."""
        # Command "picture data follows"
        self._cmd(0x2C)
        # DC = 1: data
        self.gpio.set(DC, 1)
        # Send all bytes
        self.spi.writebytes2(data)

    # ------------------------------------------------------------------------------------------------
    # show_gl(rgba_bottom_up): shows a picture that comes directly from the GPU
    # ------------------------------------------------------------------------------------------------
    def show_gl(self, rgba_bottom_up):
        """Fast path for the OpenGL read-back (RGBA, rows bottom-up, landscape 320x240).

        For this module (MADCTL 0x60, window 240x320, flip v + rotate 90) the panel needs the
        transpose of the top-down image, and transpose(top-down) == rot90cw(bottom-up):
        one cv2.rotate, one cv2.cvtColor, one byte swap. No flip, no BGR step.
        """
        # Not our module's normal setting?
        if not (self.flip == "v" and self.rot == 90 and (self.w, self.h) == (240, 320)):
            # Then use the slow way
            return self.show(cv2.cvtColor(rgba_bottom_up[::-1], cv2.COLOR_RGBA2BGR))
        # Convert and send it
        self.write565(gl_to_panel565(rgba_bottom_up, self.turn180))

    # ------------------------------------------------------------------------------------------------
    # close(): ends the SPI connection
    # ------------------------------------------------------------------------------------------------
    def close(self):
        # Close it
        self.spi.close()


# ----------------------------------------------------------------------------------------------------
# FUNCTION gl_to_panel565(rgba_bottom_up, turn180): GPU picture -> bytes for the screen
# ----------------------------------------------------------------------------------------------------
def gl_to_panel565(rgba_bottom_up, turn180=False):
    """GPU read-back (RGBA, bottom-up, 320x240) -> big-endian RGB565 bytes in this module's
    panel order (MADCTL 0x60, window 240x320): transpose(top-down) == rot90cw(bottom-up).
    turn180 (SCREEN_ROTATE = 180): rot90cw + 180 degrees == rot90ccw, so it costs nothing extra."""
    # One quarter turn does everything (mirror + turn); for "upside down" simply turn the other way
    img = cv2.rotate(rgba_bottom_up, cv2.ROTATE_90_COUNTERCLOCKWISE if turn180 else cv2.ROTATE_90_CLOCKWISE)
    # Colours to 16 bits, swap the two bytes of each pixel, return plain bytes
    return cv2.cvtColor(img, cv2.COLOR_RGBA2BGR565).view(np.uint16).byteswap().tobytes()


# ----------------------------------------------------------------------------------------------------
# FUNCTION bgr_to_panel565(bgr, turn180): OpenCV picture -> bytes for the screen
# ----------------------------------------------------------------------------------------------------
def bgr_to_panel565(bgr, turn180=False):
    """Top-down BGR 320x240 -> panel bytes for this module: transpose == flip-v + rotate-90."""
    # Not 320x240?
    if bgr.shape[:2] != (240, 320):
        # Change the size
        bgr = cv2.resize(bgr, (320, 240), interpolation=cv2.INTER_AREA)
    # Swap rows and columns (mirror + turn in one step)
    img = cv2.transpose(bgr)
    # Upside down?
    if turn180:
        # Mirror both directions
        img = cv2.flip(img, -1)
    # Colours to 16 bits, swap bytes, return plain bytes
    return cv2.cvtColor(img, cv2.COLOR_BGR2BGR565).view(np.uint16).byteswap().tobytes()


# ----------------------------------------------------------------------------------------------------
# FUNCTION _display_proc(conn, core, parent_end, parent_pid): THE SCREEN PROCESS
# It runs beside the main program and repeats: say "ready", wait for a picture, send it to the screen.
# conn = our end of the pipe to the main program, core = processor core reserved for this process
# ----------------------------------------------------------------------------------------------------
def _display_proc(conn, core, parent_end=None, parent_pid=None):
    # If we also got the other end of the pipe:
    if parent_end is not None:
        # close it, otherwise we would never notice that the main program has ended
        parent_end.close()                   # else the pipe never reports EOF when the parent dies
    # If a core was chosen:
    if core is not None:
        # run only on this one
        os.sched_setaffinity(0, {core})      # own core: SPI chunks are not delayed by the others
    # Start the screen
    tft = TFT()
    # Counters: pictures, waiting time, sending time
    n, t_wait, t_write = 0, 0.0, 0.0
    # How often the setup is repeated (1 second)
    refresh_s = float(os.environ.get("TFT_REFRESH_S", 1.0))   # 0 = never (see TFT.refresh)
    # Time of the last repeat
    t_refresh = time.monotonic()
    # For ever:
    while True:
        # Try ...
        try:
            # tell the main program that we are free
            conn.send(b"ready")
            # start the stopwatch
            t = time.perf_counter()
            # look every second if a picture has arrived
            while not conn.poll(1.0):            # parent killed without EOF (e.g. SIGKILL)? stop too
                # Is the main program still alive? (its number would change otherwise)
                if parent_pid and os.getppid() != parent_pid:
                    # No: leave
                    raise EOFError
            # Take the picture
            data = conn.recv_bytes()
        # The pipe was closed:
        except (EOFError, OSError):
            # end
            break
        # Add the waiting time
        t_wait += time.perf_counter() - t
        # An empty message means "please stop":
        if not data:
            # end
            break
        # Is it time to repeat the setup?
        if refresh_s and time.monotonic() - t_refresh >= refresh_s:
            # Do it
            tft.refresh()
            # Remember the time
            t_refresh = time.monotonic()
        # Start the stopwatch
        t = time.perf_counter()
        # Send the picture to the screen (about 20 ms)
        tft.write565(data)
        # Add the time
        t_write += time.perf_counter() - t
        # Count
        n += 1
    # If statistics are wanted (TFT_STATS=1):
    if n and os.environ.get("TFT_STATS"):
        # print the average times
        print(f"[display process] {n} frames: waiting for frame {1e3 * t_wait / n:.1f} ms, "
              f"SPI write {1e3 * t_write / n:.1f} ms per frame", flush=True)
    # Close the screen
    tft.close()


# ----------------------------------------------------------------------------------------------------
# CLASS TFTProcess: the main program's side of the screen process
# ----------------------------------------------------------------------------------------------------
class TFTProcess:
    """The SPI output in its own process.

    Why: in one process, Python's GIL made the 20 ms SPI write take 30-200 ms whenever the
    camera/tracker threads were busy (measured). In a separate process the transfer of
    frame N runs in parallel with rendering frame N+1. Hand-off: the display process says
    'ready', the main process sends the next frame (150 KB over a pipe, < 1 ms).
    """

    # ------------------------------------------------------------------------------------------------
    # __init__(core): starts the screen process on processor core 3
    # ------------------------------------------------------------------------------------------------
    def __init__(self, core=3):
        """core: CPU core reserved for the display process (the caller is moved off it)."""
        # multiprocessing: Python's tool for separate processes
        import multiprocessing as mp
        # "fork" = the new process starts as a copy of this one
        ctx = mp.get_context("fork")              # fork before the camera/GL are created
        # A pipe with two ends: ours and the child's
        self.conn, child = ctx.Pipe()
        # Prepare the process; daemon = it ends together with us
        self.proc = ctx.Process(target=_display_proc, args=(child, core, self.conn, os.getpid()), daemon=True)
        # Start it
        self.proc.start()
        # We do not need the child's end
        child.close()                             # parent keeps only its own end
        # If a core is reserved for the screen:
        if core is not None:
            # all other cores ...
            others = set(range(os.cpu_count())) - {core}
            # ... are for us and our threads
            os.sched_setaffinity(0, others)       # main process + its threads use the other cores
        # Counter of the pictures
        self.sent = 0
        # Upside down?
        self.turn180 = settings.get("SCREEN_ROTATE") == 180

    # ------------------------------------------------------------------------------------------------
    # show(bgr, block): hands over an OpenCV picture
    # ------------------------------------------------------------------------------------------------
    def show(self, bgr, block=True):
        """Send a top-down BGR 320x240 image (camera picture, OSD...)."""
        # block=False and the screen is still busy:
        if not block and not self.conn.poll():
            # throw this picture away
            return False
        # Convert it first; meanwhile the screen can finish the last one
        data = bgr_to_panel565(bgr, self.turn180)               # convert before waiting: overlaps with the SPI write
        # Wait for "ready"
        self.conn.recv()
        # Send the bytes through the pipe
        self.conn.send_bytes(data)
        # Count
        self.sent += 1
        # It was handed over
        return True

    # ------------------------------------------------------------------------------------------------
    # show_gl(rgba_bottom_up, block): the same for a picture from the GPU (used by the main program)
    # ------------------------------------------------------------------------------------------------
    def show_gl(self, rgba_bottom_up, block=True):
        """Send a frame. block=False drops the frame if the display is still busy."""
        # block=False and the screen is still busy:
        if not block and not self.conn.poll():
            # throw it away
            return False
        # Convert it
        data = gl_to_panel565(rgba_bottom_up, self.turn180)
        # Wait for "ready"
        self.conn.recv()                          # wait for 'ready'
        # Send the bytes through the pipe
        self.conn.send_bytes(data)
        # Count
        self.sent += 1
        # It was handed over
        return True

    # ------------------------------------------------------------------------------------------------
    # close(): ends the screen process
    # ------------------------------------------------------------------------------------------------
    def close(self):
        # Try ...
        try:
            # ... to wait until it is ready
            self.conn.recv()
            # and send an empty message = "please stop"
            self.conn.send_bytes(b"")
        # It has already ended:
        except (EOFError, OSError):
            # fine
            pass
        # Wait up to 2 seconds until it is gone
        self.proc.join(timeout=2)
