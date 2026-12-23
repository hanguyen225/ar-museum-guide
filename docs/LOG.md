# Work log

## 2026-12-09
- Read the project list (project 13) and the Week 1 and Week 3 progress reports.
- Wrote README, PLAN and RESEARCH notes.
- Pi `pi4` is reachable on the network, but only accepts password login; waiting for SSH key setup before Step 0.
- SSH key login set up. Copied the project to `~/ar-museum-guide/` on the Pi and created the subfolders.
- Ran step 0 check. Results in `docs/CHECKPOINT_0.md`. Key findings: 1 GB RAM, OV5647 camera OK, no screen connected, no Python libs yet, under-voltage flag set.
- Step 1: camera test OK (rpicam-still photo, 60.1 fps at 640x480). Image is upside down → detect_live.py rotates 180 by default.
- Wrote tracker/detect_live.py and scripts/01_install.sh. Install needs sudo password → waiting for user to run it.
- Libraries installed by user (OpenCV 4.10, ArucoDetector available). detect_live.py runs: auto mode (6 dicts) 5.6 fps; single 4X4_50 28.1 fps, 25.8 ms/frame detection. Rotation 180 confirmed correct. No markers in view yet (camera faces back of monitor).
- Detected the printed sheet: 5x7 DICT_6X6_250 markers (ids 2-34), 100% stable. Single dict 22.9 fps / 35 ms. Checkpoint 1 written (docs/CHECKPOINT_1.md).
- Step 2: calibration capture saved 0 views (sheet not moved) → stopped; using datasheet camera model (calib/camera.yaml, fx=fy=643). Wrote tracker/pose.py + pose_live.py. 14.6 fps with 21 markers; jitter 2.37 → 1.18 mm. Checkpoint 2 written.
- Step 3: no screen attached → headless EGL. moderngl pip build failed (py3.13/arm64); wrote ctypes GLES binding (renderer/gles.py). OpenGL ES 3.1 on V3D 4.2 works. ar_renderer.py + ar_live.py (MJPEG on :8080). 9.8 fps → 11.4 fps after RGBA upload + cv2 readback fix. Checkpoint 3 written.
- Screen: 2.8" ILI9341 SPI (no touch). Fixes: VCC to 5 V; CS/SDO wires were swapped. fbtft orientation unusable -> own user-space driver renderer/tft_spi.py (MADCTL 0x60, 240x320 window, 62.5 MHz, 48.9 fps raw). Camera viewport ~31 fps. AR on TFT: 24.6 -> 35.6 fps (GPU->panel path, display process, own CPU core). Checkpoint 3b written.
- Camera turned 90 cw (viewport + AR, poses turned too). OSD with fps/temp/CPU/GPU/clock/throttle. Viewport 23 -> 35 fps (display process). AR 38 fps.
- Boot: cron @reboot -> scripts/display_start.sh (viewport, auto-restart). Fixed orphaned display process (pipe end inherited by fork).

## 2026-12-23
- Steps 4-5 written (not yet run on the Pi): narration player on the 3.5 mm headphone jack (own process, audio clock), guide state machine, exhibit packages + 3 sample exhibits (markers 2/3/4, OBJ + TTS narration), exhibit models in the renderer, `renderer/guide_tft.py`, GPIO buttons, web authoring tool (port 8090). 14 unit tests pass on a PC. Details and the measurements still to do: `docs/WP3_GUIDE.md`.
