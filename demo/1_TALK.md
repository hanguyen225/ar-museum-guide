# The talk (~8 minutes + demo)

Three people: split it as **A** = intro + live demo, **B** = how it works, **C** = results, limits, questions.
"SHOW" = what to put on the screen / in hand at that moment.

---

## 1. The problem (A, 30 s)
- Museum visitors want more than a label: what the object looked like, who made it, its story.
- Our guide: point a handheld camera at an exhibit → a 3D model appears on the screen and the narration plays.
- Required by the brief: Pi + camera + screen, OpenCV ArUco, OpenGL ES, audio out, AAC narration; WP1 tracking,
  WP2 3D overlay, WP3 synchronized narration + authoring tool.

## 2. Live demo (A, 2 min) — do it early, it is the strongest part
SHOW: the device, markers flat on the table (print of `docs/markers_A4.pdf`, 50 mm).
1. Point at **15 Napoleon**: the statue stands on the marker, name tag above it.
2. Keep looking: after ~0.5 s the narration starts; captions + progress bar at the bottom.
3. Move around it: the model stays locked to the marker in 3D (perspective changes).
4. Look away > 1 s: caption shows `||` paused. Look back: it **continues where it stopped**.
5. Point at **18 Cosmic Buddha**: switches exhibit. Several markers at once: all models drawn.
6. Point at the status bar: 30 fps, temperature, CPU/GPU load.

## 3. How it works (B, 3 min)
SHOW: `demo/diagrams/pipeline.svg`.
- **Four stages in parallel**: camera thread → tracker thread → main/render thread → display process.
  Each takes only the **newest** frame, so delay never piles up.
- **Tracking (WP1)**: OpenCV ArUco finds the marker's 4 corners; `solvePnP` with the calibration gives its 3D
  position and rotation; a filter smooths jitter (−50 %). SHOW `tracker/pose.py:37` and `:48`.
- **Rendering (WP2)**: OpenGL ES 3.1 on the Pi's GPU, no desktop needed. The camera picture is drawn as background,
  then each model with a projection matrix built **from the calibration**, so the virtual camera matches the real
  one. SHOW `renderer/ar_renderer.py:114` and `demo/diagrams/transforms.svg`.
- **Narration (WP3)**: AAC decoded once with FFmpeg, streamed to ALSA in 20 ms blocks. The amount of audio
  actually played is the **master clock**: captions follow it, so they can never drift from the voice, and pause with
  it. (Models stand still in the demo; an exhibit can be given a turntable spin, which then also follows this clock.) State machine: SHOW `demo/diagrams/state_machine.svg`.
- **Screen**: our own SPI driver (62.5 MHz in the AR view, 83 MHz for the 60 fps camera view) in a separate process on its own CPU core. SHOW `renderer/tft_spi.py:416`.
- **Content**: one folder per exhibit (manifest + model + audio). SHOW `content/exhibit_15_napoleon/manifest.json`.
  Authoring web tool: SHOW `demo/images/p3_authoring_preview.jpg` (or open it live at `:8000`).

## 4. Results (C, 1.5 min)
SHOW: `demo/4_EVIDENCE.md` table (or `docs/REPORT_PERIOD_3.md` §6).
- 30.0 fps steady with 0–3 markers, CPU 28–40 %, ~44 °C with the fan.
- 130 ms median from a marker appearing to its pose (measured with PC/Pi clock sync, ±2.6 ms).
- The narration starts 0.4 s after the marker is recognised: a deliberate dwell to avoid accidental starts. (Do not quote a
  marker-to-sound time: not measured, see `4_EVIDENCE.md` section 3.)
- Jitter 2.4 mm → 1.2 mm with the filter; calibration error 0.85 px.
- 13 exhibits, 7 of them real museum scans (CC0 / no-copyright).

## 5. Design decisions (C, 1 min) — the HW–SW co-design points
- Separate display process + core pinning: in one process the SPI write took 30–200 ms (Python GIL); now ~2 ms hand-off.
- 30 fps cap chosen from measurements: 60 fps costs 70 % CPU and 4–5 °C more for little visible gain on this screen.
- Own SPI driver because the kernel driver could not orient this screen module.
- Buttons instead of touch: this screen module has no touch controller.
- Audio as master clock instead of a timer, so captions can never drift from the voice.

*Optional, +3 min:* the UML component diagram and two live SystemC steps — `demo/6_UML_SYSTEMC.md`, short version at the end.

## 6. Limits and next steps (C, 30 s) — say it before they ask
Not yet in a case with battery and buttons; narration is placeholder text-to-speech; audio not yet tested with a
speaker; tested with markers on a monitor. Next: battery + case + wiring the 4 buttons (code done), real voice recordings, room test.

## 7. Questions
Use `demo/5_AUDIT_QA.md`. If unsure: open the file and line it names, and read the comment there.
