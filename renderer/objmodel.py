"""Minimal Wavefront OBJ loader for exhibit models (WP2 real content).

Reads `v`, `vn` and `f` lines (polygons are fan-triangulated, negative indices allowed);
materials and textures are ignored (one colour per model from the manifest).
Faces without normals get flat normals. Returns float32 rows [x y z nx ny nz], ready for
ar_renderer.Mesh with GL_TRIANGLES.

OBJ was picked over glTF here: no extra library on the Pi (pip builds failed on
Python 3.13/arm64 before), text files a curator can export from Blender, and the
animation we need (spin / pulse / lift on narration cues) is done in the renderer.
"""
import numpy as np

MAX_TRIANGLES = 20000          # keeps a model well under 1 ms of GPU time on the Pi's V3D


def load_obj(path):
    vs, ns, tri = [], [], []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            p = line.split()
            if not p:
                continue
            if p[0] == "v":
                vs.append([float(x) for x in p[1:4]])
            elif p[0] == "vn":
                ns.append([float(x) for x in p[1:4]])
            elif p[0] == "f":
                idx = []
                for corner in p[1:]:
                    parts = corner.split("/")
                    vi = int(parts[0])
                    ni = int(parts[2]) if len(parts) > 2 and parts[2] else 0
                    idx.append((vi - 1 if vi > 0 else len(vs) + vi,
                                (ni - 1 if ni > 0 else len(ns) + ni) if ni else None))
                for k in range(1, len(idx) - 1):
                    tri.append((idx[0], idx[k], idx[k + 1]))
    if not tri:
        raise ValueError(f"{path}: no faces")
    if len(tri) > MAX_TRIANGLES:
        raise ValueError(f"{path}: {len(tri)} triangles, limit {MAX_TRIANGLES} (simplify it in Blender)")
    V = np.asarray(vs, np.float32)
    N = np.asarray(ns, np.float32) if ns else np.zeros((0, 3), np.float32)
    out = np.empty((len(tri) * 3, 6), np.float32)
    for t, corners in enumerate(tri):
        pts = V[[c[0] for c in corners]]
        flat = np.cross(pts[1] - pts[0], pts[2] - pts[0])
        ln = np.linalg.norm(flat)
        flat = flat / ln if ln > 0 else np.array([0, 0, 1], np.float32)
        for k, (vi, ni) in enumerate(corners):
            out[t * 3 + k, :3] = V[vi]
            out[t * 3 + k, 3:] = N[ni] if ni is not None and len(N) else flat
    return out


def model_matrix(transform):
    """4x4 from manifest model_transform: translate(offset) @ R(z) @ R(y) @ R(x) @ scale."""
    s = float(transform.get("scale", 1.0))
    rx, ry, rz = np.radians(transform.get("rotate_deg", [0, 0, 0]))
    cx, sx, cy, sy, cz, sz = np.cos(rx), np.sin(rx), np.cos(ry), np.sin(ry), np.cos(rz), np.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    M = np.eye(4)
    M[:3, :3] = Rz @ Ry @ Rx * s
    M[:3, 3] = transform.get("offset", [0, 0, 0])
    return M
