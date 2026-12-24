#!/usr/bin/env python3
# ====================================================================================================
# FILE: renderer/content_preview.py  -  a picture of an exhibit WITHOUT camera and printed marker
#
# It draws a pretend marker on a grey background and puts the 3D model on it, using the same code as the real guide.
# The web tool uses it for the button "Render preview".
# ====================================================================================================
"""Render every exhibit package without the camera: three markers on a grey "wall", seen from
slightly above and to the side, with the same name tags and info bar as the AR view.
Use it to check a new package (model, size, colour, placement) before trying it on real markers.

  python3 renderer/content_preview.py                 # -> tests/content_preview.jpg
  python3 renderer/content_preview.py --tft           # also show it on the screen for 10 s
"""
# argparse: reads the options typed after the program name, such as --seconds 30
import argparse
# os: files, folders, paths and environment variables
import os
# sys: things about the running Python itself (program arguments, import path, exit)
import sys
# time: clocks and waiting
import time

# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2
# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np

# Folder of this file
HERE = os.path.dirname(os.path.abspath(__file__))
# Our code folders ...
for d in (HERE, os.path.join(HERE, "..", "calib")):
    # ... must be known to Python
    sys.path.insert(0, d)
# Calibration and marker settings
import board as B  # noqa: E402
# The 3D renderer
from ar_renderer import ARRenderer  # noqa: E402
# Name tag, caption bar and the turned camera matrix from the main program
from ar_tft import draw_banner, draw_label, view_transform  # noqa: E402
# The exhibits
from content import ContentLibrary, screen_up_in_marker  # noqa: E402


# ----------------------------------------------------------------------------------------------------
# FUNCTION wall_pose(x_m, dist_m, yaw_deg, pitch_deg, roll_deg, table): invents the position of a marker
# x_m = left / right, dist_m = distance, the angles say from where we look; table = lying flat
# ----------------------------------------------------------------------------------------------------
def wall_pose(x_m, dist_m, yaw_deg=25, pitch_deg=15, roll_deg=0, table=False):
    """Marker on a wall facing the camera (camera a bit to the side and above), turned by roll_deg
    on the wall; or with table=True lying flat, seen from above at 45 degrees."""
    # Marker that looks straight at the camera
    R0 = np.diag([1.0, -1.0, -1.0])                  # marker z towards the camera, marker y up
    # Turn it on the wall by roll_deg
    R0 = R0 @ cv2.Rodrigues(np.array([0, 0, np.radians(roll_deg)]))[0]
    # Lying on a table:
    if table:   # flat on a table, turned yaw_deg about the vertical, camera level looking 35 deg down
        # turn it, then tip it back as if we look down on it
        R = (cv2.Rodrigues(np.array([np.radians(-55), 0, 0]))[0] @ R0
             @ cv2.Rodrigues(np.array([0, 0, np.radians(yaw_deg)]))[0])
        # Rotation as 3 numbers, and the position
        return cv2.Rodrigues(R)[0].ravel(), np.array([x_m, 0.02, dist_m])
    # On a wall: look from the side
    ry = cv2.Rodrigues(np.array([0, np.radians(yaw_deg), 0]))[0]
    # and from above
    rx = cv2.Rodrigues(np.array([np.radians(-pitch_deg), 0, 0]))[0]
    # both together
    R = rx @ ry @ R0
    # Rotation as 3 numbers, and the position
    return cv2.Rodrigues(R)[0].ravel(), np.array([x_m, 0.02, dist_m])


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Options:
    ap = argparse.ArgumentParser()
    # folder with the exhibits
    ap.add_argument("--content", default=os.path.join(HERE, "..", "content"))
    # file for the picture
    ap.add_argument("--out", default="tests/content_preview.jpg")
    # size of the marker
    ap.add_argument("--marker-mm", type=float, default=float(os.environ.get("AR_MARKER_MM", 50)),
                    help="printed marker side (black square) in mm; docs/markers_A4.pdf = 50")
    # also show it on the small screen
    ap.add_argument("--tft", action="store_true")
    # turn the marker
    ap.add_argument("--roll", type=float, default=0, help="turn the markers on the wall (degrees)")
    # lying on a table
    ap.add_argument("--table", action="store_true", help="markers lying flat instead of on a wall")
    # distance of the camera
    ap.add_argument("--dist", type=float, default=None, help="camera distance (m); default 10 marker sizes")
    # Read the options
    a = ap.parse_args()

    # Camera calibration
    K, _, (cw, ch) = B.load_camera(os.path.join(HERE, "..", "calib", "camera.yaml"))
    # Camera matrix of the finished screen picture (turned by 90 degrees)
    _, Kv, _ = view_transform(K, cw, ch, 90)
    # Start the renderer, 320x240
    ren = ARRenderer(Kv, 320, 240)
    # Load the exhibits
    lib = ContentLibrary(a.content)
    # Problems ...
    for e in lib.errors:
        # ... are printed
        print("content problem:", e)
    # At most the first three exhibits
    ids = sorted(lib.ids())[:3]
    # For each:
    for i in ids:
        # send its model to the GPU
        ren.add_exhibit(lib.get(i))

    # Marker size in metres
    size = a.marker_mm / 1000
    # Distance: 10 marker sizes, unless one was given
    a.dist = a.dist or 10 * size                      # same framing for any marker size
    # A grey background
    bg = np.full((240, 320, 3), 150, np.uint8)
    # with a darker "floor"
    bg[170:] = 110                                     # "floor"
    # Side by side positions, or the middle if there is only one
    xs = np.linspace(-1.27 * size, 1.27 * size, len(ids)) if len(ids) > 1 else [0.0]
    # One entry per exhibit: invented position, size, colour, exhibit
    items = [(*wall_pose(x, a.dist, roll_deg=a.roll, table=a.table), size, (0.1, 0.9, 1.0), lib.get(i))
             for x, i in zip(xs, ids)]
    # For each of them:
    for rv, _, _, _, ex in items:
        # make it stand upright (for mount = auto)
        ex.update_up(screen_up_in_marker(rv))
    # draw the printed markers themselves on the wall, so the overlay can be judged
    # The marker dictionary
    dic = B.dictionary()
    # Draw the markers themselves into the background:
    for rv, tv, s, _, ex in items:
        # picture of the marker, 60 pixels wide
        mk = cv2.aruco.generateImageMarker(dic, ex.marker_id, 60, borderBits=1)
        # half of its side
        h = s / 2
        # its four corners in space
        obj = np.array([[-h, h, 0], [h, h, 0], [h, -h, 0], [-h, -h, 0]], np.float32)
        # where these corners are in the picture
        img_pts, _ = cv2.projectPoints(obj, rv, tv, Kv, None)
        # the transformation from the flat marker to this shape
        M = cv2.getPerspectiveTransform(np.float32([[0, 0], [59, 0], [59, 59], [0, 59]]), img_pts.reshape(4, 2).astype(np.float32))
        # draw the marker with it
        warped = cv2.warpPerspective(cv2.cvtColor(mk, cv2.COLOR_GRAY2BGR), M, (320, 240), borderValue=(0, 0, 0))
        # the same for a white area, to know which pixels belong to it
        mask = cv2.warpPerspective(np.full((60, 60), 255, np.uint8), M, (320, 240))
        # copy only those pixels
        bg[mask > 0] = warped[mask > 0]
    # Rectangles of the name tags
    taken = []
    # Name tags, nearest first:
    for rv, tv, _, _, ex in sorted(items, key=lambda it: it[1][2]):
        # rotation as a matrix
        R = cv2.Rodrigues(rv)[0]
        # point above the model as a pixel
        p = Kv @ (R @ ex.label_anchor(size) + tv)
        # draw the tag
        draw_label(bg, p[0] / p[2], p[1] / p[2], ex.title, ex.info, taken)
    # Caption bar for the exhibit in the middle
    draw_banner(bg, items[len(items) // 2][4], items[len(items) // 2][1][2])
    # Draw the 3D models (at the time 0.8 s)
    out = ren.render(bg, items, 0.8)
    # Create the folder if necessary
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    # Save the picture
    cv2.imwrite(a.out, out)
    # Tell the user
    print("saved", a.out, "exhibits", ids)
    # Also on the small screen?
    if a.tft:
        # Load the driver only now
        from tft_spi import TFTProcess
        # Start it
        tft = TFTProcess()
        # Show the picture
        tft.show(out)
        # for 10 seconds
        time.sleep(10)
        # Close it
        tft.close()


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
