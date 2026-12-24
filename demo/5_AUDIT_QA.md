# Likely questions, short answers

Each answer: say the one-line answer, then point to the file/line or number if they want more.

## 1. Overall
**Q: What does it do, in one sentence?**
Point it at a marked exhibit: the exhibit's 3D model appears on the marker and its narration plays, with captions
synchronized to the voice.

**Q: Which parts of the brief are done?**
All software: tracker (WP1), OpenGL ES renderer (WP2), synchronized narration and authoring tool (WP3), AAC files.
Not finished: the handheld hardware (case, battery, buttons) and touch. Table: `docs/COVERAGE.md`.

**Q: What is your own work vs. libraries?**
Libraries: OpenCV (ArUco detection, solvePnP), Picamera2/libcamera (camera), PyAV/FFmpeg (AAC decode), NumPy, Mesa
(GPU driver). Our own: the pipeline and threading, pose filter, the OpenGL ES binding and renderer, the projection
from calibration, the SPI screen driver, the narration player and state machine, content format and loader,
authoring tool, scan import, tests and measurements. ~4 200 lines.

**Q: Did you use AI tools?**
Answer honestly how the team worked. If AI assistance was used, say so, and show you understand each part —
this pack and `docs/` exist so every line can be explained.

## 2. Tracking (WP1)
**Q: Why ArUco and not QR codes or image recognition?**
ArUco is built for pose: 4 sharp corners, error-correcting IDs, fast (14–19 ms on the Pi) and in OpenCV. QR codes carry
data, not designed for robust pose at small size; natural-image tracking (feature matching) is much heavier for a Pi 4.

**Q: Why DICT_6X6_250?**
Our printed sheet used it; 250 IDs is plenty, and 6×6 bits gives more error correction than 4×4 → no false hits seen.

**Q: How do you get 3D position from one camera?**
The marker's real size is known (50 mm). Its 4 corners in the image + calibrated camera → solvePnP finds the rotation
and translation that project those corners where we see them. `tracker/pose.py:37`.

**Q: Why calibrate? What did you get?**
The projection needs focal length, image centre and lens distortion. 25 views of a marker board, error 0.85 px,
fx = 686.9 px. Without it the model would sit off the marker, worse near the edges.

**Q: Why does the model not shake?**
Pose filter: exponential smoothing on position, quaternion blending on rotation; jitter halved (2.37 → 1.18 mm).
Pose kept 0.3 s when the marker is briefly hidden. `tracker/pose.py:83`.

**Q: What is the "IPPE flip"?**
A flat square seen almost head-on has two nearly equally good poses; the solver can jump between them. We damp
sudden > 60° rotation changes 5× (`pose.py:119`).

**Q: Range and angle?**
The pose test ran at 38–53 cm with the 30 mm markers of the first sheet; the demo markers are now 50 mm, which
roughly scales the usable range up by 5/3. Limits of range and angle have not been measured yet.

**Q: Several markers at once?**
Yes, up to 4 posed per frame (largest first). Same ID twice in view → ignored to avoid wrong poses.

## 3. Rendering (WP2)
**Q: Where is OpenGL ES?**
`renderer/gles.py` creates an OpenGL ES 3.1 context on the GPU via EGL (no desktop); `renderer/ar_renderer.py` has the
shaders and draw calls. The log prints `V3D 4.2 | OpenGL ES 3.1 Mesa`.

**Q: How do OpenCV's pose and OpenGL's camera line up?**
Projection matrix built from the calibration (`projection_from_K`), view matrix from the marker pose with an axis flip
(OpenCV y-down/z-forward → OpenGL y-up/z-back). `ar_renderer.py:107–141`, `diagrams/transforms.svg`.

**Q: Why your own GL binding instead of a library?**
Pi OS Lite has no desktop, and the common Python GL packages expect a window. ctypes + EGL needs no extra package,
works headless, and shows exactly which GL calls are made.

**Q: How detailed are the models? Textures?**
~6 000 triangles each, one colour, simple directional lighting. Textures are possible future work (needs UVs).

**Q: Does the model hide behind real objects (occlusion)?**
No. It is always drawn over the camera picture. Would need depth sensing.

## 4. Narration (WP3)
**Q: How is the audio synchronized with the picture?**
The audio is the master clock: we count samples actually sent to the sound card and subtract the 100 ms still in
its buffer = what the visitor has heard. Captions read that clock (and a model's optional
turntable spin; off in the demo). `narration.py:276`.

**Q: Why not just use a timer?**
A timer drifts from the audio and keeps running on pause or underrun. The sound card's own pace cannot drift from itself.

**Q: Why AAC? How is it decoded?**
Required by the brief; small files (64 kbit/s). Decoded once at start with PyAV (FFmpeg) to PCM in memory; 100–150 ms
per file; ~1.5 MB RAM per 16 s.

**Q: What happens when I look away / at another exhibit?**
1 s grace, then pause; back within 20 s → resumes at the same point; another exhibit → switches and remembers where the
first one stopped. 0.4 s dwell before starting. `diagrams/state_machine.svg`.

**Q: Latency to sound?**
Not measured end to end. Our SystemC model says ~1.3 s: 0.13 s to pose + 0.4 s intentional dwell + ~0.77 s of queued audio
(pipe + `aplay` + ALSA buffer). The queue is measured on the Pi: 719 ms (`tests/audio_lag_check.py`); it can be made shorter.

**Q: Is the narration real?**
Not yet: placeholder text-to-speech made from the museums' catalogue facts, to test the engine. Real recordings are
uploaded through the authoring tool; nothing in the code changes.

## 5. Authoring tool
**Q: How does a curator add an exhibit?**
Browser → `http://<pi>:8000` → new exhibit, marker ID, upload model and audio, set captions while listening, save.
The running guide reloads in about 5 seconds, without a restart. Images: `images/p3_authoring_preview.jpg`.

**Q: Is it secure?**
For a trusted network: optional access token (`--token`), strict input checks (ID range, unique IDs, folder-name
pattern so no path tricks, 60 MB upload limit), deletes go to a trash folder. No user accounts; not started at boot.

**Q: Where do the statues come from? Copyright?**
Lincoln 3D Scans ("without copyright restrictions") and Smithsonian Open Access items marked CC0. Items with "usage
conditions" were left out. `docs/CREDITS.md`.

## 6. Performance and design (HW–SW co-design)
**Q: Frame rate and load?**
30.0 fps steady with 0–3 markers, CPU 28–40 %, ~44 °C. `4_EVIDENCE.md` §1.

**Q: Why 30 and not 60 fps?**
At 60 the screen reaches 33–49 fps (limited by render + SPI), CPU ~70 %, +4–5 °C, for little visible gain on a 2.8"
screen. 30 leaves headroom for a battery-powered device. One setting (`AR_FPS`) changes it.

**Q: Why is the screen in a separate process?**
Python's GIL: in one process the 20 ms SPI write stretched to 30–200 ms when other threads were busy. Own process on its
own core → transfer of frame N overlaps rendering of N+1.

**Q: Why your own screen driver?**
The kernel fbtft driver showed this module's picture transposed with a noise strip at every rotation; driving it from
user space let us set the panel's address mode directly. It runs far above the panel's 10 MHz rating: 62.5 MHz in the AR view, 83 MHz for the 60 fps camera view. Our module only shows a picture between 55.6 and
83.4 MHz (measured with a speed sweep); below that it stays white.

**Q: Why Python and not C/C++?**
The heavy work is already native: OpenCV (C++), NumPy (C), the GPU, FFmpeg, ALSA, the kernel SPI driver. Python is the
glue; the target 30 fps is reached at ~40 % CPU. Python made iteration much faster. Hot spots were moved into
vectorised NumPy/OpenCV calls (e.g. model loading 11.3 → 1.7 s).

**Q: Where are the bottlenecks?**
Detection (14–19 ms, in its own thread) and the main loop's 2D work (~8.6 ms). GPU load is low. At 60 fps the SPI link
(15.7 ms per frame) is the limit.

**Q: What about heat and power?**
Fan added: ~60 °C → ~44–48 °C. The USB-C supply sometimes sags (under-voltage flag at boot); the battery design uses a
5.1 V / 5 A converter to fix that.

**Q: Why does the camera look turned?**
The camera is mounted rotated; the ISP flips it in hardware and the software turns it 90° and adjusts the
calibration and poses to match (`ar_tft.py:91`).

## 7. Testing
**Q: How did you test without printing markers each time?**
Markers shown full screen on the laptop monitor with timed schedules (`tests/show_markers.py`) — repeatable
appear/disappear tests.

**Q: How was latency measured?**
PC shows a marker and records the time; Pi logs when the pose first exists; clocks synced over UDP to ±2.6 ms; 9 trials.

**Q: Automated tests?**
Yes, for the parts that need no hardware: `python -m unittest discover -s tests` → 28 tests (settings file, screen turn, narration state machine
with a fake player, the buttons' effect on it, captions on the audio clock, exhibit packages, OBJ loader, jack finder).
They pass on the PC and on the Pi. Everything with camera, GPU, screen and sound was tested by measured runs, logs
and saved frames.

**Q: Did you use SystemC or UML?**
Yes, for design, not on the device. UML: four diagrams drawn from the code (`docs/uml/`). SystemC: a timing model of the
pipeline (`systemc-model/`), checked against our Pi measurements: within 2 % for the screen link and the 60 fps median latency, 3–18 % at the
60 fps cap. It showed that the 3D model is drawn one frame behind the picture, and that audio is queued longer than we assumed
(model 760 ms, then measured on the Pi: 719 ms). To present both: `6_UML_SYSTEMC.md`.

## 8. The hard ones — answer openly
**Q: Where is the touchscreen?**
The screen module we have has no touch controller. We use 4 buttons on GPIO instead (replay, pause, volume ±) —
cheaper and more robust in a handheld. The code works (tested by pulling the pins low in software); the physical
buttons still have to be wired. Alternative: the touch version of the same screen.

**Q: Is it handheld?**
The software is; the device is not finished — no case or battery yet. Battery designed: 2× 2 18650 cells + BMS +
5.1 V / 5 A converter, ~4–5 h.

**Q: Did you hear the audio?**
Playback verified at the sound-card level; not yet through a speaker at the time of writing. (Update this if you
connected one before the demo.)

**Q: Tested in a real room?**
Mostly with markers on a monitor; the table setup is what we demo today.

**Q: What would you do next?**
Case + battery + buttons, real voice recordings, a room test with measured range/angle, glass-to-glass latency with a
slow-motion video, textured models.
