# Project 13: Marker-Based AR Museum Guide

Embedded Multimedia Systems, semester 20261.
Team: Tran Gia Huy, Nguyen Le Trung Hieu, Nguyen Dinh Hoang Ha.

A handheld guide. You point it at an exhibit, it finds the ArUco marker beside the exhibit, draws 3D content on top of the camera image, and plays the narration for that exhibit.

## What the course asks for (from the project list)

| Item | Requirement |
|---|---|
| Goal | Handheld guide that overlays 3D content and plays narration when pointed at exhibits |
| Min. tech specs | Pi + camera + touchscreen, OpenCV (ArUco), OpenGL ES, audio out, AAC narration files |
| WP1 | Marker detection and pose estimation |
| WP2 | 3D overlay rendering with OpenGL ES |
| WP3 | Synchronized audio narration and content authoring tool |
| Min. outcomes | HW: handheld guide device. SW: AR tracker, renderer, narration player, content authoring tool |

Grading rubric: Innovation 15%, Technical depth 20%, Multimedia integration 20%, HW–SW co-design 15%, Functionality and performance 15%, Usability/UX 10%, Documentation 5%, Reusability 5%.

**Presenting / being examined:** `demo/README.md` (talk script, how it works, code tour, evidence, Q&A, diagrams). **Start here — full walk-through (parts, wiring, setup, content, demo, troubleshooting, what is left):** `docs/GUIDE.md`. **How the code is built, set up and run:** `docs/CODEBASE.md`. **What is left / where to improve:** `docs/REMAINING_WORK.md` (priorities, effort, split for 3 people). Coverage of the brief: `docs/COVERAGE.md`.

## Folder layout

```
ar-museum-guide/
├── README.md            this file
├── settings.conf        volume, screen / camera rotation, model spin speed: edit this, not the code
├── docs/                plan, research notes, checkpoints, work log, progress reports
├── scripts/             Pi setup + boot start/stop (display_start.sh, display_stop.sh, ...)
├── calib/               camera calibration (images, camera.yaml)
├── tracker/             WP1: ArUco detection + pose + smoothing
├── renderer/            WP2 + WP3 runtime: ar_tft.py (the guide), OpenGL ES renderer, TFT driver,
│                        content.py (packages), narration.py (audio player + state machine)
├── authoring/           WP3: authoring web tool (server.py + web/), example/placeholder generators
├── content/             exhibit packages: <folder>/manifest.json, model.obj, narration.m4a
└── tests/               test helpers (show_markers.py, latency_test.py) and test images
```

## Screen at boot
- At boot, cron (`@reboot`, user `pi`, no sudo) runs `scripts/display_start.sh`, which starts the **AR view** (camera + marker tracking + 3D exhibits) on the TFT (plain camera instead: `APP=viewport`) and restarts it if it ever exits. Log: `logs/display.log`.
- Frame rate: capped at **30 fps** (steady 30 fps with 0–3 markers, CPU ~40 %). `AR_FPS=60` before `display_start.sh` for the maximum (33–49 fps, CPU ~70 %).
- **Before running any other camera/screen script, stop it:** `scripts/display_stop.sh` (two programs cannot share the camera and the SPI screen).
- **Volume:** move the slider at the top of the authoring tool's web page (see below), or edit `VOLUME_PERCENT` (0-100) in `settings.conf`. Heard after ~2 s, no restart, kept after a reboot.
- **Turn the screen upside down, turn the camera picture, make the models spin:** edit `settings.conf` (each line is explained there). Spin works ~1 s after saving; the two rotations need a restart of the guide.
- Remove the boot start: `crontab -l | grep -v display_start.sh | crontab -`

## Network
- Wifi (main): `ssh pi@192.168.1.253` · Cable (fallback): `ssh pi@192.168.1.252`. Both fixed, set by `scripts/set_static_ip.sh`.
- CPU kept at full clock by `scripts/set_performance.sh` (needed for 60 fps on the screen).

## Exhibit content (per-marker 3D)
- One folder per exhibit in `content/`, each with `manifest.json` (marker ID, title, info, model file, size, mount, colour, spin, narration, cues), a 3D model (`model.obj`) and optionally `narration.m4a`. Format documented at the top of `renderer/content.py`.
- The examples use `"mount": "table"`: lay the marker paper flat on the table and the model stands on it.
- **Real museum statues** on markers **13–19** (Seated Lion, Saint Hugh, Napoleon, Mars, Aphrodite, Cosmic Buddha, Kneeling Winged Monster): free 3D scans from Lincoln 3D Scans and Smithsonian CC0, simplified to ~6 000 triangles. Sources and terms: `docs/CREDITS.md`. Rebuild: `authoring/import_scan.py` (any STL/OBJ/PLY/GLB scan → light OBJ) + `authoring/make_museum_examples.py`.
- **UML diagrams:** `docs/uml/` (use case, component, sequence, state machine).
- **SystemC timing model** (runs on the PC only): `systemc-model/README.md`.
- **Printable markers 10–22:** `docs/markers_A4.pdf` — 2 A4 pages, **50 mm** markers, cut lines, a 50 mm check ruler. Print at 100 %. Remake it with `python authoring/make_marker_sheet.py` (uses the names in `content/`). **Any other size:** `markers/` has one image per marker; the model grows and shrinks with the printed marker, no setting needed (black square = 80 % of the image width; keep the white border). Only the "cm away" on the screen assumes 50 mm. Set `AR_MARKER_MM` to the printed size only if you want correct distances and models of a fixed real size instead.
- **Demo:** only the Pi is needed. Power it on; the guide starts by itself. The authoring tool is not started at boot (start it only when editing content).
- Examples: `python3 authoring/make_examples.py` creates markers **10 = Ceramic Vase, 11 = Stone Column, 12 = Step Pyramid** (see `docs/marker_sheet_ids.png` for which square is which).
- Check packages without the camera: `python3 renderer/content_preview.py` → `tests/content_preview.jpg`.
- The AR view (`renderer/ar_tft.py`) draws each exhibit's model on its marker, a name tag above it and an info bar for the nearest exhibit. Markers without a package are ignored (`--show-unknown` draws the placeholder box on them).

## Narration (step 4)
- Each exhibit can have a narration (AAC `narration.m4a`) and captions (`cues`: text from time t). Played through the 3.5 mm jack (ALSA, `aplay`); `--audio-device` / `AR_AUDIO` picks another ALSA device, `--volume` scales it.
- Behaviour: marker in view 0.4 s → narration starts; marker gone > 1 s → pauses; back → resumes where it stopped; finished → "look away and back to replay"; another exhibit in view → switches (the first keeps its position for 20 s).
- The audio is the master clock: the caption bar follows the audio position. Models stand still (`SPIN_DPS = 0` in `settings.conf`, `spin_dps` 0 in every exhibit); with a speed they turn with the audio clock and stop while paused.
- The example narrations are **placeholder text-to-speech** (`authoring/make_test_narration.py`, needs a Windows PC with ffmpeg). Replace them with real recordings in the authoring tool.

## Authoring tool (step 5)
- Start on the Pi: `python3 authoring/server.py` → open `http://192.168.1.253:8000/` in a browser on the same network.
- Create / edit / delete exhibits (delete moves the folder to `content/.trash`), upload an OBJ model, upload narration in any audio format (converted to AAC), write captions while listening, render a preview with the guide's own renderer, print the marker for the chosen ID.
- The slider **Handheld volume** at the top changes the loudness of the guide (`VOLUME_PERCENT` in `settings.conf`).
- Saving touches `content/.changed`; the running guide reloads the exhibits in about 5 s (no restart; measured with 13 exhibits).
- No login by default (anyone on the network can edit). `--token SECRET` requires `?token=SECRET` in the address.

## Testing without printing
- `python tests/show_markers.py --ids 10,11,12` shows markers full screen on a PC monitor; point the Pi at it. `"--schedule=10:8,-:3,10:5"` shows/hides them over time (narration pause/resume tests).
- `python tests/latency_test.py` measures marker-on-screen → pose-in-the-guide latency (syncs the PC and Pi clocks over UDP).
- `touch /tmp/ar_snap` on the Pi saves the current screen to `tests/ar_tft_req.jpg`.
