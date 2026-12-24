# Coverage: what the project brief asks for vs. what exists (2026-12-20)

Legend: **Done** = built and tested on the Pi · **Partly** = works, but something the brief or rubric expects is missing · **Not done**.

## 1. Brief requirements

| Requirement (project list, #13) | Status | Evidence / what is missing |
|---|---|---|
| Goal: handheld guide that overlays 3D content and plays narration when pointed at exhibits | **Partly** | The software does exactly this on the Pi (10 exhibits, 30 fps, narration + captions). Not yet a *handheld device*: no case, no battery, wires loose (see HW below). |
| Pi + camera | **Done** | Raspberry Pi 4B 1 GB, OV5647, calibrated (RMS 0.85 px) |
| Touchscreen | **Replaced by buttons** (code done, not wired) | 2.8" ILI9341 SPI screen works at 30–60 fps, but the module has **no touch controller** (XPT2046 not fitted). Input instead: 4 GPIO buttons (replay, pause, volume ±), code merged from Tran Gia Huy and tested by pulling the pins low in software; the buttons themselves are not wired yet. |
| OpenCV (ArUco) | **Done** | DICT_6X6_250, ArucoDetector, IPPE_SQUARE pose, smoothing; 30 Hz tracking, 14–19 ms per frame |
| OpenGL ES | **Done** | Own ctypes binding, OpenGL ES 3.1 on V3D, lit models, offscreen render → SPI screen |
| Audio out | **Partly** | 3.5 mm jack via ALSA, verified playing at driver level; **never listened to** (no speaker connected). |
| AAC narration files | **Done** (placeholder content) | AAC/M4A decoded with PyAV; all 13 exhibits have narration, but it is **placeholder text-to-speech**. |
| WP1: marker detection + pose | **Done** | Checkpoints 1, 2; calibration; latency marker → pose 130 ms median |
| WP2: 3D overlay with OpenGL ES | **Done** | Checkpoint 3/3b; per-exhibit models, labels, HUD; 7 real museum scans |
| WP3: synchronized narration | **Done** | Audio = master clock; captions + model animation follow it; state machine with pause/resume (Checkpoint 4) |
| WP3: content authoring tool | **Done** | Web tool on the Pi (:8000), tested end to end; changes reload live (Checkpoint 5). Optional for the demo itself. |
| Outcome HW: handheld guide device | **Not done** | Battery design discussed (2S2P 18650 + BMS + 5 V/5 A buck), not built; no enclosure; power supply sags under load. |
| Outcome SW: AR tracker, renderer, narration player, authoring tool | **Done** | all four exist and run on the Pi |

**Count:** of 13 items, 9 done, 2 partly, 2 not done. All software items are done; what remains is mostly hardware (touch/input, enclosure, battery, speaker) and real content.

## 2. Rubric view

| Criterion (weight) | Where we stand | Gaps that cost points |
|---|---|---|
| Innovation (15 %) | Own GLES binding + own SPI driver with GPU → panel path; audio-clock-driven animation; automatic wall/table placement; live hot reload from the authoring tool | Nothing unusual in UX/interaction yet |
| Technical depth (20 %) | Calibration, pose filtering, threaded newest-frame pipeline, CPU-core pinning, SPI tuning (83 MHz), latency measured with synced clocks | — |
| Multimedia integration (20 %) | Video + 3D + audio + captions, all synchronized to the audio clock | Real narration (voice recordings) missing; audio not checked by ear |
| HW–SW co-design (15 %) | Camera turned for mounting, SPI driver/display process on its own core, 30 fps cap chosen from CPU/thermal data, fan | Physical device (case, battery, buttons/touch) not built; under-voltage unsolved |
| Functionality & performance (15 %) | 30.0 fps with 0–3 markers, CPU 28–40 %, ~44 °C, 130 ms marker → pose, 1.7 s content load | No real-table / real-room test after the table-mount change |
| Usability / UX (10 %) | Name tags, caption bar with progress and state, dwell to avoid accidental starts, resume where you left off | No replay / pause by hand on the device (volume: web page or `settings.conf`), no touch |
| Documentation (5 %) | Plan, checkpoints, work log, 3 period reports, README, this coverage list, credits | UML diagrams done (`docs/uml/`), SystemC timing model done (`systemc-model/`); user guide, test report, demo video not started |
| Reusability (5 %) | Content packages (folder per exhibit), authoring tool, `import_scan.py` for any STL/OBJ/PLY/GLB scan, documented manifest format | — |

## 3. Requests made during the work (chat), and their state

| Request | State |
|---|---|
| Camera view turned 90°, status bar (temp, CPU, GPU, power) | Done |
| Start on the screen at boot | Done (AR guide) |
| Fixed IPs (.253 wifi, .252 cable) | Done |
| 60 fps viewport | Done (viewport 60 fps); AR view now capped at 30 by request |
| Calibration | Done |
| Per-marker 3D, modular | Done (content packages) |
| Models upright; marker on the table, model on top | Done (`mount: table`) |
| Reports for teammates, zip of code | Done (period 2 and 3 reports, `export/ar-museum-guide.zip`) |
| Touch screen? | Answered: no touch on this module |
| Battery power (4× 18650) | Design given; waiting on your cell/BMS details; not built |
| Restore point on the Pi | Done (`~/restore-points/latest/restore.sh`) |
| Narration, authoring tool, measurements | Done (steps 4–6) |
| Real museum statues as examples | Done: 7 free scans (markers 13–19), see `docs/CREDITS.md` |
| Demo without the PC | Done: the guide runs from boot on the Pi alone; the authoring tool is not started by default |

## 4. What to do next, by value for the grade
1. **Build the handheld** (HW outcome, co-design, UX): case + battery + speaker; wire the 4 GPIO buttons (replay, pause, volume ±; code done) since there is no touch.
2. **Record real narration** for a few exhibits (multimedia).
3. **Real demo test**: printed markers on a table, measure in the room.
4. **Step 7 docs**: user guide, test report, demo video.

Full list with effort, how-to and a split for 3 people: `docs/REMAINING_WORK.md`.
