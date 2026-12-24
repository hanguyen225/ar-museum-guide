#!/usr/bin/env python3
# ====================================================================================================
# FILE: renderer/viewport.py  -  shows only the camera picture on the small screen (no 3D, no sound)
#
# Good for checking camera and screen. Start it with:  APP=viewport scripts/display_start.sh
# Its class LatestFrame (the camera thread) is also used by the main program ar_tft.py.
# ====================================================================================================
"""Camera viewport on the 2.8" TFT: live camera picture, like a phone camera app.

Two threads: the camera thread always keeps the newest frame, the display thread
sends the newest frame to the screen. The camera ISP does the scaling to 320x240
and the 180-degree turn (hflip+vflip), so the CPU does almost nothing.

  python3 renderer/viewport.py --seconds 20
  python3 renderer/viewport.py --seconds 0     # until Ctrl+C
"""
# argparse: reads the options typed after the program name, such as --seconds 30
import argparse
# os: files, folders, paths and environment variables
import os
# sys: things about the running Python itself (program arguments, import path, exit)
import sys
# threading: runs several jobs at the same time inside one program
import threading
# time: clocks and waiting
import time

# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2
# Transform: lets the camera chip mirror the picture
from libcamera import Transform
# Picamera2: the Raspberry Pi camera library
from picamera2 import Picamera2

# Let Python find the files in this folder
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# settings.conf
import settings  # noqa: E402
# The green status bar
from osd import SysStats  # noqa: E402
# The screen driver in its own process
from tft_spi import TFTProcess  # noqa: E402


# ----------------------------------------------------------------------------------------------------
# CLASS LatestFrame: the camera thread. It always keeps ONLY the newest picture.
# Why: if the program is slow for a moment, old pictures are simply skipped, so the delay can never grow.
# ----------------------------------------------------------------------------------------------------
class LatestFrame:
    """Camera thread: grabs frames continuously, keeps only the newest one."""

    # ------------------------------------------------------------------------------------------------
    # __init__(cam): starts the thread
    # ------------------------------------------------------------------------------------------------
    def __init__(self, cam):
        # The camera, the newest picture (none yet), number of pictures, and one unused counter
        self.cam, self.frame, self.n, self.seq = cam, None, 0, 0
        # A "Condition" = a lock that other threads can also wait on
        self.cond = threading.Condition()
        # The switch that keeps the thread running
        self.running = True
        # Start the thread
        threading.Thread(target=self._run, daemon=True).start()

    # ------------------------------------------------------------------------------------------------
    # _run(): the thread
    # ------------------------------------------------------------------------------------------------
    def _run(self):
        # Until running is set to False:
        while self.running:
            # Wait for the next camera picture and get it as an array
            f = self.cam.capture_array()
            # Lock ...
            with self.cond:
                # ... replace the old picture and count
                self.frame, self.n = f, self.n + 1
                # Wake up everybody who waits for a new picture
                self.cond.notify_all()

    # ------------------------------------------------------------------------------------------------
    # wait_new(last_seen): waits until there is a picture that the caller has not seen yet
    # Out: the picture and its number
    # ------------------------------------------------------------------------------------------------
    def wait_new(self, last_seen):
        # Lock
        with self.cond:
            # As long as there is nothing new:
            while self.n == last_seen and self.running:
                # sleep until the camera thread wakes us up (0.5 s at most, then look again)
                self.cond.wait(0.5)
            # Return picture and number
            return self.frame, self.n


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # The options:
    ap = argparse.ArgumentParser()
    # how long to run
    ap.add_argument("--seconds", type=float, default=20, help="0 = until Ctrl+C")
    # camera pictures per second
    ap.add_argument("--fps", type=float, default=60, help="camera frame rate")
    # without the status bar
    ap.add_argument("--no-hud", action="store_true")
    # turn of the camera picture (normally from settings.conf)
    ap.add_argument("--cam-rotate", type=int, choices=[0, 90, 180, 270],
                    default=settings.get("CAM_ROTATE"),
                    help="extra clockwise turn of the camera picture (default: CAM_ROTATE in settings.conf)")
    # Read what was typed
    a = ap.parse_args()

    # Switch between threads every 0.5 ms (default 5 ms), so that nobody waits long
    sys.setswitchinterval(0.0005)
    # Start the screen process
    tft = TFTProcess()                     # SPI output in its own process, on its own core
    # Start collecting temperature, load, ...
    stats = SysStats()
    # Open the camera
    cam = Picamera2()
    # Sideways turn: take 640x480, turn it, crop the middle 4:3 part, scale to 320x240 (fills the screen).
    # Not sideways: the camera can deliver 320x240 directly. Sideways: take more, because we cut a part out later
    cap = (320, 240) if a.cam_rotate in (0, 180) else (640, 480)
    # The OpenCV command for the wanted turn (None for 0 degrees)
    turn = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}.get(a.cam_rotate)
    # Camera configuration: size, colour format, 4 buffers, ...
    cfg = cam.create_video_configuration(main={"size": cap, "format": "RGB888"}, buffer_count=4,
                                         # ... turned by 180 degrees in the camera chip, ...
                                         transform=Transform(hflip=1, vflip=1),
                                         # ... and a fixed time per picture in microseconds
                                         controls={"FrameDurationLimits": (int(1e6 / a.fps), int(1e6 / a.fps))})
    # Use this configuration
    cam.configure(cfg)
    # Start the camera
    cam.start()
    # Start the camera thread (class above)
    src = LatestFrame(cam)

    # Counters: pictures shown, last picture number, time used for showing, pictures at the last log line
    shown, last, t_show, shown_prev = 0, 0, 0.0, 0
    # Start time and time of the last log line
    t0 = t_print = time.monotonic()
    # Current pictures per second
    fps = 0.0
    # Until Ctrl+C:
    try:
        # run for ever (0) or for the given time
        while a.seconds <= 0 or time.monotonic() - t0 < a.seconds:
            # Wait for a new picture
            frame, last = src.wait_new(last)
            # None yet:
            if frame is None:
                # try again
                continue
            # If the picture must be turned:
            if turn is not None:
                # turn it
                frame = cv2.rotate(frame, turn)
                # Quarter turn: the picture is now higher than wide
                if a.cam_rotate in (90, 270):          # now 480x640 portrait -> middle 480x360 -> 320x240
                    # Its height and width
                    h, w = frame.shape[:2]
                    # Height of a 4:3 part with the full width
                    ch = w * 3 // 4
                    # First row, so that the part is in the middle
                    y0 = (h - ch) // 2
                    # Cut the part out and shrink it to the screen size
                    frame = cv2.resize(frame[y0:y0 + ch], (320, 240), interpolation=cv2.INTER_AREA)
            # Unless --no-hud was given:
            if not a.no_hud:
                # make a copy (the original belongs to the camera thread)
                frame = frame.copy()
                # and draw the status bar
                stats.draw(frame, fps)
            # Start the stopwatch
            t = time.perf_counter()
            # Hand the picture to the screen process
            tft.show(frame)
            # Add the time used
            t_show += time.perf_counter() - t
            # Count
            shown += 1
            # Current time
            now = time.monotonic()
            # Once per second:
            if now - t_print >= 1.0:
                # calculate the pictures per second
                fps = (shown - shown_prev) / (now - t_print)
                # remember the counter
                shown_prev = shown
                # Write a line into the log: rates, times, temperature, load, voltage
                print(f"[{now - t0:5.1f}s] screen {fps:5.1f} fps | camera {src.n / (now - t0):5.1f} fps | "
                      f"show() {1000 * t_show / shown:4.1f} ms | {stats.temp}C CPU {stats.cpu and round(stats.cpu)}% "
                      f"GPU {stats.gpu and round(stats.gpu)}% {stats.mhz}MHz thr=0x{stats.throttled:x} Vcore={stats.vcore} lowV={stats.low_now}", flush=True)
                # Remember the time
                t_print = now
    # Ctrl+C:
    except KeyboardInterrupt:
        # leave the loop
        pass
    # Stop the camera thread
    src.running = False
    # Stop the screen process
    tft.close()
    # Stop the camera
    cam.stop()
    # Total time
    el = time.monotonic() - t0
    # Print the averages
    print(f"\nSUMMARY: screen {shown / el:.1f} fps, camera {src.n / el:.1f} fps, show() {1000 * t_show / max(shown, 1):.1f} ms")


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
