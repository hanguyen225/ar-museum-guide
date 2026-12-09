#!/usr/bin/env python3
"""Camera viewport on the 2.8" TFT: live camera picture, like a phone camera app.

Two threads: the camera thread always keeps the newest frame, the display thread
sends the newest frame to the screen. The camera ISP does the scaling to 320x240
and the 180-degree turn (hflip+vflip), so the CPU does almost nothing.

  python3 renderer/viewport.py --seconds 20
  python3 renderer/viewport.py --seconds 0     # until Ctrl+C
"""
import argparse
import os
import sys
import threading
import time

import cv2
from libcamera import Transform
from picamera2 import Picamera2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from osd import SysStats  # noqa: E402
from tft_spi import TFTProcess  # noqa: E402


class LatestFrame:
    """Camera thread: grabs frames continuously, keeps only the newest one."""

    def __init__(self, cam):
        self.cam, self.frame, self.n, self.seq = cam, None, 0, 0
        self.cond = threading.Condition()
        self.running = True
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while self.running:
            f = self.cam.capture_array()
            with self.cond:
                self.frame, self.n = f, self.n + 1
                self.cond.notify_all()

    def wait_new(self, last_seen):
        with self.cond:
            while self.n == last_seen and self.running:
                self.cond.wait(0.5)
            return self.frame, self.n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=20, help="0 = until Ctrl+C")
    ap.add_argument("--fps", type=float, default=60, help="camera frame rate")
    ap.add_argument("--no-hud", action="store_true")
    ap.add_argument("--cam-rotate", type=int, choices=[0, 90, 180, 270],
                    default=int(os.environ.get("CAM_ROTATE", 90)),
                    help="extra clockwise turn of the camera picture (camera mounted sideways)")
    a = ap.parse_args()

    sys.setswitchinterval(0.0005)
    tft = TFTProcess()                     # SPI output in its own process, on its own core
    stats = SysStats()
    cam = Picamera2()
    # Sideways turn: take 640x480, turn it, crop the middle 4:3 part, scale to 320x240 (fills the screen).
    cap = (320, 240) if a.cam_rotate in (0, 180) else (640, 480)
    turn = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}.get(a.cam_rotate)
    cfg = cam.create_video_configuration(main={"size": cap, "format": "RGB888"}, buffer_count=4,
                                         transform=Transform(hflip=1, vflip=1),
                                         controls={"FrameDurationLimits": (int(1e6 / a.fps), int(1e6 / a.fps))})
    cam.configure(cfg)
    cam.start()
    src = LatestFrame(cam)

    shown, last, t_show, shown_prev = 0, 0, 0.0, 0
    t0 = t_print = time.time()
    fps = 0.0
    try:
        while a.seconds <= 0 or time.time() - t0 < a.seconds:
            frame, last = src.wait_new(last)
            if frame is None:
                continue
            if turn is not None:
                frame = cv2.rotate(frame, turn)
                if a.cam_rotate in (90, 270):          # now 480x640 portrait -> middle 480x360 -> 320x240
                    h, w = frame.shape[:2]
                    ch = w * 3 // 4
                    y0 = (h - ch) // 2
                    frame = cv2.resize(frame[y0:y0 + ch], (320, 240), interpolation=cv2.INTER_AREA)
            if not a.no_hud:
                frame = frame.copy()
                stats.draw(frame, fps)
            t = time.perf_counter()
            tft.show(frame)
            t_show += time.perf_counter() - t
            shown += 1
            now = time.time()
            if now - t_print >= 1.0:
                fps = (shown - shown_prev) / (now - t_print)
                shown_prev = shown
                print(f"[{now - t0:5.1f}s] screen {fps:5.1f} fps | camera {src.n / (now - t0):5.1f} fps | "
                      f"show() {1000 * t_show / shown:4.1f} ms | {stats.temp}C CPU {stats.cpu and round(stats.cpu)}% "
                      f"GPU {stats.gpu and round(stats.gpu)}% {stats.mhz}MHz thr=0x{stats.throttled:x}", flush=True)
                t_print = now
    except KeyboardInterrupt:
        pass
    src.running = False
    tft.close()
    cam.stop()
    el = time.time() - t0
    print(f"\nSUMMARY: screen {shown / el:.1f} fps, camera {src.n / el:.1f} fps, show() {1000 * t_show / max(shown, 1):.1f} ms")


if __name__ == "__main__":
    main()
