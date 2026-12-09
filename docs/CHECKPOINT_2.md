# Checkpoint 2: pose estimation + smoothing (2026-12-09)

Scripts: `tracker/pose.py` (solvePnP IPPE_SQUARE per marker, pose filter), `tracker/pose_live.py` (headless test: draws axes + a wireframe box standing on each marker, prints distance, FPS and jitter).

## Camera model
- Real calibration (`calib/capture_calib.py` + `calib/calibrate.py`) is written and on the Pi, but **not run yet**: it needs someone to move the sheet in front of the camera for ~2 min.
- For now `calib/camera.yaml` = **datasheet estimate** for the OV5647 (f = 3.6 mm, 5.6 µm effective pixel at 640x480 → fx = fy ≈ 643 px, HFOV ≈ 53°, no distortion). Good enough to develop on; the overlay may be a little off near the image edges.
- Distances use an assumed marker size of 30 mm until the real size is measured (`--marker-mm`). Distance scales linearly with it.

## Results (sheet still, ~21 markers in view, 38–53 cm)
| Test | Result |
|---|---|
| 3D overlay | Axes and a wireframe cube sit on each marker in correct perspective (`tests/pose/pose_012s.jpg`) |
| Speed | 14.6 fps total: detection 39 ms + pose/filter 19 ms per frame **for 21 markers**. One exhibit = 1–4 markers → pose cost ~1–4 ms, so ~22–25 fps expected. |
| Jitter (position std, still scene) | mean **2.37 mm raw → 1.18 mm smoothed (−50%)**. Worst axis is depth (z): 4–5 mm raw at 50 cm → ~2 mm smoothed. |
| Lost marker | Pose is held 0.3 s after the marker disappears, so the overlay does not blink on short occlusion. |
| IPPE flip | Sudden rotation jumps > 60° are damped 5× (guards against the known front/back ambiguity of a flat square). |

## Notes / issues
- Detection is slower here (39 ms) than in checkpoint 1 (26–35 ms): more markers + under-voltage throttling (flag still 0x50005).
- Two sheets with the same IDs in view are now ignored instead of giving wrong poses.

## Next (step 3)
- OpenGL ES window: camera image as background, model on the marker using the same pose (projection from `camera.yaml`). Needs a screen (HDMI monitor is fine for development).
