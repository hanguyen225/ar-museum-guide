# Checkpoint 1: camera + ArUco detection on the Pi (2026-12-09)

Script: `tracker/detect_live.py` (Picamera2 640x480 → rotate 180° → OpenCV 4.10 `ArucoDetector`, sub-pixel corners), headless, saves annotated frames.

## Results
| Test | Result |
|---|---|
| Camera | OV5647 works, 60 fps raw at 640x480. Mounted upside down; fixed in software (rotate 180°). |
| Printed markers | Sheet of 5×7 markers, dictionary **DICT_6X6_250** (not 4X4_50 as in the Week 1 report). 31 IDs (2–34) detected. |
| Stability | 30 of 31 markers detected in **100%** of frames, 1 in 79% (partly hidden). |
| Speed, one dictionary (6X6_250) | **22.9 fps**, detection 35 ms/frame with ~31 markers in view |
| Speed, one dictionary, no markers | 28.1 fps, 26 ms/frame |
| Speed, auto mode (6 dictionaries) | 4.3 fps (only for identifying the prints) |
| False positives | In auto mode, other dictionaries gave rare false hits (4X4_50 ids 10/49/17 in ≤13% of frames). With one fixed dictionary this goes away. |
| Temperature / power | 57 °C; under-voltage flag still set (0x50005) |

Saved frame: `tests/detect/frame_010s.jpg`.

## Decisions for the next step
- Use **DICT_6X6_250** from now on (matches the prints; 250 IDs is plenty for exhibits).
- The 5×7 sheet looks like an ArUco **GridBoard**, so it can be used for camera calibration in step 2 (`cv2.aruco.GridBoard`) if we know the marker size and gap in mm. A chessboard is not needed.
- With ~23–28 fps for detection alone, there is headroom for pose and rendering, but 1 GB RAM and throttling must be watched.

## Not covered yet
- Detection distance and tilt limits (needs a single marker moved by hand).
- Pose (needs calibration first, step 2).
