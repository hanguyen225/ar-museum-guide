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

## Folder layout

```
ar-museum-guide/
├── README.md            this file
├── docs/
│   ├── PLAN.md          step-by-step plan with a checkpoint after each step
│   ├── RESEARCH.md      technical notes (ArUco, pose, OpenGL ES, audio sync)
│   ├── LOG.md           what was done on the Pi, by date
│   ├── CHECKPOINT_*.md  results of each step
│   └── WP3_GUIDE.md     narration, headphones, buttons, content packages, authoring tool
├── scripts/             Pi checks, install, display start/stop at boot
├── calib/               camera calibration (camera.yaml) + marker sheet helpers
├── tracker/             WP1: detection + pose
├── renderer/            WP2: OpenGL ES overlay, TFT driver, guide_tft.py (the full guide)
├── narration/           WP3: AAC player on the 3.5 mm jack, guide state machine
├── ui/                  GPIO push buttons
├── authoring/           WP3: package format, web authoring tool, text-to-speech narration
├── content/             exhibit packages (manifest.json, model.obj, narration.aac)
└── tests/               test images + unit tests (python -m unittest discover -s tests)
```

Done and measured on the Pi: steps 0-3 (tracking, 3D overlay, TFT). Steps 4-5 (narration, packages,
authoring tool, buttons) are written and unit-tested off the Pi, and still need to be measured on the device
(see docs/WP3_GUIDE.md).

## Quick start (on the Pi)
- Full guide: `scripts/display_stop.sh; python3 renderer/guide_tft.py`. Point it at markers 2, 3 or 4, and
  listen with wired headphones on the 3.5 mm jack.
- Headphone test: `python3 narration/audio_out.py`
- Authoring tool: `python3 authoring/server.py`, then open `http://pi4.local:8090/`

## Screen at boot
- At boot, cron (`@reboot`, user `pi`, no sudo) runs `scripts/display_start.sh`, which starts the **camera viewport** on the TFT and restarts it if it ever exits. Log: `logs/display.log`.
- Show the AR view instead: `scripts/display_stop.sh; APP=ar_tft setsid nohup scripts/display_start.sh >/dev/null 2>&1 &` (or `APP=guide_tft` for the full guide)
- **Before running any other camera/screen script, stop it:** `scripts/display_stop.sh` (two programs cannot share the camera and the SPI screen).
- Remove the boot start: `crontab -l | grep -v display_start.sh | crontab -`
