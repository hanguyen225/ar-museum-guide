# ====================================================================================================
# FILE: renderer/content.py  -  LOADS THE EXHIBITS: which marker shows which 3D model, name, sound and captions
#
# Every folder in content/ is one exhibit: manifest.json (the description), model.obj (3D model), narration.m4a (sound).
# Parts:
#   Exhibit               one exhibit with all its data, and the matrix that places its model on the marker
#   ContentLibrary        all exhibits, found by their marker ID
#   load_obj              reads a 3D model file (.obj)
#   screen_up_in_marker   finds out which direction on the marker points up on the screen
# Used by: ar_tft.py, content_preview.py, authoring/server.py
# ====================================================================================================

"""Exhibit content packages: which marker ID shows which 3D model and name.

One folder per exhibit under content/, each with a manifest.json:

    {
      "marker_id": 10,                 ArUco ID (DICT_6X6_250) that triggers this exhibit
      "title": "Ceramic Vase",         shown as a label above the model
      "info": "Example exhibit A",     second label line (optional)
      "model": "model.obj",            3D model in the same folder (Wavefront OBJ)
      "up": "z",                       model's up axis in the file: "y" (most OBJ exports), "z", or "-y" / "-z"
                                       (scans that come upside down)
      "size_mm": 60,                   largest dimension of the model, in mm
      "mount": "auto",                 "auto" (default): guess from the pose. Marker normal pointing towards
                                       the top of the screen (> ~24 deg) = lying on a table: the model stands
                                       out of it. Else = on a wall (any rotation): the model stands along the
                                       in-plane direction closest to screen-up. Real exhibits should set
                                       "wall" or "table" explicitly (the curator knows), auto is for testing.
                                       "wall": always along the marker's printed up (y) axis
                                       "table": always out of the marker
      "offset_mm": [0, 0, 0],          extra shift in the marker frame (x right, y up, z out of the marker)
      "rotate_deg": 0,                 extra turn of the model about its own up axis
      "spin_dps": 20,                  slow turntable spin in degrees per second
                                       (0 = use SPIN_DPS from settings.conf, which is 0 = still by default)
      "color": [0.85, 0.45, 0.25],     RGB 0..1
      "narration": "narration.m4a",    audio file in the folder (AAC/M4A, MP3, WAV...; null = none)
      "cues": [{"t": 0.0, "text": "..."}, ...]   captions: shown from time t (s) of the narration on
    }

The renderer only needs `ContentLibrary.get(marker_id)` -> Exhibit (or None for unknown IDs).
"""
# glob: finds files by a pattern such as *.png
import glob
# json: reads and writes JSON text (the manifest.json files)
import json
# os: files, folders, paths and environment variables
import os

# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np


# ----------------------------------------------------------------------------------------------------
# CLASS Exhibit: one exhibit
# ----------------------------------------------------------------------------------------------------
class Exhibit:
    # ------------------------------------------------------------------------------------------------
    # __init__(folder, m, spin_dps): m = the content of manifest.json, spin_dps = turning speed from settings.conf
    # ------------------------------------------------------------------------------------------------
    def __init__(self, folder, m, spin_dps=0.0):
        # Folder of the exhibit
        self.folder = folder
        # Marker ID (must be there, otherwise this is an error)
        self.marker_id = int(m["marker_id"])
        # Title; if there is none, "Exhibit <number>"
        self.title = m.get("title", f"Exhibit {self.marker_id}")
        # Second line of the name tag
        self.info = m.get("info", "")
        # Size of the biggest side, millimetres -> metres
        self.size = float(m.get("size_mm", 50)) / 1000.0
        # "table", "wall" or "auto"
        self.mount = m.get("mount", "auto")
        # Only for "auto": the direction used last
        self._dir = (0.0, 1.0)                  # last snapped "up" direction in the marker plane (auto)
        # Only for "auto": was the marker lying flat the last time?
        self._flat = False                      # last auto decision: marker lying flat?
        # Extra shift, millimetres -> metres
        self.offset = np.array(m.get("offset_mm", [0, 0, 0]), float) / 1000.0
        # Extra turn, degrees -> radians
        self.rotate = np.radians(float(m.get("rotate_deg", 0)))
        # Its own turning speed (0 = use the general one)
        self.own_spin = float(m.get("spin_dps", 0))
        # Set the turning speed
        self.set_default_spin(spin_dps)
        # Colour of the model (red, green, blue from 0 to 1); light grey if there is none
        self.color = tuple(float(c) for c in m.get("color", [0.8, 0.8, 0.8]))
        # File name of the sound, or None
        self.narration = m.get("narration")
        # The captions as (time, text) ...
        self.cues = sorted(({"t": float(c["t"]), "text": str(c.get("text", ""))} for c in m.get("cues", [])),
                           # ... sorted by time
                           key=lambda c: c["t"])
        # Position of the voice; set by the main program for every picture
        self.audio_t = None                     # set by the guide: narration position = animation clock
        # Read the 3D model
        self.triangles = load_obj(os.path.join(folder, m["model"]), m.get("up", "y"))
        # unit model: largest dimension 1, centred on x/y, base at z = 0
        # footprint radius of the unit model (it may spin), used to keep a wall model out of the wall
        # Largest distance of any point from the middle axis, needed for the "wall" placement
        self.radius = float(np.sqrt((self.triangles[:, :2] ** 2).sum(1)).max())

    # ------------------------------------------------------------------------------------------------
    # set_default_spin(dps): sets the turning speed
    # ------------------------------------------------------------------------------------------------
    def set_default_spin(self, dps):
        """Turntable speed (deg/s) to use when the manifest gives none."""
        # Own speed if it is not 0, otherwise the general one; degrees -> radians
        self.spin = np.radians(self.own_spin or dps)

    # ------------------------------------------------------------------------------------------------
    # update_up(up_m): only for mount = "auto": guesses if the marker lies on a table or hangs on a wall
    # up_m = direction "up on the screen", expressed in the axes of the marker
    # ------------------------------------------------------------------------------------------------
    def update_up(self, up_m):
        """Auto mount: up_m = screen-up direction in the marker frame (see screen_up_in_marker).
        Decides table vs wall and snaps the wall direction to the marker's +-x / +-y axes,
        with hysteresis so the model does not flip back and forth near 45 degrees."""
        # Nothing to do for "table" and "wall":
        if up_m is None or self.mount != "auto":
            # leave
            return
        # up_m[2] = how much the marker's normal points towards the top of the screen.
        # Table seen while holding the Pi tilted down by a (25..90 deg): up_m[2] = cos(a) ... about 0.4-0.9.
        # Wall seen with the Pi roughly level: about 0, and negative when looking down at it.
        # (Measured live, sheet on a table, Pi tilted ~60 deg down: 0.45-0.54.)
        # A wall seen while pointing the Pi up by more than ~24 deg would look like a table: set
        # "mount": "wall" in the manifest for such exhibits.
        # How much the marker points towards the top of the screen
        out = up_m[2]
        # Flat (= table) above 0.40; once flat, it stays flat until it falls below 0.30, so it does not jump back and forth
        self._flat = out > (0.30 if self._flat else 0.40)
        # The four possible directions on a wall: right, left, up, down
        cands = [(1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)]
        # How well does each of them fit to "up"?
        score = {c: c[0] * up_m[0] + c[1] * up_m[1] for c in cands}
        # The best one
        best = max(cands, key=score.get)
        # Change only if it is clearly better than the current one
        if score[best] > score[self._dir] + 0.25 * np.hypot(up_m[0], up_m[1]):
            # Use the new direction
            self._dir = best

    # ------------------------------------------------------------------------------------------------
    # _base(marker_size): the place where the foot of the model stands, as a matrix
    # ------------------------------------------------------------------------------------------------
    def _base(self, marker_size):
        """Placement of the model's base point in the marker frame (no scale, no spin)."""
        # Flat on a table?
        flat = self.mount == "table" or (self.mount == "auto" and self._flat)
        # Table:
        if flat:
            # the model simply stands on the marker
            place = np.eye(4)                        # stands out of the marker
        # Wall:
        else:
            # chosen direction (auto), or straight up
            dx, dy = self._dir if self.mount == "auto" else (0.0, 1.0)
            # Angle of this direction
            phi = np.arctan2(-dx, dy)                # turns marker +y onto (dx, dy)
            # model z (up) -> marker +y, base at the marker's bottom edge, then turned to the chosen
            # direction, pushed out of the wall so the model just touches it
            # Lay the model against the wall: turn it so that its "up" follows the wall, put its foot on the lower edge ...
            place = (_translate(0, 0, self.radius * self.size) @ _rot_z(phi)
                     # ... of the marker, turn it to the chosen direction, and pull it out of the wall by its own radius
                     @ _translate(0, -marker_size / 2, 0) @ _rot_x(-np.pi / 2))
        # Add the extra shift from the manifest
        return _translate(*self.offset) @ place

    # ------------------------------------------------------------------------------------------------
    # model_matrix(t, marker_size): the complete matrix of the model at the time t
    # ------------------------------------------------------------------------------------------------
    def model_matrix(self, t, marker_size):
        """4x4 transform: unit model -> marker frame (metres), at time t (s)."""
        # Size of the model
        s = self.size
        # Is the narration of this exhibit playing or paused?
        if self.audio_t is not None:            # narrating: the model turns with the audio clock (stops when paused)
            # Then use the time of the voice, so the model stops when the voice stops
            t = self.audio_t
        # Read from right to left: turn the model, make it the right size, put it on the marker
        return self._base(marker_size) @ np.diag([s, s, s, 1.0]) @ _rot_z(self.rotate + self.spin * t)

    # ------------------------------------------------------------------------------------------------
    # label_anchor(marker_size): the point where the name tag is attached
    # ------------------------------------------------------------------------------------------------
    def label_anchor(self, marker_size):
        """Point (marker frame, metres) just above the top of the model, for the name label."""
        # 1.3 x the model size above its foot
        return (self._base(marker_size) @ np.array([0, 0, self.size * 1.3, 1.0]))[:3]


# ----------------------------------------------------------------------------------------------------
# FUNCTION screen_up_in_marker(rvec): which direction of the marker points up on the screen?
# ----------------------------------------------------------------------------------------------------
def screen_up_in_marker(rvec):
    """The screen's up direction (camera -y) expressed in the marker frame, for Exhibit.update_up.
    rvec must be the pose in the screen's camera frame (after the view turn)."""
    # cv2 is loaded here, so that the web tool can use this file without waiting for it
    import cv2
    # Rotation of the marker as a matrix
    R = cv2.Rodrigues(np.asarray(rvec, float))[0]
    # "Up" for the camera is (0, -1, 0); the transposed matrix (.T) changes it to the axes of the marker
    return R.T @ np.array([0.0, -1.0, 0.0])


# ----------------------------------------------------------------------------------------------------
# CLASS ContentLibrary: all exhibits
# ----------------------------------------------------------------------------------------------------
class ContentLibrary:
    # ------------------------------------------------------------------------------------------------
    # __init__(root, spin_dps): reads all exhibits from the folder `root`
    # ------------------------------------------------------------------------------------------------
    def __init__(self, root, spin_dps=0.0):
        """spin_dps: turntable speed for exhibits whose own "spin_dps" is 0 (settings.conf SPIN_DPS)."""
        # Folder with all exhibits
        self.root = root
        # Table: marker ID -> Exhibit
        self.by_id = {}
        # List of problems
        self.errors = []
        # Every folder that has a manifest.json, in alphabetical order. (A folder without one, for example an untagged
        # exhibit with only untagged.json, is not found here and therefore not shown.)
        for mf in sorted(glob.glob(os.path.join(root, "*", "manifest.json"))):
            # Try ...
            try:
                # ... to open the description
                with open(mf, encoding="utf-8") as f:
                    # ... and to create the exhibit from it (this also loads the 3D model)
                    ex = Exhibit(os.path.dirname(mf), json.load(f), spin_dps)
                # Is this marker ID already used by another exhibit?
                if ex.marker_id in self.by_id:
                    # Then report it
                    self.errors.append(f"{mf}: marker {ex.marker_id} already used by {self.by_id[ex.marker_id].folder}")
                    # and leave this one out
                    continue
                # Store it
                self.by_id[ex.marker_id] = ex
            # Any error in this exhibit:
            except Exception as e:                      # a broken package must not stop the guide
                # report it and go on with the others
                self.errors.append(f"{mf}: {e}")

    # ------------------------------------------------------------------------------------------------
    # get(marker_id): the exhibit of a marker, or None
    # ------------------------------------------------------------------------------------------------
    def get(self, marker_id):
        # Look it up in the table
        return self.by_id.get(int(marker_id))

    # ------------------------------------------------------------------------------------------------
    # ids(): all marker IDs that have an exhibit
    # ------------------------------------------------------------------------------------------------
    def ids(self):
        # As a set, so that "is it in there?" is fast
        return set(self.by_id)


# ----------------------------------------------------------------------------------------------------
# FUNCTION load_obj(path, up): reads a 3D model
# An .obj file is text:  "v x y z" = a point,  "vn x y z" = a normal,  "f 1 2 3" = a face made of the points 1, 2, 3
# ----------------------------------------------------------------------------------------------------
def load_obj(path, up="y"):
    """Minimal Wavefront OBJ reader -> float32 array (N*3, 6): x y z nx ny nz per triangle corner.

    Uses the file's normals when present, else flat face normals. Polygons are fan-triangulated.
    The result is converted to z-up and normalised (largest dimension 1, centred, base at z = 0).
    """
    # Lists for points, normals and triangles
    V, N, tris = [], [], []
    # Open the file; strange characters are replaced instead of causing an error
    with open(path, encoding="utf-8", errors="replace") as f:
        # Line by line:
        for line in f:
            # split it at the spaces
            p = line.split()
            # Empty line:
            if not p:
                # skip it
                continue
            # A point:
            if p[0] == "v":
                # store its three coordinates
                V.append([float(x) for x in p[1:4]])
            # A normal:
            elif p[0] == "vn":
                # store its three numbers
                N.append([float(x) for x in p[1:4]])
            # A face:
            elif p[0] == "f":
                # list of its corners
                idx = []
                # Every corner looks like "5", "5/2" or "5/2/7" (point / texture / normal)
                for tok in p[1:]:
                    # Split it at the "/"
                    parts = tok.split("/")
                    # Number of the point
                    vi = int(parts[0])
                    # Number of the normal, if there is one
                    ni = int(parts[2]) if len(parts) > 2 and parts[2] else None
                    # Files count from 1, Python from 0; negative numbers count from the end
                    vi = vi - 1 if vi > 0 else len(V) + vi
                    # The same for the normal, if there is one:
                    if ni is not None:
                        # convert its number
                        ni = ni - 1 if ni > 0 else len(N) + ni
                    # Store the corner
                    idx.append((vi, ni))
                # A face can have more than 3 corners: cut it into triangles like a fan
                for k in range(1, len(idx) - 1):
                    # Triangle: first corner, corner k, corner k+1
                    tris.append((idx[0], idx[k], idx[k + 1]))
    # No triangle at all?
    if not tris:
        # Then this is not a usable model
        raise ValueError("no faces")
    # Points as an array
    V = np.array(V, np.float64)
    # Normals as an array (or an empty one)
    N = np.array(N, np.float64) if N else np.zeros((0, 3))
    # Triangles as an array: n triangles x 3 corners x 2 numbers
    T = np.array(tris, dtype=object)                   # (n, 3, 2): (vertex, normal) per corner
    # Only the point numbers
    vi = T[:, :, 0].astype(np.int64)
    # Only the normal numbers, -1 where there is none
    ni = np.array([[-1 if c is None else c for c in row] for row in T[:, :, 1]], np.int64)
    # Look up the coordinates of all corners at once (much faster than a loop)
    pts = V[vi]                                       # (n, 3, 3) -- vectorised: ~10x faster than a loop
    # Normal of every triangle: cross product of two of its edges
    fn = np.cross(pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0])
    # Make them 1 long (1e-12 avoids a division by zero)
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    # Use this normal for all three corners
    nrm = np.repeat(fn[:, None, :], 3, axis=1)
    # Which corners have a valid normal in the file?
    ok = (ni >= 0) & (ni < len(N))
    # If there are any:
    if ok.any():
        # use those (they make round surfaces look smooth)
        nrm[ok] = N[ni[ok]]
    # One row per corner: x y z nx ny nz
    out = np.concatenate([pts.reshape(-1, 3), nrm.reshape(-1, 3)], axis=1)
    # turn the file's up axis onto +z (rotations only, so normals turn the same way)
    # Rotation that turns the "up" axis of the file into our "up" (z). z: nothing to do
    rot = {"z": None,
           # y is up (most programs)
           "y": np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float),    # (x, y, z) -> (x, -z, y)
           # the model stands on its head (y)
           "-y": np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float),   # (x, y, z) -> (x, z, -y)
           # the model stands on its head (z)
           "-z": np.array([[1, 0, 0], [0, -1, 0], [0, 0, -1]], float)}.get(up)
    # Any other word in the manifest:
    if up not in ("z", "y", "-y", "-z"):
        # is an error
        raise ValueError(f"up must be y, z, -y or -z (got {up!r})")
    # If a turn is needed:
    if rot is not None:
        # turn the points
        out[:, :3] = out[:, :3] @ rot.T
        # turn the normals
        out[:, 3:] = out[:, 3:] @ rot.T
    # Smallest and largest x, y, z of the model
    lo, hi = out[:, :3].min(0), out[:, :3].max(0)
    # Move the middle to x = 0
    out[:, 0] -= (lo[0] + hi[0]) / 2
    # and to y = 0
    out[:, 1] -= (lo[1] + hi[1]) / 2
    # Put its foot on z = 0
    out[:, 2] -= lo[2]
    # Shrink or enlarge it so that the longest side is exactly 1
    out[:, :3] /= max(hi - lo)
    # 32-bit numbers for the GPU
    return out.astype(np.float32)


# ----------------------------------------------------------------------------------------------------
# FUNCTION _translate(x, y, z): matrix that moves something
# ----------------------------------------------------------------------------------------------------
def _translate(x, y, z):
    # Start with "do nothing"
    M = np.eye(4)
    # Shift in the right column
    M[:3, 3] = (x, y, z)
    # Return it
    return M


# ----------------------------------------------------------------------------------------------------
# FUNCTION _rot_x(a): matrix that turns around the x axis
# ----------------------------------------------------------------------------------------------------
def _rot_x(a):
    # Cosine and sine
    c, s = np.cos(a), np.sin(a)
    # Return the matrix
    return np.array([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1]], float)


# ----------------------------------------------------------------------------------------------------
# FUNCTION _rot_z(a): matrix that turns around the z axis
# ----------------------------------------------------------------------------------------------------
def _rot_z(a):
    # Cosine and sine
    c, s = np.cos(a), np.sin(a)
    # Return the matrix
    return np.array([[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], float)
