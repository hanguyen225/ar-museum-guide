# Remaining work and improvements (2026-12-22)

What is left of the project, and where it can be improved. Written so a teammate (or an AI helping them) can pick up any item without the chat history.
State of the brief and rubric: `docs/COVERAGE.md`. What was built and measured: `docs/REPORT_PERIOD_3.md`.

**Short version:** all software parts of the brief are built and run on the Pi (tracker, 3D renderer, narration player with captions, authoring tool, 10 exhibits, 30 fps). What is left is **the physical handheld device, a way to give input, real narration, real-room testing, and the Step 7 documents.**

Legend — Priority: **P1** = costs rubric points if missing · **P2** = clearly improves the grade · **P3** = nice to have.
Effort: S = under 2 h · M = half a day · L = a day or more.

---

## A. Must finish (P1)

| # | Item | Why (rubric) | Effort | Done when |
|---|---|---|---|---|
| A1 | **Handheld enclosure** | HW outcome "handheld guide device", co-design 15 %, UX 10 % | L | Pi, camera, screen, fan, speaker and battery in one case you can hold in two hands; camera looks out the back like a phone |
| A2 | **Battery power** | Handheld; also fixes the under-voltage problem | M | 2S2P 18650 → 2S BMS → 5 V / 5 A buck → Pi 5 V pins (or USB-C). `vcgencmd get_throttled` stays `0x0` for 30 min of AR use |
| A3 | **Speaker + listen test** | Audio out is required; never heard yet | S | Small amp (e.g. PAM8403) + speaker on the 3.5 mm jack, or a USB/I²S speaker; narration audible at arm's length; volume set |
| A4 | **Input: 4 GPIO buttons** (the screen has no touch) | Touchscreen requirement → we answer it with buttons; UX 10 % | S (wiring) | **Code done 2026-12-23** (Tran Gia Huy's `buttons.py`, merged): REPLAY / PAUSE / VOL − / VOL + on GPIO 5/6/13/26. Left: wire the buttons; optional long-press = safe shutdown |
| A5 | **Real narration** for at least 3 exhibits | Multimedia 20 % (placeholder TTS now) | M | Recorded voice (phone is fine) → upload in the authoring tool → AAC; captions retimed by double-click in the cue table |
| A6 | **Real demo test** on a table with printed markers | Functionality 15 %; tests so far were on a monitor | S | Print `docs/markers_A4.pdf` at 100 %; record fps, detection distance range, angle range, time to sound, in normal room light |
| A7 | **Step 7 documents** | Documentation 5 %, but the report needs them | M–L | ~~UML~~ done 2026-12-24 (`docs/uml/`); user guide (1 page), test report (tables from A6 + REPORT_PERIOD_3 §6), demo video 1–2 min |

### Notes for A
- **A2 battery:** still waiting on the cells' mAh and the BMS model. Pi 4 + screen + fan draws about 1.0–1.5 A at 5 V under AR load, peaks near 2.5 A; the buck must give 5.1 V under load. With 4 × 2500 mAh cells (2S2P = 7.4 V, 5000 mAh ≈ 37 Wh), expect about 4–5 h. Add a switch and a fuse; never charge 18650 cells without the BMS.
- **A4 buttons:** pins and code in `docs/GUIDE.md` Part 3.5. Each button between its GPIO and GND, no resistors (internal pull-ups). Safe shutdown would still matter: pulling power can corrupt the SD card.
- **A5 narration:** keep each clip 20–40 s. In the authoring tool: open the exhibit → upload audio (any format, it is converted to AAC mono 48 kHz) → edit cues. Without the tool, put `narration.m4a` in the exhibit folder and list `cues` in `manifest.json`.
- **A7 UML (done, `docs/uml/`):** the four diagrams follow the code directly: camera thread → tracker thread → render thread → display process (`renderer/ar_tft.py`); guide states IDLE → TRACKING → PLAYING → LOST → (resume / FORGET) → DONE (`renderer/narration.py`).

---

## B. Should improve (P2)

| # | Item | Why | Effort | How |
|---|---|---|---|---|
| B1 | **Run the guide as a systemd service** instead of cron | Robustness, restarts on crash | S | `Restart=on-failure`, after `display_start.sh`'s env; keep cron as fallback until tested |
| B2 | **Battery / power on the status bar** | The Pi has no current sensor; HW–SW co-design | S–M | INA219 on I²C (V, A, W) between buck and Pi; show in `renderer/osd.py` (line 2 now shows supply OK/under-voltage) |
| B3 | **Measure glass-to-glass and marker-to-sound latency** | Only estimated so far | S | Phone slow-motion video of the monitor marker + Pi screen; for sound, record both with one mic. Compare with 130 ms marker → pose |
| B4 | **Textured / coloured models** | Scans are one colour, ~6 000 triangles | M | `import_scan.py` keeps only geometry; add vertex colour or a texture + UV path to `content.py` and the shader |
| B5 | **More stable pose when close/far** | Markers are now 50 mm (2026-12-23); further gains: | S–M | even bigger markers, or a 2×2 marker board per exhibit; tune the smoothing in `tracker/` |
| B6 | **Second language** for narration and captions | Multimedia, UX (museums are multilingual) | M | `narration_<lang>.m4a` + `cues_<lang>`; one button switches language |
| B7 | **Read-only SD card for demos** | Prevents corruption when power is pulled | S | `raspi-config` → overlay file system; turn off when developing |
| B8 | **Authoring tool login** | Has no password by default (`--token` exists) | S | Always start with `--token` when on a shared network |
| B9 | **Shorten the audio queue** | SystemC model: captions run ~0.66 s ahead of the sound, sound starts ~0.77 s after `play()`. Queue confirmed on the Pi: 719 ms (code assumes 100) | S | `renderer/narration.py`: pipe of 16 KB (`F_SETPIPE_SZ`) and count the pipe in `position()` |
| B10 | **Draw the 3D model with its own frame's pose** | SystemC model: it is one frame behind the picture | S | In `ar_tft.py`, wait for the tracker's result for this frame (with a short timeout) before `trk.poses()` |

---

## C. Nice to have (P3)

- C1 Shadow or contact ellipse under table models so they "sit" on the paper.
- C2 Small "point the camera at a marker" hint after 10 s with no marker.
- C3 Fade the model in/out when a marker appears/disappears instead of popping.
- C4 Simple usage log on the Pi (which exhibits were viewed, how long) → a stats page in the authoring tool.
- ~~C5 Unit tests~~ done 2026-12-23: `tests/test_guide.py`, 28 tests (settings file, screen turn, state machine with a fake player, buttons, content, OBJ loader, jack finder), based on Tran Gia Huy's tests.

---

## D. Known problems (fix or state in the report)

| Problem | Effect | Fix |
|---|---|---|
| Under-voltage flag seen at checkpoints 0–3 (`0x50005` / `0x50000`) | Can throttle CPU, slow fps, risk SD corruption | A2 battery with a proper buck, or the official 5.1 V 3 A supply |
| No touch controller on the screen module | Touch requirement not met as written | A4 buttons, or buy the touch version (MSP2807, XPT2046) — the driver would need a touch reader |
| Audio never heard | Unknown volume/quality | A3 |
| Narration is placeholder TTS | Weak multimedia content | A5 |
| Table mount only tested with the monitor upright | Real demo angle untested | A6 |
| Pi has no internet on the laptop hotspot | `apt` impossible there | Use home Wi-Fi (.253) or cable (.252) when installing anything |

---

## E. Suggested split for 3 people

| Person | Items |
|---|---|
| 1 — hardware | A1 enclosure, A2 battery, A3 speaker, A4 button wiring, B2 INA219 |
| 2 — software | B1 service, B5 stability, B7 read-only SD, C1–C3 |
| 3 — content & docs | A5 narration, A6 test, A7 UML / user guide / test report / video, B3 latency video |

Order that unblocks the most: **A3 → A6 → A5** (cheap, big gain) in parallel with **A2 → A1** (longest lead time; parts may need ordering), then **A4**, then **A7** last (needs photos and numbers from the finished device).
