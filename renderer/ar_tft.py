#!/usr/bin/env python3
# ====================================================================================================
# FILE: renderer/ar_tft.py  -  THE MAIN PROGRAM of the AR museum guide (starts when the Pi boots)
#
# What it does, 30 times per second:
#   1. take the newest camera picture
#   2. ask the tracker thread which markers are visible and where they are in space ("pose")
#   3. draw the 3D exhibits on top of the camera picture with the graphics chip (GPU)
#   4. let the narration start / pause / resume, and draw the caption
#   5. send the finished picture to the small screen
#
# Parts in this file:
#   view_transform, turn_pose          turn and crop the camera picture so it fits the screen
#   draw_label, draw_banner, ...       2D drawing: name tags, caption bar, short messages
#   Tracker                            the thread that looks for markers
#   load_settings                      reads settings.conf and prints it to the log
#   main                               sets everything up, then runs the loop described above
#
# Uses: calib/board.py, tracker/pose.py, ar_renderer.py, content.py, narration.py, buttons.py, settings.py,
#       osd.py, tft_spi.py, viewport.py
# Lines starting with "# noqa" are notes for a style checker and do nothing.
# ====================================================================================================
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
# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np
# Transform: tells the camera chip to mirror / turn the picture by itself
from libcamera import Transform
# Picamera2: the official Raspberry Pi camera library
from picamera2 import Picamera2

# HERE = the folder of this file (renderer/), whatever folder the program was started from
HERE = os.path.dirname(os.path.abspath(__file__))
# For our three code folders (renderer, tracker, calib) ...
for d in (HERE, os.path.join(HERE, "..", "tracker"), os.path.join(HERE, "..", "calib")):
    # ... put the folder at the front of Python's search list, so that the imports below find our own files
    sys.path.insert(0, d)
# board.py: camera calibration file and marker detector settings (short name B)
import board as B  # noqa: E402
# ARRenderer: draws camera picture + 3D models with the GPU
from ar_renderer import ARRenderer  # noqa: E402
# ContentLibrary: all exhibits; screen_up_in_marker: which way is "up" on the marker
from content import ContentLibrary, screen_up_in_marker  # noqa: E402
# Guide: decides when to play; NarrationPlayer: plays the sound; load_narrations: reads all audio files
from narration import Guide, NarrationPlayer, load_narrations  # noqa: E402
# Buttons: the four push buttons on the GPIO pins
from buttons import Buttons  # noqa: E402
# settings: reads settings.conf (volume, rotation, model speed)
import settings  # noqa: E402
# PoseFilter: smooths the marker position; solve_marker: computes it from the four corners
from pose import PoseFilter, solve_marker  # noqa: E402
# SysStats: temperature, processor load ... for the green status bar
from osd import SysStats  # noqa: E402
# TFTProcess: the screen driver in its own process
from tft_spi import TFTProcess  # noqa: E402
# LatestFrame: the camera thread that always keeps only the newest picture
from viewport import LatestFrame  # noqa: E402

# ----------------------------------------------------------------------------------------------------
# FUNCTION view_transform(K, cw, ch, rot, W, H)
# Purpose: the camera is mounted sideways and gives 640x480, the screen wants 320x240. This prepares "turn, cut, shrink".
# In:  K = camera matrix (focal lengths and picture centre, in pixels), cw/ch = camera width/height,
#      rot = 0/90/180/270 degrees clockwise, W/H = screen size
# Out: make_view = a function that converts one picture, Kv = the camera matrix that belongs to the converted
#      picture, Rz = a rotation that turns marker positions the same way
# ----------------------------------------------------------------------------------------------------
def view_transform(K, cw, ch, rot, W=320, H=240):
    """How the screen view is made from the camera image: turn `rot` degrees clockwise,
    crop the middle 4:3 part (for 90/270), scale to W x H.

    Returns (make_view(frame) -> W x H image, K_view for rendering, Rz to turn the
    marker poses the same way). The tracker keeps working on the original image with
    the original K (and its distortion), so tracking accuracy does not change.
    """
    # Take four numbers out of the matrix K: focal length in x and y, and the picture centre (cx, cy)
    fx, fy, cx, cy = K[0, 0], K[1, 1], K[0, 2], K[1, 2]
    # Case 90 degrees clockwise (our camera). In the turned picture: new x = height-1-old y, new y = old x
    if rot == 90:      # u' = ch-1-v, v' = u
        # Rotation matrix for the same quarter turn in space: new x = -old y, new y = old x, depth z stays
        Rz = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]], float)
        # k = focal lengths and centre after the turn (x and y swap); vw/vh = picture size after the turn; code = OpenCV turn command
        k = (fy, fx, ch - 1 - cy, cx); vw, vh, code = ch, cw, cv2.ROTATE_90_CLOCKWISE
    # Case 270 degrees (= 90 degrees to the left): the same idea in the other direction
    elif rot == 270:   # u' = v, v' = cw-1-u
        # Rotation matrix for the turn to the left
        Rz = np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1]], float)
        # Swapped focal lengths, new centre, new size and the OpenCV command for this turn
        k = (fy, fx, cy, cw - 1 - cx); vw, vh, code = ch, cw, cv2.ROTATE_90_COUNTERCLOCKWISE
    # Case 180 degrees (upside down)
    elif rot == 180:
        # Half turn: x and y change their sign, depth stays
        Rz = np.diag([-1.0, -1.0, 1.0])
        # The centre is mirrored in both directions, the size stays the same
        k = (fx, fy, cw - 1 - cx, ch - 1 - cy); vw, vh, code = cw, ch, cv2.ROTATE_180
    # Case 0 degrees: nothing to turn
    else:
        # np.eye(3) = the "do nothing" rotation matrix
        Rz = np.eye(3)
        # All values stay as they are; code = None means "no turn needed"
        k = (fx, fy, cx, cy); vw, vh, code = cw, ch, None
    # crop the middle part with the screen's aspect ratio
    # Height of the part we keep: the biggest 4:3 cut that fits (for 480x640 this is 360)
    crop_h = min(vh, vw * H // W)
    # Width of the part we keep, worked out the same way (480)
    crop_w = min(vw, vh * W // H)
    # Left / top corner of the cut, so that it is exactly in the middle
    x0, y0 = (vw - crop_w) // 2, (vh - crop_h) // 2
    # How much the cut is shrunk to fit the screen (320 / 480 = 0.67)
    s = W / crop_w
    # Camera matrix for the finished screen picture: centre moved by the cut, then everything multiplied by the scale.
    # The 3D models are drawn with this matrix, so they land exactly on the marker in the picture.
    Kv = np.array([[k[0] * s, 0, (k[2] - x0) * s], [0, k[1] * s, (k[3] - y0) * s], [0, 0, 1]])

    # ------------------------------------------------------------------------------------------------
    # INNER FUNCTION make_view(frame): converts one camera picture to the 320x240 screen picture
    # ------------------------------------------------------------------------------------------------
    def make_view(frame):
        # Only if a turn is needed ...
        if code is not None:
            # ... turn the whole picture
            frame = cv2.rotate(frame, code)
        # Cut out the middle part [rows, columns] and shrink it; INTER_AREA averages pixels, which looks clean when shrinking
        return cv2.resize(frame[y0:y0 + crop_h, x0:x0 + crop_w], (W, H), interpolation=cv2.INTER_AREA)

    # Give back the function itself (not a picture), the new matrix and the rotation
    return make_view, Kv, Rz


# ----------------------------------------------------------------------------------------------------
# FUNCTION turn_pose(Rz, rvec, tvec)
# Purpose: turn a marker position (pose) the same way as the picture was turned.
# rvec = rotation of the marker as 3 numbers, tvec = its position (x, y, z) in metres, seen from the camera
# ----------------------------------------------------------------------------------------------------
def turn_pose(Rz, rvec, tvec):
    # Rodrigues changes the 3-number rotation into a 3x3 matrix, which can be multiplied
    R = cv2.Rodrigues(np.asarray(rvec, float))[0]
    # Turn the rotation (back to 3 numbers) and turn the position; "@" is matrix multiplication
    return cv2.Rodrigues(Rz @ R)[0].ravel(), Rz @ np.ravel(tvec)


# ----------------------------------------------------------------------------------------------------
# FUNCTION draw_label(img, x, y, title, info, taken)
# Purpose: draw the name tag of an exhibit above its model.
# taken = rectangles of the tags already drawn, so that two tags never cover each other
# ----------------------------------------------------------------------------------------------------
def draw_label(img, x, y, title, info="", taken=None):
    """Name tag centred above (x, y): dark box, white title, grey second line.
    taken: list of (x0, y0, x1, y1) tags already drawn; an overlapping tag moves up above them."""
    # The font of all texts
    f = cv2.FONT_HERSHEY_SIMPLEX
    # Measure how wide and high the title will be (font size 0.45)
    (tw, th), _ = cv2.getTextSize(title, f, 0.45, 1)
    # Measure the second line too, or use 0 if there is none
    (iw, ih), _ = cv2.getTextSize(info, f, 0.35, 1) if info else ((0, 0), 0)
    # Size of the dark box: the wider of both lines, plus a margin of 10 pixels
    w, h = max(tw, iw) + 10, th + (ih + 6 if info else 0) + 10
    # Left / top corner: the box is centred on x and stands above y
    x0, y0 = int(x - w / 2), int(y - h)
    # Push the box back into the picture if it sticks out at the left or right
    x0 = min(max(x0, 0), img.shape[1] - w)
    # If there is a list of other tags:
    if taken is not None:
        # Remember if the box was moved in this round (start with "yes" so the loop runs once)
        moved = True
        # Repeat until one complete round needs no move
        while moved:
            # Assume that nothing overlaps
            moved = False
            # Look at every tag that is already there
            for (a0, b0, a1, b1) in taken:
                # Do the two rectangles overlap? (true only if they overlap in x AND in y)
                if x0 < a1 and x0 + w > a0 and y0 < b1 and y0 + h > b0:
                    # Then put our box 2 pixels above the other one, and check everything again
                    y0, moved = b0 - h - 2, True
        # Write our own rectangle into the list for the next tag
        taken.append((x0, y0, x0 + w, y0 + h))
    # Not higher than the status bar (32 pixels) and not below the picture
    y0 = min(max(y0, 32), img.shape[0] - h)          # stay below the status bar
    # roi ("region of interest") = the piece of the picture under the box; it is the same memory, not a copy
    roi = img[y0:y0 + h, x0:x0 + w]
    # Make this piece dark (30 % brightness): a see-through box
    roi[:] = (roi * 0.3).astype(roi.dtype)
    # Write the title in white; LINE_AA = smooth edges
    cv2.putText(img, title, (x0 + 5, y0 + th + 4), f, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
    # If there is a second line:
    if info:
        # Write it smaller and in grey below the title
        cv2.putText(img, info, (x0 + 5, y0 + th + ih + 10), f, 0.35, (190, 190, 190), 1, cv2.LINE_AA)


# ----------------------------------------------------------------------------------------------------
# FUNCTION _wrap(text, f, scale, width): splits a long text into lines that fit into `width` pixels
# (a name starting with "_" means: only used inside this file)
# ----------------------------------------------------------------------------------------------------
def _wrap(text, f, scale, width):
    # lines = finished lines, cur = the line we are filling now
    lines, cur = [], ""
    # Take the text word by word
    for w in text.split():
        # Try the current line plus this word
        t = (cur + " " + w).strip()
        # Does it still fit? (a single word that is too long is accepted, otherwise the loop would never use it)
        if cv2.getTextSize(t, f, scale, 1)[0][0] <= width or not cur:
            # Yes: keep the longer line
            cur = t
        # No:
        else:
            # The current line is finished
            lines.append(cur)
            # Start a new line with this word
            cur = w
    # Add the last line if it is not empty, and return all lines
    return lines + ([cur] if cur else [])


# ----------------------------------------------------------------------------------------------------
# FUNCTION draw_banner(img, ex, dist_m, cap): the bar at the bottom with exhibit name, caption and progress
# In:  ex = the exhibit, dist_m = distance in metres, cap = (state, caption text, progress 0..1) or None
# Out: the height of the bar in pixels (needed later by hud_on_top)
# ----------------------------------------------------------------------------------------------------
def draw_banner(img, ex, dist_m, cap=None):
    """Bottom info bar for the nearest exhibit. cap = Guide.caption(): (state, caption text, progress)
    -> narration state icon, progress bar and the current caption (up to 2 lines)."""
    # The font
    f = cv2.FONT_HERSHEY_SIMPLEX
    # Picture width and height
    W, Hh = img.shape[1], img.shape[0]
    # Split the caption into lines, at most 2; no caption = empty list
    lines = _wrap(cap[1], f, 0.38, W - 16)[:2] if cap and cap[1] else []
    # Bar height: 34 pixels, plus 13 if there is a second caption line
    h = 34 + 13 * max(0, len(lines) - 1)
    # First pixel row of the bar
    y0 = Hh - h
    # bar = the rows at the bottom of the picture
    bar = img[y0:]
    # Darken them to 25 % so that white text is easy to read
    bar[:] = (bar * 0.25).astype(bar.dtype)
    # Colour of the exhibit: 0..1 becomes 0..255, and [::-1] turns red-green-blue into OpenCV's blue-green-red
    col = tuple(int(255 * c) for c in ex.color[::-1])
    # A thin coloured strip at the left edge of the bar (-1 = filled)
    cv2.rectangle(img, (0, y0), (4, Hh - 1), col, -1)
    # First line of text, for example "#15  Napoleon"
    head = f"#{ex.marker_id}  {ex.title}"
    # Write it in white
    cv2.putText(img, head, (10, y0 + 15), f, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    # If this exhibit has a narration:
    if cap:
        # Take the three values apart (the text was used above, so "_" ignores it)
        state, _, prog = cap
        # A small sign for the state: > playing, || paused, ... waiting, ok finished
        icon = {"PLAYING": ">", "LOST": "||", "HELD": "||", "TRACKING": "...", "DONE": "ok"}.get(state, "")
        # Write the sign at the right: green while playing, orange-yellow otherwise
        cv2.putText(img, icon, (W - 26, y0 + 15), f, 0.45, (120, 255, 120) if state == "PLAYING" else (0, 200, 255),
                    1, cv2.LINE_AA)
        # Progress bar: a 2 pixel high line that grows from left to right
        cv2.rectangle(img, (5, y0), (5 + int((W - 5) * prog), y0 + 2), col, -1)
    # If there is a caption:
    if lines:
        # for every line of it (k = 0, 1) ...
        for k, ln in enumerate(lines):
            # ... write it, each line 13 pixels lower
            cv2.putText(img, ln, (10, y0 + 29 + 13 * k), f, 0.38, (230, 230, 230), 1, cv2.LINE_AA)
    # No caption:
    else:
        # show the info line of the exhibit and its distance in centimetres instead
        cv2.putText(img, f"{ex.info}   {100 * dist_m:.0f} cm away", (10, y0 + 29), f, 0.38, (200, 200, 200), 1,
                    cv2.LINE_AA)
    # Tell the caller how high the bar is
    return h


# The green status bar at the top is 30 pixels high
HUD_TOP = 30                                    # status bar height (osd.py)


# ----------------------------------------------------------------------------------------------------
# FUNCTION draw_toast(img, text): a short message such as "Volume 60 %" below the status bar
# Out: the row where the message ends (needed by hud_on_top)
# ----------------------------------------------------------------------------------------------------
def draw_toast(img, text):
    """Short message under the status bar after a button press (volume, paused, replay)."""
    # The font
    f = cv2.FONT_HERSHEY_SIMPLEX
    # Measure the text
    (tw, th), _ = cv2.getTextSize(text, f, 0.5, 1)
    # Centre it horizontally, 6 pixels below the status bar
    x0, y0 = (img.shape[1] - tw) // 2 - 8, HUD_TOP + 6
    # Darken the box behind it to 25 %
    img[y0:y0 + th + 12, x0:x0 + tw + 16] = (img[y0:y0 + th + 12, x0:x0 + tw + 16] * 0.25).astype(img.dtype)
    # Write the text in white
    cv2.putText(img, text, (x0 + 8, y0 + th + 5), f, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    # Return the lower edge of the box
    return y0 + th + 12


# ----------------------------------------------------------------------------------------------------
# FUNCTION hud_on_top(raw, small, bottom_h, top_h): makes sure texts are never covered by a 3D model
# raw = the finished picture from the GPU (its rows go from bottom to top), small = the 2D picture with the texts
# ----------------------------------------------------------------------------------------------------
def hud_on_top(raw, small, bottom_h, top_h=0):
    """The 3D models are drawn over the camera image, so they would cover the status bar, the button
    toast and the caption bar. Copy those rows back from `small` into the rendered RGBA frame
    (bottom-up rows)."""
    # How many rows at the top must stay visible: status bar, or more if there is a message
    top = max(HUD_TOP, top_h)
    # Copy these rows from `small` into `raw`; [::-1] reverses the row order, cvtColor changes the colour order
    raw[-top:] = cv2.cvtColor(small[:top][::-1], cv2.COLOR_BGR2RGBA)
    # If there is a bar at the bottom:
    if bottom_h:
        # copy those rows as well (the bottom of the picture is the start of `raw`)
        raw[:bottom_h] = cv2.cvtColor(small[-bottom_h:][::-1], cv2.COLOR_BGR2RGBA)


# Extra debug output, only if the program was started with AR_DEBUG=1
DEBUG = os.environ.get("AR_DEBUG") == "1"
# If this file appears, the program saves a picture of the screen (see the end of the loop)
SNAP_REQ = "/tmp/ar_snap"
# When the last debug line of each exhibit was printed
dbg_last = {}

# Colours of the placeholder boxes for markers without an exhibit
PALETTE = [(0.1, 0.9, 1.0), (0.3, 1.0, 0.4), (1.0, 0.4, 0.8), (1.0, 0.6, 0.1), (0.6, 0.5, 1.0)]


# ----------------------------------------------------------------------------------------------------
# CLASS Tracker: a thread that searches the newest camera picture for markers and keeps their positions
# It runs beside the main loop, so a slow search never slows down the screen.
# ----------------------------------------------------------------------------------------------------
class Tracker(threading.Thread):
    # ------------------------------------------------------------------------------------------------
    # __init__: called once when the tracker is created
    # src = camera thread, K/dist = camera calibration, size = marker side in metres, only_ids = IDs we care about
    # ------------------------------------------------------------------------------------------------
    def __init__(self, src, K, dist, size, max_markers, only_ids=None):
        # Prepare the thread; daemon = it ends together with the program
        super().__init__(daemon=True)
        # The set of allowed marker IDs
        self.only = only_ids                     # None = every marker, else only these IDs get a pose
        # Remember all other parameters in the object
        self.src, self.K, self.dist, self.size, self.maxm = src, K, dist, size, max_markers
        # Create the ArUco detector (settings in calib/board.py)
        self.det = B.detector()
        # Create the smoothing filter for the positions
        self.filt = PoseFilter()
        # A lock: only one thread at a time may touch the positions
        self.lock = threading.Lock()
        # Counters for the log: number of runs, time used; and the switch that keeps the thread running
        self.runs, self.t_work, self.running = 0, 0.0, True

    # ------------------------------------------------------------------------------------------------
    # run: the work of the thread (started by trk.start() in main)
    # ------------------------------------------------------------------------------------------------
    def run(self):
        # Number of the last picture we have seen
        last = 0
        # Until somebody sets running to False:
        while self.running:
            # Wait for a picture that is newer than the last one
            frame, last = self.src.wait_new(last)
            # No picture yet (only right after the start):
            if frame is None:
                # try again
                continue
            # Start the stopwatch
            t = time.perf_counter()
            # Markers are black and white, so a grey picture is enough and faster
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            # Find the markers: corners = 4 corner points each, ids = their numbers; the third result (rejected shapes) is ignored
            corners, ids, _ = self.det.detectMarkers(gray)
            # If at least one marker was found:
            if ids is not None:
                # found = marker ID -> list of corners
                found = {}
                # Go through all markers of this picture
                for c, i in zip(corners, ids.ravel()):
                    # Do we care about this ID?
                    if self.only is None or int(i) in self.only:
                        # Then add its corners to the list of this ID
                        found.setdefault(int(i), []).append(c)
                # Keep only IDs that appear exactly once (the same ID twice would make the position jump) ...
                cand = sorted(((i, cs[0]) for i, cs in found.items() if len(cs) == 1),
                              # ... sort them by area, biggest first, and take at most `maxm` of them
                              key=lambda ic: -cv2.contourArea(ic[1].reshape(4, 2)))[:self.maxm]
                # Lock the positions while we change them
                with self.lock:
                    # For each marker that is left:
                    for i, c in cand:
                        # compute its position in space from the 4 corners (tracker/pose.py)
                        r = solve_marker(c, self.K, self.dist, self.size)
                        # if that worked:
                        if r is not None:
                            # give it to the smoothing filter ("*r" passes rotation and position as two values)
                            self.filt.update(i, *r)
            # Stop the stopwatch and add the time
            self.t_work += time.perf_counter() - t
            # Count this run
            self.runs += 1

    # ------------------------------------------------------------------------------------------------
    # poses: called by the main loop; returns the current markers, nearest first
    # ------------------------------------------------------------------------------------------------
    def poses(self):
        # Lock, because the tracker thread may be writing right now
        with self.lock:
            # Active markers sorted by their distance (z of the position), at most `maxm`
            return sorted(self.filt.active().items(), key=lambda kv: kv[1][1][2])[:self.maxm]


# ----------------------------------------------------------------------------------------------------
# FUNCTION load_settings: reads settings.conf and writes values and mistakes into the log
# ----------------------------------------------------------------------------------------------------
def load_settings():
    # conf = name -> value, problems = list of messages about wrong lines
    conf, problems = settings.load()
    # For each problem:
    for p in problems:
        # print it (flush = write it at once, not later)
        print("settings problem:", p, flush=True)
    # Print all values in one line, for example "settings: SCREEN_ROTATE=0, ..."
    print("settings: " + ", ".join(f"{k}={v:g}" for k, v in conf.items()), flush=True)
    # Return the values
    return conf


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: sets everything up, then runs the picture loop until the program is stopped
# ----------------------------------------------------------------------------------------------------
def main():
    # PART 1: OPTIONS. The parser knows all options and also creates the --help text
    ap = argparse.ArgumentParser()
    # --camera: file with the camera calibration
    ap.add_argument("--camera", default=os.path.join(HERE, "..", "calib", "camera.yaml"))
    # --marker-mm: size of the printed black square; 50 mm, or the environment variable AR_MARKER_MM
    ap.add_argument("--marker-mm", type=float, default=float(os.environ.get("AR_MARKER_MM", 50)),
                    help="printed marker side (black square) in mm; docs/markers_A4.pdf = 50")
    # --seconds: how long to run; the start script uses 0 = forever
    ap.add_argument("--seconds", type=float, default=30, help="0 = until Ctrl+C")
    # --max-markers: how many markers are handled at the same time
    ap.add_argument("--max-markers", type=int, default=4)
    # --content: folder with the exhibits
    ap.add_argument("--content", default=os.path.join(HERE, "..", "content"), help="exhibit packages folder")
    # --show-unknown: also draw a box on markers without an exhibit (for tests)
    ap.add_argument("--show-unknown", action="store_true",
                    help="also draw the placeholder box on markers that belong to no exhibit")
    # --snapshot: file name for a test picture
    ap.add_argument("--snapshot", default="tests/ar_tft.jpg", help="save one rendered frame here")
    # --cam-rotate: turn of the camera picture; the normal value comes from settings.conf
    ap.add_argument("--cam-rotate", type=int, choices=[0, 90, 180, 270],
                    default=settings.get("CAM_ROTATE"),
                    help="extra clockwise turn of the camera picture (default: CAM_ROTATE in settings.conf)")
    # --audio-device: force another sound output
    ap.add_argument("--audio-device", default=os.environ.get("AR_AUDIO"),
                    help="ALSA device for aplay -D; default: the 3.5 mm jack (audio_out.py)")
    # --volume: start volume for this run only; without it VOLUME_PERCENT from settings.conf is used
    ap.add_argument("--volume", type=float, default=os.environ.get("AR_VOLUME"),
                    help="start volume 0..1 (default: VOLUME_PERCENT in settings.conf). Software gain on top of the "
                         "jack's 85 %% level; the VOL buttons change it in 10 %% steps until the next restart")
    # --fps: pictures per second; 30 is our normal value
    ap.add_argument("--fps", type=float, default=float(os.environ.get("AR_FPS", 30)),
                    help="camera (and so screen) frame rate cap; 30 leaves CPU for tracking/audio, 60 = max")
    # Camera picture tone (camera ISP only, not the screen backlight). Measured in a dim room (exposure already at
    # its 33 ms / gain 8 limit): brightness -0.1 -> picture ~25 % darker with real blacks; EV -1 -> only ~17 %.
    # --brightness: makes the camera picture a little darker (-0.1)
    ap.add_argument("--brightness", type=float, default=float(os.environ.get("AR_BRIGHTNESS", -0.1)),
                    help="camera brightness offset (-1..1), negative = darker; default -0.1")
    # --ev: exposure correction of the camera
    ap.add_argument("--ev", type=float, default=float(os.environ.get("AR_EV", 0.0)),
                    help="camera exposure compensation in stops (-8..8); works when the room is bright enough")
    # Read what was typed; from here on a.seconds, a.fps, ... hold the values
    a = ap.parse_args()

    # Threads hand the GIL over every 5 ms by default; each OpenCV call re-acquires it, so the
    # main loop waited up to 5 ms several times per frame. 0.5 ms keeps the hand-offs short.
    # Let Python switch between threads every 0.5 ms instead of every 5 ms (reason: see the comment above)
    sys.setswitchinterval(0.0005)

    # PART 2: SET UP. Load the calibration: camera matrix, lens distortion, picture size
    K, dist, (cw, ch) = B.load_camera(a.camera)     # calibrated at 640x480
    # Millimetres to metres (50 -> 0.05)
    size = a.marker_mm / 1000.0
    # Size of the screen in pixels
    W, H = 320, 240                                  # screen / render size
    # Prepare the turn / cut / shrink step for our camera
    make_view, K_view, Rz = view_transform(K, cw, ch, a.cam_rotate, W, H)

    # Start the thread that watches the push buttons
    buttons = Buttons()                              # before the TFT process: see buttons.py
    # Start the screen process
    tft = TFTProcess()                               # SPI output in its own process (see tft_spi.py)
    # Start the GPU renderer
    ren = ARRenderer(K_view, W, H)
    # Start collecting temperature, load, ...
    stats = SysStats()
    # Read settings.conf; conf_start keeps the start values to notice changes that need a restart
    conf = conf_start = load_settings()
    # Read all exhibits from content/
    lib = ContentLibrary(a.content, conf["SPIN_DPS"])
    # Show the problems found there (for example a missing model) ...
    for e in lib.errors:
        # ... in the log; the other exhibits still work
        print("content problem:", e, flush=True)
    # For every exhibit, in the order of the marker IDs:
    for i in sorted(lib.ids()):
        # send its 3D model to the GPU once
        ren.add_exhibit(lib.get(i))
    # List all exhibits in the log
    print(f"exhibits: " + ", ".join(f"{i}={lib.get(i).title}" for i in sorted(lib.ids())), flush=True)
    # A mini function that prints immediately; the narration uses it for its messages
    log = lambda m: print(m, flush=True)  # noqa: E731
    # Create the sound player. Volume: from --volume if given, otherwise from settings.conf (percent / 100)
    player = NarrationPlayer(a.audio_device, conf["VOLUME_PERCENT"] / 100 if a.volume is None else a.volume)
    # Decode all narration files into memory
    load_narrations(lib, player, log)
    # Create the state machine that decides when to play
    guide = Guide(lib, player, log)
    # Write the name of the graphics chip and its driver version into the log
    print(f"GPU: {ren.info['renderer']} | {ren.info['version']}", flush=True)

    # Open the camera
    cam = Picamera2()
    # Configure it: 640x480 colour pictures, 4 buffers, ...
    cam.configure(cam.create_video_configuration(main={"size": (cw, ch), "format": "RGB888"}, buffer_count=4,
                                                 # ... turned by 180 degrees in the camera chip (mirrored horizontally and vertically), ...
                                                 transform=Transform(hflip=1, vflip=1),
                                                 # ... time per picture in microseconds (1,000,000 / 30), shortest = longest = fixed frame rate, ...
                                                 controls={"FrameDurationLimits": (int(1e6 / a.fps),) * 2,
                                                           # ... exposure and brightness
                                                           "ExposureValue": a.ev, "Brightness": a.brightness}))
    # Start the camera
    cam.start()
    # Start the thread that keeps the newest picture
    src = LatestFrame(cam)
    # Create the tracker; normally it only looks for IDs that belong to an exhibit
    trk = Tracker(src, K, dist, size, a.max_markers, None if a.show_unknown else lib.ids())
    # Start the tracker thread
    trk.start()

    # The web tool and tag.py write this small file whenever an exhibit was changed
    changed = os.path.join(a.content, ".changed")              # touched by the authoring tool on every save
    # stamp() = when that file was written last (0 if it does not exist)
    stamp = lambda: os.path.getmtime(changed) if os.path.exists(changed) else 0.0  # noqa: E731
    # Remember the current state of both files and when we looked
    seen_stamp, seen_conf, t_check = stamp(), settings.mtime(), time.monotonic()
    # Marker IDs that were visible in the previous picture
    prev_ids = set()

    # Time sums for the log: preparing the picture, drawing, handing over to the screen
    st = dict(scale=0.0, render=0.0, show=0.0)
    # Counters: pictures shown, number of the last picture, current fps, pictures at the last log line
    shown, last, fps, shown_prev = 0, 0, 0.0, 0
    # Start time, and time of the last log line
    t0 = t_print = time.monotonic()
    # The test picture has not been saved yet
    snap_done = False
    # Text of the short message on the screen, and until when it is shown
    toast, toast_until = "", 0.0
    # PART 3: THE LOOP. "try" makes sure that Ctrl+C leads to a clean end
    try:
        # Run forever (seconds = 0) or until the time is over
        while a.seconds <= 0 or time.monotonic() - t0 < a.seconds:
            # Wait for the next camera picture; `last` is its number
            frame, last = src.wait_new(last)
            # Nothing there yet:
            if frame is None:
                # go back to the start of the loop
                continue
            # STEP A, once per second: did somebody change a setting or an exhibit?
            if time.monotonic() - t_check > 1.0:                        # hot reload of the exhibit packages
                # Remember when we looked
                t_check = time.monotonic()
                # Has settings.conf been saved since last time?
                if settings.mtime() != seen_conf:                       # settings.conf saved: speed + volume at once
                    # Remember the new time stamp
                    seen_conf = settings.mtime()
                    # Read all values again
                    conf = load_settings()
                    # For all exhibits:
                    for i in lib.ids():
                        # use the new turning speed
                        lib.get(i).set_default_spin(conf["SPIN_DPS"])
                    # Volume before the change
                    v = player.volume                                   # by hand or with the slider on the web page
                    # Set the new volume; if it is different from before ...
                    if player.set_volume(conf["VOLUME_PERCENT"] / 100) != v:
                        # ... show it on the screen for 1.5 seconds
                        toast, toast_until = f"Volume {round(100 * player.volume)} %", time.monotonic() + 1.5
                    # Did one of the two rotation settings change?
                    if any(conf[k] != conf_start[k] for k in ("SCREEN_ROTATE", "CAM_ROTATE")):
                        # They only work after a restart, so say it in the log
                        print("settings: SCREEN_ROTATE / CAM_ROTATE changed, restart the guide to use them", flush=True)
                # When was an exhibit saved last?
                s_now = stamp()
                # If that is new:
                if s_now != seen_stamp:
                    # remember it
                    seen_stamp = s_now
                    # Stop the sound
                    player.stop()
                    # Read all exhibits again
                    lib = ContentLibrary(a.content, conf["SPIN_DPS"])
                    # Show problems ...
                    for e in lib.errors:
                        # ... in the log
                        print("content problem:", e, flush=True)
                    # For all exhibits:
                    for i in sorted(lib.ids()):
                        # send the 3D model to the GPU again
                        ren.add_exhibit(lib.get(i))
                    # Forget the old sound files ...
                    player.tracks.clear()
                    # ... and decode them again
                    load_narrations(lib, player, log)
                    # Start with a fresh state machine
                    guide = Guide(lib, player, log)
                    # In normal operation:
                    if not a.show_unknown:
                        # tell the tracker the new list of marker IDs
                        trk.only = lib.ids()
                    # Write the new list into the log
                    print("content reloaded: " + ", ".join(f"{i}={lib.get(i).title}" for i in sorted(lib.ids())),
                          flush=True)
            # STEP B: prepare the picture. t1, t2, ... are stopwatch times
            t1 = time.perf_counter()
            # A second clock value, for the debug output
            now_dbg = time.monotonic()
            # Turn, cut and shrink the camera picture to 320x240
            small = make_view(frame)
            # Stop time of this step
            t2 = time.perf_counter()
            # STEP C: one entry per visible marker: turned pose, marker size, colour, exhibit (or None) ...
            items = [(*turn_pose(Rz, rv, tv), size, PALETTE[i % len(PALETTE)], lib.get(i))
                     # ... taken from the newest result of the tracker thread
                     for i, (rv, tv, _) in trk.poses()]
            # For each of them:
            for rv, tv, _, _, ex in items:
                # if the marker belongs to an exhibit:
                if ex is not None:
                    # find out which direction on the marker points up on the screen ...
                    up = screen_up_in_marker(rv)
                    # ... so that the model stands upright
                    ex.update_up(up)                         # stand upright whichever way the marker faces
                    # Debug mode only, at most once per second and exhibit:
                    if DEBUG and now_dbg - dbg_last.get(ex.marker_id, 0) > 1.0:
                        # remember the time
                        dbg_last[ex.marker_id] = now_dbg
                        # rotation as a matrix
                        Rm = cv2.Rodrigues(rv)[0]
                        # print the directions of the marker axes and its position
                        print(f"[debug] id {ex.marker_id}: up_in_marker {np.round(up, 2)} flat={ex._flat} "
                              f"dir={ex._dir} | marker x {np.round(Rm[:, 0], 2)} y {np.round(Rm[:, 1], 2)} "
                              f"z {np.round(Rm[:, 2], 2)} (screen: x right, y down, z forward) | "
                              f"t {np.round(np.ravel(tv) * 100, 1)} cm", flush=True)
            # Rectangles of the name tags in this picture
            taken = []                           # nearest exhibit's tag first, others stack above it
            # STEP D: name tags, nearest exhibit first (it[1][2] = distance)
            for rv, tv, _, _, ex in sorted(items, key=lambda it: it[1][2]):
                # Only for real exhibits:
                if ex is not None:               # name tag above the model (drawn under the 3D, it sits above it)
                    # marker rotation as a matrix
                    R = cv2.Rodrigues(rv)[0]
                    # Where is the top of the model? Marker point -> camera position -> pixel (still to be divided by the depth)
                    p = K_view @ (R @ ex.label_anchor(size) + tv)
                    # Only if the point is in front of the camera:
                    if p[2] > 0:
                        # draw the tag there; dividing by p[2] (depth) gives the pixel position
                        draw_label(small, p[0] / p[2], p[1] / p[2], ex.title, ex.info, taken)
            # STEP E: list of (distance, exhibit) of everything visible
            near = [(tv[2], ex) for _, tv, _, _, ex in items if ex is not None]
            # Only the IDs, as a set
            vis_ids = {ex.marker_id for _, ex in near}
            # IDs that are new in this picture:
            for i in vis_ids - prev_ids:                           # for latency tests (tests/latency_test.py)
                # write the exact time into the log; tests/latency_test.py reads this line
                print(f"[marker] #{i} appeared epoch {time.time():.3f}", flush=True)
            # Remember the IDs for the next picture
            prev_ids = vis_ids
            # marker ID -> distance, for the state machine
            visible = {ex.marker_id: d for d, ex in near}
            # The state machine decides: start, pause, resume or stop the narration
            guide.update(visible)
            # STEP F: all buttons pressed since the last picture
            for b in buttons.events():                             # GPIO push buttons (buttons.py)
                # PAUSE button:
                if b == "PAUSE":
                    # hold or continue the narration
                    guide.toggle_pause()
                    # message for the screen, depending on the new state
                    toast = {"HELD": "Paused", "PLAYING": "Playing"}.get(guide.state, "")
                # REPLAY button:
                elif b == "REPLAY":
                    # start again from 0 seconds
                    guide.replay(visible=visible)
                    # message, if something is playing now
                    toast = "Replay" if guide.state == "PLAYING" else ""
                # One of the volume buttons:
                elif b in ("VOL_UP", "VOL_DOWN"):
                    # 10 % louder or quieter
                    v = player.set_volume(player.volume + (0.1 if b == "VOL_UP" else -0.1))
                    # message for the screen
                    toast = f"Volume {round(100 * v)} %"
                    # and for the log
                    log(f"[button] volume {round(100 * v)} %")
                # Show the message for 1.5 seconds
                toast_until = time.monotonic() + 1.5
            # For all exhibits:
            for ex in (lib.get(i) for i in lib.ids()):
                # set the animation clock to the position of the voice, so model and voice stay together
                ex.audio_t = guide.audio_time(ex.marker_id)
            # STEP G: caption bar. 0 = no bar
            banner_h = 0
            # If at least one exhibit is visible:
            if near:
                # take the nearest one
                d, ex = min(near, key=lambda n: n[0])
                # its caption (or None if it is not the one that is talking)
                cap = guide.caption(ex.marker_id)
                # Another exhibit is still talking (or paused)?
                if cap is None and guide.cur is not None and guide.state in ("PLAYING", "LOST"):
                    # Then show that one
                    ex = lib.get(guide.cur)          # keep showing the exhibit that is talking
                    # with its caption
                    cap = guide.caption(guide.cur)
                # Draw the bar and remember its height
                banner_h = draw_banner(small, ex, d, cap)
            # Nothing visible, but a narration is paused because its marker was lost:
            elif guide.state == "LOST":
                # keep showing its caption
                banner_h = draw_banner(small, lib.get(guide.cur), 0, guide.caption(guide.cur))
            # Draw the green status bar (fps, temperature, load)
            stats.draw(small, fps)
            # Draw the short message as long as its time is not over; otherwise its height is 0
            top_h = draw_toast(small, toast) if toast and time.monotonic() < toast_until else 0
            # STEP H: the GPU draws camera picture + 3D models; raw = the finished pixels
            raw = ren.render(small, items, time.monotonic() - t0, raw=True)
            # Put the texts back on top
            hud_on_top(raw, small, banner_h, top_h)
            # Stop time of drawing
            t3 = time.perf_counter()
            # STEP I: hand the picture to the screen process
            tft.show_gl(raw)                       # waits only if the display is still sending
            # Stop time of the hand-over
            t4 = time.perf_counter()
            # For the three steps and their times ...
            for k, dt in zip(st, (t2 - t1, t3 - t2, t4 - t3)):
                # ... add the time to the sums
                st[k] += dt
            # One more picture shown
            shown += 1
            # Current time
            now = time.monotonic()
            # Somebody asked for a picture of the screen (touch /tmp/ar_snap)?
            if os.path.exists(SNAP_REQ):                 # `touch /tmp/ar_snap` = save this frame (tests/docs)
                # Delete the request
                os.remove(SNAP_REQ)
                # Save the current picture as ..._req.jpg (rows turned the right way up, colours in OpenCV order)
                cv2.imwrite(a.snapshot.replace(".jpg", "_req.jpg"), cv2.cvtColor(raw[::-1], cv2.COLOR_RGBA2BGR))
            # Once, 3 seconds after the start, if a marker is visible:
            if not snap_done and items and now - t0 > 3:
                # save a test picture
                cv2.imwrite(a.snapshot, cv2.cvtColor(raw[::-1], cv2.COLOR_RGBA2BGR))
                # do not do it again
                snap_done = True
            # Once per second: write a line into the log
            if now - t_print >= 1.0:
                # Pictures per second since the last line
                fps = (shown - shown_prev) / (now - t_print)
                # Counter value for the next calculation
                shown_prev = shown
                # Average milliseconds of the three steps
                ms = " ".join(f"{k}={1000 * v / shown:4.1f}" for k, v in st.items())
                # The line: running time, screen / camera / tracker rate, times, number of markers, temperature, load
                print(f"[{now - t0:5.1f}s] screen {fps:5.1f} fps | camera {src.n / (now - t0):5.1f} | "
                      f"tracker {trk.runs / (now - t0):5.1f} Hz ({1000 * trk.t_work / max(trk.runs, 1):4.1f} ms) | "
                      f"{ms} | markers {len(items)} | {stats.temp}C CPU {stats.cpu and round(stats.cpu)}% "
                      f"GPU {stats.gpu and round(stats.gpu)}% {stats.mhz}MHz", flush=True)
                # Remember when the line was printed
                t_print = now
    # Ctrl+C was pressed:
    except KeyboardInterrupt:
        # nothing special, just leave the loop
        pass
    # PART 4: CLEAN END. Stop the tracker thread
    trk.running = False
    # Stop the camera thread
    src.running = False
    # Close the sound output
    player.close()
    # If a narration was played in this run:
    if guide.trigger_delays:
        # print how long it took each time from the first sight of the marker to the start
        print(f"narration trigger delays (marker first seen -> play): "
              + ", ".join(f"{1000 * d:.0f}" for d in guide.trigger_delays) + " ms", flush=True)
    # Stop the screen process
    tft.close()
    # Stop the camera
    cam.stop()
    # Total running time
    el = time.monotonic() - t0
    # Average times of the three steps
    ms = ", ".join(f"{k} {1000 * v / max(shown, 1):.1f}" for k, v in st.items())
    # Last line: the averages of the whole run
    print(f"\nSUMMARY: screen {shown / el:.1f} fps, camera {src.n / el:.1f} fps, tracker {trk.runs / el:.1f} Hz "
          f"({1000 * trk.t_work / max(trk.runs, 1):.1f} ms/run) | main loop ms: {ms}")


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
