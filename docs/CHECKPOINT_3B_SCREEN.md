# Checkpoint 3b: 2.8" TFT screen + handheld AR view (2026-12-09)

## Hardware
- Module: red "2.8" TFT 240xRGBx320 V1.1", ILI9341-class controller, SPI, **no touch** (U1 touch chip not fitted), on-board 3.3 V regulator (U2, J1 open) → **VCC must be 5 V** (pin 2). On 3.3 V the backlight lit but the controller did not start.
- Final wiring (Pi physical pins): VCC 2 · GND 6 · CS 24 · RESET 22 · DC 18 · SDI/MOSI 19 · SCK 23 · LED 17 (3.3 V) · SDO/MISO 21.
- Debugging history: (1) white screen on 3.3 V → moved VCC to 5 V; (2) still white → photos showed **CS and SDO wires swapped** (pins 21/24) → fixed → boot console appeared.

## Driver
- The kernel `fbtft` ili9341 driver showed the picture transposed with an undrawn strip for every `rotate` value (its MADCTL/window pairing does not match this glass). Removed it; `config.txt` keeps only `dtparam=spi=on`.
- **Own user-space driver** `renderer/tft_spi.py`: ILI9341 init sequence, MADCTL + address window, RGB565 over `/dev/spidev0.0`, DC/RESET through `/dev/gpiomem` (no sudo at run time).
- Orientation found with `renderer/tft_orient_test.py` (16 MADCTL × window combinations): **MADCTL 0x60, window 240x320**, plus a vertical flip + 90° turn of our landscape image (= one transpose).
- SPI clock **62.5 MHz** (core 500 MHz / 8): 20.5 ms per full 320x240 frame = **48.9 fps** raw.

## Camera viewport (`renderer/viewport.py`)
- ISP scales to 320x240 and turns the image 180° (free). Camera thread + display thread.
- **~31 fps** on screen (camera 59 fps).

## AR on the screen (`renderer/ar_tft.py`)
Pipeline: camera thread (640x480) · tracker thread (ArUco + pose + smoothing) · main thread (resize to 320x240 → OpenGL ES render → RGB565) · **display process** (SPI).

| Version | Screen fps | Finding |
|---|---|---|
| single process, BGR path | 24.6 | `show()` 33 ms although the SPI write alone is 20.5 ms |
| GPU read-back straight to panel order (one rotate + cvtColor, no flip/BGR) | 26.0 | conversion was not the main cost |
| bench | – | with one busy Python thread the SPI write took **213 ms** instead of 20.6 ms → **GIL contention** |
| SPI output in its own process | 29.1 | SPI write still 28.9 ms: CPU contention between 4 busy threads |
| + display process pinned to its own core (`sched_setaffinity`) | **35.1–35.6** | SPI write back to 20.5 ms; tracker 45–51 Hz (~19–21 ms) |

Final per-frame times (main loop): resize 1.7 ms, render 5.3 ms, hand-off to display 20.5 ms. Camera 59 fps. Temperature 64 °C, no throttling.

## Open
- AR overlay on the TFT not yet photographed with markers in view (`tests/ar_tft.jpg` is saved automatically on the first frame with markers).
- No touch → GPIO push buttons planned for the UI.

## Update: camera turn + on-screen stats (same day)
- Camera is mounted sideways in the handheld → picture turned **90° clockwise** (`--cam-rotate`, env `CAM_ROTATE`, default 90): 640x480 → turn → middle 480x360 → 320x240 (fills the screen; a bit of field of view is lost top/bottom).
- AR view: the tracker keeps using the original image + K (and distortion); only the drawing is turned: `K_view` for the turned/cropped/scaled view and the marker poses turned by `Rz`. Checked numerically for 0/90/180/270°: a point drawn in the view and the same 3D point projected through `K_view·Rz` agree within 0.3 px.
- **OSD** (`renderer/osd.py`): fps, SoC temperature, CPU load + clock, **GPU load** (from the V3D driver's `gpu_stats`), throttling warnings (under-voltage / throttled / temp limit from `vcgencmd get_throttled`).
- Viewport moved to the display process too: 23 → **35 fps** (it was GIL-bound in one process).
- AR view with turn + OSD: **38 fps** screen, camera 59 fps, tracker 47 Hz, CPU 74 %, 63 °C, 1.8 GHz.
- Observation: at low load the CPU governor drops to 1.0 GHz and the SPI write slows from 20 to 27 ms (viewport dips to ~30 fps). Optional fix (sudo): `performance` governor.
- The "23–24 fps" seen before was **not** thermal: 52 °C, 1.8 GHz, no current throttling flags.

## Update: 60 fps (2026-12-10)
- Research: the OV5647 driver offers 640x480 at max **62.5 fps** (asking 90 or 120 fps still gives 62.9). The screen is limited by the SPI wire: 153,600 bytes per frame.
- SPI clock steps (core 500 MHz / even divider), measured bus time per frame: 62.5 MHz 20.6 ms (49 fps) · **83.3 MHz 15.7 ms (64 fps)** · 125 MHz 10.8 ms (93 fps, not tried on the panel).
- **83.3 MHz is now the default** (`TFT_SPI_HZ`); the panel shows a clean picture.
- The default CPU governor (`ondemand`) dropped to 1100 MHz at the viewport's light load → 40 fps. `scripts/set_performance.sh` (sudo, once) installs `cpu-performance.service` → CPU stays at 1800 MHz.
- Result: **viewport 60.1 fps = camera rate**, show() 10.6 ms, CPU 18 %, 47 °C (with fan).
- Possible tearing above ~40 fps: the module has no TE (sync) pin.

## Fan and power (2026-12-10)
- Fan added. AR view 60 s: 48 → 52 °C (earlier without fan: 63 °C, at higher CPU load).
- Status bar line 2: CPU core voltage + supply status (Pi's under-voltage alarm). The Pi 4 has no current sensor, so amps can't be shown.
- `throttled=0x50000`: under-voltage has happened since boot (not continuous).

## Camera calibration (2026-12-10)
- Printed 5×7 sheet (A4, markers **30 mm**, measured) taped flat to a wall; the handheld was moved around it. `calib/capture_calib.py` now shows the live view, a "n/25" counter, a tip line and a green flash per saved view on the TFT.
- **25 views in 53 s**, all usable. Gap/marker ratio found automatically: 0.266 (≈ 8 mm gaps).
- Full lens model (k1,k2,p1,p2,k3): RMS 0.851 px but k3 = −10.3 (over-fitted; views mostly central). **Used: k3 fixed at 0** (new default in `calibrate.py`, `--full-model` for the other): **RMS 0.851 px**, fx = 686.9, fy = 688.9, cx = 326.0, cy = 232.5, dist = [0.296, −0.404, 0.001, −0.002, 0], FOV 50.0° × 38.4°, distortion ≈ 18–22 px at the image corners.
- Compared with the datasheet estimate (fx = fy = 642.9, no distortion): focal length was **~7 % too small**, so distances were ~7 % short and the overlay drifted towards the edges.
- AR view with the calibrated camera: boxes sit on the markers (`tests/ar_tft.jpg`). Old file kept as `calib/camera_before_calib.yaml`.
- AR speed with 4 markers drawn: 39.9 fps (tracker 36.6 Hz, render 14 ms); 52 fps with no markers. `--max-markers 4` draws the 4 largest markers.
