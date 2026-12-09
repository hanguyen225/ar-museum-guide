#!/usr/bin/env python3
"""AR viewport on the 2.8" TFT (the handheld view).

Pipeline (threads, newest-frame-wins, no queues growing):
  camera thread   : 640x480 frames from the ISP (already turned 180 degrees)
  tracker thread  : ArUco detect + pose + smoothing on the newest frame (~40 ms)
  main thread     : newest frame -> 320x240 -> OpenGL ES render with the newest
                    pose -> RGB565 -> SPI to the TFT
So the screen rate is set by render + SPI, not by detection: detection runs
side by side and the overlay uses the latest pose it produced.

  python3 renderer/ar_tft.py --seconds 30
  python3 renderer/ar_tft.py --seconds 0          # until Ctrl+C
"""
import argparse
import os
import sys
import threading
import time

import cv2
import numpy as np
from libcamera import Transform
from picamera2 import Picamera2

HERE = os.path.dirname(os.path.abspath(__file__))
for d in (HERE, os.path.join(HERE, "..", "tracker"), os.path.join(HERE, "..", "calib")):
    sys.path.insert(0, d)
import board as B  # noqa: E402
from ar_renderer import ARRenderer  # noqa: E402
from pose import PoseFilter, solve_marker  # noqa: E402
from osd import SysStats  # noqa: E402
from tft_spi import TFTProcess  # noqa: E402
from viewport import LatestFrame  # noqa: E402

def view_transform(K, cw, ch, rot, W=320, H=240):
    """How the screen view is made from the camera image: turn `rot` degrees clockwise,
    crop the middle 4:3 part (for 90/270), scale to W x H.

    Returns (make_view(frame) -> W x H image, K_view for rendering, Rz to turn the
    marker poses the same way). The tracker keeps working on the original image with
    the original K (and its distortion), so tracking accuracy does not change.
    """
    fx, fy, cx, cy = K[0, 0], K[1, 1], K[0, 2], K[1, 2]
    if rot == 90:      # u' = ch-1-v, v' = u
        Rz = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]], float)
        k = (fy, fx, ch - 1 - cy, cx); vw, vh, code = ch, cw, cv2.ROTATE_90_CLOCKWISE
    elif rot == 270:   # u' = v, v' = cw-1-u
        Rz = np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1]], float)
        k = (fy, fx, cy, cw - 1 - cx); vw, vh, code = ch, cw, cv2.ROTATE_90_COUNTERCLOCKWISE
    elif rot == 180:
        Rz = np.diag([-1.0, -1.0, 1.0])
        k = (fx, fy, cw - 1 - cx, ch - 1 - cy); vw, vh, code = cw, ch, cv2.ROTATE_180
    else:
        Rz = np.eye(3)
        k = (fx, fy, cx, cy); vw, vh, code = cw, ch, None
    # crop the middle part with the screen's aspect ratio
    crop_h = min(vh, vw * H // W)
    crop_w = min(vw, vh * W // H)
    x0, y0 = (vw - crop_w) // 2, (vh - crop_h) // 2
    s = W / crop_w
    Kv = np.array([[k[0] * s, 0, (k[2] - x0) * s], [0, k[1] * s, (k[3] - y0) * s], [0, 0, 1]])

    def make_view(frame):
        if code is not None:
            frame = cv2.rotate(frame, code)
        return cv2.resize(frame[y0:y0 + crop_h, x0:x0 + crop_w], (W, H), interpolation=cv2.INTER_AREA)

    return make_view, Kv, Rz


def turn_pose(Rz, rvec, tvec):
    R = cv2.Rodrigues(np.asarray(rvec, float))[0]
    return cv2.Rodrigues(Rz @ R)[0].ravel(), Rz @ np.ravel(tvec)


PALETTE = [(0.1, 0.9, 1.0), (0.3, 1.0, 0.4), (1.0, 0.4, 0.8), (1.0, 0.6, 0.1), (0.6, 0.5, 1.0)]


class Tracker(threading.Thread):
    def __init__(self, src, K, dist, size, max_markers):
        super().__init__(daemon=True)
        self.src, self.K, self.dist, self.size, self.maxm = src, K, dist, size, max_markers
        self.det = B.detector()
        self.filt = PoseFilter()
        self.lock = threading.Lock()
        self.runs, self.t_work, self.running = 0, 0.0, True

    def run(self):
        last = 0
        while self.running:
            frame, last = self.src.wait_new(last)
            if frame is None:
                continue
            t = time.perf_counter()
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            corners, ids, _ = self.det.detectMarkers(gray)
            if ids is not None:
                found = {}
                for c, i in zip(corners, ids.ravel()):
                    found.setdefault(int(i), []).append(c)
                cand = sorted(((i, cs[0]) for i, cs in found.items() if len(cs) == 1),
                              key=lambda ic: -cv2.contourArea(ic[1].reshape(4, 2)))[:self.maxm]
                with self.lock:
                    for i, c in cand:
                        r = solve_marker(c, self.K, self.dist, self.size)
                        if r is not None:
                            self.filt.update(i, *r)
            self.t_work += time.perf_counter() - t
            self.runs += 1

    def poses(self):
        with self.lock:
            return sorted(self.filt.active().items(), key=lambda kv: kv[1][1][2])[:self.maxm]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", default=os.path.join(HERE, "..", "calib", "camera.yaml"))
    ap.add_argument("--marker-mm", type=float, default=30)
    ap.add_argument("--seconds", type=float, default=30, help="0 = until Ctrl+C")
    ap.add_argument("--max-markers", type=int, default=4)
    ap.add_argument("--snapshot", default="tests/ar_tft.jpg", help="save one rendered frame here")
    ap.add_argument("--cam-rotate", type=int, choices=[0, 90, 180, 270],
                    default=int(os.environ.get("CAM_ROTATE", 90)),
                    help="extra clockwise turn of the camera picture (same as viewport.py)")
    a = ap.parse_args()

    # Threads hand the GIL over every 5 ms by default; each OpenCV call re-acquires it, so the
    # main loop waited up to 5 ms several times per frame. 0.5 ms keeps the hand-offs short.
    sys.setswitchinterval(0.0005)

    K, dist, (cw, ch) = B.load_camera(a.camera)     # calibrated at 640x480
    size = a.marker_mm / 1000.0
    W, H = 320, 240                                  # screen / render size
    make_view, K_view, Rz = view_transform(K, cw, ch, a.cam_rotate, W, H)

    tft = TFTProcess()                               # SPI output in its own process (see tft_spi.py)
    ren = ARRenderer(K_view, W, H)
    stats = SysStats()
    print(f"GPU: {ren.info['renderer']} | {ren.info['version']}", flush=True)

    cam = Picamera2()
    cam.configure(cam.create_video_configuration(main={"size": (cw, ch), "format": "RGB888"}, buffer_count=4,
                                                 transform=Transform(hflip=1, vflip=1),
                                                 controls={"FrameDurationLimits": (16666, 16666)}))
    cam.start()
    src = LatestFrame(cam)
    trk = Tracker(src, K, dist, size, a.max_markers)
    trk.start()

    st = dict(scale=0.0, render=0.0, show=0.0)
    shown, last, fps, shown_prev = 0, 0, 0.0, 0
    t0 = t_print = time.time()
    snap_done = False
    try:
        while a.seconds <= 0 or time.time() - t0 < a.seconds:
            frame, last = src.wait_new(last)
            if frame is None:
                continue
            t1 = time.perf_counter()
            small = make_view(frame)
            t2 = time.perf_counter()
            items = [(*turn_pose(Rz, rv, tv), size, PALETTE[i % len(PALETTE)]) for i, (rv, tv, _) in trk.poses()]
            stats.draw(small, fps)
            raw = ren.render(small, items, time.time() - t0, raw=True)
            t3 = time.perf_counter()
            tft.show_gl(raw)                       # waits only if the display is still sending
            t4 = time.perf_counter()
            for k, dt in zip(st, (t2 - t1, t3 - t2, t4 - t3)):
                st[k] += dt
            shown += 1
            now = time.time()
            if not snap_done and items and now - t0 > 3:
                cv2.imwrite(a.snapshot, cv2.cvtColor(raw[::-1], cv2.COLOR_RGBA2BGR))
                snap_done = True
            if now - t_print >= 1.0:
                fps = (shown - shown_prev) / (now - t_print)
                shown_prev = shown
                ms = " ".join(f"{k}={1000 * v / shown:4.1f}" for k, v in st.items())
                print(f"[{now - t0:5.1f}s] screen {fps:5.1f} fps | camera {src.n / (now - t0):5.1f} | "
                      f"tracker {trk.runs / (now - t0):5.1f} Hz ({1000 * trk.t_work / max(trk.runs, 1):4.1f} ms) | "
                      f"{ms} | markers {len(items)} | {stats.temp}C CPU {stats.cpu and round(stats.cpu)}% "
                      f"GPU {stats.gpu and round(stats.gpu)}% {stats.mhz}MHz", flush=True)
                t_print = now
    except KeyboardInterrupt:
        pass
    trk.running = False
    src.running = False
    tft.close()
    cam.stop()
    el = time.time() - t0
    ms = ", ".join(f"{k} {1000 * v / max(shown, 1):.1f}" for k, v in st.items())
    print(f"\nSUMMARY: screen {shown / el:.1f} fps, camera {src.n / el:.1f} fps, tracker {trk.runs / el:.1f} Hz "
          f"({1000 * trk.t_work / max(trk.runs, 1):.1f} ms/run) | main loop ms: {ms}")


if __name__ == "__main__":
    main()
