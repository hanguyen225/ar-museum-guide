#!/usr/bin/env python3
# ====================================================================================================
# FILE: renderer/ar_live.py  -  AR view in a web browser instead of on the small screen
#
# An older test program from the time before we had the screen: it sends the picture as a stream of JPG pictures.
# Open http://<address of the Pi>:8080/ to watch. The guide itself does not need this file.
# It does everything one after the other in one loop (no tracker thread), so ar_tft.py is the better example.
# ====================================================================================================
"""Step 3: live AR view. Camera -> ArUco pose -> OpenGL ES render on the GPU.

No screen needed: the rendered view is streamed as MJPEG, so it can be watched
in any browser on the same network at  http://pi4.local:8080/  (and saved to
tests/ar/ every few seconds). When a screen is attached later, the same
renderer output goes to the display instead.

  python3 renderer/ar_live.py --seconds 30
  python3 renderer/ar_live.py --seconds 0        # run until Ctrl+C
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
# A simple web server from Python itself
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2
# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np
# Camera library
from picamera2 import Picamera2

# Folder of this file
HERE = os.path.dirname(os.path.abspath(__file__))
# Our three code folders ...
for d in (HERE, os.path.join(HERE, "..", "tracker"), os.path.join(HERE, "..", "calib")):
    # ... must be known to Python
    sys.path.insert(0, d)
# Calibration and detector settings
import board as B  # noqa: E402
# The 3D renderer
from ar_renderer import ARRenderer  # noqa: E402
# Position of markers + smoothing
from pose import PoseFilter, solve_marker  # noqa: E402

# Colours of the placeholder boxes
PALETTE = [(0.1, 0.9, 1.0), (0.3, 1.0, 0.4), (1.0, 0.4, 0.8), (1.0, 0.6, 0.1), (0.6, 0.5, 1.0)]


# ----------------------------------------------------------------------------------------------------
# CLASS Stream: holds the newest JPG picture and sends it to browsers
# ----------------------------------------------------------------------------------------------------
class Stream:
    """Latest JPEG frame, served to browsers as multipart MJPEG."""

    # ------------------------------------------------------------------------------------------------
    # __init__(): prepares the place for the picture
    # ------------------------------------------------------------------------------------------------
    def __init__(self):
        # No picture yet; a lock that others can wait on
        self.jpg, self.cond = None, threading.Condition()

    # ------------------------------------------------------------------------------------------------
    # put(jpg): a new picture is ready
    # ------------------------------------------------------------------------------------------------
    def put(self, jpg):
        # Lock
        with self.cond:
            # replace the old one
            self.jpg = jpg
            # wake up all waiting browsers
            self.cond.notify_all()

    # ------------------------------------------------------------------------------------------------
    # serve(port): starts the web server
    # ------------------------------------------------------------------------------------------------
    def serve(self, port):
        # "self" has another meaning inside the class below, so give it a second name
        stream = self

        # --------------------------------------------------------------------------------------------
        # INNER CLASS H: answers the requests of a browser
        # --------------------------------------------------------------------------------------------
        class H(BaseHTTPRequestHandler):
            # ----------------------------------------------------------------------------------------
            # log_message(): would print every request
            # ----------------------------------------------------------------------------------------
            def log_message(self, *a):
                # we do not want that
                pass

            # ----------------------------------------------------------------------------------------
            # do_GET(): the browser asks for an address
            # ----------------------------------------------------------------------------------------
            def do_GET(self):
                # The start page:
                if self.path == "/":
                    # a tiny web page that only contains the picture
                    body = (b"<html><body style='margin:0;background:#111;display:flex;justify-content:center'>"
                            b"<img src='/stream' style='height:100vh'></body></html>")
                    # Answer 200 = OK
                    self.send_response(200)
                    # what kind of content follows
                    self.send_header("Content-Type", "text/html")
                    # end of the header
                    self.end_headers()
                    # send the page
                    self.wfile.write(body)
                    # done
                    return
                # Any other address than /stream:
                if self.path != "/stream":
                    # answer 404 = not found
                    self.send_error(404)
                    # done
                    return
                # /stream: answer OK
                self.send_response(200)
                # "many pictures follow, separated by the word frame"
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                # end of the header
                self.end_headers()
                # Try ...
                try:
                    # ... for ever:
                    while True:
                        # lock
                        with stream.cond:
                            # wait for a new picture (2 seconds at most)
                            stream.cond.wait(timeout=2)
                            # take it
                            jpg = stream.jpg
                        # Nothing yet:
                        if jpg is None:
                            # wait again
                            continue
                        # Send the separator, the length and the picture
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                         + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
                # The browser was closed:
                except (BrokenPipeError, ConnectionResetError):
                    # stop sending
                    pass

        # Create the server for all network addresses
        srv = ThreadingHTTPServer(("0.0.0.0", port), H)
        # Its threads end together with the program
        srv.daemon_threads = True
        # Run it in the background
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        # Return it
        return srv


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Options:
    ap = argparse.ArgumentParser()
    # camera calibration
    ap.add_argument("--camera", default=os.path.join(HERE, "..", "calib", "camera.yaml"))
    # size of the printed marker
    ap.add_argument("--marker-mm", type=float, default=float(os.environ.get("AR_MARKER_MM", 50)),
                    help="printed marker side (black square) in mm; docs/markers_A4.pdf = 50")
    # running time
    ap.add_argument("--seconds", type=float, default=30, help="0 = run until Ctrl+C")
    # the camera is mounted upside down
    ap.add_argument("--rotate", type=int, default=180, choices=[0, 180])
    # number of markers
    ap.add_argument("--max-markers", type=int, default=4, help="draw content on the N nearest markers")
    # port of the web server
    ap.add_argument("--port", type=int, default=8080)
    # seconds between two saved pictures
    ap.add_argument("--save-every", type=float, default=5.0)
    # folder for them
    ap.add_argument("--out", default="tests/ar")
    # Read the options
    a = ap.parse_args()

    # Load the calibration
    K, dist, (w, h) = B.load_camera(a.camera)
    # Millimetres -> metres
    size = a.marker_mm / 1000.0
    # Marker detector
    det = B.detector()
    # Smoothing filter
    filt = PoseFilter()
    # Start the GPU renderer
    ren = ARRenderer(K, w, h)
    # Print the name of the GPU
    print(f"GPU: {ren.info['renderer']} | {ren.info['version']} | EGL {ren.info['egl']}", flush=True)
    # Create the folder for the pictures
    os.makedirs(a.out, exist_ok=True)
    # Prepare the stream
    stream = Stream()
    # Start the web server
    stream.serve(a.port)
    # Print its address
    print(f"Live view: http://{os.uname().nodename}.local:{a.port}/", flush=True)

    # Open the camera
    cam = Picamera2()
    # Its size and colour format
    cam.configure(cam.create_video_configuration(main={"size": (w, h), "format": "RGB888"}, buffer_count=4))
    # Start it
    cam.start()
    # Give the automatic exposure one second
    time.sleep(1.0)

    # Time sums of the five steps: camera, detection, pose, rendering, JPG
    st = dict(cap=0.0, det=0.0, pose=0.0, ren=0.0, enc=0.0)
    # Picture counter
    frames = 0
    # Start time, and times of the last print and the last saved picture
    t0 = last_print = last_save = time.monotonic()
    # Until Ctrl+C:
    try:
        # for ever or for the given time
        while a.seconds <= 0 or time.monotonic() - t0 < a.seconds:
            # Stopwatch
            t = time.perf_counter()
            # Next picture
            frame = cam.capture_array()
            # Upside down?
            if a.rotate == 180:
                # turn it
                frame = cv2.rotate(frame, cv2.ROTATE_180)
            # Time 1
            t1 = time.perf_counter()
            # Grey picture
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            # Find markers
            corners, ids, _ = det.detectMarkers(gray)
            # Time 2
            t2 = time.perf_counter()
            # At least one found:
            if ids is not None:
                # table: ID -> corners
                found = {}
                # For every marker
                for c, i in zip(corners, ids.ravel()):
                    # add its corners
                    found.setdefault(int(i), []).append(c)
                # nearest = biggest in the image; only solve those (one exhibit has few markers)
                # IDs that appear once, biggest first, only the first few
                cand = sorted(((i, cs[0]) for i, cs in found.items() if len(cs) == 1),
                              key=lambda ic: -cv2.contourArea(ic[1].reshape(4, 2)))[:a.max_markers]
                # For each of them:
                for i, c in cand:
                    # compute its position
                    r = solve_marker(c, K, dist, size)
                    # if that worked
                    if r is not None:
                        # smooth it
                        filt.update(i, *r)
            # Current markers, nearest first
            act = sorted(filt.active().items(), key=lambda kv: kv[1][1][2])[:a.max_markers]
            # List for the renderer: position, size, colour
            items = [(rv, tv, size, PALETTE[i % len(PALETTE)]) for i, (rv, tv, _) in act]
            # Time 3
            t3 = time.perf_counter()
            # Draw camera picture + 3D
            out = ren.render(frame, items, time.monotonic() - t0)
            # Time 4
            t4 = time.perf_counter()
            # Current time
            now = time.monotonic()
            # Average pictures per second
            fps = (frames + 1) / (now - t0)
            # Write it into the picture
            cv2.putText(out, f"{fps:4.1f} fps  {len(items)} exhibit(s)", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                        (0, 255, 0), 2)
            # Convert to JPG with quality 75
            ok, jpg = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 75])
            # Give it to the browsers
            stream.put(jpg.tobytes())
            # Time 5
            t5 = time.perf_counter()
            # For the five steps ...
            for k, dt in zip(st, (t1 - t, t2 - t1, t3 - t2, t4 - t3, t5 - t4)):
                # ... add the times
                st[k] += dt
            # Count
            frames += 1

            # Time to save a picture?
            if now - last_save >= a.save_every:
                # Save it
                cv2.imwrite(os.path.join(a.out, f"ar_{int(now - t0):03d}s.jpg"), out)
                # Remember when
                last_save = now
            # Every 2 seconds:
            if now - last_print >= 2.0:
                # average times as text
                ms = " ".join(f"{k}={1000 * v / frames:4.1f}" for k, v in st.items())
                # print them
                print(f"[{now - t0:5.1f}s] fps={fps:5.1f}  ms/frame: {ms}  markers={len(items)}", flush=True)
                # Remember when
                last_print = now
    # Ctrl+C:
    except KeyboardInterrupt:
        # leave the loop
        pass
    # Stop the camera
    cam.stop()
    # Total time
    el = time.monotonic() - t0
    # Average times as text
    ms = ", ".join(f"{k} {1000 * v / max(frames, 1):.1f}" for k, v in st.items())
    # Print the summary
    print(f"\nSUMMARY: {frames} frames in {el:.1f}s = {frames / el:.1f} fps | ms per frame: {ms}")


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
