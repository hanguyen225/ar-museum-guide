#!/usr/bin/env python3
# ====================================================================================================
# FILE: authoring/make_marker_sheet.py  -  makes the A4 pages with all markers for printing (docs/markers_A4.pdf)
#
# Every page has 3 x 4 fields: 10 markers, one ruler to check the size, one field with instructions.
# "px" = pixel. 300 dpi = 300 pixels per inch, one inch = 25.4 mm.
# ====================================================================================================
"""Printable A4 sheet of the exhibit markers (ArUco DICT_6X6_250), as large as fits on one page.

Layout: 3 columns x 4 rows of cells (8 mm page margin -> 64.7 x 70.3 mm per cell), 10 markers per page.
Each marker is 50 mm with at least one marker cell (6.25 mm) of white around it, which ArUco needs to find
the edge. Light grey cut lines between cells. The two last cells of every page hold a 50 mm check ruler and
the printing note. More than 10 exhibits -> more pages (one PDF; PNG per page: markers_A4.png, _p2.png ...).
Names come from the exhibit packages in content/ (marker_id + title).

  python authoring/make_marker_sheet.py                    # -> docs/markers_A4.png + docs/markers_A4.pdf
  python authoring/make_marker_sheet.py --mm 50 --dpi 300

The guide must be told the same size: ar_tft.py --marker-mm (default 50, env AR_MARKER_MM).
Needs: opencv, numpy, pillow (only for the PDF).
"""
# argparse: reads the options typed after the program name, such as --seconds 30
import argparse
# glob: finds files by a pattern such as *.png
import glob
# json: reads and writes JSON text (the manifest.json files)
import json
# os: files, folders, paths and environment variables
import os

# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2
# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np

# Folder of this file
HERE = os.path.dirname(os.path.abspath(__file__))
# Project folder
ROOT = os.path.join(HERE, "..")


# ----------------------------------------------------------------------------------------------------
# FUNCTION exhibits(content): marker ID and title of all exhibits
# ----------------------------------------------------------------------------------------------------
def exhibits(content):
    # Empty list
    out = []
    # For every exhibit:
    for p in sorted(glob.glob(os.path.join(content, "*", "manifest.json"))):
        # open its description
        with open(p, encoding="utf-8") as f:
            # read it
            m = json.load(f)
        # add ID and title
        out.append((int(m["marker_id"]), m.get("title", "")))
    # Return them sorted by ID
    return sorted(out)


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Options:
    ap = argparse.ArgumentParser()
    # side length of a marker
    ap.add_argument("--mm", type=float, default=50, help="black square side in mm")
    # pixels per inch
    ap.add_argument("--dpi", type=int, default=300)
    # folder with the exhibits
    ap.add_argument("--content", default=os.path.join(ROOT, "content"))
    # name of the result
    ap.add_argument("--out", default=os.path.join(ROOT, "docs", "markers_A4"))
    # Read the options
    a = ap.parse_args()

    # px(mm): millimetres -> pixels
    px = lambda mm: int(round(mm / 25.4 * a.dpi))  # noqa: E731
    # Size of an A4 page
    W, H = px(210), px(297)
    # Margin, columns, rows
    margin, cols, rows = px(8), 3, 4
    # Width and height of one field
    cw, ch = (W - 2 * margin) / cols, (H - 2 * margin) / rows
    # Side length of a marker in pixels
    m = px(a.mm)
    # Our marker family
    dic = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_6X6_250)
    # Font
    font = cv2.FONT_HERSHEY_SIMPLEX
    # All exhibits
    items = exhibits(a.content)
    # Markers per page: 10
    per = cols * rows - 2                               # two cells per page: ruler + printing note
    # Divide the list into pages
    chunks = [items[k:k + per] for k in range(0, len(items), per)] or [[]]

    # ------------------------------------------------------------------------------------------------
    # INNER FUNCTION cell(k): top left corner of the field number k
    # ------------------------------------------------------------------------------------------------
    def cell(k):
        # Column and row
        c, r = k % cols, k // cols
        # Position in pixels
        return int(margin + c * cw), int(margin + r * ch)

    # List of finished pages
    pages = []
    # For every page:
    for pno, chunk in enumerate(chunks, 1):
        # white page
        page = np.full((H, W), 255, np.uint8)

        # --------------------------------------------------------------------------------------------
        # INNER FUNCTION text(...): writes black text onto the page
        # --------------------------------------------------------------------------------------------
        def text(s, x, y, scale, thick=2, color=0):
            # Write it with OpenCV
            cv2.putText(page, s, (int(x), int(y)), font, scale, color, thick, cv2.LINE_AA)

        # Number of rows that are used
        used = (len(chunk) + 2 + cols - 1) // cols          # rows with something in them
        # Vertical cut lines:
        for c in range(cols + 1):                           # cut lines (light grey, dashed)
            # their position
            x = int(margin + c * cw)
            # short pieces with gaps:
            for y in range(margin, int(margin + used * ch), 40):
                # draw one piece in grey
                cv2.line(page, (x, y), (x, min(y + 20, int(margin + used * ch))), 200, 2)
        # Horizontal cut lines:
        for r in range(used + 1):
            # their position
            y = int(margin + r * ch)
            # short pieces with gaps:
            for x in range(margin, W - margin, 40):
                # draw one piece
                cv2.line(page, (x, y), (min(x + 20, W - margin), y), 200, 2)

        # Space above a marker
        gap_top = int((ch - m - px(7.5)) / 2)           # marker + 7.5 mm label area, centred (>= 6.25 mm white on top)
        # For every marker of this page:
        for k, (mid, title) in enumerate(chunk):
            # its field
            x0, y0 = cell(k)
            # its position in the middle of the field
            mx, my = x0 + int((cw - m) / 2), y0 + gap_top
            # draw it
            page[my:my + m, mx:mx + m] = cv2.aruco.generateImageMarker(dic, mid, m)
            # Text below: number and title
            label = f"#{mid}  {title}"
            # Size of the letters
            scale = 1.15
            # Too wide for the field?
            while cv2.getTextSize(label, font, scale, 3)[0][0] > cw - px(6) and scale > 0.6:
                # Make the letters smaller
                scale -= 0.05
            # Width of the text
            tw = cv2.getTextSize(label, font, scale, 3)[0][0]
            # Write it in the middle
            text(label, x0 + (cw - tw) / 2, my + m + px(5.5), scale, 3)

        # spare cell 1: ruler to check the print scale
        # Next field: the ruler
        x0, y0 = cell(len(chunk))
        # Its position and length
        rx, ry, rl = x0 + int((cw - m) / 2), y0 + int(ch * 0.45), m
        # Black bar as long as a marker
        cv2.rectangle(page, (rx, ry), (rx + rl, ry + px(4)), 0, -1)
        # Every 5 mm:
        for i in range(0, int(a.mm) + 1, 5):
            # position
            xx = rx + px(i)
            # a line, longer every 10 mm
            cv2.line(page, (xx, ry - px(3 if i % 10 == 0 else 1.5)), (xx, ry), 0, 3)
        # Write the length below
        text(f"{a.mm:.0f} mm", rx + rl / 2 - px(6), ry + px(11), 1.1, 3)
        # Explanation, line 1
        text("Check: this bar and each", x0 + px(5), y0 + px(12), 0.9, 2)
        # Explanation, line 2
        text("black square = " + f"{a.mm:.0f} mm", x0 + px(5), y0 + px(19), 0.9, 2)

        # spare cell 2: printing note
        # Last field: instructions
        x0, y0 = cell(len(chunk) + 1)
        # The text
        note = ["AR Museum Guide markers", "ArUco DICT_6X6_250",
                # (100 % size is important, otherwise the distances are wrong)
                "Print at 100% / Actual size", "(NOT 'fit to page'), matte paper.",
                # (the white border is needed to find the marker)
                "Cut on the grey lines: keep", "the white border around each.",
                # Page number, if there are several pages
                "Lay flat on the table."] + ([f"Page {pno} of {len(chunks)}"] if len(chunks) > 1 else [])
        # Line by line:
        for i, line in enumerate(note):
            # write it, the first line thicker
            text(line, x0 + px(4), y0 + px(10 + i * 7.5), 0.85, 3 if i == 0 else 2)
        # The page is finished
        pages.append(page)

    # For every page:
    for pno, page in enumerate(pages, 1):
        # save it as a picture
        cv2.imwrite(a.out + (".png" if pno == 1 else f"_p{pno}.png"), page)
    # Try ...
    try:
        # ... to load Pillow, a library that can write PDF files
        from PIL import Image
        # Convert the pages
        imgs = [Image.fromarray(p) for p in pages]
        # Save all of them in one PDF
        imgs[0].save(a.out + ".pdf", resolution=a.dpi, save_all=True, append_images=imgs[1:])
    # Pillow is missing:
    except ImportError:
        # only pictures then
        print("pillow not installed: PNG only (print it at", a.dpi, "dpi)")
    # Tell the user
    print(f"{len(items)} markers of {a.mm:.0f} mm on {len(pages)} page(s) -> {a.out}.pdf + PNG per page"
          f"  (A4, {a.dpi} dpi)")


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
