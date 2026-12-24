# Project 13: Marker-Based AR Museum Guide: Full Technical Record

> **How to use this document.** This file is the single source of facts for writing progress reports, the final report and slides. It is meant to be given to a person or an AI as input.
> **Rules for anyone (or any AI) writing from it:**
> 1. Use only the facts and numbers written here. Do not invent measurements, features, test results or hardware.
> 2. Section 12 lists what is **not done yet**. Do not describe those items as finished.
> 3. Section 13 lists corrections to earlier weekly reports (Week 1, Week 3). Use the corrected facts.
> 4. Personal contributions (who did what) are not recorded here; ask the team.
>
> **Later work (2026-12-10: 60 fps, calibration, per-exhibit 3D content) is recorded separately in `docs/REPORT_PERIOD_2.md`.** **Period 3 (2026-12-20: narration, authoring tool, 30 fps cap, latency and performance) is in `docs/REPORT_PERIOD_3.md`.**
>
> Course: Embedded Multimedia Systems, semester 20261. Project #13.
> Team: Tran Gia Huy (20233853), Nguyen Le Trung Hieu (20233849), Nguyen Dinh Hoang Ha (20233847).
> Date of this record: 2026-12-09. Code folder on the device: `~/ar-museum-guide/` on the Raspberry Pi (`pi4`). Fixed addresses: wifi 192.168.1.253 (main), cable 192.168.1.252.

---

## 1. Project brief (from the course project list)

| Item | Requirement |
|---|---|
| Title | Marker-Based AR Museum Guide |
| Goal | Handheld guide that overlays 3D content and plays narration when pointed at exhibits |
| Minimum technical specs | Pi + camera + touchscreen, OpenCV (ArUco), OpenGL ES, audio out, AAC narration files |
| Work package 1 (WP1) | Marker detection & pose estimation |
| Work package 2 (WP2) | 3D overlay rendering with OpenGL ES |
| Work package 3 (WP3) | Synchronized audio narration & content authoring tool |
| Minimum outcomes | HW: handheld guide device. SW: AR tracker, renderer, narration player, content authoring tool |

Preliminary grading rubric: Innovation & Creativity 15 %, Technical Depth 20 %, Multimedia Integration 20 %, Hardware–Software Co-Design 15 %, Functionality & Performance 15 %, Usability & UX 10 %, Documentation & Presentation 5 %, Reusability & Future Potential 5 %.

**Concept in one paragraph.** Each exhibit has a printed ArUco marker next to it, like a museum label. The handheld device (Raspberry Pi 4 + camera + small screen + speaker) sees the marker, reads its ID (which exhibit it is), and computes the marker's exact 3D position and tilt relative to the camera. The device then draws 3D content (an outline around the exhibit, an info pin, later a 3D model) locked onto the real scene on its screen, and plays the narration for that exhibit. The system never "recognises" the object itself; the marker gives identity and a 3D coordinate frame, and content is placed relative to the marker.

---

## 2. Status at a glance (2026-12-09)

| Work package / item | Status |
|---|---|
| Pi set-up, camera, libraries | **Done** |
| WP1 marker detection | **Done**, measured |
| WP1 pose estimation + smoothing | **Done**, measured; **camera calibrated** (RMS 0.85 px) |
| WP2 OpenGL ES 3D overlay | **Done**: per-exhibit 3D models from content packages (3 generated examples); real exhibit models not yet |
| Screen (2.8" SPI TFT) | **Done**: own driver, viewport 60 fps, AR 38–42 fps on the screen |
| Camera viewport + on-screen stats | **Done** |
| Boot behaviour (viewport starts at power-on) | **Done** |
| WP3 narration player + audio sync | **Not started** (next step, step 4) |
| WP3 content packages + authoring tool | **Partly**: package format + loader + example generator + preview done; authoring tool not yet |
| Buttons (instead of touch) | **Not started** |
| Handheld enclosure, battery | **Not started** |

---

## 3. Hardware

### 3.1 Components actually used
| Part | Details (as measured/identified on the device) |
|---|---|
| Computer | Raspberry Pi 4 Model B **rev 1.5, 1 GB RAM** (905 MiB usable). CPU 4× Cortex-A72 up to 1.8 GHz. GPU VideoCore VI (Mesa driver "V3D 4.2.14.0"). |
| OS | Debian 13 "trixie" (Raspberry Pi OS Lite, 64-bit, no desktop), kernel 6.18 |
| Storage | 57 GB SD card (6 % used) |
| Camera | **OV5647** (Raspberry Pi Camera Module v1, 5 MP, fixed focus) on CSI. Modes include 640x480 @ 62.5 fps. Mounted **upside down** and **sideways** in the current set-up (handled in software, see 6.1). |
| Screen | **2.8" TFT SPI module, 240×320, red PCB, "V1.1"**, ILI9341-class controller, **no touch** (the touch chip footprint U1 is empty), SD-card slot unused. Has its own 3.3 V regulator (U2, jumper J1 open) → **VCC must be 5 V**. |
| Audio out | 3.5 mm headphone jack (bcm2835) and 2× HDMI audio. Speaker not yet tested. |
| Power | USB-C supply. A weak cable/supply caused under-voltage warnings early on and a disconnect once; replaced → `throttled=0x0`. |
| Markers | Printed sheet: **5 × 7 grid, dictionary DICT_6X6_250**, IDs 0–34 (an ArUco GridBoard). A second smaller sheet with the same IDs also exists. |

### 3.2 Screen wiring (final, working)
Pi 4 40-pin header, physical pin numbers. Odd pins = inner row, even = outer row; pin 1 nearest the SD-card end.

| Screen pin | Pi pin | Pi signal | Wire colour used |
|---|---|---|---|
| VCC | **2** | **5 V** | red |
| GND | 6 | GND | black |
| CS | 24 | GPIO 8 (SPI0 CE0) | grey |
| RESET | 22 | GPIO 25 | purple |
| DC | 18 | GPIO 24 | green |
| SDI (MOSI) | 19 | GPIO 10 | yellow |
| SCK | 23 | GPIO 11 | orange |
| LED (backlight) | 17 | 3.3 V | blue |
| SDO (MISO) | 21 | GPIO 9 | white |

`/boot/firmware/config.txt` contains `dtparam=spi=on` (no display overlay; the screen is driven by our own user-space driver, see 6.3).

### 3.3 Hardware debugging history (useful for the report: "challenges")
1. **White screen, nothing drawn.** The kernel driver loaded and sent frames without errors, but the panel stayed white.
2. **Power:** VCC was on 3.3 V. The board's regulator drops voltage, so the controller got too little; moved VCC to **5 V** (photo of the PCB confirmed the regulator U2 and open J1).
3. **Still white → electrical diagnosis from software:** we wrote `scripts/tft_probe.py`, which bit-bangs the SPI pins through `/dev/gpiomem` to ask the display controller for its status (commands 0x0A, 0x0C, 0x0B, 0x04). All replies were 0xFF (no answer). A second test switched each signal pin to input with pull-up then pull-down to detect accidental shorts to GND/VCC: none.
4. **Photos of both ends of the wiring** showed **CS and SDO swapped** (grey on pin 21, white on pin 24). After swapping, the boot console appeared on the screen.
5. **Picture transposed + mirrored with an undrawn strip** for every rotation of the kernel `fbtft` driver → wrote our own driver and found the correct orientation by test (see 6.3).
6. **Pi disappeared from the network** once: bad power cable; replaced.

---

## 4. Software environment

| Item | Version / note |
|---|---|
| Python | 3.13.5 |
| OpenCV | 4.10.0 from Debian apt (`python3-opencv`), new ArUco API (`cv2.aruco.ArucoDetector`) available |
| NumPy | from apt |
| Picamera2 | 0.3.39 (libcamera stack) |
| PyAV | 14.2 (FFmpeg bindings, for AAC later) + `ffmpeg` |
| OpenGL ES | **OpenGL ES 3.1**, GLSL ES 3.10, EGL 1.5, Mesa 26.2 |
| GL binding | **our own** ctypes binding (`renderer/gles.py`); moderngl could not be built for Python 3.13/arm64 and `libGLESv2` was not installed |
| spidev | Python `spidev` module (for the screen) |
| Access | SSH with key login (user `pi`). Installs needing sudo were run by the team. |

---

## 5. System architecture

### 5.1 Pipeline (current implementation)

```
 OV5647 camera ──CSI──► libcamera ISP (debayer, scale, 180° flip)  [hardware, free]
        │ 640x480 BGR, 59–60 fps
        ▼
 ┌──────────────── main process ───────────────────────────────────────────┐
 │ camera thread : keeps only the newest frame (LatestFrame)               │
 │ tracker thread: ArUco detect → solvePnP (IPPE_SQUARE) → PoseFilter      │
 │                 ~45–53 Hz, ~18–21 ms per run                           │
 │ main thread   : newest frame → turn 90° + crop + scale to 320x240       │
 │                 → OpenGL ES render on the GPU (background + 3D content) │
 │                 → read back → RGB565 in panel order                     │
 └──────────────────────────────┬──────────────────────────────────────────┘
                                │ 150 KB per frame over a pipe
 ┌──────────────── display process (own CPU core) ─────────────────────────┐
 │ ILI9341 driver: SPI 62.5 MHz, 320x240 RGB565, ~20.5 ms per frame         │
 └──────────────────────────────────────────────────────────────────────────┘
                                ▼
                     2.8" TFT (handheld view)
```

- **Newest-frame-wins** between stages: no queue can grow, so latency stays bounded and a slow stage only drops frames.
- **CPU/GPU split (HW–SW co-design):** the ISP does scaling and flipping, the CPU does detection and pose, the GPU does compositing and 3D, and a dedicated CPU core feeds the SPI display.
- Planned (WP3): audio thread/process with the narration clock as master clock (Section 11).

### 5.2 Guide state machine (designed in Week 1, to be implemented in step 4)
IDLE → TRACKING (marker seen) → PLAYING (narration for that marker ID) → LOST (marker not seen; 1 s grace before pausing) → back to PLAYING (resume) or switch to another exhibit.

### 5.3 Code layout (`~/ar-museum-guide/`)

| Path | Purpose |
|---|---|
| `README.md` | Overview, folder layout, boot behaviour |
| `docs/PLAN.md` | Step-by-step plan with checkpoints |
| `docs/RESEARCH.md` | Technical background notes |
| `docs/CHECKPOINT_0..3B*.md` | Results per step (source of the numbers here) |
| `docs/SCREEN_WIRING.md` | Screen wiring + set-up |
| `docs/LOG.md` | Dated work log |
| `scripts/00_check_env.sh` | Read-only system check |
| `scripts/01_install.sh` | Installs OpenCV, Picamera2, PyAV, ffmpeg |
| `scripts/tft_probe.py` | Screen wiring probe (bit-banged SPI read of controller status) |
| `scripts/display_start.sh` / `display_stop.sh` | Boot-time screen app with auto-restart / stop it |
| `tracker/detect_live.py` | Step 1: headless ArUco detection + FPS, "auto" mode tries 6 dictionaries |
| `tracker/pose.py` | Marker pose (solvePnP IPPE_SQUARE) + `PoseFilter` smoothing |
| `tracker/pose_live.py` | Step 2: headless pose test, axes + box drawing, jitter statistics |
| `calib/board.py` | Marker sheet (GridBoard 5×7, DICT_6X6_250), camera file load/save |
| `calib/capture_calib.py` | Automatic calibration view capture (sharpness/diversity filter) |
| `calib/calibrate.py` | Calibration with automatic gap/marker ratio search |
| `calib/camera.yaml` | Camera model in use (datasheet estimate) |
| `renderer/gles.py` | Own OpenGL ES 3.1 + EGL binding (ctypes), off-screen framebuffer |
| `renderer/ar_renderer.py` | GLSL ES shaders, camera background, 3D content per marker |
| `renderer/ar_live.py` | Step 3: AR view streamed to a browser (MJPEG, port 8080) |
| `renderer/tft_spi.py` | Own ILI9341 SPI driver + display process (`TFTProcess`) |
| `renderer/tft_orient_test.py` | Orientation finder (16 MADCTL/window combinations) |
| `renderer/viewport.py` | Camera viewport on the TFT |
| `renderer/ar_tft.py` | **Handheld AR view on the TFT** (main app so far) |
| `renderer/osd.py` | On-screen stats: fps, temperature, CPU load/clock, GPU load, throttle flags |
| `renderer/fbscreen.py`, `renderer/screen_test.py` | Old framebuffer path (kernel driver), kept for reference |
| `tests/` | Saved test images |

---

## 6. Implementation details by work package

### 6.1 Camera
- Captured through **Picamera2/libcamera** (the CSI camera does not work through `cv2.VideoCapture`).
- The ISP is asked for the final size and for `Transform(hflip=1, vflip=1)` (= 180° turn, camera mounted upside down). This costs no CPU.
- The camera is also mounted **sideways** in the current set-up: the view is turned **90° clockwise** in software (`--cam-rotate`, default 90). For the screen: 640×480 → turn → middle 480×360 (4:3) → scale to 320×240, so it fills the screen (some field of view lost top/bottom).
- 640×480 at up to 60 fps is used (raw sensor mode 62.5 fps).

### 6.2 WP1: marker detection and pose estimation
**Detection.**
- OpenCV 4.10 `cv2.aruco.ArucoDetector` with `DICT_6X6_250` and `CORNER_REFINE_SUBPIX` (sub-pixel corners → steadier pose).
- The printed markers' dictionary was found automatically: the "auto" mode of `tracker/detect_live.py` tried 6 dictionaries; DICT_6X6_250 matched (31 markers, 30 of them in 100 % of frames). A few false hits appeared only in other dictionaries (≤13 % of frames) and disappear when one dictionary is used.
- Frames where the same ID appears twice (two sheets in view) are skipped for pose, to avoid wrong poses.

**Pose.**
- Per marker: the 4 corners in the marker frame are (±s/2, ±s/2, 0); `cv2.solvePnP(..., flags=SOLVEPNP_IPPE_SQUARE)` gives rotation `rvec` and translation `tvec` (camera frame).
- Marker side length `s` is a parameter (`--marker-mm`, default 30 mm; **measured: 30 mm** on the A4 print). Distances scale linearly with it; the drawing on screen does not depend on it.

**Smoothing (`PoseFilter`).**
- Position: exponential filter, α = 0.35.
- Rotation: quaternion normalized-lerp with the same α; if the rotation jumps by more than 60° in one frame (the known front/back ambiguity of a flat square, "IPPE flip"), the update is damped 5×.
- Hold: the last pose is kept for 0.3 s after a marker is lost, so the overlay does not blink on short occlusion.

**Camera model.**
- Currently a **datasheet estimate**: OV5647 focal length 3.6 mm, pixel 1.4 µm, 640×480 mode = 2560×1920 area scaled by 4 → effective pixel 5.6 µm → fx = fy = 642.9 px, principal point (320, 240), no distortion, horizontal FOV ≈ 52.9°.
- **Calibrated on 2026-12-10** (`calib/capture_calib.py` + `calib/calibrate.py`): the printed 5×7 sheet (A4, 30 mm markers, taped flat to a wall) is used as an ArUco GridBoard, and the handheld is moved around it. Capture saves only sharp, diverse views (≥10 markers, Laplacian sharpness threshold, pose-diversity descriptor) and guides the user on the TFT (live view, n/25 counter, tips, green flash). 25 views in 53 s. The unknown gap/marker ratio is found by minimum reprojection error (0.266).
- Result (k3 fixed at 0, because the full model over-fitted with k3 = −10.3): **RMS 0.851 px**, fx = 686.9, fy = 688.9, cx = 326.0, cy = 232.5, dist = [0.296, −0.404, 0.001, −0.002, 0], FOV 50.0° × 38.4°. The datasheet focal length was ~7 % too small.
- The datasheet estimate below was used before calibration:

### 6.3 Screen: own ILI9341 SPI driver (`renderer/tft_spi.py`)
- The kernel `fbtft` driver (`dtoverlay=fbtft,...ili9341...`) worked electrically but showed the image transposed/mirrored with an undrawn strip for every `rotate` value, because its pairing of MADCTL (memory access control register) and address window does not match this module's glass.
- Replaced by a user-space driver (~150 lines): reset + ILI9341 init sequence, MADCTL, column/page address window, RGB565 pixels over `/dev/spidev0.0`; DC and RESET toggled through `/dev/gpiomem` (no root at run time).
- **Orientation found experimentally** with `renderer/tft_orient_test.py`, which showed 16 combinations (8 MADCTL values × 2 window sizes) with a numbered test picture. Result: **MADCTL = 0x60** (MX | MV, RGB order) and window **240×320**, plus a vertical flip and 90° turn of our landscape image, which equals **one transpose**. The test picture showed that 0xE8 filled the screen but was mirrored with red/blue swapped; flipping one axis bit and the BGR bit fixed both.
- **SPI clock 83.3 MHz** (core clock 500 MHz / 6), raised from 62.5 MHz on 2026-12-10, see 7.5. At 62.5 MHz: One full 320×240 frame = 153,600 bytes = **20.5 ms → 48.9 fps** raw. Per-transfer overhead measured at ~0.02 ms (spidev buffer 4096 bytes → 38 transfers per frame).
- Fast path from the GPU: the GL read-back (RGBA, rows bottom-up) is turned straight into panel order: `rot90cw(bottom-up) == transpose(top-down)`, then `cvtColor(RGBA→RGB565)` and a byte swap (big-endian on the wire). No separate flip or BGR step.
- **Display process (`TFTProcess`):** the SPI writes run in a separate process pinned to its own CPU core (`os.sched_setaffinity`); the main process hands over each frame through a pipe when the display process says "ready". This overlaps the SPI transfer of frame N with rendering frame N+1. The child closes the inherited parent pipe end and also checks its parent PID, so it exits if the main program dies (bug found and fixed while testing the boot auto-restart).

### 6.4 WP2: OpenGL ES rendering (`renderer/gles.py`, `renderer/ar_renderer.py`)
- **Headless GPU context:** EGL 1.5 `EGL_PLATFORM_SURFACELESS_MESA`, `EGL_OPENGL_ES_API`, context version 3.1, `EGL_KHR_no_config_context`; render into an off-screen framebuffer (RGBA8 color + DEPTH24_STENCIL8), read back with `glReadPixels`. All GL functions are loaded via `eglGetProcAddress`, so no extra libraries are needed.
- **Pass 1: camera background:** the camera frame is uploaded as an RGBA texture (RGBA upload measured 1.7 ms vs 6.5 ms for RGB at 640×480) and drawn as a full-screen quad.
- **Pass 2: 3D content per marker:**
  - wireframe outline box (stands in for the exhibit outline), drawn with lines
  - a lit, spinning octahedron "info pin" floating above it
  - translucent box faces (alpha 0.22, blending on, depth writes off, drawn last)
- **Matrices:**
  - Projection from the camera intrinsics (w, h image size; n, f near/far): `P = [[2fx/w, 0, 1−2cx/w, 0], [0, 2fy/h, 2cy/h−1, 0], [0, 0, −(f+n)/(f−n), −2fn/(f−n)], [0, 0, −1, 0]]`
  - Model-view: `diag(1,−1,−1,1) · [R|t]`, converting the OpenCV camera frame (y down, z forward) to OpenGL (y up, z backward)
  - Matrices are uploaded transposed (NumPy row-major → GL column-major)
- **Turned view:** for the 90° camera turn, the tracker still uses the original image and K. Only rendering is turned: `K_view` (turned, cropped, scaled intrinsics) and marker poses multiplied by the in-plane rotation `Rz`. Verified numerically for 0/90/180/270°: the projected point and the drawn point agree within **0.3 px**.
- Lighting: simple two-sided Lambert in view space (ambient 0.35 + diffuse 0.65).

### 6.4b Exhibit content packages (`renderer/content.py`, `authoring/make_examples.py`)
- One folder per exhibit in `content/`: `manifest.json` + a Wavefront OBJ model. Manifest fields: `marker_id`, `title`, `info`, `model`, `up` (y or z), `size_mm` (largest dimension), `mount` (wall: the model stands up along the marker's y axis and touches the wall; table: it stands out of the marker), `offset_mm`, `rotate_deg`, `spin_dps`, `color`, `narration` (reserved for step 4).
- Loader: minimal OBJ reader (vertices, normals, polygons → triangles, flat normals if none), converts to z-up and normalises (largest dimension 1, centred, base at 0). A broken package is reported and skipped, never stops the guide. Duplicate marker IDs are rejected.
- Renderer: each exhibit's model is uploaded to the GPU once; markers with a package get their model (lit, coloured, optional slow spin) and a thin frame on the marker; others are ignored (or get the placeholder with `--show-unknown`). Only markers with a package are pose-estimated, which saves tracker time.
- 2D: name tag above each model (projected anchor point; overlapping tags stack upward) and an info bar for the nearest exhibit (ID, title, info, distance in cm), the place where step 4's captions will appear.
- Examples generated in code: marker 10 Ceramic Vase (lathe profile, 864 triangles, 40 mm), 11 Stone Column (fluted shaft, 1560 triangles, 45 mm), 12 Step Pyramid (stacked blocks, 84 triangles, 35 mm).
- `renderer/content_preview.py` renders all packages on synthetic wall markers without the camera (for checking new content).

### 6.5 On-screen display (`renderer/osd.py`)
One status line at the top of the screen, updated every second by a background thread, read from cheap kernel files:
- fps
- SoC temperature (`/sys/class/thermal/thermal_zone0/temp`)
- CPU load (`/proc/stat`)
- CPU clock (`scaling_cur_freq`)
- **GPU load** (V3D driver `gpu_stats`: busy ns per queue / elapsed ns)
- red warnings for under-voltage / throttled / temperature limit (`vcgencmd get_throttled`)

### 6.6 Boot behaviour
`cron @reboot` (user `pi`, no root) → `scripts/display_start.sh`, which runs the camera viewport (or `APP=ar_tft` for the AR view) in a loop and restarts it 2 s after any exit. Logged to `logs/display.log`. Tested: start at boot works; killing the app → restarted after 2 s with no leftover processes.

---

## 7. Measured results (all on the Pi 4, 1 GB)

### 7.1 Camera and detection (checkpoint 1)
| Test | Result |
|---|---|
| Camera raw rate 640×480 | 60.1 fps |
| Detection, 1 dictionary, ~31 markers in view | **22.9 fps, 35 ms/frame** |
| Detection, 1 dictionary, no markers | 28.1 fps, 26 ms/frame |
| Detection, "auto" mode (6 dictionaries) | 4.3 fps (only for identifying the prints) |
| Stability on the printed sheet | 30 of 31 markers detected in 100 % of frames, 1 (partly hidden) in 79 % |

### 7.2 Pose (checkpoint 2; still scene, ~21 markers at 38–53 cm, assumed 30 mm marker size)
| Test | Result |
|---|---|
| Speed (headless, single thread, 21 markers) | 14.6 fps: detection 39 ms + pose/filter 19 ms per frame |
| Jitter (std. dev. of position) | mean **2.37 mm raw → 1.18 mm smoothed (−50 %)** |
| Worst axis | depth z: 4–5 mm raw at ~50 cm → ~2 mm smoothed |

### 7.3 OpenGL ES (checkpoint 3; browser stream, single thread, 4 markers drawn)
| Item | Result |
|---|---|
| End-to-end | 9.8 fps → **11.4 fps** after optimization |
| Render time (benchmark) | 34 ms → **18 ms**: RGBA upload instead of RGB (6.5 → 1.7 ms); flip + colour swap of the read-back with OpenCV instead of NumPy slicing (18.5 → ~5 ms) |
| Per frame (after) | capture 5.9 · detect 39.8 · pose 5.5 · render 24.2 · JPEG 12.0 ms |

### 7.4 Screen and handheld AR view (checkpoint 3b)
| Version | Screen fps | Finding |
|---|---|---|
| Screen raw SPI (62.5 MHz) | 48.9 | 20.5 ms per full frame |
| Camera viewport, first version | ~31 | camera 59 fps |
| AR on TFT, one process | 24.6 | `show()` 33 ms although SPI alone is 20.5 ms |
| + GPU read-back straight to panel order | 26.0 | conversion was not the main cost |
| Bench: SPI write while another Python thread is busy | – | **213 ms instead of 20.6 ms → Python GIL contention** |
| + SPI output in its own process | 29.1 | SPI write still 28.9 ms: CPU contention |
| + display process pinned to its own core | **35.1–35.6** | SPI back to 20.5 ms; tracker 45–51 Hz |
| + 90° camera turn + on-screen stats | **38.1** | camera 59 fps, tracker 47 Hz, CPU 74 %, 63 °C, 1.8 GHz |
| Viewport with stats in its own display process | 35.2 average | dips to ~30 when the CPU clocks down to 1.0 GHz at low load (SPI write then 27 ms) |

### 7.5 Reaching 60 fps (2026-12-10)
| Item | Result |
|---|---|
| Camera driver limit (OV5647, 640x480) | 62.5 fps max; asking 90/120 fps still gives 62.9 fps |
| SPI bus time per frame | 62.5 MHz: 20.6 ms (49 fps) · 83.3 MHz: 15.7 ms (64 fps) · 125 MHz: 10.8 ms (93 fps, not tried on the panel) |
| Viewport at 83.3 MHz, CPU clock dropping to 1100 MHz (`ondemand` governor) | ~40 fps |
| Viewport at 83.3 MHz + `performance` governor (CPU fixed at 1800 MHz) | **60.1 fps = camera rate**, CPU 18 %, 47 °C with fan |
| Fan added: AR view 60 s | 48 → 52 °C (63 °C before, at higher CPU load) |

Thermal: 48–64 °C under these loads, no thermal throttling observed. A reported drop to "23–24 fps" was investigated with the on-screen stats: not thermal (52 °C, 1.8 GHz); it was the viewport running the SPI output in its main process, and was fixed by the display process.

---

## 8. Design decisions and why (for "technical depth" and "co-design" sections)

| Decision | Reason |
|---|---|
| ArUco DICT_6X6_250 | Matches the printed sheet; 250 IDs is enough for many exhibits |
| One marker per exhibit (start), multi-marker later | One marker = like a museum label; several markers per exhibit would add robustness to occlusion and less jitter (possible extension) |
| solvePnP IPPE_SQUARE + temporal filter | Accurate for square planar markers; filter halves jitter; flip damping handles the IPPE ambiguity |
| Datasheet camera model for now | Calibration capture needs manual sheet movement; the overlay works and real calibration can be dropped in later (same file) |
| Own OpenGL ES binding over EGL (ctypes) | No suitable package for Python 3.13 arm64 without root; gives direct control and no dependencies |
| Headless EGL + read-back | No HDMI screen; same renderer feeds a browser stream or the SPI screen |
| Own SPI display driver instead of kernel fbtft | fbtft could not orient this module; own driver allows any MADCTL/window and run-time changes |
| Separate display process on its own core | Python's GIL made SPI writes 10× slower under load; process + core pinning restored full speed |
| Newest-frame-wins threading | Bounded latency; slow stage drops frames instead of queuing |
| ISP for scaling/flip | Free in hardware, saves CPU |
| 320×240 rendering | Matches the screen; less GPU and read-back work |
| Push buttons instead of touch (planned) | The screen has no touch controller; GPIO buttons are cheap and robust in a handheld |

---

## 9. How to run (on the Pi, in `~/ar-museum-guide/`)

At boot the camera viewport starts automatically. **Stop it before running anything else that uses the camera or screen:** `scripts/display_stop.sh`.

| What | Command |
|---|---|
| Handheld AR view on the TFT | `python3 renderer/ar_tft.py --seconds 300` |
| Camera viewport on the TFT | `python3 renderer/viewport.py --seconds 300` |
| AR view in a browser (no screen) | `python3 renderer/ar_live.py --seconds 120`, then open `http://192.168.1.253:8080/` |
| Detection test (headless) | `python3 tracker/detect_live.py --dict 6X6_250 --seconds 15` |
| Pose test (headless) | `python3 tracker/pose_live.py --marker-mm 30 --seconds 15` |
| Calibration | `python3 calib/capture_calib.py` (move the sheet ~2 min), then `python3 calib/calibrate.py` |
| Screen orientation test | `python3 renderer/tft_orient_test.py --current` |
| System check | `bash scripts/00_check_env.sh` |
| Make AR the boot app | `scripts/display_stop.sh; APP=ar_tft setsid nohup scripts/display_start.sh >/dev/null 2>&1 &` |

---

## 10. Test images available (`tests/`)
| File | Shows |
|---|---|
| `tests/cam_test.jpg` | First camera photo from the Pi (upside down, before the software turn) |
| `tests/detect/frame_010s.jpg` | DICT_6X6_250 sheet with detected markers outlined |
| `tests/still_ids.jpg` | Two sheets in view with duplicate IDs (why duplicates are filtered) |
| `tests/pose/pose_012s.jpg` | 3D axes and wireframe boxes on markers (pose) |
| `tests/ar/ar_015s.jpg` | OpenGL ES render: boxes, translucent faces, gold info pins |
| (team photos) | Screen photos taken by the team: orientation test picture, boot console |

---

## 11. Next steps (planned, not done)
1. **Step 4: narration player + sync (WP3a).** Play one AAC narration per exhibit (PyAV/FFmpeg → ALSA, 3.5 mm jack); state machine IDLE/TRACKING/PLAYING/LOST with 1 s grace, resume and switch; audio position as master clock for captions and 3D cues. Measure marker-to-sound delay and audio–caption drift. Test narrations can be generated with text-to-speech if no recordings exist. Needs a speaker.
2. **Step 5: content packages + authoring tool (WP3b).** Package per exhibit `content/<id>/manifest.json` (marker ID, title, 3D model glTF/OBJ, scale/offset, narration file, cue list); a small authoring tool (likely a web page served by the Pi) to create packages without code.
3. **Real 3D models** (glTF) instead of the box + pin placeholder.
4. **Buttons** on GPIO (Replay / Next / Volume), since the screen has no touch.
5. **Run the real camera calibration** and measure the marker side length.
6. **Handheld build:** enclosure, battery, speaker; measure power and run time.
7. **Optional performance:** CPU governor "performance" (needs sudo) to avoid clock drops; detection in a region of interest.
8. **Final docs:** updated UML (use case, component, sequence, state machine), test report, user guide, demo video.

---

## 12. Not done / limitations (do not report as finished)
- No audio narration yet; no AAC playback tested; no speaker connected and tested.
- No authoring tool yet (packages are edited by hand / generated by a script).
- No real 3D exhibit models: the three examples (vase, column, pyramid) are generated shapes.
- Per-exhibit content has been verified with a camera-free render (`tests/content_preview.jpg`); the live test on the printed sheet is pending.
- Calibration views were mostly in the middle of the picture; a re-run with more views at the image edges could refine the lens distortion.
- Detection range and tilt limits not measured systematically.
- No touch input; no buttons yet.
- No enclosure, no battery; device is a desk set-up.
- The AR view on the TFT was measured for speed but not yet photographed with markers in view (`tests/ar_tft.jpg` is saved automatically on the first frame with markers).
- Accuracy of pose was measured as jitter (repeatability), not against ground-truth distances.

---

## 13. Corrections to earlier weekly reports
| Earlier report said | Actual |
|---|---|
| Raspberry Pi 4B **4 GB** | Pi 4B **1 GB** (rev 1.5) |
| Marker dictionary **DICT_4X4_50**, 5 cm | Printed sheet is **DICT_6X6_250**, 5×7 grid |
| **7-inch** official touchscreen | **2.8" SPI TFT, 240×320, no touch** |
| Screen controlled via **I2C** (Week 3) | Screen uses **SPI** (I2C is not used) |
| OpenGL ES 3.1 "checked" | Confirmed on the device: OpenGL ES 3.1, Mesa V3D 4.2 |
| Jira board (Week 1) / Trello (template) | Use whichever the team actually uses; this record does not track it |
| Week 3: "~50 °C idle" | Confirmed: 50–57 °C idle, up to 64 °C under AR load, no thermal throttling |

---

## 14. Progress-report material (maps to the course template)

**a. Overall summary (this period).**
- The Pi now runs the complete visual AR chain: camera → ArUco detection → pose estimation with smoothing → OpenGL ES 3D overlay → 2.8" SPI screen.
- The handheld AR view runs at **35–38 fps**, and the viewport starts automatically at boot.
- Narration (WP3) has not started.
- Cumulative progress estimate (the team should confirm): WP1 and WP2 basically working; WP3 not started.

**b. System design.** Pipeline in Section 5.1: threads with newest-frame-wins hand-off, a separate display process on its own CPU core, and the ISP/CPU/GPU split.

**c. System modeling.** UML from Week 1 (use case, component, sequence, state machine) is still valid. Update it with:
- the display process
- the tracker thread
- the turned-view rendering
- the GPIO buttons in place of touch

**d. HW/SW development.**
- HW: screen wired and debugged (5 V VCC, CS/SDO swap) and camera mounted; Section 3.
- SW: own GL ES binding, renderer, own SPI display driver, OSD and boot service; Section 6.

**e. Testing.** All numbers in Section 7.

**f. Remaining issues.** Section 12.

**g. Tasks for next period.** Section 11, items 1–2 first.

**h. Milestone.** "Marker tracking + 3D shape on the device screen" is reached. The next milestone is "+ synchronized narration".

---

## 15. Glossary
| Term | Meaning |
|---|---|
| **ArUco** | Square black-and-white fiducial markers with an ID, detected by OpenCV |
| **Pose** | The 3D position (`tvec`) and orientation (`rvec`) of a marker relative to the camera |
| **solvePnP / IPPE_SQUARE** | Algorithm computing pose from 2D corners and known 3D marker geometry; IPPE is specialised for planar squares |
| **Intrinsics K** | Camera matrix (focal lengths fx, fy; principal point cx, cy) |
| **MADCTL** | ILI9341 register controlling the scan direction (row/column exchange, mirroring, RGB/BGR order) |
| **RGB565** | 16-bit pixel format (5 bits red, 6 green, 5 blue) used by the screen |
| **EGL** | API that creates OpenGL ES contexts; "surfaceless" = no window, off-screen rendering |
| **GIL** | Python's global interpreter lock: one thread runs Python code at a time |
| **ISP** | Image signal processor inside the Pi that converts raw sensor data, scales and flips for free |
| **fbtft** | Linux kernel driver family for small SPI displays (not used in the final set-up) |
