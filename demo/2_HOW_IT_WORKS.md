# How it works

Picture: `diagrams/pipeline.svg`. Everything below runs on the Pi; the PC is not needed for the demo.

## 1. Hardware

| Part | Role | Interface |
|---|---|---|
| Raspberry Pi 4B, 1 GB | 4× Cortex-A72 @ 1.8 GHz, VideoCore VI GPU (V3D 4.2) | — |
| OV5647 camera | 640×480 at up to 60 fps | CSI-2 ribbon → ISP (hardware flip) |
| 2.8" ILI9341 TFT, 320×240 | the viewfinder | SPI0 at 62.5 MHz in the AR view (83.3 MHz for the 60 fps camera view), RGB565, own driver |
| 3.5 mm jack | narration out | ALSA `bcm2835 Headphones` |
| Fan | ~44 °C instead of ~60 °C under load | 5 V |

## 2. One frame, step by step

```
 camera  ──640×480 RGB──►  tracker thread: gray → ArUco detect → solvePnP → filter   (~19 ms)
    │                                              │ poses {id: rvec, tvec}
    └──────newest frame──►  main thread:                                            (~16 ms)
                              turn 90° + crop + scale to 320×240        (make_view, ar_tft.py:141)
                              name tags (2D)                            (draw_label)
                              Guide.update(visible markers)             (narration.py:404)
                              caption bar + status bar (2D)             (draw_banner, osd)
                              GPU: camera texture + 3D models           (ar_renderer.py:364)
                              status/caption copied back on top         (hud_on_top)
                                                   │ RGBA 320×240
                              display process: → RGB565 → SPI → screen  (tft_spi.py:347)
 audio thread: PCM 20 ms blocks → aplay → ALSA → jack                  (narration.py:292)
```

- **Newest-frame hand-off** (`renderer/viewport.py:49` `LatestFrame`): the camera thread overwrites one slot; the
  others wait for a *new* frame number and take whatever is newest. No queue, so no growing delay; if a stage is
  slow it skips frames instead of falling behind.
- **Why threads + a process:** OpenCV and NumPy release Python's GIL while they work, so the tracker thread runs truly
  in parallel with rendering. The SPI write did not (it held the GIL for 30–200 ms when other threads were busy), so
  it got its **own process pinned to CPU core 3** (`tft_spi.py:416`); the main process uses cores 0–2.
- **Frame rate cap:** the camera is set to 30 fps (`FrameDurationLimits`, `ar_tft.py:550`); everything else
  follows the camera.

## 3. WP1 — finding markers and their pose

1. **Markers**: ArUco dictionary `DICT_6X6_250` (6×6 bits, 250 IDs, large Hamming distance → few false hits).
   Printed 50 mm (`docs/markers_A4.pdf`, made by `authoring/make_marker_sheet.py`). Detector with sub-pixel corner refinement (`calib/board.py:47`).
2. **Calibration** (once): 25 views of a 5×7 marker board → camera matrix K (fx = 686.9 px) and lens distortion,
   reprojection error **0.85 px** (`calib/calibrate.py`, result `calib/camera.yaml`).
3. **Pose**: the 4 corners + K + distortion → `cv2.solvePnP(..., SOLVEPNP_IPPE_SQUARE)` (`tracker/pose.py:37`).
   IPPE is the method made for flat squares: fast and exact for 4 coplanar points. Result: rotation `rvec`
   (axis-angle) and translation `tvec` (metres) of the marker in the camera frame.
4. **Smoothing** (`tracker/pose.py:83` `PoseFilter`): position by exponential filter (α = 0.35), rotation as a
   quaternion blended the same way (normalised lerp). A sudden turn > 60° (the known IPPE front/back flip of a flat
   square) is damped 5× harder. A pose is kept 0.3 s after the marker is lost so the model does not blink.
   Result: jitter **2.37 mm → 1.18 mm**.
5. Only markers that have an exhibit are posed, the 4 largest at most; duplicate IDs in view are ignored
   (`ar_tft.py:353`).

## 4. WP2 — drawing 3D on the marker (OpenGL ES 3.1)

Picture: `diagrams/transforms.svg`.

- **Context without a desktop**: EGL "surfaceless" on Mesa's V3D driver, rendering into an off-screen framebuffer
  (`renderer/gles.py:242`). Our own ctypes binding: ~50 GL functions loaded with `eglGetProcAddress`; no extra
  package.
- **Background**: the camera picture is uploaded as a texture and drawn as a full-screen quad, depth test off
  (`ar_renderer.py:379`).
- **Projection = the real camera**: `projection_from_K` (`ar_renderer.py:114`) builds the OpenGL projection matrix
  from fx, fy, cx, cy of the calibration, so a 3D point lands on the same pixel as in the real image.
  Because the screen shows a turned and cropped view, K is converted to that view first (`view_transform`,
  `ar_tft.py:91`) and the poses are turned the same way (`turn_pose`).
- **View matrix = marker pose**: `view_from_pose` (`ar_renderer.py:132`) = [R | t] from solvePnP, then
  `FLIP = diag(1, −1, −1)` because OpenCV's camera looks down +z with y down, OpenGL's looks down −z with y up.
- **Model matrix** (`content.py:173`): the exhibit's own placement: stand on the marker (table) or stick out from a
  wall; scale to `size_mm`; optional turntable spin `spin_dps`, or `SPIN_DPS` in `settings.conf` for all (0 = still, as in the demo).
  Final: `MVP = P · FLIP · [R|t] · Model`, computed per model per frame in NumPy, sent as one uniform.
- **Shaders** (`ar_renderer.py:48–104`, GLSL ES 3.00): background = textured quad; models = one directional light,
  `0.35 + 0.65·|n·L|`, single colour per exhibit.
- **Models**: Wavefront OBJ, loaded with a vectorised NumPy reader (`content.py:263`), any up axis, centred, base at
  0, scaled so the largest side = 1; uploaded once as a vertex buffer (position + normal).
- **2D on top**: name tags and the caption/status bars are drawn with OpenCV; the bars are copied back over the
  GPU result so a tall model can never cover them (`hud_on_top`, `ar_tft.py:324`).
- **Read-back**: `glReadPixels` → RGBA → turned + converted to big-endian RGB565 for the panel (`tft_spi.py:313`).

## 5. WP3 — synchronized narration

Picture: `diagrams/state_machine.svg`.

- **Decode** (`narration.py:66`): each `narration.m4a` (AAC-LC, mono, 48 kHz, 64 kbit/s) is decoded once at start-up
  with PyAV (FFmpeg) into 16-bit PCM in memory (~1.5 MB per 16 s). 100–150 ms per file.
- **Output** (`narration.py:292`): one `aplay` process stays open for the whole run; a thread writes 20 ms blocks
  (960 samples). `aplay` has a 100 ms ALSA buffer; once it is full, each write blocks until the sound card has
  played a block → the thread is paced by the **sound card's own clock**. Paused = it writes silence (device stays
  open, resume is instant).
- **Master clock** (`narration.py:276`): `position = samples written − 100 ms still in the buffer` = what the visitor
  has actually heard. Captions (`caption()`, `:293`) pick the last cue whose time has passed; if an exhibit has a spin
  (`spin_dps` > 0) its rotation uses the same position (`content.py:178`) and stops when the voice pauses.
  The demo exhibits are all still.
- **State machine** (`narration.py:404` `Guide.update`, called every frame with the visible exhibits and their
  distance; the nearest one with narration is the target):

| From | Event | To | Why |
|---|---|---|---|
| IDLE | exhibit in view | TRACKING | start 0.4 s dwell |
| TRACKING | still in view after 0.4 s | PLAYING | dwell avoids starting on a marker that just passes by |
| PLAYING | not seen > 1 s | LOST (pause) | grace: short occlusions do not pause |
| LOST | seen again | PLAYING (resume) | continue at the same word |
| LOST | other exhibit | TRACKING (other) | position of the first kept 20 s |
| LOST | > 20 s | IDLE | forget the position |
| PLAYING | audio ended | DONE | "look away and back to replay" |
| DONE | away > 3 s | IDLE | next look replays |

- If no sound card works, a software clock takes over so captions still run (`narration.py:340`).

## 6. Content and authoring

- **Package** = folder `content/<name>/` with `manifest.json` + `model.obj` + `narration.m4a`
  (fields: `renderer/content.py` top). Any number of exhibits; marker ID → exhibit.
- **Hot reload**: the guide checks `content/.changed` once a second and reloads all packages when it changes
  (`ar_tft.py:592`).
- **Authoring tool** (`authoring/server.py`, standard-library HTTP server, port 8000, optional token): list / create /
  edit / delete (to `.trash`) exhibits; upload model (validated with the guide's own loader) and audio in any format
  (FFmpeg → AAC); caption editor timed against the audio in the browser; marker PNG at print size. Input checks:
  marker ID 0–249 and unique, size 5–500 mm, folder name pattern (no path tricks), 60 MB upload limit.
- **Museum scans** (PC, `authoring/import_scan.py`): 100k–690k-triangle scans → ~6 000 triangles (quadric
  decimation), largest piece kept, smooth normals.

## 7. Start-up and robustness

- Boot: cron `@reboot` → `scripts/display_start.sh` → `renderer/ar_tft.py`; if it exits it restarts after 2 s.
- Start to first AR frame: ~5 s after the script starts (content load 1.7 s, narration decode ~1 s, camera/GL).
- Timers use `time.monotonic()`, so the clock jump when the Pi gets internet time after boot changes nothing.
- CPU governor fixed at `performance` (1.8 GHz) by a one-shot systemd service — steadier frame times.
