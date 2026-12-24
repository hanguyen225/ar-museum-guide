#!/usr/bin/env python3
# ====================================================================================================
# FILE: authoring/make_examples.py  -  creates the first three example exhibits (vase, column, pyramid) by calculation
#
# Everywhere in this file: V = list of points, N = list of normals (directions of the surface), F = list of faces.
# A face is a list of point numbers.
# CAREFUL: it writes new manifest.json files for the exhibits 10, 11 and 12, and their sound settings are then empty.
# ====================================================================================================
"""Create three example exhibit packages (placeholders until real models exist):

  content/exhibit_10_vase/      marker 10  "Ceramic Vase"   (lathe-turned profile)
  content/exhibit_11_column/    marker 11  "Stone Column"   (base, fluted shaft, capital)
  content/exhibit_12_pyramid/   marker 12  "Step Pyramid"   (stacked blocks)

Each gets manifest.json + model.obj (z-up, metres do not matter: the loader normalises).
Replace model.obj with any OBJ export (Blender etc.) and edit the manifest to use real content.

  python3 authoring/make_examples.py
"""
# json: reads and writes JSON text (the manifest.json files)
import json
# os: files, folders, paths and environment variables
import os

# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np

# Folder with all exhibits
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "content")


# ----------------------------------------------------------------------------------------------------
# FUNCTION lathe(profile, segments): makes a round body, like a potter's wheel
# profile = list of (radius, height) from bottom to top, segments = number of steps around
# ----------------------------------------------------------------------------------------------------
def lathe(profile, segments=40):
    """Surface of revolution around z. profile: [(radius, height), ...] bottom to top.
    Returns (vertices, normals, faces) with smooth normals."""
    # Profile as an array
    prof = np.array(profile, float)
    # Number of its points
    n = len(prof)
    # Empty lists
    V, N, F = [], [], []
    # For every point of the profile:
    for i in range(n):
        # the point before
        a = prof[max(i - 1, 0)]
        # the point after
        b = prof[min(i + 1, n - 1)]
        # direction of the outline here
        dr, dh = b - a
        # turned by 90 degrees = direction outwards
        nr, nh = dh, -dr                          # perpendicular to the profile, pointing outwards
        # its length
        ln = np.hypot(nr, nh) or 1.0
        # make it 1 long
        nr, nh = nr / ln, nh / ln
        # radius and height here
        r, h = prof[i]
        # Once around:
        for k in range(segments):
            # angle
            t = 2 * np.pi * k / segments
            # point on the circle
            V.append((r * np.cos(t), r * np.sin(t), h))
            # normal at this point
            N.append((nr * np.cos(t), nr * np.sin(t), nh))
    # For every ring:
    for i in range(n - 1):
        # once around:
        for k in range(segments):
            # two neighbours on this ring
            a, b = i * segments + k, i * segments + (k + 1) % segments
            # and the two above them
            c, d = a + segments, b + segments
            # make a face with 4 corners
            F.append((a, b, d, c))
    # caps on closed ends (radius > 0): flat discs
    # Bottom and top:
    for i, sign in ((0, -1), (n - 1, 1)):
        # radius and height there
        r, h = prof[i]
        # is it open?
        if r > 1e-6:
            # number of the new middle point
            c = len(V)
            # add the middle point
            V.append((0, 0, h)); N.append((0, 0, sign))
            # numbers of the points on the edge
            ring = []
            # Once around:
            for k in range(segments):
                # angle
                t = 2 * np.pi * k / segments
                # point on the edge
                V.append((r * np.cos(t), r * np.sin(t), h)); N.append((0, 0, sign))
                # remember its number
                ring.append(len(V) - 1)
            # Close it with triangles:
            for k in range(segments):
                # in one direction for the top,
                F.append((c, ring[k], ring[(k + 1) % segments]) if sign > 0 else
                         # in the other direction for the bottom
                         (c, ring[(k + 1) % segments], ring[k]))
    # Return the body
    return V, N, F


# ----------------------------------------------------------------------------------------------------
# FUNCTION box(x0, y0, z0, x1, y1, z1): a box between two corners
# ----------------------------------------------------------------------------------------------------
def box(x0, y0, z0, x1, y1, z1):
    # Empty lists
    V, N, F = [], [], []
    # The six sides, each with its normal and four corners: bottom,
    for (n, quad) in [((0, 0, -1), [(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)]),
                      # top,
                      ((0, 0, 1), [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]),
                      # front,
                      ((0, -1, 0), [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)]),
                      # back,
                      ((0, 1, 0), [(x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)]),
                      # left,
                      ((-1, 0, 0), [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)]),
                      # right
                      ((1, 0, 0), [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)])]:
        # number of the next point
        base = len(V)
        # add the four corners
        V += quad
        # all with the same normal
        N += [n] * 4
        # add the face
        F.append((base, base + 1, base + 2, base + 3))
    # Return the box
    return V, N, F


# ----------------------------------------------------------------------------------------------------
# FUNCTION merge(parts): puts several bodies together
# ----------------------------------------------------------------------------------------------------
def merge(*parts):
    # Empty lists
    V, N, F = [], [], []
    # For every body:
    for v, n, f in parts:
        # the numbers of its points start here
        off = len(V)
        # add points and normals
        V += list(v); N += list(n)
        # add the faces with changed numbers
        F += [tuple(i + off for i in face) for face in f]
    # Return the result
    return V, N, F


# ----------------------------------------------------------------------------------------------------
# FUNCTION write_obj(path, V, N, F, comment): saves a body as an .obj file
# ----------------------------------------------------------------------------------------------------
def write_obj(path, V, N, F, comment):
    # Open the file
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        # Comment at the top
        f.write(f"# {comment}\n# generated by authoring/make_examples.py, z-up\n")
        # Every point ...
        for v in V:
            # ... as "v x y z"
            f.write("v %.5f %.5f %.5f\n" % tuple(v))
        # Every normal ...
        for n in N:
            # ... as "vn x y z"
            f.write("vn %.5f %.5f %.5f\n" % tuple(n))
        # Every face ...
        for face in F:
            # ... as "f 1//1 2//2 ..." (point//normal, counted from 1)
            f.write("f " + " ".join(f"{i + 1}//{i + 1}" for i in face) + "\n")


# ----------------------------------------------------------------------------------------------------
# FUNCTION vase(): the example "vase", a round body
# ----------------------------------------------------------------------------------------------------
def vase():
    # Its outline from bottom to top: (radius, height)
    prof = [(0.30, 0.00), (0.34, 0.04), (0.46, 0.25), (0.50, 0.40), (0.45, 0.58), (0.28, 0.74),
            (0.20, 0.84), (0.22, 0.94), (0.28, 1.00)]
    # Turn it on the "potter's wheel"
    return lathe(prof, 48)


# ----------------------------------------------------------------------------------------------------
# FUNCTION column(): base, ring, shaft, ring, plate
# ----------------------------------------------------------------------------------------------------
def column():
    # Square base
    base = box(-0.32, -0.32, 0.0, 0.32, 0.32, 0.08)
    # Round ring
    torus = lathe([(0.26, 0.08), (0.29, 0.11), (0.26, 0.14)], 32)
    # fluted shaft: radius varies around the circumference
    # Shaft: 48 steps around, 12 steps up
    seg, rings = 48, 12
    # Empty lists
    V, N, F = [], [], []
    # For every step up:
    for i in range(rings + 1):
        # height
        h = 0.14 + 0.72 * i / rings
        # radius, a little smaller at the top
        r0 = 0.22 - 0.03 * i / rings                     # slight taper
        # Once around:
        for k in range(seg):
            # angle
            t = 2 * np.pi * k / seg
            # 12 grooves: the radius changes with the angle
            r = r0 * (1 - 0.06 * np.cos(12 * t) ** 2)       # 12 flutes
            # add the point
            V.append((r * np.cos(t), r * np.sin(t), h))
            # and its normal
            N.append((np.cos(t), np.sin(t), 0))
    # Between two rings:
    for i in range(rings):
        # once around:
        for k in range(seg):
            # two neighbours
            a, b = i * seg + k, i * seg + (k + 1) % seg
            # face with the two points above them
            F.append((a, b, b + seg, a + seg))
    # The shaft is ready
    shaft = (V, N, F)
    # Upper ring
    echinus = lathe([(0.19, 0.86), (0.24, 0.89), (0.30, 0.92)], 32)
    # Square plate on top
    abacus = box(-0.34, -0.34, 0.92, 0.34, 0.34, 1.00)
    # Put everything together
    return merge(base, torus, shaft, echinus, abacus)


# ----------------------------------------------------------------------------------------------------
# FUNCTION pyramid(): six steps and a small temple
# ----------------------------------------------------------------------------------------------------
def pyramid():
    # Empty list
    parts = []
    # Number of steps
    steps = 6
    # For every step:
    for i in range(steps):
        # half width, smaller every time
        w = 0.5 * (1 - i / steps)
        # add a flat box
        parts.append(box(-w, -w, i / steps * 0.75, w, w, (i + 1) / steps * 0.75))
    # The temple
    parts.append(box(-0.08, -0.08, 0.75, 0.08, 0.08, 0.85))     # small temple on top
    # Put everything together
    return merge(*parts)


# The three examples: folder name, function that makes the model, settings
EXAMPLES = [
    ("exhibit_10_vase", vase, dict(marker_id=10, title="Ceramic Vase", info="Example exhibit A",
                                   # size, colour (red, green, blue), no turning
                                   size_mm=65, color=[0.85, 0.45, 0.25], spin_dps=0)),
    ("exhibit_11_column", column, dict(marker_id=11, title="Stone Column", info="Example exhibit B",
                                       size_mm=75, color=[0.88, 0.84, 0.74], spin_dps=0)),
    ("exhibit_12_pyramid", pyramid, dict(marker_id=12, title="Step Pyramid", info="Example exhibit C",
                                         size_mm=60, color=[0.86, 0.70, 0.40], spin_dps=0)),
]


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # For every example:
    for folder, make, m in EXAMPLES:
        # its folder
        d = os.path.join(ROOT, folder)
        # create it if necessary
        os.makedirs(d, exist_ok=True)
        # make the model
        V, N, F = make()
        # save it
        write_obj(os.path.join(d, "model.obj"), V, N, F, m["title"])
        # the description:
        manifest = dict(marker_id=m["marker_id"], title=m["title"], info=m["info"], model="model.obj", up="z",
                        # size, placement on a table, no shift, no turn
                        size_mm=m["size_mm"], mount="table", offset_mm=[0, 0, 0], rotate_deg=0,
                        # turning speed, colour, no sound yet
                        spin_dps=m["spin_dps"], color=m["color"], narration=None)
        # Open manifest.json
        with open(os.path.join(d, "manifest.json"), "w", encoding="utf-8", newline="\n") as f:
            # and write it
            json.dump(manifest, f, indent=2)
        # Tell the user
        print(f"{folder}: marker {m['marker_id']}, {len(V)} vertices, {len(F)} faces")


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
