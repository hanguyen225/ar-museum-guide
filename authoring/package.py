"""WP3: exhibit content packages (shared by the guide app and the authoring tool).

One folder per exhibit:  content/<exhibit_id>/
    manifest.json    what this file describes (see FIELDS below)
    model.obj        optional 3D model (Wavefront OBJ, metres, marker frame)
    narration.aac    optional narration (AAC; any format ffmpeg reads also works)

Marker frame (same as tracker/pose.py): origin at the marker centre, x to the right,
y up along the printed marker, z out of the paper towards the camera. A model with
offset (0, 0, 0) stands on the marker.

No OpenCV/numpy here, so it can be used and tested on any PC.
"""
import json
import os
import re

CONTENT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "content")
MANIFEST = "manifest.json"
ID_RE = re.compile(r"^[a-z0-9_]{1,40}$")
ACTIONS = ("none", "spin", "pulse", "lift")   # 3D animation driven by the narration clock
MAX_MARKER_ID = 249                            # DICT_6X6_250

FIELDS = {
    "id": "folder name: lower case letters, digits, _",
    "marker_id": "ArUco id (DICT_6X6_250) printed next to the exhibit",
    "title": "short title shown on screen (ASCII: the TFT font has no accents)",
    "subtitle": "optional second line",
    "model": "optional OBJ file name in the folder",
    "model_transform": "{scale, offset [x,y,z] m, rotate_deg [x,y,z]}",
    "color": "[r,g,b] 0..1 for the model and outline",
    "narration": "optional audio file name in the folder",
    "cues": "[{t: seconds, text: caption, action: none|spin|pulse|lift}] sorted by t",
}


class PackageError(ValueError):
    pass


def default_manifest(exhibit_id, marker_id):
    return {
        "id": exhibit_id,
        "marker_id": marker_id,
        "title": exhibit_id.replace("_", " ").title(),
        "subtitle": "",
        "model": "",
        "model_transform": {"scale": 1.0, "offset": [0.0, 0.0, 0.0], "rotate_deg": [0.0, 0.0, 0.0]},
        "color": [0.1, 0.9, 1.0],
        "narration": "",
        "cues": [],
    }


def _vec(v, n, name):
    if not isinstance(v, (list, tuple)) or len(v) != n:
        raise PackageError(f"{name} must be a list of {n} numbers")
    try:
        return [float(x) for x in v]
    except (TypeError, ValueError):
        raise PackageError(f"{name} must be a list of {n} numbers") from None


def normalize(m, folder=None):
    """Check a manifest dict and return a clean copy (missing optional fields filled in).

    If `folder` is given, also check that the referenced files exist.
    """
    if not isinstance(m, dict):
        raise PackageError("manifest must be a JSON object")
    eid = str(m.get("id", ""))
    if not ID_RE.match(eid):
        raise PackageError(f"id {eid!r}: use 1-40 characters a-z, 0-9, _")
    try:
        mid = int(m.get("marker_id"))
    except (TypeError, ValueError):
        raise PackageError("marker_id must be a number") from None
    if not 0 <= mid <= MAX_MARKER_ID:
        raise PackageError(f"marker_id must be 0..{MAX_MARKER_ID}")
    out = default_manifest(eid, mid)
    out["title"] = str(m.get("title") or out["title"])[:60]
    out["subtitle"] = str(m.get("subtitle") or "")[:80]
    out["model"] = str(m.get("model") or "")
    out["narration"] = str(m.get("narration") or "")
    tr = m.get("model_transform") or {}
    try:
        scale = float(tr.get("scale", 1.0))
    except (TypeError, ValueError):
        raise PackageError("model_transform.scale must be a number") from None
    if scale <= 0:
        raise PackageError("model_transform.scale must be > 0")
    out["model_transform"] = {"scale": scale,
                              "offset": _vec(tr.get("offset", [0, 0, 0]), 3, "offset"),
                              "rotate_deg": _vec(tr.get("rotate_deg", [0, 0, 0]), 3, "rotate_deg")}
    out["color"] = [min(1.0, max(0.0, c)) for c in _vec(m.get("color", out["color"]), 3, "color")]
    cues = []
    for i, c in enumerate(m.get("cues") or []):
        try:
            t = float(c["t"])
        except (KeyError, TypeError, ValueError):
            raise PackageError(f"cue {i + 1}: t must be a number of seconds") from None
        if t < 0:
            raise PackageError(f"cue {i + 1}: t must be >= 0")
        act = str(c.get("action") or "none")
        if act not in ACTIONS:
            raise PackageError(f"cue {i + 1}: action must be one of {', '.join(ACTIONS)}")
        cues.append({"t": round(t, 3), "text": str(c.get("text") or ""), "action": act})
    out["cues"] = sorted(cues, key=lambda c: c["t"])
    if folder is not None:
        for key in ("model", "narration"):
            name = out[key]
            if name and (os.path.basename(name) != name or not os.path.isfile(os.path.join(folder, name))):
                raise PackageError(f"{key} file {name!r} not found in {eid}/")
    return out


def load(folder):
    with open(os.path.join(folder, MANIFEST), encoding="utf-8") as f:
        try:
            m = json.load(f)
        except json.JSONDecodeError as e:
            raise PackageError(f"{MANIFEST}: {e}") from None
    m = normalize(m, folder)
    if m["id"] != os.path.basename(os.path.normpath(folder)):
        raise PackageError(f"id {m['id']!r} does not match folder name")
    m["folder"] = os.path.abspath(folder)
    return m


def save(folder, m):
    m = normalize(m, folder)
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, MANIFEST + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(m, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, os.path.join(folder, MANIFEST))
    return m


def load_all(content_dir=CONTENT_DIR, strict=False):
    """All packages as {marker_id: manifest}. Broken packages are skipped (and reported)
    unless strict=True. Two packages on the same marker is always an error."""
    out, errors = {}, []
    if not os.path.isdir(content_dir):
        return out, errors
    for name in sorted(os.listdir(content_dir)):
        folder = os.path.join(content_dir, name)
        if not os.path.isfile(os.path.join(folder, MANIFEST)):
            continue
        try:
            m = load(folder)
        except (OSError, PackageError) as e:
            if strict:
                raise
            errors.append(f"{name}: {e}")
            continue
        if m["marker_id"] in out:
            raise PackageError(f"marker {m['marker_id']} used by both {out[m['marker_id']]['id']} and {m['id']}")
        out[m["marker_id"]] = m
    return out, errors


def cue_at(cues, t):
    """Index of the cue active at narration time t (the last one with cue.t <= t), or -1."""
    lo, hi = 0, len(cues)
    while lo < hi:
        mid = (lo + hi) // 2
        if cues[mid]["t"] <= t:
            lo = mid + 1
        else:
            hi = mid
    return lo - 1
