# Checkpoint 3: OpenGL ES 3D overlay (2026-12-09)

## What was built
- `renderer/gles.py`: own minimal **OpenGL ES 3.1 + EGL binding with ctypes**. Headless (surfaceless) GPU context on the Pi 4 V3D, off-screen framebuffer, read-back. No extra packages needed (moderngl would not build for Python 3.13 on arm64, and installing libGLESv2 needs sudo).
- `renderer/ar_renderer.py`: GLSL ES 3.00 shaders. Pass 1 draws the camera frame as a full-screen texture; pass 2 draws per marker a glowing wireframe outline box, a lit spinning "info pin" above it, and translucent box faces (blended, depth-write off).
  - Projection matrix built from the camera matrix K; model-view from solvePnP rvec/tvec with the OpenCV→OpenGL axis flip `diag(1,-1,-1,1)`.
- `renderer/ar_live.py`: camera → detect → pose + smoothing → GPU render → MJPEG stream on `http://pi4.local:8080/` (any browser on the LAN, phone included) + saved frames in `tests/ar/`.

## Results
| Item | Result |
|---|---|
| GPU | V3D 4.2.14, **OpenGL ES 3.1**, GLSL ES 3.10, EGL 1.5, Mesa 26.2 |
| Overlay | Boxes + pins locked to the markers with correct perspective (`tests/ar/ar_015s.jpg`) |
| End-to-end FPS (single thread, 4 exhibits drawn) | **11.4 fps** |
| Time per frame | capture 5.9 · detect 39.8 · pose 5.5 · render 24.2 · JPEG encode 12.0 ms |
| Optimization done | Render 34 → 18 ms (bench): RGBA texture upload instead of RGB (6.5 → 1.7 ms), flip + colour swap of the read-back with cv2 instead of NumPy slicing (18.5 → ~5 ms) |
| Temperature | ~60 °C under load; under-voltage flag still set |

## Why only ~11 fps, and how step 6 fixes it
- Stages run one after another (sum ≈ 87 ms). In a pipeline (capture k / detect k−1 / render k−2 in separate threads) the frame rate is set by the slowest stage (detect ≈ 40 ms) → **~20–25 fps** expected.
- With a real screen, read-back + JPEG (≈ 17 ms) disappear: the GPU draws straight to the display.
- Detection could run on a down-scaled image or only in a region around the last known marker.

## Still open
- **Screen**: development view is the browser stream. The handheld needs a real display (HDMI/DSI LCD). A phone browser as the "screen" is a possible budget option.
- Real 3D exhibit models (glTF) instead of the box + pin placeholder: planned with the content packages (step 5).
- Camera model is still the datasheet estimate; marker size still assumed 30 mm.
