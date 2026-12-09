# 2.8" SPI TFT (ILI9341, 240x320, no touch) → Raspberry Pi 4

**Wire with the Pi switched off.** Physical pin numbers on the 40-pin header; pin 1 is the corner pin nearest the SD card slot (the square solder pad). Odd pins are the row on the inside edge of the board, even pins on the outer edge.

## Wiring (9 wires)

| Screen pin | Pi physical pin | Pi name |
|---|---|---|
| VCC | **2** | **5 V** (board has its own 3.3 V regulator) |
| GND | 6 | GND |
| CS | 24 | GPIO 8 (SPI0 CE0) |
| RESET | 22 | GPIO 25 |
| DC (sometimes "RS" or "A0") | 18 | GPIO 24 |
| SDI (MOSI) | 19 | GPIO 10 (SPI0 MOSI) |
| SCK | 23 | GPIO 11 (SPI0 SCLK) |
| LED | 17 | 3.3 V (backlight always on) |
| SDO (MISO) | 21 | GPIO 9 (SPI0 MISO) — optional, the display is write-only |

```
 Pi header (top view, SD card slot at the left)
  3V3 [1]•  •[2]  5V
       [3]•  •[4]
       [5]•  •[6]  GND ── screen GND
       ...
       [11]• •[12]
       [17]• •[18] GPIO24 ── DC
 MOSI  [19]• •[20]
 MISO  [21]• •[22] GPIO25 ── RESET
 SCLK  [23]• •[24] CE0 ── CS
```
Pin 2 → VCC (5 V), pin 17 → LED (3.3 V).

Notes:
- Only 3.3 V on the signal pins. The Pi's GPIOs are not 5 V tolerant.
- Keep the wires short (≤ 15 cm). Long jumper wires limit the SPI speed.

## Software (needs sudo: do it yourself)

> **Update:** the kernel `fbtft` driver did not orient this module correctly. Final setup: only `dtparam=spi=on` in config.txt; the screen is driven by `renderer/tft_spi.py`. See `docs/CHECKPOINT_3B_SCREEN.md`. Final VCC is pin 2 (5 V), not pin 1.

1. Edit the boot config:
   ```
   sudo nano /boot/firmware/config.txt
   ```
2. Add at the end (under `[all]`):
   ```
   dtparam=spi=on
   dtoverlay=fbtft,spi0-0,ili9341,bgr,reset_pin=25,dc_pin=24,rotate=0,speed=40000000
   ```
   - `rotate=0` = panel in its native portrait mode; the software turns images for landscape use (rotate=90 in the driver showed a turned picture with a noisy strip on this module).
   - If colours look wrong (red ↔ blue), remove `,bgr`.
   - If the image is noisy or white, lower `speed` to `24000000`.
3. Reboot: `sudo reboot`.
4. Check: `ls /dev/fb*` should now show `/dev/fb1` (or `/dev/fb0` if no HDMI framebuffer exists).

Then run the test: `python3 renderer/screen_test.py` (colour bars + text, and an FPS measurement).

## No touch → how the user controls the guide
The course asks for a touchscreen. This module has none, so use **2–3 push buttons on GPIO** instead (e.g. Replay / Next language / Volume), wired between a GPIO pin and GND with the internal pull-up. Cheap, robust in a handheld, and a good HW–SW co-design point for the report. Suggested pins: GPIO 5 (pin 29), GPIO 6 (pin 31), GPIO 13 (pin 33) + any GND (pin 30, 34 or 39).
