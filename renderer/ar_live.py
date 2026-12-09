#!/usr/bin/env python3
"""Step 3: live AR view. Camera -> ArUco pose -> OpenGL ES render on the GPU.

No screen needed: the rendered view is streamed as MJPEG, so it can be watched
in any browser on the same network at  http://pi4.local:8080/  (and saved to
tests/ar/ every few seconds). When a screen is attached later, the same
renderer output goes to the display instead.

  python3 renderer/ar_live.py --seconds 30
  python3 renderer/ar_live.py --seconds 0        # run until Ctrl+C
"""
import argparse
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np
from picamera2 import Picamera2

HERE = os.path.dirname(os.path.abspath(__file__))
for d in (HERE, os.path.join(HERE, "..", "tracker"), os.path.join(HERE, "..", "calib")):
    sys.path.insert(0, d)
import board as B  # noqa: E402
from ar_renderer import ARRenderer  # noqa: E402
from pose import PoseFilter, solve_marker  # noqa: E402

PALETTE = [(0.1, 0.9, 1.0), (0.3, 1.0, 0.4), (1.0, 0.4, 0.8), (1.0, 0.6, 0.1), (0.6, 0.5, 1.0)]


class Stream:
    """Latest JPEG frame, served to browsers as multipart MJPEG."""

    def __init__(self):
        self.jpg, self.cond = None, threading.Condition()

    def put(self, jpg):
        with self.cond:
            self.jpg = jpg
            self.cond.notify_all()

    def serve(self, port):
        stream = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == "/":
                    body = (b"<html><body style='margin:0;background:#111;display:flex;justify-content:center'>"
                            b"<img src='/stream' style='height:100vh'></body></html>")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if self.path != "/stream":
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.end_headers()
                try:
                    while True:
                        with stream.cond:
                            stream.cond.wait(timeout=2)
                            jpg = stream.jpg
                        if jpg is None:
                            continue
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                         + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
                except (BrokenPipeError, ConnectionResetError):
                    pass

        srv = ThreadingHTTPServer(("0.0.0.0", port), H)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", default=os.path.join(HERE, "..", "calib", "camera.yaml"))
    ap.add_argument("--marker-mm", type=float, default=30)
    ap.add_argument("--seconds", type=float, default=30, help="0 = run until Ctrl+C")
    ap.add_argument("--rotate", type=int, default=180, choices=[0, 180])
    ap.add_argument("--max-markers", type=int, default=4, help="draw content on the N nearest markers")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--save-every", type=float, default=5.0)
    ap.add_argument("--out", default="tests/ar")
    a = ap.parse_args()

    K, dist, (w, h) = B.load_camera(a.camera)
    size = a.marker_mm / 1000.0
    det = B.detector()
    filt = PoseFilter()
    ren = ARRenderer(K, w, h)
    print(f"GPU: {ren.info['renderer']} | {ren.info['version']} | EGL {ren.info['egl']}", flush=True)
    os.makedirs(a.out, exist_ok=True)
    stream = Stream()
    stream.serve(a.port)
    print(f"Live view: http://{os.uname().nodename}.local:{a.port}/", flush=True)

    cam = Picamera2()
    cam.configure(cam.create_video_configuration(main={"size": (w, h), "format": "RGB888"}, buffer_count=4))
    cam.start()
    time.sleep(1.0)

    st = dict(cap=0.0, det=0.0, pose=0.0, ren=0.0, enc=0.0)
    frames = 0
    t0 = last_print = last_save = time.time()
    try:
        while a.seconds <= 0 or time.time() - t0 < a.seconds:
            t = time.perf_counter()
            frame = cam.capture_array()
            if a.rotate == 180:
                frame = cv2.rotate(frame, cv2.ROTATE_180)
            t1 = time.perf_counter()
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            corners, ids, _ = det.detectMarkers(gray)
            t2 = time.perf_counter()
            if ids is not None:
                found = {}
                for c, i in zip(corners, ids.ravel()):
                    found.setdefault(int(i), []).append(c)
                # nearest = biggest in the image; only solve those (one exhibit has few markers)
                cand = sorted(((i, cs[0]) for i, cs in found.items() if len(cs) == 1),
                              key=lambda ic: -cv2.contourArea(ic[1].reshape(4, 2)))[:a.max_markers]
                for i, c in cand:
                    r = solve_marker(c, K, dist, size)
                    if r is not None:
                        filt.update(i, *r)
            act = sorted(filt.active().items(), key=lambda kv: kv[1][1][2])[:a.max_markers]
            items = [(rv, tv, size, PALETTE[i % len(PALETTE)]) for i, (rv, tv, _) in act]
            t3 = time.perf_counter()
            out = ren.render(frame, items, time.time() - t0)
            t4 = time.perf_counter()
            now = time.time()
            fps = (frames + 1) / (now - t0)
            cv2.putText(out, f"{fps:4.1f} fps  {len(items)} exhibit(s)", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                        (0, 255, 0), 2)
            ok, jpg = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 75])
            stream.put(jpg.tobytes())
            t5 = time.perf_counter()
            for k, dt in zip(st, (t1 - t, t2 - t1, t3 - t2, t4 - t3, t5 - t4)):
                st[k] += dt
            frames += 1

            if now - last_save >= a.save_every:
                cv2.imwrite(os.path.join(a.out, f"ar_{int(now - t0):03d}s.jpg"), out)
                last_save = now
            if now - last_print >= 2.0:
                ms = " ".join(f"{k}={1000 * v / frames:4.1f}" for k, v in st.items())
                print(f"[{now - t0:5.1f}s] fps={fps:5.1f}  ms/frame: {ms}  markers={len(items)}", flush=True)
                last_print = now
    except KeyboardInterrupt:
        pass
    cam.stop()
    el = time.time() - t0
    ms = ", ".join(f"{k} {1000 * v / max(frames, 1):.1f}" for k, v in st.items())
    print(f"\nSUMMARY: {frames} frames in {el:.1f}s = {frames / el:.1f} fps | ms per frame: {ms}")


if __name__ == "__main__":
    main()
