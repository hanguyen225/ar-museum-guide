# Checkpoint 0: Pi inspection (2026-12-09)

Read-only check with `scripts/00_check_env.sh`. Nothing was installed or changed.

| Item | Found | OK for the project? |
|---|---|---|
| Board | Raspberry Pi 4B rev 1.5, **1 GB RAM** (905 MiB usable) | Works, but tight. Reports say 4 GB, so fix the report or the hardware list. Keep resolution at 640x480 and avoid a full desktop. |
| OS | Debian 13 trixie (Raspberry Pi OS Lite, no desktop), kernel 6.18, 64-bit | Yes |
| Disk | 57 GB, 6% used | Yes |
| Camera | **OV5647** (Camera Module v1, 5 MP) on CSI, detected by libcamera. 640x480 @ 62 fps available | Yes. Fixed focus, so markers must stay roughly 20 cm – 1.5 m away. |
| GPU | vc4-kms-v3d enabled, `/dev/dri/renderD128` present | Yes, OpenGL ES 3.1 should work (confirm in step 3) |
| Display | Both HDMI ports **disconnected**, no I2C/SPI enabled | **No screen yet.** Needs a decision (see below). |
| Audio | 3.5 mm headphone jack + 2× HDMI audio | Yes, the jack works for a speaker |
| Python | 3.13.5, venv available | Yes |
| Python libs | OpenCV, NumPy, Picamera2, PyAV, moderngl: **none installed** | Install in step 1. apt has OpenCV 4.10 (new ArUco API), Picamera2 0.3.39, PyAV 14.2 |
| Temperature | 56 °C at idle | Warm. Get a heatsink/fan before heavy work. |
| Power | `vcgencmd get_throttled` = **0x50005** | **Problem:** under-voltage right now and the CPU has been throttled. Use the official 5.1 V 3 A USB-C supply or a better cable. This also slows FPS and can corrupt the SD card. |

## What step 1 will install (after your OK)
`sudo apt install python3-opencv python3-numpy python3-picamera2 python3-av ffmpeg` (all from the official repo, no pip builds). Then `tracker/detect_live.py`: Picamera2 → ArUco → saved frames + FPS. With no screen it runs headless and saves images I can show you.
