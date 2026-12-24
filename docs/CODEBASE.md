# Codebase guide (2026-12-22)

What is in the code, how the parts fit together, how to set it up, "build" it and run it.
For what is left to do: `docs/REMAINING_WORK.md`. For results and measurements: `docs/REPORT_PERIOD_3.md`.

## 1. In one paragraph

The guide is **Python 3** on a Raspberry Pi 4B (Raspberry Pi OS Lite 64-bit, Debian 13). A camera thread grabs frames,
a tracker thread finds ArUco markers and their 3D pose (OpenCV), the main thread draws the camera picture plus each
exhibit's 3D model with **OpenGL ES 3.1 on the Pi's GPU** (own ctypes binding, no extra GL package), and a separate
display process pushes the picture to the 2.8" SPI screen (own driver). When a marker stays in view, the exhibit's
AAC narration plays through ALSA, and the captions follow the audio clock (models stand still). Each exhibit is a
folder (`content/…`) with a manifest, an OBJ model and a narration file; a small web tool edits them.

Size: about **4 200 lines** of own code (Python, shell, one HTML page), 13 exhibit packages, no third-party code
copied in.

## 2. "Compiling"

There is **nothing to compile ahead of time**: Python runs from source, and the OpenGL shaders (GLSL ES 3.00, inside
`renderer/ar_renderer.py`) are compiled by the GPU driver when the guide starts (`gles.py` → `glCompileShader`; a
shader error stops the start with the driver's message).

To check every file for syntax errors (what a compile step would catch):

```
python3 -m py_compile $(find . -name "*.py" -not -path "./content/*")      # on the Pi
python -m compileall -q renderer tracker calib authoring tests scripts     # on the PC
```

Checked 2026-12-22: all files compile on the PC and on the Pi; the guide starts at boot with no errors.

## 3. Folder map

| Folder | Files | What it is |
|---|---|---|
| `renderer/` | 13 files, ~2 200 lines | The guide itself: camera, rendering, screen, narration, status bar |
| `tracker/` | 3 files, ~310 lines | Marker detection and pose (WP1), plus the step 1–2 test programs |
| `calib/` | 3 scripts + `camera.yaml` + 25 photos | Camera calibration (done once; result in `camera.yaml`) |
| `content/` | 13 folders | Exhibit packages: markers 10–12 generated shapes, 13–19 museum scans, 20–22 Tran Gia Huy's WP3 samples |
| `authoring/` | 6 files, ~1 000 lines | Web authoring tool (Pi) + PC tools to make content |
| `tests/` | 4 scripts + test pictures | Unit tests (`test_guide.py`), markers on a PC monitor, latency measurement, audio queue check (`audio_lag_check.py`, Pi) |
| `systemc-model/` | C++ + 3 Python scripts | SystemC timing model of the guide; PC only, not used by the Pi |
| `scripts/` | 8 files | Setup, boot start/stop, fixed IPs, CPU speed, screen wiring check |
| `docs/` | | Plan, checkpoints, reports, this guide, credits, marker sheets, UML diagrams (`uml/`) |

### renderer/ — the guide

| File | Role |
|---|---|
| `ar_tft.py` | **Main program** (started at boot). Threads: camera → tracker → render → display process. Hot reload of content, HUD, caption bar, stats log |
| `ar_renderer.py` | WP2: draws the camera picture as background, then each exhibit's lit model on its marker. Shaders are here |
| `gles.py` | Minimal OpenGL ES 3.1 + EGL binding in ctypes; headless (no X/Wayland), renders off screen |
| `content.py` | Loads exhibit packages (`manifest.json`, OBJ loader, up axis, size, wall/table placement, animation) |
| `narration.py` | WP3: `NarrationPlayer` (AAC → PCM → `aplay`, master clock) and `Guide` (state machine IDLE → TRACKING → PLAYING → LOST → DONE) |
| `settings.py` | Reads `settings.conf` (`SCREEN_ROTATE` 0/180, `CAM_ROTATE`, `SPIN_DPS`, `VOLUME_PERCENT`); `save()` changes one line and keeps the comments (used by the web tool); environment variable > file > default; bad values are reported in the log and ignored |
| `tft_spi.py` | Own ILI9341 SPI driver (62.5 MHz in the AR view, 83 MHz in the 60 fps camera view; `TFT_SPI_HZ`; our module works only at 55.6–83.4 MHz), run in its own process (`TFTProcess`) so sending never blocks rendering |
| `osd.py` | Status bar data: temperature, CPU/GPU load, clock, under-voltage flags |
| `viewport.py` | Plain camera on the screen (no AR), 60 fps: `APP=viewport scripts/display_start.sh` |
| `content_preview.py` | Renders all exhibits without the camera → `tests/content_preview.jpg` (check a new package) |
| `ar_live.py` | Earlier step 3 version: AR without a screen, streamed as MJPEG to a browser (`:8080`) |
| `tft_orient_test.py` | Screen test used to find this module's orientation (our driver) |
| `screen_test.py` | Old screen test for the kernel fbtft driver; does not work with the current setup |
| `fbscreen.py` | Old output through the kernel fbtft driver; replaced by `tft_spi.py`, kept for reference |

### tracker/

| File | Role |
|---|---|
| `pose.py` | Shared: marker corners → pose with `solvePnP` (IPPE_SQUARE), `PoseFilter` smoothing |
| `detect_live.py` | Step 1 test: detection only, finds which dictionary is printed |
| `pose_live.py` | Step 2 test: pose, axes and box, distance and jitter numbers |

### calib/

`board.py` (the printed 5×7 DICT_6X6_250 sheet), `capture_calib.py` (collects sharp, varied views automatically, with
live feedback on the screen), `calibrate.py` (solves the camera matrix; writes `camera.yaml`, RMS 0.85 px).
Only needed again if the camera or its lens focus changes.

### authoring/

| File | Where it runs | Role |
|---|---|---|
| `server.py` + `web/index.html` | Pi | Web tool on port 8000 (standard library only): create/edit/delete exhibits, upload model and audio (converted to AAC), caption editor, marker PNG, volume slider (`/api/volume` → `settings.conf`). Not started at boot |
| `import_scan.py` | PC | Any STL/OBJ/PLY/GLB scan → ~6 000-triangle OBJ (needs `pip install trimesh fast_simplification numpy networkx scipy`) |
| `make_museum_examples.py` | PC | Writes the packages for markers 13–19 from the simplified scans |
| `make_examples.py` | Pi or PC | Writes the generated packages for markers 10–12 |
| `make_test_narration.py` | Windows PC | Placeholder text-to-speech narration + captions for the example packages (needs ffmpeg) |
| `tts_narration.py` | Pi or PC | Text-to-speech narration for one package, caption times set exactly; espeak-ng (Pi, also Vietnamese) or Windows SAPI (from Tran Gia Huy's WP3 work) |
| `make_marker_sheet.py` | Pi or PC | Printable A4 marker sheets (50 mm, 10 per page) from the packages in `content/` |
| `tag.py` | Pi | Tag a model + audio to a marker or take the tag off: `tag 17 aphrodite`, `untag 17`, no argument = list |
| `make_model_pictures.py` | Pi | One picture per exhibit, the model on its marker → `markers/models/`, `markers/00_models_overview.jpg` |

### content/ — one folder per exhibit

```
content/exhibit_15_napoleon/
  manifest.json     marker_id, title, info, model, up, size_mm, mount, colour, spin_dps, narration, cues, source
  model.obj         Wavefront OBJ (any up axis; the loader centres, stands and scales it)
  narration.m4a     AAC, mono 48 kHz
```

All fields are documented at the top of `renderer/content.py`. Add a folder (or use the web tool) and the running
guide picks it up in about 5 seconds.

### tests/ and scripts/

- `tests/show_markers.py` (PC): markers full screen on a monitor, with a schedule (appear / disappear).
- `tests/latency_test.py` (PC): marker → pose latency with PC/Pi clock sync (median 130 ms).
- `scripts/00_check_env.sh` read-only check of the Pi · `01_install.sh` installs the packages ·
  `display_start.sh` / `display_stop.sh` boot app on/off · `show_version.sh report|new` shows the version from the final report or ours · `set_performance.sh` CPU at full clock ·
  `set_static_ip.sh` fixed IPs · `tft_probe.py` screen wiring check.

## 4. How the main program works (`renderer/ar_tft.py`)

```
 Camera thread ──newest frame──► Tracker thread (ArUco + pose + smoothing, ~19 ms)
      │                                   │ newest poses
      └────────newest frame──────► Main thread: 640×480 → 320×240, labels, Guide.update(),
                                    caption bar, GLES render, HUD on top
                                          │ RGBA frame
                                          ▼
                                   Display process: RGB565 → SPI 62.5 MHz → ILI9341
 NarrationPlayer thread: AAC (decoded once) → 20 ms blocks → aplay → ALSA  (its position = master clock)
```

- Every stage takes only the **newest** item, so delay never builds up.
- Screen rate is capped at 30 fps (`AR_FPS`); measured 30.0 fps with 0–3 markers, CPU 28–40 %, ~44 °C.
- Timers use a steady clock (`time.monotonic`), so the clock jump when the Pi sets its time from the internet
  after boot does not disturb anything (fixed 2026-12-22; before, only the logged camera/tracker rates were wrong).

The settings people change most are in `settings.conf` (`SCREEN_ROTATE`, `CAM_ROTATE`, `SPIN_DPS`, `VOLUME_PERCENT`). The last two work on
the running guide, which looks at the file once per second. `SCREEN_ROTATE = 180` reverses the
pixel order while converting to RGB565 (no extra work per frame; the panel registers stay the same).

More options (also as environment variables): `--fps` / `AR_FPS`, `--brightness` / `AR_BRIGHTNESS` (camera, default −0.1),
`--ev` / `AR_EV` (camera exposure compensation, default 0), `--audio-device` / `AR_AUDIO` (else `AUDIO_DEVICE`, else the 3.5 mm jack), `--volume` / `AR_VOLUME` (start volume 0-1 for one run; default `VOLUME_PERCENT` in `settings.conf`), `TFT_REFRESH_S` (screen setup re-sent every 1 s so a reset panel recovers; 0 = off), `AUDIO_HW_VOLUME` (jack hardware level, default 85 %), `BUTTONS` (pin map),
`--marker-mm` / `AR_MARKER_MM` (50), `--max-markers` (4), `--content`, `--cam-rotate`, `--show-unknown`, `--seconds` (0 = forever).
`touch /tmp/ar_snap` saves the current frame to `tests/ar_tft_req.jpg`.

## 5. Dependencies

| On the Pi (installed by `scripts/01_install.sh`) | Version on our Pi |
|---|---|
| Python | 3.13.5 |
| python3-opencv (ArUco) | 4.10.0 |
| python3-numpy | 2.2.4 |
| python3-picamera2 / libcamera | 0.3.39 / 0.8.0 |
| python3-av (PyAV, AAC decode) | 14.2.0 |
| python3-spidev | 3.6 |
| ffmpeg (audio upload conversion) | 7.1.5 |
| alsa-utils (`aplay`) | 1.2.14 |
| OpenGL ES: Mesa V3D (comes with the OS) | Mesa 26.2.8, OpenGL ES 3.1 |

`/boot/firmware/config.txt` needs `dtparam=spi=on` (screen) and `dtparam=audio=on` (3.5 mm jack); the camera is
auto-detected. The user `pi` must be in the `video`, `spi`, `gpio`, `audio`, `render` groups (default on Raspberry Pi OS).

On a PC only for content making: Python 3 + `trimesh fast_simplification numpy networkx scipy`, ffmpeg; Windows for the
placeholder voice.

## 6. Set up a new Pi from this folder

1. Flash Raspberry Pi OS Lite 64-bit, user `pi`, ssh on. Wire the screen as in `docs/SCREEN_WIRING.md`.
2. Copy the folder to `/home/pi/ar-museum-guide`.
3. `bash scripts/01_install.sh` (asks for sudo), make sure SPI is on, reboot.
4. Optional: `sudo bash scripts/set_performance.sh` (steady CPU clock), `sudo bash scripts/set_static_ip.sh`.
5. Test: `python3 renderer/viewport.py --seconds 20` (camera on the screen), then `python3 renderer/ar_tft.py --seconds 30`.
6. Start at boot: `crontab -e` and add
   `@reboot sleep 5 && /home/pi/ar-museum-guide/scripts/display_start.sh >/dev/null 2>&1`
7. Logs: `logs/display.log` (one stats line per second, narration events, errors).

On our Pi this is all done; `~/restore-points/latest/restore.sh` puts back the last saved state (2026-12-22).

## 7. Everyday commands (on the Pi, in `~/ar-museum-guide`)

| What | Command |
|---|---|
| Stop the boot app (before any other camera/screen program) | `scripts/display_stop.sh` |
| Start it again | `setsid nohup scripts/display_start.sh >/dev/null 2>&1 &` |
| Plain camera instead of AR | `APP=viewport scripts/display_start.sh` |
| Watch the log | `tail -f logs/display.log` |
| Preview all exhibits | `python3 renderer/content_preview.py` |
| Authoring tool | `python3 authoring/server.py --token SECRET` → `http://192.168.1.253:8000/?token=SECRET` |
| Syntax check of all code | `python3 -m py_compile $(find . -name "*.py" -not -path "./content/*")` |

## 8. Code quality notes (honest)

- **Good:** small modules with one job each; docstrings at the top of every file say what it does and how to run it;
  no global installs beyond Debian packages; the content format is documented and validated by the web tool.
- **Weak spots:**
  - the 28 unit tests (`tests/test_guide.py`) cover the logic only; camera, GPU, screen and sound are checked by
    measured runs and test pictures;
  - `ar_tft.py`'s main loop is long (~110 lines); render, HUD and stats could be split out;
  - old step programs (`ar_live.py`, `fbscreen.py`, test scripts) are kept for the record and are not used by the demo;
  - starts from cron with a shell restart loop rather than a systemd service (`REMAINING_WORK.md` B1);
  - the authoring tool has no login unless started with `--token`.
