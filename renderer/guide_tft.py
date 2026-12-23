#!/usr/bin/env python3
"""The museum guide on the 2.8" TFT: AR view + exhibit content + narration + buttons.

Builds on ar_tft.py (same camera / tracker threads and TFT display process) and adds WP3:
  - exhibit packages from content/<id>/manifest.json (authoring/package.py)
  - the exhibit's 3D model on its marker (objmodel.py)
  - narration player in its own process (narration/player.py)
  - guide state machine IDLE/TRACKING/PLAYING/LOST/PAUSED (narration/guide_state.py)
  - captions + 3D animation follow the narration position (audio = master clock)
  - GPIO buttons: replay, play/pause, volume (ui/buttons.py)

  python3 renderer/guide_tft.py --seconds 0          # until Ctrl+C
  APP=guide_tft scripts/display_start.sh             # at boot instead of the viewport
"""
import argparse
import math
import os
import sys
import time
import unicodedata

import cv2
import numpy as np
from libcamera import Transform
from picamera2 import Picamera2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
for d in (HERE, os.path.join(ROOT, "tracker"), os.path.join(ROOT, "calib"), os.path.join(ROOT, "narration"),
          os.path.join(ROOT, "authoring"), os.path.join(ROOT, "ui")):
    sys.path.insert(0, d)
import board as B  # noqa: E402
import package as P  # noqa: E402
from ar_renderer import ARRenderer  # noqa: E402
from ar_tft import PALETTE, Tracker, turn_pose, view_transform  # noqa: E402
from buttons import Buttons  # noqa: E402
from guide_state import GuideState  # noqa: E402
from objmodel import load_obj, model_matrix  # noqa: E402
from osd import SysStats  # noqa: E402
from player import NarrationPlayer  # noqa: E402
from tft_spi import TFTProcess  # noqa: E402
from viewport import LatestFrame  # noqa: E402

FONT = cv2.FONT_HERSHEY_SIMPLEX


def ascii_text(s):
    """The OpenCV font is ASCII only: drop Vietnamese accents instead of showing '?'."""
    s = s.replace("đ", "d").replace("Đ", "D")
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def wrap(text, width_px, scale):
    words, lines, cur = ascii_text(text).split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if cv2.getTextSize(trial, FONT, scale, 1)[0][0] <= width_px or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def anim_matrix(action, t_cue, s):
    """Extra transform for the model, driven by narration time since the cue started."""
    M = np.eye(4)
    if action == "spin":
        a = 1.2 * t_cue
        M[:2, :2] = [[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]
    elif action == "pulse":
        k = 1.0 + 0.08 * math.sin(2 * math.pi * 1.2 * t_cue)
        M[:3, :3] *= k
    elif action == "lift":
        M[2, 3] = 0.6 * s * min(1.0, t_cue / 1.5)
    return M


class Exhibits:
    """Packages + their GPU meshes + model matrices."""

    def __init__(self, ren, content_dir):
        self.pkgs, errors = P.load_all(content_dir)
        for e in errors:
            print("content:", e, flush=True)
        self.mesh, self.M = {}, {}
        for mid, m in self.pkgs.items():
            if m["model"]:
                try:
                    self.mesh[mid] = ren.load_mesh(load_obj(os.path.join(m["folder"], m["model"])))
                except (OSError, ValueError) as e:
                    print(f"content: {m['id']}: {e}", flush=True)
            self.M[mid] = model_matrix(m["model_transform"])
            print(f"exhibit {m['id']:<16} marker {mid:3d}  model {'yes' if mid in self.mesh else 'no ':3}  "
                  f"narration {m['narration'] or '-'}  cues {len(m['cues'])}", flush=True)

    def narration(self, mid):
        m = self.pkgs[mid]
        return os.path.join(m["folder"], m["narration"]) if m["narration"] else None


def draw_guide(img, ex, guide, player, t_n, cue_i, now):
    """Title (under the OSD bar), caption at the bottom, progress bar, state + volume."""
    H, W = img.shape[:2]
    mid = guide.current
    if mid is None or mid not in ex.pkgs:
        cv2.putText(img, "Point the guide at an exhibit marker", (8, H - 10), FONT, 0.42, (255, 255, 255), 1,
                    cv2.LINE_AA)
        return
    m = ex.pkgs[mid]
    y = 32
    cv2.putText(img, ascii_text(m["title"]), (6, y), FONT, 0.55, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, ascii_text(m["title"]), (6, y), FONT, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    label = f"{guide.state}  vol {round(player.volume * 100)}%"
    tw = cv2.getTextSize(label, FONT, 0.35, 1)[0][0]
    cv2.putText(img, label, (W - tw - 4, y), FONT, 0.35, (0, 255, 255), 1, cv2.LINE_AA)

    text = m["cues"][cue_i]["text"] if cue_i >= 0 else m["subtitle"]
    lines = wrap(text, W - 12, 0.42)[-3:]
    if lines:
        top = H - 6 - 16 * len(lines) - 4
        box = img[top:H - 4]
        box[:] = (box * 0.35).astype(box.dtype)
        for k, line in enumerate(lines):
            cv2.putText(img, line, (6, top + 15 + 16 * k), FONT, 0.42, (255, 255, 255), 1, cv2.LINE_AA)
    dur = player.duration()
    if dur > 0:
        x = int((W - 1) * min(1.0, t_n / dur))
        cv2.line(img, (0, H - 2), (W - 1, H - 2), (80, 80, 80), 2)
        cv2.line(img, (0, H - 2), (x, H - 2), (0, 200, 255), 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", default=os.path.join(ROOT, "calib", "camera.yaml"))
    ap.add_argument("--content", default=P.CONTENT_DIR)
    ap.add_argument("--marker-mm", type=float, default=30)
    ap.add_argument("--seconds", type=float, default=0, help="0 = until Ctrl+C")
    ap.add_argument("--max-markers", type=int, default=4)
    ap.add_argument("--show-unknown", action="store_true", help="also draw boxes on markers without a package")
    ap.add_argument("--volume", type=float, default=0.8)
    ap.add_argument("--cam-rotate", type=int, choices=[0, 90, 180, 270],
                    default=int(os.environ.get("CAM_ROTATE", 90)))
    a = ap.parse_args()
    sys.setswitchinterval(0.0005)            # see ar_tft.py

    K, dist, (cw, ch) = B.load_camera(a.camera)
    size = a.marker_mm / 1000.0
    W, H = 320, 240
    make_view, K_view, Rz = view_transform(K, cw, ch, a.cam_rotate, W, H)

    player = NarrationPlayer(core=2, volume=a.volume)   # fork before the GL context and camera exist
    tft = TFTProcess()                                   # display process on core 3
    ren = ARRenderer(K_view, W, H)
    stats = SysStats()
    ex = Exhibits(ren, a.content)
    for mid in ex.pkgs:
        if ex.narration(mid):
            player.preload(ex.narration(mid))     # decode now, so a marker starts the sound fast
    buttons = Buttons()
    guide = GuideState()

    cam = Picamera2()
    cam.configure(cam.create_video_configuration(main={"size": (cw, ch), "format": "RGB888"}, buffer_count=4,
                                                 transform=Transform(hflip=1, vflip=1),
                                                 controls={"FrameDurationLimits": (16666, 16666)}))
    cam.start()
    src = LatestFrame(cam)
    trk = Tracker(src, K, dist, size, a.max_markers)
    trk.start()

    shown, last, fps, shown_prev = 0, 0, 0.0, 0
    t0 = t_print = time.time()
    prev_state, t_cmd_play, delays = None, None, []
    try:
        while a.seconds <= 0 or time.time() - t0 < a.seconds:
            frame, last = src.wait_new(last)
            if frame is None:
                continue
            now = time.monotonic()
            poses = trk.poses()
            # "in view" = seen in the last 150 ms (the pose filter holds poses 300 ms for drawing)
            visible = [mid for mid, (_, _, age) in poses if mid in ex.pkgs and age < 0.15]

            cmds = guide.update(visible, now, finished=player.ended())
            for e in buttons.events():
                if e == "REPLAY":
                    cmds += guide.replay(now)
                elif e == "PAUSE":
                    cmds += guide.toggle_pause(now)
                elif e == "VOL_UP":
                    player.set_volume(player.volume + 0.1)
                elif e == "VOL_DOWN":
                    player.set_volume(player.volume - 0.1)
            for c in cmds:
                if c[0] == "play":
                    path = ex.narration(c[1])
                    if path:
                        player.play(path, c[2])
                        t_cmd_play = now
                    else:
                        player.play(os.devnull, 0.0)     # no narration: ends at once, captions stay
                elif c[0] == "pause":
                    player.pause()
                elif c[0] == "resume":
                    player.resume()
                elif c[0] == "stop":
                    player.stop()
            if t_cmd_play is not None and player.position() > 0.0:
                delays.append(now - t_cmd_play)          # play command -> first sound at the speaker (estimate)
                print(f"narration start delay {1000 * delays[-1]:.0f} ms", flush=True)
                t_cmd_play = None
            if guide.state != prev_state:
                print(f"[{time.time() - t0:6.1f}s] {prev_state} -> {guide.state} "
                      f"({ex.pkgs[guide.current]['id'] if guide.current in ex.pkgs else '-'})", flush=True)
                prev_state = guide.state

            # narration clock -> caption + animation
            t_n, cue_i, action, t_cue = 0.0, -1, "none", 0.0
            if guide.current in ex.pkgs:
                cues = ex.pkgs[guide.current]["cues"]
                t_n = player.position()
                cue_i = P.cue_at(cues, t_n)
                if cue_i >= 0:
                    action, t_cue = cues[cue_i]["action"], t_n - cues[cue_i]["t"]

            items = []
            for i, (mid, (rv, tv, _)) in enumerate(poses):
                rv, tv = turn_pose(Rz, rv, tv)
                if mid in ex.pkgs:
                    m = ex.pkgs[mid]
                    model = None
                    if mid in ex.mesh:
                        A = anim_matrix(action, t_cue, size) if mid == guide.current else np.eye(4)
                        model = {"mesh": ex.mesh[mid], "M": A @ ex.M[mid]}
                    items.append((rv, tv, size, tuple(m["color"]), model))
                elif a.show_unknown:
                    items.append((rv, tv, size, PALETTE[i % len(PALETTE)]))

            small = make_view(frame)
            stats.draw(small, fps)
            draw_guide(small, ex, guide, player, t_n, cue_i, now)
            raw = ren.render(small, items, time.time() - t0, raw=True)
            tft.show_gl(raw)
            shown += 1
            if time.time() - t_print >= 1.0:
                tnow = time.time()
                fps = (shown - shown_prev) / (tnow - t_print)
                shown_prev, t_print = shown, tnow
    except KeyboardInterrupt:
        pass
    trk.running = False
    src.running = False
    player.close()
    tft.close()
    cam.stop()
    el = time.time() - t0
    d = f", start delay mean {1000 * sum(delays) / len(delays):.0f} ms (n={len(delays)})" if delays else ""
    print(f"\nSUMMARY: screen {shown / el:.1f} fps, tracker {trk.runs / el:.1f} Hz{d}")


if __name__ == "__main__":
    main()
