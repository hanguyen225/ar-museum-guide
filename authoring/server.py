#!/usr/bin/env python3
"""WP3: content authoring tool. A small web app served by the Pi (Python standard library only,
plus ffmpeg for audio and OpenCV for marker images, both already on the Pi).

A curator opens  http://pi4.local:8090/  on a laptop or phone on the same network and can:
  - create an exhibit: pick its marker id (checked: one exhibit per marker)
  - print that marker
  - upload a 3D model (.obj) and place it on the marker with a live 3D preview
  - upload a narration (any audio format, converted to AAC) or generate it from the caption texts
  - write the captions and set each cue time while listening (button "cue at current time")
  - save: writes content/<id>/manifest.json, the guide picks it up at its next start
No code is touched. Deleting moves the folder to content/.trash/.

  python3 authoring/server.py              # port 8090
  python3 authoring/server.py --port 8091 --content /path/to/content

No login: run it only on the museum's own network.
"""
import argparse
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "renderer"))
import package as P  # noqa: E402
import tts_narration  # noqa: E402

MAX_UPLOAD = 50 * 1024 * 1024
STATIC = os.path.join(HERE, "static")
mimetypes.add_type("audio/aac", ".aac")
mimetypes.add_type("text/plain", ".obj")


class Store:
    def __init__(self, content_dir):
        self.dir = os.path.abspath(content_dir)
        os.makedirs(self.dir, exist_ok=True)

    def folder(self, eid):
        if not P.ID_RE.match(eid):
            raise P.PackageError("bad exhibit id")
        return os.path.join(self.dir, eid)

    def list(self):
        out, errors = [], []
        for name in sorted(os.listdir(self.dir)):
            f = os.path.join(self.dir, name)
            if os.path.isfile(os.path.join(f, P.MANIFEST)):
                try:
                    m = P.load(f)
                    m.pop("folder")
                    out.append(m)
                except (OSError, P.PackageError) as e:
                    errors.append(f"{name}: {e}")
        return out, errors

    def get(self, eid):
        m = P.load(self.folder(eid))
        m.pop("folder")
        return m

    def save(self, eid, m):
        m = dict(m, id=eid)
        clean = P.normalize(m)
        for other in self.list()[0]:
            if other["id"] != eid and other["marker_id"] == clean["marker_id"]:
                raise P.PackageError(f"marker {clean['marker_id']} is already used by {other['id']}")
        return P.save(self.folder(eid), clean)

    def delete(self, eid):
        f = self.folder(eid)
        if not os.path.isdir(f):
            raise P.PackageError("no such exhibit")
        trash = os.path.join(self.dir, ".trash")
        os.makedirs(trash, exist_ok=True)
        shutil.move(f, os.path.join(trash, f"{eid}-{time.strftime('%Y%m%d-%H%M%S')}"))

    def put_model(self, eid, data):
        from objmodel import load_obj        # numpy; only needed here
        m = self.get(eid)
        with tempfile.NamedTemporaryFile("wb", suffix=".obj", delete=False) as t:
            t.write(data)
        try:
            try:
                tris = len(load_obj(t.name)) // 3
            except (ValueError, IndexError) as e:
                raise P.PackageError("not a usable OBJ file: " + str(e).split(": ", 1)[-1]) from None
            shutil.move(t.name, os.path.join(self.folder(eid), "model.obj"))
        finally:
            if os.path.exists(t.name):
                os.unlink(t.name)
        m["model"] = "model.obj"
        return self.save(eid, m), f"model: {tris} triangles"

    def put_audio(self, eid, data, name):
        m = self.get(eid)
        ext = os.path.splitext(name)[1].lower() or ".bin"
        with tempfile.NamedTemporaryFile("wb", suffix=ext, delete=False) as t:
            t.write(data)
        try:
            out = os.path.join(self.folder(eid), "narration.aac")
            r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", t.name, "-vn", "-ac", "1",
                                "-c:a", "aac", "-b:a", "64k", "-f", "adts", out], capture_output=True, text=True)
            if r.returncode:
                raise P.PackageError("ffmpeg could not read this audio file: " + r.stderr.strip()[-200:])
        finally:
            os.unlink(t.name)
        m["narration"] = "narration.aac"
        return self.save(eid, m), "narration converted to AAC"

    def tts(self, eid, voice, speed):
        dur, cues = tts_narration.make(self.folder(eid), voice=voice, speed=speed)
        return self.get(eid), f"narration generated: {dur:.1f} s, {len(cues)} cues timed"


def marker_png(mid, px=600):
    import cv2                              # only needed for marker printing
    sys.path.insert(0, os.path.join(HERE, "..", "calib"))
    import board as B
    img = cv2.aruco.generateImageMarker(B.dictionary(), mid, px)
    img = cv2.copyMakeBorder(img, px // 6, px // 6 + 60, px // 6, px // 6, cv2.BORDER_CONSTANT, value=255)
    cv2.putText(img, f"DICT_{B.DICT_NAME}  id {mid}  - print at 30 mm", (px // 6, img.shape[0] - 40),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, 0, 2)
    return cv2.imencode(".png", img)[1].tobytes()


def make_handler(store):
    class H(BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % a))

        def _send(self, code, body, ctype="application/json"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode()
            elif isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _file(self, path):
            if not os.path.isfile(path):
                return self._send(404, {"error": "not found"})
            with open(path, "rb") as f:
                self._send(200, f.read(), mimetypes.guess_type(path)[0] or "application/octet-stream")

        def _body(self):
            n = int(self.headers.get("Content-Length", 0))
            if n > MAX_UPLOAD:
                raise P.PackageError(f"file too big (limit {MAX_UPLOAD // 2 ** 20} MB)")
            return self.rfile.read(n)

        def _route(self, method):
            u = urlparse(self.path)
            parts = [p for p in u.path.split("/") if p]
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            try:
                if method == "GET" and not parts:
                    return self._file(os.path.join(STATIC, "index.html"))
                if method == "GET" and parts[0] == "static" and len(parts) == 2:
                    return self._file(os.path.join(STATIC, os.path.basename(parts[1])))
                if method == "GET" and parts[0] == "content" and len(parts) == 3:
                    return self._file(os.path.join(store.folder(parts[1]), os.path.basename(parts[2])))
                if method == "GET" and parts[:2] == ["api", "marker"] and len(parts) == 3:
                    mid = int(re.sub(r"\.png$", "", parts[2]))
                    if not 0 <= mid <= P.MAX_MARKER_ID:
                        raise P.PackageError("marker id out of range")
                    return self._send(200, marker_png(mid), "image/png")
                if parts[:2] != ["api", "exhibits"]:
                    return self._send(404, {"error": "not found"})
                if len(parts) == 2 and method == "GET":
                    items, errors = store.list()
                    return self._send(200, {"exhibits": items, "errors": errors, "actions": P.ACTIONS})
                eid = parts[2]
                if len(parts) == 3:
                    if method == "GET":
                        return self._send(200, store.get(eid))
                    if method == "PUT":
                        return self._send(200, {"exhibit": store.save(eid, json.loads(self._body() or b"{}")),
                                                "message": "saved"})
                    if method == "DELETE":
                        store.delete(eid)
                        return self._send(200, {"message": f"{eid} moved to content/.trash"})
                if len(parts) == 4 and method == "POST":
                    if parts[3] == "model":
                        m, msg = store.put_model(eid, self._body())
                    elif parts[3] == "narration":
                        m, msg = store.put_audio(eid, self._body(), q.get("name", "audio"))
                    elif parts[3] == "tts":
                        opts = json.loads(self._body() or b"{}")
                        m, msg = store.tts(eid, str(opts.get("voice") or "en"), int(opts.get("speed") or 150))
                    else:
                        return self._send(404, {"error": "not found"})
                    return self._send(200, {"exhibit": m, "message": msg})
                return self._send(405, {"error": "method not allowed"})
            except (P.PackageError, ValueError, json.JSONDecodeError) as e:
                return self._send(400, {"error": str(e)})
            except FileNotFoundError:
                return self._send(404, {"error": "no such exhibit"})
            except (OSError, RuntimeError, subprocess.CalledProcessError, ImportError) as e:
                return self._send(500, {"error": f"{type(e).__name__}: {e}"})

        def do_GET(self):
            self._route("GET")

        def do_PUT(self):
            self._route("PUT")

        def do_POST(self):
            self._route("POST")

        def do_DELETE(self):
            self._route("DELETE")

    return H


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--content", default=P.CONTENT_DIR)
    a = ap.parse_args()
    store = Store(a.content)
    srv = ThreadingHTTPServer(("0.0.0.0", a.port), make_handler(store))
    host = os.uname().nodename if hasattr(os, "uname") else "localhost"
    print(f"Authoring tool: http://{host}.local:{a.port}/  (content: {store.dir})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
