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
