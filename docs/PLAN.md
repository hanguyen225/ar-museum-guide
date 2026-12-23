# Step-by-step plan

Rule: each step ends with a **checkpoint**. I report the result, you check it against the course requirements, and only then we move on.

Where we are (from the Week 1 and Week 3 reports): OS installed, camera connected and tested once, small OpenGL and audio experiments done. Nothing integrated. Next milestone: marker tracking + 3D shape + audio working together.

---

## Step 0: Inspect the Pi (read-only)
- Run `scripts/00_check_env.sh`: OS version, Python, OpenCV version and whether it has the `aruco` module, Picamera2/libcamera, the detected camera, the GPU (OpenGL ES version via Mesa V3D), audio outputs, display, CPU temperature.
- Create `~/ar-museum-guide/` on the Pi and copy these docs into it.
- **Checkpoint 0:** a short table of what is installed and what is missing.

## Step 1: Camera + ArUco detection on the Pi (WP1, part 1)
- Install what Step 0 says is missing (OpenCV with contrib/aruco, Picamera2).
- Script `tracker/detect_live.py`: grab frames with Picamera2 at 640x480, detect `DICT_4X4_50` markers, draw outlines and IDs, print FPS.
- Test it on your printed markers. I need to know which dictionary and size they are (the Week 1 report says 5 cm, DICT_4X4_50; if they are different I will generate new ones in `markers/`).
- **Checkpoint 1:** a saved frame with detected markers, the FPS, and the detection range.

## Step 2: Camera calibration + pose estimation (WP1, part 2)
- Print a chessboard (or ChArUco board), capture ~20 views, run calibration, save `calib/camera.yaml` (camera matrix + distortion). Reprojection error target: under 0.5 px.
- Pose per marker with `cv2.solvePnP(..., SOLVEPNP_IPPE_SQUARE)`; draw the 3D axes on the marker.
- Smooth the pose (exponential filter on translation, slerp on rotation) to fix the jitter seen in Week 1. Keep the last pose for a short time when the marker is lost.
- **Checkpoint 2:** axes drawn on the marker, distance error at 30/50/80 cm, jitter before vs after smoothing.

## Step 3: 3D overlay with OpenGL ES (WP2)
- One window: camera frame as a full-screen background texture, 3D object drawn on top.
- Projection matrix from the calibration; model-view from the pose (flip the Y and Z axes, OpenCV → OpenGL).
- Start with a cube, then load a real model (decide OBJ vs glTF here; glTF is the better choice for animation).
- Display question to settle first (see "Open questions").
- **Checkpoint 3:** cube locked to the marker, FPS with detection + rendering together.

> Status 2026-12-23: steps 4 and 5 are written (see `docs/WP3_GUIDE.md`) and still need their checkpoints measured on the Pi.

## Step 4: Narration player + sync (WP3, part 1)
- Decode AAC (FFmpeg/PyAV or GStreamer), play via ALSA/PipeWire.
- The audio clock is the master clock: animation and on-screen captions follow cue times from the narration.
- State machine from Week 1: IDLE → TRACKING → PLAYING → LOST (1 s grace, then pause).
- **Checkpoint 4:** marker in view → narration starts within a measured delay; marker lost >1 s → pauses; returns → resumes.

## Step 5: Content packages + authoring tool (WP3, part 2)
- Package format: `content/<exhibit_id>/manifest.json` (marker ID, title, model file, scale/offset, narration file, cue list).
- Authoring tool (small web page served by the Pi, or a desktop Python tool): pick a marker ID, upload model + audio, place the model with a live preview, edit cue times, export the package.
- **Checkpoint 5:** a curator makes a new exhibit without touching code.

## Step 6: Pipeline + performance (Technical depth, HW–SW co-design)
- Threads with small queues: capture (k) → detect/pose (k−1) → render (k−2); audio thread with higher priority.
- Measure FPS, end-to-end latency, CPU/GPU load and temperature; tune resolution and detector settings. (Week 3 noted ~50 °C at idle, so a heatsink/fan may be needed.)
- **Checkpoint 6:** performance report table.

## Step 7: Handheld device + final docs
- Case, battery, screen, speaker; touchscreen UI (exhibit info, volume, replay).
- Update UML (use case, component, sequence, state), test report, user guide, demo video.
- **Checkpoint 7:** demo of the full guide on 3–4 exhibits.

---

## Open questions (need your answer)
1. **Display.** The spec says touchscreen, but the Week 3 report mentions driving a screen over I2C because of budget. A small I2C screen (like a 128x64 OLED) cannot show camera video with a 3D overlay. What screen do you actually have? Options: HDMI monitor for development, a cheap SPI/HDMI LCD for the handheld, or show the AR view on a phone/laptop browser streamed from the Pi.
2. **Printed markers.** Which dictionary and size? Pointing the camera at them is a good idea for Step 1.
3. **Exhibits.** What 3–4 exhibits should the demo use? (Sets which 3D models and narration we need.)
