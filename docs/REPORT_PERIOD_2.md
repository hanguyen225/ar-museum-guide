# Project 13: Marker-Based AR Museum Guide: Progress Record, Period 2

> **How to use this document.** This record covers only the work done **after** the first record (`docs/PROJECT_REPORT_SOURCE.md`, dated 2026-12-09). It is source material for the next progress report and can be given to a person or an AI.
> **Rules for anyone (or any AI) writing from it:**
> 1. Use only the facts and numbers written here. Do not invent measurements, features or results.
> 2. Section 9 lists what is **not done** or not verified. Do not present those items as finished.
> 3. Background (hardware, pipeline, earlier results) is in `docs/PROJECT_REPORT_SOURCE.md`; this file does not repeat it.
> 4. Who did what is not recorded; the team adds it.
>
> Course: Embedded Multimedia Systems, Project #13. Period: 2026-12-09 (evening) to 2026-12-10.

---

## 1. Summary of the period

| # | Work item | Result |
|---|---|---|
| 1 | Camera view turned 90° (handheld mounting) | Viewport and AR view turned; tracking unchanged; overlay alignment verified within 0.3 px |
| 2 | On-screen status bar | fps, temperature, CPU load + clock, GPU load, core voltage, power/throttle state |
| 3 | Boot behaviour | AR view (camera, markers, 3D exhibits) starts by itself at power-on and restarts if it exits |
| 4 | Network | Fixed addresses: wifi 192.168.1.253 (main), cable 192.168.1.252 (fallback) |
| 5 | Cooling | Fan added; AR load 52 °C instead of 63 °C |
| 6 | Speed research + 60 fps | Camera limit 62.5 fps found; screen SPI clock raised to 83.3 MHz; CPU kept at full clock; **viewport 60 fps** (was 23–35) |
| 7 | Camera calibration | Done with on-screen guidance: 25 views in 53 s, **RMS 0.85 px**; focal length was 7 % off in the datasheet estimate |
| 8 | **Per-exhibit 3D content** | Content packages (one folder per exhibit), 3 example exhibits on markers 10/11/12, name tags, info bar, camera-free preview |
| 9 | Automatic upright placement | Models stand upright whether the marker is on a wall (any rotation) or on a table; decision verified with logged live data |

Overall status after this period: WP1 (tracking) complete with real calibration; WP2 (rendering) now shows exhibit-specific 3D content; WP3 has the content-package format; narration audio and the authoring tool are still open.

---

## 2. Camera view orientation (item 1)

- **Problem:** in the handheld set-up the camera sits sideways, so the picture on the screen was turned by 90°.
- **Solution:**
  - The camera picture is turned **90° clockwise** in software (`--cam-rotate`, environment `CAM_ROTATE`, default 90).
  - For the screen: 640×480 → turn → keep the middle 480×360 (4:3) → scale to 320×240, so the picture fills the screen.
- **AR consistency:**
  - The tracker keeps working on the original (unturned) image with the original camera matrix, so tracking accuracy is unchanged.
  - Only the drawing is turned. The renderer gets a turned/cropped/scaled camera matrix `K_view`, and every marker pose is multiplied by the in-plane rotation `Rz` (function `view_transform` in `renderer/ar_tft.py`).
- **Verification:** for 0°, 90°, 180° and 270°, a 3D point drawn into the camera image and the same point projected through `K_view · Rz` agree within **0.3 px**.

## 3. On-screen status bar (item 2, `renderer/osd.py`)

A background thread reads cheap kernel files once a second; the bar is drawn on every frame.

| Shown | Source |
|---|---|
| fps (rolling, per second) | frame counter |
| SoC temperature (orange above 75 °C) | `/sys/class/thermal/thermal_zone0/temp` |
| CPU load | `/proc/stat` (busy / total time) |
| CPU clock | `/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq` |
| GPU load | V3D driver `gpu_stats` (busy ns per queue / elapsed ns) |
| CPU core voltage | `vcgencmd measure_volts core` |
| Power status | live under-voltage alarm (`/sys/class/hwmon/*rpi_volt*/in0_lcrit_alarm`, trips below ~4.63 V) and `vcgencmd get_throttled` history. Green `PWR OK`, yellow `PWR OK (sagged earlier)`, red `PWR LOW <4.63V NOW` |
| THROTTLED / TEMP LIMIT | `vcgencmd get_throttled` bits |

- **Finding:** the Raspberry Pi 4 has **no current or input-voltage sensor** (the Pi 5 has one; `vcgencmd pmic_read_adc` → "Command not registered"). Amps and watts cannot be shown without extra hardware (e.g. an INA219 module on I2C). The team decided not to add one.
- **Finding:** with the status bar, a drop of the viewport to 23–24 fps was shown to be **not thermal** (52 °C, 1.8 GHz). The cause was the viewport sending frames to the screen from its main process, where it waited on the camera thread. Moving the SPI output into its own process (as in the AR view) gave **35 fps**.
- **Finding:** during AR use with the fan, the status bar showed `PWR LOW <4.63V NOW` and `THROTTLED`: the power supply/cable sags under full load (see 9).

## 4. Boot behaviour (item 3)

- `cron @reboot` for user `pi` (no root needed) runs `scripts/display_start.sh`. It starts the AR view (default since the end of period 2; plain camera with `APP=viewport`) and restarts it 2 s after any exit; log in `logs/display.log`. `scripts/display_stop.sh` stops it (needed before any other camera/screen program).
- **Tested:** start as cron does it; killing the app → restarted after 2 s; reboot → viewport appears by itself (confirmed by the team). Default later switched to the AR view: restarted, log shows `ar_tft.py` running at about 47 fps with no markers.
- **Bug found and fixed while testing:** when the main program was killed, its display child process stayed alive and kept the screen. Two causes:
  - the child inherited the parent's end of the pipe, so it never saw end-of-file
  - a hard kill sends no signal to the child

  Fix: the child closes the inherited pipe end and also checks every second whether its parent process is still alive.

## 5. Network and cooling (items 4–5)

- **Wifi had no saved network on the Pi.** The earlier address 192.168.1.9 had been the wifi interface, but its profile was gone.
- `scripts/set_static_ip.sh` (run once with sudo; the wifi password is typed by the user and never shown or stored in the script) creates:
  - a NetworkManager wifi profile with fixed address **192.168.1.253**
  - the wired profile with fixed address **192.168.1.252**

  Gateway and DNS: 192.168.1.1 (plus 8.8.8.8 as backup DNS). Both addresses lie outside the router's DHCP range (the router assigns below .50).
- **SSH host-key warning on 192.168.1.6:** verified that the key offered matched the Pi's saved key (same fingerprint), so the stale entry belonged to another device that had used that address. Replaced; the Pi's key was also saved for the two new addresses.
- **Fan added** (on the Pi's 5 V). AR view for 60 s: **48 → 52 °C**, compared with **63 °C** before the fan (that earlier run had a higher CPU load, 74 % vs 46 %, so the comparison is indicative).

## 6. Speed: research and 60 fps (item 6)

### 6.1 Research findings
- **Camera (OV5647):**
  - On paper the sensor does 640×480 at up to 90 fps.
  - The current Raspberry Pi kernel driver offers only these modes: 640×480 @ 62.5 fps, 1296×972 @ 46.3, 1920×1080 @ 32.8, 2592×1944 @ 15.6.
  - Requested 640×480 at 90 fps and 320×240 at 120 fps: both gave **62.9 fps**. Smaller output sizes are scaled by the ISP from the same sensor mode, so they are not faster.
- **Screen (ILI9341 over SPI):**
  - The limit is the wire: one 320×240 frame in RGB565 = 153,600 bytes.
  - The Pi's SPI clock is the 500 MHz core clock divided by an even number, so only these steps exist: 62.5 MHz (/8), 83.3 MHz (/6), 125 MHz (/4).
  - The ILI9341 is officially rated for 10 MHz; reports from other users vary by panel.
  - The module has no TE (tearing-effect) pin, so tearing above ~40 fps cannot be prevented in software.

### 6.2 Measurements
| SPI clock | Bus time per frame | Max fps (bus only) |
|---|---|---|
| 62.5 MHz (before) | 20.6 ms | 49 |
| **83.3 MHz (now)** | 15.7 ms | 64 |
| 125 MHz (not tried on the panel) | 10.8 ms | 93 |

| Configuration | Viewport fps |
|---|---|
| 83.3 MHz, CPU governor `ondemand` (clock drops to 1100 MHz at light load) | ~40 |
| 83.3 MHz + governor `performance` (CPU fixed at 1800 MHz) | **60.1 = camera rate** (show() 10.6 ms, CPU 18 %, 47 °C) |

- The team confirmed the picture is clean at 83.3 MHz; it is now the default (`TFT_SPI_HZ`).
- `scripts/set_performance.sh` (sudo, once) installs `cpu-performance.service`, which sets the `performance` governor at every boot.
- **AR view at the new settings:**
  - 52 fps with no markers in view (was 38–42)
  - about 40 fps with 4 markers drawn
  - The main loop (scale 6 ms + render 4.5 ms + panel conversion 8 ms ≈ 19 ms) is now the limit, not the SPI bus.

## 7. Camera calibration (item 7)

- **Set-up:**
  - The printed 5×7 marker sheet (A4, marker side measured: **30 mm**) was taped flat to a wall.
  - The handheld was moved around it.
  - The sheet is used as an ArUco GridBoard; the unknown gap between markers is found automatically by minimum reprojection error (gap/marker = 0.266, ≈ 8 mm).
- **New: on-screen guidance** in `calib/capture_calib.py`:
  - live view with detected markers outlined
  - `CALIBRATION n/25` counter
  - a tip line ("next: tilt left", "move closer", "show more of the sheet", "too blurry")
  - a green border flash on each saved view

  Views are saved only when sharp, showing ≥ 10 markers, and different enough from earlier views.
- **Result:** **25 views in 53 s**, all usable.

| Model | RMS reprojection error | Notes |
|---|---|---|
| Full (k1, k2, p1, p2, k3) | 0.851 px | k3 = −10.3: over-fitted (views mostly in the image centre); its distortion check at the image corners failed |
| **k3 fixed at 0 (used, now default)** | **0.851 px** | fx = 686.9, fy = 688.9, cx = 326.0, cy = 232.5, dist = [0.296, −0.404, 0.001, −0.002, 0], FOV 50.0° × 38.4°, distortion ≈ 18–22 px at the image corners |

- Compared with the datasheet estimate used before (fx = fy = 642.9, no distortion), the focal length was **about 7 % too small**: distances were ~7 % short and the overlay drifted towards the image edges.
- `calibrate.py` now also prints the distortion displacement at the image corners, as an over-fitting check; `--full-model` gives the 5-term model. Old camera file kept as `calib/camera_before_calib.yaml`.
- Verified: AR boxes sit on the markers with the new calibration (`tests/ar_tft.jpg`).
- Fix found on the way: `calib/board.py` now works with newer OpenCV versions (`cv2.setLogLevel` moved to `cv2.utils.logging`).

## 8. Per-exhibit 3D content (items 8–9)

### 8.1 Design
- Each exhibit is a **content package**: a folder in `content/` with `manifest.json` and a 3D model file. The renderer looks up the marker ID; markers without a package are ignored (or get the old placeholder with `--show-unknown`). Only markers that have a package are pose-estimated, which saves tracker time.
- `manifest.json` fields:

  | Field | Meaning |
  |---|---|
  | `marker_id` | ArUco ID that triggers the exhibit |
  | `title`, `info` | shown in the name tag and info bar |
  | `model` | Wavefront OBJ file in the same folder |
  | `up` | model's up axis in the file (`y` or `z`) |
  | `size_mm` | largest dimension of the model |
  | `mount` | `auto`, `wall` or `table` (see 8.3) |
  | `offset_mm`, `rotate_deg` | fine placement |
  | `spin_dps` | slow turntable spin |
  | `color` | RGB, 0–1 |
  | `narration` | reserved for step 4 (audio) |

- **Loader** (`renderer/content.py`):
  - minimal OBJ reader: vertices, normals, polygons → triangles, flat normals if the file has none
  - converts to z-up and normalises (largest dimension 1, centred, base at 0)
  - a broken package is reported and skipped and never stops the guide; duplicate marker IDs are rejected
- **Renderer:** each exhibit's model is uploaded to the GPU once; each tracked exhibit is drawn lit and coloured, with a thin frame on its marker.
- **2D layer:**
  - a name tag above each model (projected anchor point; tags that would overlap stack upwards, nearest exhibit first)
  - an **info bar** at the bottom for the nearest exhibit (ID, title, info, distance in cm), where step 4's captions will appear
- **Tools:**
  - `authoring/make_examples.py` generates the example packages
  - `renderer/content_preview.py` renders all packages on synthetic markers without the camera (options `--roll`, `--table`), to check new content quickly
- **Debug:** `AR_DEBUG=1` makes the AR view log each exhibit's pose axes, the screen-up direction in the marker frame and the wall/table decision, once a second.

### 8.2 Example exhibits (generated in code; placeholders for real models)
| Marker | Title | Model | Triangles | Size | Spin |
|---|---|---|---|---|---|
| 10 | Ceramic Vase | lathe-turned profile | 864 | 40 mm | 25°/s |
| 11 | Stone Column | base, 12-flute tapered shaft, capital | 1,560 | 45 mm | none |
| 12 | Step Pyramid | 6 stacked blocks + small temple | 84 | 35 mm | 15°/s |

Sizes were reduced from 50–70 mm after the first preview, because markers 10–12 are only ~38 mm apart on the test sheet. `docs/marker_sheet_ids.png` shows which square on the sheet has which ID (0–34, row by row).

### 8.3 Upright placement (`mount`)
The marker frame is x right, y up the printed marker, z out of the marker towards the camera.
- **First version** (`wall`): the model stands along the marker's printed up (y) axis. **Problem in the live test:** with the sheet lying on a table, the models lay flat on it.
- **Second version** (`auto`):
  - The screen's up direction is expressed in the marker frame (`screen_up_in_marker`).
  - If it points out of the marker, the marker lies flat and the model stands out of it.
  - Otherwise the model stands along the in-plane direction closest to screen-up, snapped to the marker's ±x/±y axes. This handles a sheet turned on the wall.
  - Hysteresis prevents flipping near the thresholds.
- **Problem in the live test:** still lying down. **Diagnosis from the debug log:**
  - The team holds the Pi tilted about **60° downwards** onto the table.
  - The table normal then pointed only 0.45–0.54 towards screen-up.
  - The first threshold (0.75) assumed a fairly upright Pi.
- **Fix:** table if that value is above 0.40 (leave table below 0.30). After the fix the live log shows all three markers classified as table (`flat=True`) and the models standing on the sheet.
- **Known limit:** without a gravity sensor, a table seen from straight above (Pi tilted more than ~65°) looks the same as a wall seen head-on, and a wall seen while pointing the Pi upwards by more than ~24° looks like a table. Real exhibits should therefore set `"mount": "wall"` or `"table"` in their manifest (the person setting up the exhibit knows where the marker is); `auto` is meant for testing.
- Preview check: `tests/content_preview_mounts.jpg` shows the three cases (wall, sheet turned 90° on the wall, table) with all models upright.

---

## 9. Not done / not verified (do not report as finished)
- **No audio narration** yet (no speaker/audio content available); the `narration` field is reserved.
- **No authoring tool** yet; packages are written by hand or generated by a script.
- **No real exhibit models**; the three examples are generated shapes.
- **Power supply sags under full AR load** (`PWR LOW <4.63V NOW`, `THROTTLED` seen during AR use with the fan). Not yet fixed. Likely causes: cable, supply below 5.1 V / 3 A, fan load on 5 V.
- Automatic wall/table decision has the known ambiguity described in 8.3.
- Tearing is possible above ~40 fps (no TE pin); not measured.
- The spin of the pyramid (15°/s) was at first mistaken for drift by the team; spin is a manifest setting and may be set to 0 for square exhibits.
- Calibration views were mostly in the centre of the image; a re-run with more views at the edges could refine the distortion terms.
- AR view fps with markers (~40) is below the 60 fps of the viewport.

## 10. Next steps
1. Step 4 narration (when audio content and a speaker are available): AAC player, audio as master clock, captions in the info bar, IDLE/TRACKING/PLAYING/LOST with 1 s grace.
2. Step 5 authoring tool: create/edit content packages without editing files (likely a web page served by the Pi), including model upload and a preview.
3. Real exhibit models (glTF/OBJ) and explicit `mount` per exhibit.
4. Fix the power supply (short thick USB-C cable, 5.1 V / 3 A supply).
5. Optional: speed up the AR main loop (panel conversion on the GPU), GPIO buttons, enclosure and battery.

## 11. Files added or changed in this period
| File | Change |
|---|---|
| `renderer/osd.py` | **new**: status bar (fps, temp, CPU, clock, GPU, Vcore, power) |
| `renderer/viewport.py` | camera turn, display process, status bar, rolling fps |
| `renderer/tft_spi.py` | 83.3 MHz default; `show()` for BGR images; child exits when the parent dies |
| `renderer/ar_tft.py` | camera turn (`view_transform`, `turn_pose`), status bar, content packages, name tags, info bar, upright placement, `AR_DEBUG` |
| `renderer/ar_renderer.py` | per-exhibit models (`add_exhibit`), marker frame |
| `renderer/content.py` | **new**: package format, OBJ loader, placement (`mount`), screen-up helper |
| `renderer/content_preview.py` | **new**: camera-free preview (wall / turned / table) |
| `authoring/make_examples.py` | **new**: generates exhibits 10, 11, 12 |
| `content/exhibit_10_vase`, `exhibit_11_column`, `exhibit_12_pyramid` | **new**: example packages |
| `calib/capture_calib.py` | on-screen guidance |
| `calib/calibrate.py` | k3 fixed by default, corner distortion check, `--full-model` |
| `calib/board.py` | works with newer OpenCV |
| `calib/camera.yaml` | **calibrated** camera; `camera_before_calib.yaml` = old datasheet estimate |
| `calib/images/calib_01..25.png` | the 25 calibration views |
| `scripts/display_start.sh`, `display_stop.sh` | **new**: boot app with auto-restart / stop |
| `scripts/set_static_ip.sh` | **new**: fixed wifi and cable addresses (sudo, once) |
| `scripts/set_performance.sh` | **new**: CPU at full clock at every boot (sudo, once) |
| `docs/marker_sheet_ids.png` | **new**: printed sheet with ID numbers |
| `tests/content_preview.jpg`, `tests/content_preview_mounts.jpg` | previews of the example exhibits |
| `tests/ar_tft.jpg`, `tests/ar_tft_live.jpg` | live screenshots (calibrated AR; exhibits on the table) |

## 12. Figures available for the report
| File | Shows |
|---|---|
| `docs/marker_sheet_ids.png` | Marker sheet with ID numbers |
| `calib/images/calib_*.png` | Calibration views (sheet on the wall, different angles) |
| `tests/ar_tft.jpg` | AR view with calibrated camera: boxes on markers, status bar |
| `tests/content_preview.jpg` | Three example exhibits with name tags and info bar |
| `tests/content_preview_mounts.jpg` | Upright placement: wall, turned sheet, table |
| `tests/ar_tft_live.jpg` | Live: exhibits 10–12 standing on the sheet on the table |
