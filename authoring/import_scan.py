#!/usr/bin/env python3
# ====================================================================================================
# FILE: authoring/import_scan.py  -  makes a museum 3D scan small enough for the Pi (run on a PC, once per scan)
#
# A scan can have a million triangles. Here it is reduced to about 6000 and saved as an .obj file.
# ====================================================================================================
"""Turn a museum 3D scan (STL / OBJ / PLY / GLB, often 100k-1M triangles) into a light model the
Pi can render: simplified to a few thousand triangles, smooth normals, written as OBJ.

Runs on a PC (needs: pip install trimesh fast_simplification numpy):

  python authoring/import_scan.py scan.stl content/exhibit_13_lion/model.obj --faces 6000
  python authoring/import_scan.py scan.obj out.obj --faces 6000 --up z     # model's up axis in the file

The guide's loader (renderer/content.py) then centres it, stands it on its base and scales it
to "size_mm" from the manifest. --up is written to stdout as a reminder for the manifest's "up".
"""
# argparse: reads the options typed after the program name, such as --seconds 30
import argparse

# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np
# trimesh: library for 3D models (only needed on the PC)
import trimesh


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Options:
    ap = argparse.ArgumentParser()
    # the scan
    ap.add_argument("src")
    # the file to write
    ap.add_argument("dst")
    # how many triangles are wanted
    ap.add_argument("--faces", type=int, default=6000, help="target triangle count")
    # Read the options
    a = ap.parse_args()

    # Load the scan as one single model
    m = trimesh.load(a.src, force="mesh", process=True)
    # Remember how many triangles it had
    n0 = len(m.faces)
    # Remove points that no triangle uses
    m.remove_unreferenced_vertices()
    # Too many triangles?
    if len(m.faces) > a.faces:
        # Reduce them; the method removes those first that change the shape least
        m = m.simplify_quadric_decimation(face_count=a.faces)
    # keep only the biggest connected piece if scan debris is around it
    # Split the model into its separate pieces
    parts = m.split(only_watertight=False)
    # More than one piece?
    if len(parts) > 1:
        # Find the biggest
        big = max(parts, key=lambda p: len(p.faces))
        # Is it more than 80 % of everything?
        if len(big.faces) > 0.8 * len(m.faces):
            # Then the rest is only dust from the scanning; keep the big piece
            m = big
    # Join points at the same place
    m.merge_vertices()
    # Make all triangles look outwards
    m.fix_normals()
    # Points, triangles and normals
    v, f, vn = m.vertices, m.faces, m.vertex_normals
    # Size in x, y and z
    ext = v.max(0) - v.min(0)
    # Open the result file
    with open(a.dst, "w") as out:
        # A comment with the origin
        out.write(f"# simplified from {a.src.split('/')[-1]} ({n0} -> {len(f)} triangles)\n")
        # all points
        out.write("".join(f"v {x:.5g} {y:.5g} {z:.5g}\n" for x, y, z in v))
        # all normals
        out.write("".join(f"vn {x:.4f} {y:.4f} {z:.4f}\n" for x, y, z in vn))
        # all triangles (.obj files count from 1, therefore + 1)
        out.write("".join(f"f {i + 1}//{i + 1} {j + 1}//{j + 1} {k + 1}//{k + 1}\n" for i, j, k in f))
    # Tell the user
    print(f"{a.src}: {n0} -> {len(f)} triangles, extent x/y/z = {np.round(ext / ext.max(), 2)} -> {a.dst}")


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
