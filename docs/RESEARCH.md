# Technical research notes

## 1. Camera on Raspberry Pi OS (Bookworm / Trixie)
- The CSI camera goes through **libcamera**; the old `raspistill`/MMAL stack is gone. `cv2.VideoCapture(0)` usually does **not** work with a CSI camera.
- Use **Picamera2** (`python3-picamera2` from apt) and hand frames to OpenCV as NumPy arrays. Ask for `RGB888` / `BGR888` at 640x480 to keep detection fast.
- `rpicam-hello --list-cameras` (older name `libcamera-hello`) shows the detected sensor.
- A USB webcam works with plain `cv2.VideoCapture`.

## 2. ArUco detection (OpenCV ≥ 4.7)
- New API: `cv2.aruco.ArucoDetector(dictionary, cv2.aruco.DetectorParameters())` then `detector.detectMarkers(gray)`. The old `cv2.aruco.detectMarkers` function was removed in newer versions.
- Dictionary `DICT_4X4_50`: few bits per marker → bigger cells → detected from farther away and under blur. 50 IDs is more than enough for a museum demo.
- Useful parameters: `cornerRefinementMethod = CORNER_REFINE_SUBPIX` (more stable corners → less pose jitter); `adaptiveThreshWinSizeMax` lower for speed.
- This Pi runs Debian 13 (trixie): apt's `python3-opencv` is **4.10**, so the new API is there and no pip build is needed. (On older Bookworm it was 4.6 with the old API.)

## 3. Pose estimation
- Calibrate once: chessboard or ChArUco board, `cv2.calibrateCamera` → camera matrix K and distortion d.
- Per marker: the 4 corners in the marker frame are `(±s/2, ±s/2, 0)`, s = marker side in metres. `cv2.solvePnP(obj, corners, K, d, flags=cv2.SOLVEPNP_IPPE_SQUARE)` gives rvec, tvec. (`estimatePoseSingleMarkers` is deprecated.)
- Jitter: IPPE has two solutions that can flip on a nearly frontal marker. Fixes: sub-pixel corners, bigger markers, temporal smoothing, and starting from the previous pose (`useExtrinsicGuess`).
- Marker lost: keep the last pose for ~300 ms for the graphics, and use the 1 s grace period for audio.

## 4. OpenGL ES on the Pi 4
- VideoCore VI GPU, Mesa **V3D** driver: OpenGL ES 3.1 (and desktop GL 3.1). Check with `eglinfo` or `glxinfo -B`.
- Python options: **moderngl** (+ pygame or glfw window), or **pygame + PyOpenGL**. moderngl is short and fast. C++ with EGL + GLES is faster but slower to write.
- Background: upload each camera frame to a texture and draw a full-screen quad, then draw the 3D model with depth test on.
- Projection from K (image w×h, near n, far f): `P[0][0]=2fx/w, P[1][1]=2fy/h, P[0][2]=1-2cx/w, P[1][2]=2cy/h-1, P[2][2]=-(f+n)/(f-n), P[2][3]=-2fn/(f-n), P[3][2]=-1`.
- Model-view from rvec/tvec: `R = Rodrigues(rvec)`, build [R|t], then multiply by `diag(1,-1,-1,1)` because OpenCV's camera looks down +Z with Y down and OpenGL's looks down −Z with Y up.
- Models: **glTF 2.0** (supports animation, PBR, one file with `.glb`) via `trimesh`/`pygltflib`; OBJ is simpler but static.

## 5. Audio narration (AAC)
- Decode with **PyAV** (FFmpeg bindings) or **GStreamer** (`playbin`, which also gives the playback position). `ffplay -nodisp file.aac` is enough for a quick test.
- Output: 3.5 mm jack or USB speaker through ALSA/PipeWire; check with `aplay -l`.
- Sync: the audio playback position is the master clock. Each frame the renderer asks "where is the narration now?" and picks the animation time and captions from the cue list. Easy to see, easy to measure.
- Start delay: preload/decode the first second when a marker is first seen, so playback starts fast.

## 6. Pipeline (from the lecture idea)
- 3 stages in threads with queue size 1–2: capture → detect + pose → render. NumPy and OpenCV release the GIL, so Python threads do help here.
- Audio in its own thread/process at higher priority (sound glitches are more noticeable than a dropped frame).
- Measure: per-stage time, FPS, glass-to-glass latency (film a stopwatch), CPU temperature (`vcgencmd measure_temp`).

## 7. Rubric hooks
- Technical depth: calibration accuracy, pose smoothing, pipelined threads, latency numbers.
- Multimedia integration: video + 3D + audio locked to one clock.
- HW–SW co-design: CPU for detection, GPU for rendering, thermal and power limits of a handheld.
- Reusability: content packages + authoring tool so new exhibits need no code.
