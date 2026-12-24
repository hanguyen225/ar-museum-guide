#!/usr/bin/env python3
# ====================================================================================================
# FILE: authoring/make_model_pictures.py  -  makes a nice picture of every 3D model on its marker (folder markers/)
#
# It uses the renderer of the guide and a pretend camera. Everything is drawn twice as big and then made smaller,
# which gives smooth edges ("supersampling").
# ====================================================================================================
"""One picture per exhibit: its 3D model standing on its marker, drawn by the guide's own renderer.
Runs on the Pi (needs its GPU); the screen app may keep running.

  python3 authoring/make_model_pictures.py            # -> markers/models/<ID>_<title>.jpg + markers/00_models_overview.jpg
"""
# argparse: reads the options typed after the program name, such as --seconds 30
import argparse
# os: files, folders, paths and environment variables
import os
# re: regular expressions, to search text by a pattern
import re
# sys: things about the running Python itself (program arguments, import path, exit)
import sys

# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2
# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np

# Project folder
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
# Our two code folders ...
for d in ("renderer", "calib"):
    # ... must be known to Python
    sys.path.insert(0, os.path.join(ROOT, d))
# The 3D renderer
import ar_renderer as AR  # noqa: E402
# The exhibits
from content import ContentLibrary  # noqa: E402
# Invented position of a marker
from content_preview import wall_pose  # noqa: E402

# Picture size, factor for the smooth edges, marker size in metres
N, SS, SIZE = 800, 2, 0.05          # picture side in px, supersampling, marker side in m
# Half of the paper: the marker with its white border
PAPER = 0.625 * SIZE                # half side of the marker with its white border


# ----------------------------------------------------------------------------------------------------
# FUNCTION project(pts, rv, tv, K): where are these 3D points in the picture?
# ----------------------------------------------------------------------------------------------------
def project(pts, rv, tv, K):
    # OpenCV calculates it
    return cv2.projectPoints(np.asarray(pts, np.float64), rv, tv, K, None)[0].reshape(-1, 2)


# ----------------------------------------------------------------------------------------------------
# FUNCTION picture(ren, ex, dic): picture of one exhibit
# ----------------------------------------------------------------------------------------------------
def picture(ren, ex, dic):
    # Size before making it smaller
    n = N * SS
    # Marker lying on a table, seen a little from the side
    rv, tv = wall_pose(0, 14 * SIZE, yaw_deg=20, table=True)
    # All points of the 3D model, placed on the marker
    model = (ex.model_matrix(0, SIZE) @ np.c_[ex.triangles[:, :3], np.ones(len(ex.triangles))].T).T[:, :3]
    # The four corners of the paper
    paper = np.array([[-1, 1, 0], [1, 1, 0], [1, -1, 0], [-1, -1, 0]], np.float64) * PAPER
    # Where would all these points be with a simple camera?
    p = project(np.vstack([model, paper]), rv, tv, np.eye(3))          # frame model and marker with some margin
    # Smallest and largest position
    lo, hi = p.min(0), p.max(0)
    # Zoom so that everything fills 86 % of the picture
    f = 0.86 * n / (hi - lo).max()
    # Shift so that it is in the middle
    c = n / 2 - f * (lo + hi) / 2
    # This is our pretend camera
    K = np.array([[f, 0, c[0]], [0, f, c[1]], [0, 0, 1]])
    # Tell the renderer
    ren.P = AR.projection_from_K(K, n, n)
    # White sheet
    sheet = np.full((1000, 1000), 255, np.uint8)
    # with the marker
    sheet[100:900, 100:900] = cv2.aruco.generateImageMarker(dic, ex.marker_id, 800, borderBits=1)
    # How is the flat sheet changed to look like lying on the table?
    H = cv2.getPerspectiveTransform(np.float32([[0, 0], [1000, 0], [1000, 1000], [0, 1000]]),
                                    # (from its four corners to their places in the picture)
                                    project(paper, rv, tv, K).astype(np.float32))
    # Light grey background
    bg = np.full((n, n, 3), (214, 208, 202), np.uint8)
    # Which pixels belong to the sheet?
    mask = cv2.warpPerspective(np.full((1000, 1000), 255, np.uint8), H, (n, n))
    # Copy the sheet there
    bg[mask > 0] = cv2.cvtColor(cv2.warpPerspective(sheet, H, (n, n), borderValue=255), cv2.COLOR_GRAY2BGR)[mask > 0]
    # Draw the 3D model
    out = ren.render(bg, [(rv, tv, SIZE, (0, 0, 0), ex)], 0)
    # Make it smaller
    return cv2.resize(out, (N, N), interpolation=cv2.INTER_AREA)


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Options:
    ap = argparse.ArgumentParser()
    # folder with the exhibits
    ap.add_argument("--content", default=os.path.join(ROOT, "content"))
    # folder for the pictures
    ap.add_argument("--out", default=os.path.join(ROOT, "markers"))
    # Read the options
    a = ap.parse_args()
    # Create the folder
    os.makedirs(os.path.join(a.out, "models"), exist_ok=True)
    # Load the exhibits
    lib = ContentLibrary(a.content)
    # Problems ...
    for e in lib.errors:
        # ... are printed
        print("content problem:", e)
    # Our marker family
    dic = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_6X6_250)
    # Start the renderer
    ren = AR.ARRenderer(np.eye(3), N * SS, N * SS)
    # Small pictures for the overview
    tiles = []
    # For every exhibit:
    for i in sorted(lib.ids()):
        # get it
        ex = lib.get(i)
        # send its model to the GPU
        ren.add_exhibit(ex)
        # make the picture
        img = picture(ren, ex, dic)
        # file name from ID and title, without special characters
        name = f"{i:02d}_{re.sub(r'[^A-Za-z0-9]+', '_', ex.title).strip('_')}.jpg"
        # save it
        cv2.imwrite(os.path.join(a.out, "models", name), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
        # White card for the overview
        t = np.full((470, 400, 3), 255, np.uint8)
        # with the small picture
        t[10:390, 10:390] = cv2.resize(img, (380, 380), interpolation=cv2.INTER_AREA)
        # Two lines of text: ID and title
        for y, s, z, w in ((420, f"ID {i}", 0.85, 2), (450, ex.title, 0.62, 1)):
            # their width
            tw = cv2.getTextSize(s, 0, z, w)[0][0]
            # write them in the middle
            cv2.putText(t, s, ((400 - tw) // 2, y), 0, z, (0, 0, 0), w, cv2.LINE_AA)
        # add the card
        tiles.append(t)
        # Tell the user
        print(name, len(ex.triangles) // 3, "triangles", flush=True)
    # Fill up the last row of the overview ...
    while len(tiles) % 5:
        # ... with white cards
        tiles.append(np.full((470, 400, 3), 255, np.uint8))
    # Five cards per row
    rows = [np.hstack(tiles[k:k + 5]) for k in range(0, len(tiles), 5)]
    # Save the overview
    cv2.imwrite(os.path.join(a.out, "00_models_overview.jpg"), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 92])


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
