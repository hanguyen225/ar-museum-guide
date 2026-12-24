#!/usr/bin/env python3
# ====================================================================================================
# FILE: authoring/server.py  -  THE WEB TOOL (server part): change exhibits in a browser, without programming
#
# It runs on the Pi and waits for requests from a browser. The page itself is web/index.html.
# A request has a method and an address:
#   GET     "give me something"      GET  /api/exhibits              list of all exhibits
#   PUT     "save something"         PUT  /api/exhibit/<folder>      save the settings of one exhibit
#   DELETE  "remove something"       PUT  /api/volume                change the loudness
# Answers have a number: 200 = OK, 400 = wrong input, 403 = not allowed, 404 = not found, 500 = error on our side.
# After every change the file content/.changed gets a new time; the running guide notices that and loads everything again.
# ====================================================================================================
"""Step 5: authoring tool. A small web app served by the Pi: curators create and edit exhibit
packages (content/<folder>/manifest.json + model.obj + narration.m4a) from a browser, without code.

  python3 authoring/server.py                 # then open http://<pi-address>:8000/
  python3 authoring/server.py --port 8000 --token SECRET   # optional: require ?token=SECRET

Standard library only (http.server), so nothing has to be installed on the Pi. What it does:
  - list / create / edit / delete (moves to content/.trash) exhibit packages
  - upload an OBJ model (checked with the same loader the guide uses)
  - upload narration audio in any format FFmpeg reads -> converted to AAC (narration.m4a)
  - cue editor: captions at times in the narration (set while listening in the browser)
  - preview: the exhibit rendered on a synthetic marker by the real renderer (renderer/content_preview.py)
  - printable marker PNG for the chosen ID
  - volume slider: writes VOLUME_PERCENT into settings.conf, the running guide follows in ~2 s
  - every save touches content/.changed -> the running AR guide reloads the content in ~5 s (13 exhibits, Pi 4)
"""
# argparse: reads the options typed after the program name, such as --seconds 30
import argparse
# json: reads and writes JSON text (the manifest.json files)
import json
# os: files, folders, paths and environment variables
import os
# re: regular expressions, to search text by a pattern
import re
# shutil: copies, moves and deletes files and folders
import shutil
# subprocess: starts other programs (aplay, ffmpeg, ...) and reads what they print
import subprocess
# sys: things about the running Python itself (program arguments, import path, exit)
import sys
# tempfile: temporary files and folders
import tempfile
# threading: runs several jobs at the same time inside one program
import threading
# time: clocks and waiting
import time
# urllib.parse: takes web addresses apart
import urllib.parse
# The web server that is built into Python; "Threading" = several requests at the same time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Folder of this file
HERE = os.path.dirname(os.path.abspath(__file__))
# Project folder
ROOT = os.path.abspath(os.path.join(HERE, ".."))
# Let Python find the files in renderer/
sys.path.insert(0, os.path.join(ROOT, "renderer"))
# Reads and writes settings.conf
import settings  # noqa: E402
# The same exhibit loader as the guide, so the check here is the same as there
from content import Exhibit, load_obj  # noqa: E402

# Folder with all exhibits
CONTENT = os.path.join(ROOT, "content")
# Rule for folder names: small letters, digits, - and _, at most 40 characters. This also stops names like "../.."
SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
# Biggest file that is accepted: 60 MB
MAX_UPLOAD = 60 * 1024 * 1024
# Allowed values for the placement of a model
MOUNTS = ("auto", "table", "wall")
# Optional password for the web tool (None = no password)
TOKEN = None
# Lock, so that two requests cannot write settings.conf at the same time
SETTINGS_LOCK = threading.Lock()


# ----------------------------------------------------------------------------------------------------
# FUNCTION touch_changed(): tells the running guide "something has changed"
# ----------------------------------------------------------------------------------------------------
def touch_changed():
    # Open the small file content/.changed
    with open(os.path.join(CONTENT, ".changed"), "w") as f:
        # and write the current time into it
        f.write(str(time.time()))


# ----------------------------------------------------------------------------------------------------
# FUNCTION read_manifest(folder): reads the manifest.json of one exhibit
# ----------------------------------------------------------------------------------------------------
def read_manifest(folder):
    # Open it
    with open(os.path.join(CONTENT, folder, "manifest.json"), encoding="utf-8") as f:
        # JSON text -> Python dictionary
        return json.load(f)


# ----------------------------------------------------------------------------------------------------
# FUNCTION list_exhibits(): list of all exhibits for the left side of the page
# ----------------------------------------------------------------------------------------------------
def list_exhibits():
    # Empty list
    out = []
    # Every folder in content/, in alphabetical order
    for folder in sorted(os.listdir(CONTENT)):
        # Path of its description
        mf = os.path.join(CONTENT, folder, "manifest.json")
        # Hidden folder, or no description?
        if folder.startswith(".") or not os.path.isfile(mf):
            # Skip it
            continue
        # Start the entry with the folder name
        item = {"folder": folder}
        # Try ...
        try:
            # ... to read the description
            m = read_manifest(folder)
            # Add marker ID, title,
            item.update(marker_id=m.get("marker_id"), title=m.get("title", ""),
                        # "has a sound?" and the number of captions
                        has_audio=bool(m.get("narration")), cues=len(m.get("cues", [])))
            # Load the exhibit completely, exactly like the guide would do
            Exhibit(os.path.join(CONTENT, folder), m)          # same check as the guide
            # No error: it is fine
            item["ok"] = True
        # An error:
        except Exception as e:
            # remember its text, the page shows it in red
            item.update(ok=False, error=str(e))
        # Add the entry
        out.append(item)
    # Return the list
    return out


# ----------------------------------------------------------------------------------------------------
# FUNCTION validate(folder, m): checks everything that comes from the browser and makes a clean manifest
# ----------------------------------------------------------------------------------------------------
def validate(folder, m):
    """Clean a manifest coming from the browser. Raises ValueError with a readable message."""
    # Start empty, so only known fields get in
    clean = {}
    # Try ...
    try:
        # ... to read the marker ID as a number
        clean["marker_id"] = int(m["marker_id"])
    # Missing or not a number:
    except (KeyError, TypeError, ValueError):
        # error message
        raise ValueError("marker ID must be a number")
    # Is it one of the 250 markers of our family?
    if not 0 <= clean["marker_id"] <= 249:
        # error message if not
        raise ValueError("marker ID must be 0-249 (DICT_6X6_250)")
    # Look at all other exhibits:
    for other in list_exhibits():
        # does one of them use the same marker?
        if other["folder"] != folder and other.get("marker_id") == clean["marker_id"]:
            # error message
            raise ValueError(f"marker {clean['marker_id']} is already used by '{other['folder']}'")
    # Title: at most 60 characters; empty = "Exhibit <number>"
    clean["title"] = str(m.get("title", "")).strip()[:60] or f"Exhibit {clean['marker_id']}"
    # Second line: at most 80 characters
    clean["info"] = str(m.get("info", "")).strip()[:80]
    # The model file always has this name
    clean["model"] = "model.obj"
    # "Up" direction of the model; unknown = y
    clean["up"] = m.get("up") if m.get("up") in ("y", "z", "-y", "-z") else "y"
    # Size in millimetres
    clean["size_mm"] = float(m.get("size_mm", 50))
    # Not between 5 and 500?
    if not 5 <= clean["size_mm"] <= 500:
        # error message
        raise ValueError("size must be 5-500 mm")
    # Placement; unknown = table
    clean["mount"] = m.get("mount") if m.get("mount") in MOUNTS else "table"
    # Shift
    off = m.get("offset_mm", [0, 0, 0])
    # Exactly three numbers; missing ones become 0
    clean["offset_mm"] = [float(x) for x in (list(off) + [0, 0, 0])[:3]]
    # Extra turn in degrees
    clean["rotate_deg"] = float(m.get("rotate_deg", 0))
    # Turning speed in degrees per second
    clean["spin_dps"] = float(m.get("spin_dps", 0))
    # Colour
    col = m.get("color", [0.8, 0.8, 0.8])
    # Exactly three numbers, each between 0 and 1
    clean["color"] = [min(max(float(c), 0.0), 1.0) for c in (list(col) + [0.8] * 3)[:3]]
    # Folder of the exhibit
    d = os.path.join(CONTENT, folder)
    # Is there a 3D model?
    if not os.path.isfile(os.path.join(d, "model.obj")):
        # error message if not
        raise ValueError("upload a model (.obj) first")
    # Sound: only if the file is there
    clean["narration"] = "narration.m4a" if os.path.isfile(os.path.join(d, "narration.m4a")) else None
    # Captions:
    cues = []
    # for each:
    for c in m.get("cues", []):
        # its text without spaces at both ends
        text = str(c.get("text", "")).strip()
        # Not empty?
        if text:
            # Keep it: time not below 0, two decimals; text at most 200 characters
            cues.append({"t": round(max(0.0, float(c.get("t", 0))), 2), "text": text[:200]})
    # Sort them by time
    clean["cues"] = sorted(cues, key=lambda c: c["t"])
    # Return the clean manifest
    return clean


# ----------------------------------------------------------------------------------------------------
# FUNCTION audio_duration(path): length of a sound file in seconds
# ----------------------------------------------------------------------------------------------------
def audio_duration(path):
    # Ask the program ffprobe
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    # Try ...
    try:
        # ... to read its answer as a number
        return float(r.stdout.strip())
    # Not a number:
    except ValueError:
        # unknown
        return None


# ----------------------------------------------------------------------------------------------------
# CLASS Handler: answers the requests. A new object is made for every request.
# ----------------------------------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    # Name that is sent in the answer
    server_version = "ARGuideAuthoring/1.0"

    # ---- helpers ----------------------------------------------------------------------------
    # ------------------------------------------------------------------------------------------------
    # _send(code, body, ctype): sends an answer. code = number (200 = OK), body = content, ctype = kind of content
    # ------------------------------------------------------------------------------------------------
    def _send(self, code, body=b"", ctype="application/json"):
        # A dictionary or a list?
        if isinstance(body, (dict, list)):
            # Turn it into JSON text
            body = json.dumps(body).encode()
        # A text?
        elif isinstance(body, str):
            # Turn it into bytes
            body = body.encode()
        # Send the number
        self.send_response(code)
        # the kind of content
        self.send_header("Content-Type", ctype)
        # its length
        self.send_header("Content-Length", str(len(body)))
        # "do not keep a copy", so the browser always shows the newest state
        self.send_header("Cache-Control", "no-store")
        # end of the header
        self.end_headers()
        # Send the content
        self.wfile.write(body)

    # ------------------------------------------------------------------------------------------------
    # _err(code, msg): sends an error message
    # ------------------------------------------------------------------------------------------------
    def _err(self, code, msg):
        # As JSON: {"error": "..."}
        self._send(code, {"error": msg})

    # ------------------------------------------------------------------------------------------------
    # _body(): reads what the browser has sent
    # ------------------------------------------------------------------------------------------------
    def _body(self):
        # How many bytes will come?
        n = int(self.headers.get("Content-Length", 0))
        # Too many?
        if n > MAX_UPLOAD:
            # error message
            raise ValueError(f"file too large (max {MAX_UPLOAD // 2**20} MB)")
        # Read exactly this many
        return self.rfile.read(n)

    # ------------------------------------------------------------------------------------------------
    # _route(): takes the address apart
    # Out: (parts of the path, options after "?", the whole address); three times None if the password is wrong
    # ------------------------------------------------------------------------------------------------
    def _route(self):
        # Split the address
        u = urllib.parse.urlparse(self.path)
        # Options after the "?"
        q = urllib.parse.parse_qs(u.query)
        # Is a password set, and is it missing or wrong?
        if TOKEN and q.get("token", [""])[0] != TOKEN and self.headers.get("X-Token") != TOKEN:
            # Refuse
            self._err(403, "token required")
            # and tell the caller to stop
            return None, None, None
        # "/api/exhibit/abc" -> ["api", "exhibit", "abc"]
        parts = [urllib.parse.unquote(p) for p in u.path.strip("/").split("/") if p]
        # Return the parts
        return parts, q, u

    # ------------------------------------------------------------------------------------------------
    # _folder(name): checks a folder name from the browser
    # ------------------------------------------------------------------------------------------------
    def _folder(self, name):
        # Does it follow the rule SLUG?
        if not SLUG.match(name or ""):
            # error message if not
            raise ValueError("folder name: lowercase letters, digits, - and _ only (max 40)")
        # Return the name
        return name

    # ------------------------------------------------------------------------------------------------
    # log_message(): Python calls this for every request
    # ------------------------------------------------------------------------------------------------
    def log_message(self, fmt, *args):
        # Print one line
        sys.stdout.write("[authoring] " + (fmt % args) + "\n")
        # immediately
        sys.stdout.flush()

    # ---- GET ---------------------------------------------------------------------------------
    # ------------------------------------------------------------------------------------------------
    # do_GET(): the browser wants to have something
    # ------------------------------------------------------------------------------------------------
    def do_GET(self):
        # Take the address apart
        parts, q, _ = self._route()
        # Wrong password:
        if parts is None:
            # stop
            return
        # Try:
        try:
            # only "/":
            if not parts:
                # open the page
                with open(os.path.join(HERE, "web", "index.html"), "rb") as f:
                    # and send it
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            # "/api/exhibits":
            if parts == ["api", "exhibits"]:
                # send the list
                return self._send(200, list_exhibits())
            # "/api/volume":
            if parts == ["api", "volume"]:
                # send the loudness from settings.conf
                return self._send(200, {"volume": settings.get("VOLUME_PERCENT")})
            # "/api/marker/17.png":
            if len(parts) == 3 and parts[:2] == ["api", "marker"]:
                # make the picture of this marker
                return self._marker_png(int(parts[2].split(".")[0]))
            # "/api/exhibit/<folder>...":
            if len(parts) >= 3 and parts[:2] == ["api", "exhibit"]:
                # check the folder name
                folder = self._folder(parts[2])
                # its path
                d = os.path.join(CONTENT, folder)
                # nothing after the folder name:
                if len(parts) == 3:
                    # read the manifest
                    m = read_manifest(folder)
                    # add the length of the sound (only for the page, it is not saved)
                    m["_duration"] = audio_duration(os.path.join(d, "narration.m4a")) if m.get("narration") else None
                    # send it
                    return self._send(200, m)
                # ".../preview.jpg":
                if parts[3] == "preview.jpg":
                    # make a preview picture
                    return self._preview(folder)
                # ".../narration.m4a" or ".../model.obj":
                if parts[3] in ("narration.m4a", "model.obj"):
                    # path of this file
                    p = os.path.join(d, parts[3])
                    # not there?
                    if not os.path.isfile(p):
                        # error 404
                        return self._err(404, "not found")
                    # open it
                    with open(p, "rb") as f:
                        # and send it
                        return self._send(200, f.read(), "audio/mp4" if p.endswith("m4a") else "text/plain")
            # Any other address: not found
            self._err(404, "not found")
        # A file was missing:
        except FileNotFoundError:
            # error 404
            self._err(404, "not found")
        # Wrong input:
        except ValueError as e:
            # error 400 with the text
            self._err(400, str(e))

    # ------------------------------------------------------------------------------------------------
    # _marker_png(mid): a printable picture of one marker
    # ------------------------------------------------------------------------------------------------
    def _marker_png(self, mid):
        # OpenCV is loaded only when it is needed
        import cv2
        # numpy too
        import numpy as np
        # Valid ID?
        if not 0 <= mid <= 249:
            # error if not
            return self._err(400, "marker ID must be 0-249")
        # Our marker family
        dic = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_6X6_250)
        # Side length in pixels
        px = 591                                          # 50 mm at 300 dpi (same as docs/markers_A4.pdf)
        # Draw the marker
        mk = cv2.aruco.generateImageMarker(dic, mid, px, borderBits=1)
        # White page around it
        page = np.full((px + 140, px + 120), 255, np.uint8)
        # Copy the marker onto it
        page[60:60 + px, 60:60 + px] = mk
        # Write the ID below
        cv2.putText(page, f"ID {mid}  (print at 300 dpi = 50 mm)", (20, px + 110), cv2.FONT_HERSHEY_SIMPLEX,
                    0.6, 0, 1, cv2.LINE_AA)
        # Convert it to a PNG file in memory
        ok, png = cv2.imencode(".png", page)
        # Send it
        self._send(200, png.tobytes(), "image/png")

    # ------------------------------------------------------------------------------------------------
    # _preview(folder): picture of the exhibit, made by the real renderer
    # ------------------------------------------------------------------------------------------------
    def _preview(self, folder):
        # Read the manifest
        m = read_manifest(folder)
        # A temporary folder
        tmp = tempfile.mkdtemp()
        # Try:
        try:
            # put a link to this one exhibit into it, so that only this one is drawn
            os.symlink(os.path.join(CONTENT, folder), os.path.join(tmp, folder))
            # File for the picture
            out = os.path.join(tmp, "preview.jpg")
            # The command: run content_preview.py with this folder
            cmd = [sys.executable, os.path.join(ROOT, "renderer", "content_preview.py"), "--content", tmp, "--out", out]
            # Everything except "wall":
            if m.get("mount", "table") != "wall":
                # show it lying on a table
                cmd.append("--table")
            # Run it, for at most 60 seconds
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            # No picture?
            if not os.path.isfile(out):
                # send the end of its error message
                return self._err(500, "preview failed: " + (r.stderr or r.stdout)[-400:])
            # Open the picture
            with open(out, "rb") as f:
                # and send it
                self._send(200, f.read(), "image/jpeg")
        # In any case:
        finally:
            # delete the temporary folder
            shutil.rmtree(tmp, ignore_errors=True)

    # ---- PUT / DELETE ------------------------------------------------------------------------
    # ------------------------------------------------------------------------------------------------
    # do_PUT(): the browser wants to save something
    # ------------------------------------------------------------------------------------------------
    def do_PUT(self):
        # Take the address apart
        parts, q, _ = self._route()
        # Wrong password:
        if parts is None:
            # stop
            return
        # Try:
        try:
            # "/api/volume":
            if parts == ["api", "volume"]:
                # read the content, for example {"volume": 60}
                body = json.loads(self._body() or b"{}")
                # take the number out
                v = body.get("volume") if isinstance(body, dict) else None
                # Really a number?
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    # error message if not
                    raise ValueError("volume must be a number from 0 to 100")
                # Only one request at a time:
                with SETTINGS_LOCK:
                    # write it into settings.conf (this also checks 0 to 100)
                    settings.save("VOLUME_PERCENT", v)
                # Answer with the value that is valid now
                return self._send(200, {"ok": True, "volume": settings.get("VOLUME_PERCENT")})
            # Not "/api/exhibit/...":
            if len(parts) < 3 or parts[:2] != ["api", "exhibit"]:
                # not found
                return self._err(404, "not found")
            # Check the folder name
            folder = self._folder(parts[2])
            # Its path
            d = os.path.join(CONTENT, folder)
            # "/api/exhibit/<folder>" = save the settings
            if len(parts) == 3:                                   # manifest
                # Check and clean them
                m = validate(folder, json.loads(self._body() or b"{}"))
                # Open manifest.json
                with open(os.path.join(d, "manifest.json"), "w", encoding="utf-8") as f:
                    # and write it
                    json.dump(m, f, indent=2)
                # Tell the guide
                touch_changed()
                # Answer with the clean settings
                return self._send(200, {"ok": True, "manifest": m})
            # For uploads: create the folder if it is new
            os.makedirs(d, exist_ok=True)
            # ".../model" = a 3D model
            if parts[3] == "model":
                # Read the file
                data = self._body()
                # First save it under a temporary name
                tmp = os.path.join(d, ".upload.obj")
                # Open this file
                with open(tmp, "wb") as f:
                    # and write the data
                    f.write(data)
                # Try ...
                try:
                    # ... to load it like the guide does
                    tris = load_obj(tmp, q.get("up", ["y"])[0])
                # Not usable:
                except Exception as e:
                    # delete it
                    os.remove(tmp)
                    # error message; the old model is still there
                    raise ValueError(f"not a usable OBJ model: {e}")
                # Fine: replace the old model
                os.replace(tmp, os.path.join(d, "model.obj"))
                # Tell the guide
                touch_changed()
                # Answer with the number of triangles
                return self._send(200, {"ok": True, "triangles": len(tris) // 3})
            # ".../audio" = a sound
            if parts[3] == "audio":
                # Read the file
                data = self._body()
                # Save it under a temporary name
                src = os.path.join(d, ".upload_audio")
                # Open this file
                with open(src, "wb") as f:
                    # and write the data
                    f.write(data)
                # Name for the converted sound
                out = os.path.join(d, ".narration_new.m4a")
                # Convert it with ffmpeg: one channel, 48,000 samples per second,
                r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", src, "-vn", "-ac", "1", "-ar", "48000",
                                    # format AAC with 64 kbit/s
                                    "-c:a", "aac", "-b:a", "64k", out], capture_output=True, text=True)
                # Delete the uploaded original
                os.remove(src)
                # Did it work?
                if r.returncode != 0 or not os.path.isfile(out):
                    # error message if not; the old sound is still there
                    raise ValueError("cannot read this audio file: " + r.stderr[-300:])
                # Replace the old sound
                os.replace(out, os.path.join(d, "narration.m4a"))
                # The manifest
                mf = os.path.join(d, "manifest.json")
                # Does it exist already?
                if os.path.isfile(mf):                            # keep the manifest pointing at it
                    # read it
                    m = read_manifest(folder)
                    # enter the sound
                    m["narration"] = "narration.m4a"
                    # remove an old remark about the sound
                    m.pop("narration_note", None)
                    # open it
                    with open(mf, "w", encoding="utf-8") as f:
                        # save it
                        json.dump(m, f, indent=2)
                    # tell the guide
                    touch_changed()
                # Answer with the length
                return self._send(200, {"ok": True, "duration": audio_duration(os.path.join(d, "narration.m4a"))})
            # Any other address: not found
            self._err(404, "not found")
        # Wrong input:
        except (ValueError, json.JSONDecodeError) as e:
            # error 400 with the text
            self._err(400, str(e))
        # Problem while writing, for example a full SD card:
        except OSError as e:
            # error 500
            self._err(500, f"cannot save: {e}")

    # ------------------------------------------------------------------------------------------------
    # do_DELETE(): remove an exhibit. It is only MOVED to content/.trash, so it can be brought back.
    # ------------------------------------------------------------------------------------------------
    def do_DELETE(self):
        # Take the address apart
        parts, q, _ = self._route()
        # Wrong password:
        if parts is None:
            # stop
            return
        # Try:
        try:
            # Not "/api/exhibit/<folder>"?
            if len(parts) != 3 or parts[:2] != ["api", "exhibit"]:
                # not found
                return self._err(404, "not found")
            # Check the folder name
            folder = self._folder(parts[2])
            # Folder for deleted exhibits
            trash = os.path.join(CONTENT, ".trash")
            # Create it if necessary
            os.makedirs(trash, exist_ok=True)
            # Move the exhibit there, with date and time in its new name
            shutil.move(os.path.join(CONTENT, folder), os.path.join(trash, f"{folder}-{time.strftime('%Y%m%d-%H%M%S')}"))
            # Tell the guide
            touch_changed()
            # Answer OK
            self._send(200, {"ok": True, "moved_to": ".trash"})
        # Error:
        except (ValueError, FileNotFoundError) as e:
            # error 400
            self._err(400, str(e))


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: starts the server
# ----------------------------------------------------------------------------------------------------
def main():
    # We will change the variable TOKEN from above
    global TOKEN
    # Options:
    ap = argparse.ArgumentParser()
    # port number (8000)
    ap.add_argument("--port", type=int, default=8000)
    # password, also possible through an environment variable
    ap.add_argument("--token", default=os.environ.get("AUTHORING_TOKEN"))
    # Read the options
    a = ap.parse_args()
    # Remember the password
    TOKEN = a.token
    # Create the folder for the exhibits if necessary
    os.makedirs(CONTENT, exist_ok=True)
    # Create the server; 0.0.0.0 = reachable from every device in the network
    srv = ThreadingHTTPServer(("0.0.0.0", a.port), Handler)
    # Print the address
    print(f"authoring tool on http://0.0.0.0:{a.port}/  (content: {CONTENT})", flush=True)
    # Try:
    try:
        # wait for requests, for ever
        srv.serve_forever()
    # Ctrl+C:
    except KeyboardInterrupt:
        # end quietly
        pass


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
