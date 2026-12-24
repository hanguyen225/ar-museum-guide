# Project 13: Marker-Based AR Museum Guide: Progress Record, Period 3

> **How to use this document.** This record covers only the work done **after** `docs/REPORT_PERIOD_2.md`. It is source material for the next progress report and can be given to a person or an AI.
> **Rules for anyone (or any AI) writing from it:**
> 1. Use only the facts and numbers written here. Do not invent measurements, features or results.
> 2. Section 8 lists what is **not done** or not verified. Do not present those items as finished.
> 3. Background is in `docs/PROJECT_REPORT_SOURCE.md` and `docs/REPORT_PERIOD_2.md`; this file does not repeat it.
> 4. Who did what is not recorded; the team adds it.
>
> Course: Embedded Multimedia Systems, Project #13. Period: 2026-12-10 to 2026-12-20.

---

## 1. Summary of the period

| # | Work item | Result |
|---|---|---|
| 1 | Boot behaviour | The **AR guide** (not the plain camera view) starts at power-on |
| 2 | Frame-rate cap | AR view capped at **30 fps**: steady 30.0 fps with 0–3 markers, CPU 28–40 % (was ~70–75 % uncapped) |
| 3 | Table placement | Example exhibits set to `mount: table`: marker paper lies on the table, the model stands on it (demo setup) |
| 4 | **Step 4: narration** | AAC narration per exhibit, played from the Pi; audio position is the master clock for captions and animation; state machine IDLE → TRACKING → PLAYING → LOST → DONE |
| 5 | **Step 5: authoring tool** | Web app served by the Pi: create/edit/delete exhibits, upload model + audio, caption editor, preview, printable marker; the running guide reloads changes in ~1 s |
| 6 | **Step 6: measurements** | Marker → pose latency 130 ms (median, 30 fps cap); fps/CPU/temperature table for 30 vs 60 fps caps |
| 7 | Test method | Markers shown on a PC monitor in front of the Pi camera: repeatable, scripted tests (appear/disappear schedules, latency) without printing |

Status after this period: WP1, WP2 and WP3 all have working implementations on the Pi. The narration content is placeholder text-to-speech; real recordings and real exhibit models are still needed (section 8).

---

## 2. Test setup used in this period

- The Pi camera was pointed at a laptop monitor. `tests/show_markers.py` shows ArUco markers (DICT_6X6_250) full screen, optionally on a schedule such as "marker 10 for 7 s, blank 3 s, marker 10 again" (`--schedule=10:7,-:3,10:5`).
- The guide was the normal boot instance (`scripts/display_start.sh`), so every test ran the same program the user sees.
- `touch /tmp/ar_snap` on the Pi saves the exact frame sent to the screen (`tests/ar_tft_req.jpg`); the screenshots below were taken this way.
- Because the monitor stands upright, table-mounted models point toward the camera in these images (`tests/p3_table_mount_on_monitor.jpg`). On a table they stand upright.

---

## 3. Frame-rate cap and table mount

- New option `--fps` (env `AR_FPS`), default **30**. It sets the camera frame duration, so camera, tracker and screen all run at 30 Hz.
- Reason: the screen cannot show 60 fps with markers anyway (33–40 fps measured), and the free CPU is needed for audio and leaves the Pi cooler. Numbers in section 6.
- `content/*/manifest.json` and `authoring/make_examples.py`: `"mount": "table"` for the three examples (model stands straight out of the marker). `auto` and `wall` still exist for other exhibits.

---

## 4. Step 4: synchronized narration (WP3 part 1)

**Files:** `renderer/narration.py` (new), `renderer/ar_tft.py`, `renderer/content.py`, `authoring/make_test_narration.py` (new).

### 4.1 Player (`NarrationPlayer`)
- Decoding: PyAV 14.2 (FFmpeg 7.1 libraries, already on the Pi). Each narration is decoded once at start-up into 48 kHz mono 16-bit PCM in memory (16 s file → ~1.5 MB; decode time 136–705 ms per file, first one slower).
- Output: one `aplay` process (ALSA, 3.5 mm jack, `bcm2835 Headphones`), raw PCM written in 20 ms blocks, ALSA buffer 100 ms. The blocking write paces the thread in real time.
- Paused or idle: the thread writes silence, so the device stays open and resume is immediate.
- **Master clock:** `position()` = samples written − the 100 ms still in the ALSA buffer.
- If no sound card can be opened, a software clock replaces it, so captions and states still work.
- Checked on the Pi: the ALSA substream is in state `RUNNING`, owned by the `aplay` process; mixer PCM at 96 %.

### 4.2 State machine (`Guide`)
| From | Event | To | Action |
|---|---|---|---|
| IDLE | exhibit with narration in view | TRACKING | start dwell timer |
| TRACKING | still in view after **0.4 s** | PLAYING | play from 0, or from the saved position |
| PLAYING | marker not seen for **> 1 s** | LOST | pause |
| LOST | marker back | PLAYING | resume at the same position |
| LOST | another exhibit in view | TRACKING (other) | save position of the first (kept 20 s) |
| LOST | > 20 s | IDLE | forget the position |
| PLAYING | audio finished | DONE | "Narration finished. Look away and back to replay." |
| DONE | marker away > 3 s | IDLE | next look replays |

The 0.4 s dwell prevents a narration starting from a marker that only passes through the view.

### 4.3 Sync with the picture
- **Captions:** each package has `cues` = list of `{t, text}`. The caption bar at the bottom shows the cue whose `t` was last passed by the **audio** position, wrapped to two lines, with a progress bar and a state icon (`>` playing, `||` paused, `...` tracking, `ok` done).
- **Animation:** while an exhibit narrates, its model's spin uses the audio position instead of wall-clock time; when the narration pauses, the model stops turning.
- **HUD on top:** the status bar and caption bar are copied back over the rendered frame, so 3D models never cover them (first test showed the vase covering the caption; fixed, compare `tests/p3_caption.jpg`).

### 4.4 Placeholder narration
- No real narration recordings exist yet. To test the engine, `authoring/make_test_narration.py` makes **placeholder text-to-speech** clips (Windows SAPI voice, 4 sentences per exhibit, 16.2–16.9 s, AAC 64 kbit/s). Cue times are the real start times of the sentences.
- Their manifests say `"narration_note": "PLACEHOLDER text-to-speech, replace with a real recording"`. Uploading real audio in the authoring tool removes the note.

### 4.5 Test results (Checkpoint 4)
Schedule on the monitor: blank 2 s, marker 10 for 7 s, blank 3 s, marker 10 for 5 s, blank 1 s, marker 11 for 20 s, blank 6 s. Guide log:

```
#10 PLAYING from 0.0 s (marker first seen 433 ms ago)
#10 lost > 1 s -> paused at 7.8 s
#10 back -> resumed at 7.7 s
#10 lost > 1 s -> paused at 14.1 s
#11 PLAYING from 0.0 s (marker first seen 432 ms ago)
```
Second run, full playback and replay (marker 12 for 21 s, blank 5 s, marker 12 again):
```
#12 PLAYING from 0.0 s (marker first seen 436 ms ago)
#12 finished
#12 PLAYING from 0.0 s (marker first seen 401 ms ago)
```
- Marker first in view → narration starts: **0.40–0.44 s** after the guide first has the pose (0.4 s of it is the intended dwell). Plus 0.1 s ALSA buffer and the 0.13 s camera→pose latency (section 6), so about **0.65 s from the marker appearing to sound**.
- Pause after the marker is lost: 1 s grace by design. Resume: same position (the 0.1 s difference in the log is the ALSA buffer).
- **Correction (2026-12-24):** the 0.1 s counts only the ALSA buffer. The Linux pipe in front of `aplay` can hold ~0.64 s more (SystemC model, `systemc-model/README.md`); to be measured on the Pi.
- Audio was **not heard** during these tests (no speaker connected); playback to the sound card was checked as in 4.1.

---

## 5. Step 5: authoring tool (WP3 part 2)

**Files:** `authoring/server.py` (new), `authoring/web/index.html` (new), `renderer/ar_tft.py` (hot reload).

- Python standard library only (`http.server`), nothing to install. Start: `python3 authoring/server.py`, open `http://<pi-address>:8000/`.
- Functions:
  - list exhibits (marker ID, title, ♪ when narration exists, error text when a package is broken);
  - create / edit; delete moves the folder to `content/.trash/` (recoverable);
  - upload an OBJ model: checked with the guide's own OBJ loader; triangle count reported;
  - upload narration in any format FFmpeg reads → converted on the Pi to AAC (mono, 48 kHz, 64 kbit/s);
  - caption editor: listen in the browser, "Caption at current time", type the text; double-click a time to jump there;
  - preview image rendered by the guide's real renderer (`renderer/content_preview.py`) on a synthetic 30 mm marker;
  - printable marker PNG for the chosen ID (30 mm at 300 dpi).
- Validation on the server: marker ID 0–249 and not used by another exhibit; size 5–500 mm; mount table/wall/auto; model must exist; folder names limited to `a–z 0–9 - _` (blocks path tricks); uploads max 60 MB.
- **Hot reload:** every save touches `content/.changed`; the guide checks it once per second and reloads the packages, models and narrations without restarting.
- Security: no login by default (anyone on the same network can edit). `--token SECRET` requires `?token=SECRET`.

**Test (Checkpoint 5)**, through the HTTP API and in a browser:
| Check | Result |
|---|---|
| List exhibits | 3 examples listed, all valid, with narration |
| Upload model for a new exhibit "test_13_drum" | accepted, 1 560 triangles |
| Upload audio (M4A) | converted, 16.2 s |
| Save with marker 12 (already used) | rejected: "marker 12 is already used by 'exhibit_12_pyramid'" |
| Save with marker 13 + 2 captions | saved; guide log: "content reloaded: … 13=Test Drum" ~1 s later, narration decoded |
| Marker 13 shown on the monitor | model, name, narration and first caption appear (`tests/p3_authored_exhibit.jpg`) |
| Preview | rendered, model standing on the marker (`tests/p3_authoring_preview.jpg`) |
| Printable marker | PNG returned |
| Folder name `../etc` | rejected |
| Delete | moved to `content/.trash/` |
| Browser page | lists exhibits, loads editor, preview and audio player (checked in a browser) |

The test exhibit was deleted afterwards (it is in `content/.trash/` on the Pi).

---

## 6. Step 6: performance and latency (Checkpoint 6)

### 6.1 Frame rate, load, temperature
Markers on the monitor, 16 s per case, averages of the guide's once-per-second log; fan running.

| Cap | Markers | Screen fps | Tracker rate | CPU load | SoC temperature |
|---|---|---|---|---|---|
| 30 fps | 0 | 30.0 | 29.4 Hz | 28 % | 42.9 °C |
| 30 fps | 1 | 30.0 | 29.7 Hz | 37 % | 43.5 °C |
| 30 fps | 3 | 30.0 | 29.8 Hz | 40 % | 43.8 °C |
| 60 fps | 0 | 48.8 | 53.8 Hz | 69 % | 47.1 °C |
| 60 fps | 1 | 39.7 | 53.3 Hz | 74 % | 48.2 °C |
| 60 fps | 3 | 33.4 | 50.9 Hz | 70 % | 48.0 °C |

Detection + pose time per frame: 14–19 ms. CPU clock 1800 MHz throughout (performance governor).
At 30 fps the guide keeps up with every camera frame; at 60 fps the screen output (render + SPI) is the limit and frames are dropped.

### 6.2 Latency: marker appears → pose available in the guide
Method (`tests/latency_test.py`): the PC shows a blank screen, then a marker, and notes the time. The guide logs the time it first has that marker's pose. PC and Pi clocks are matched over UDP (best of 30 round trips: 5.2 ms → error ±2.6 ms). 9 trials, markers 10/11/12 in turn.

| Cap | Median | Min | Max |
|---|---|---|---|
| 30 fps | **130 ms** | 103 ms | 150 ms |
| 60 fps | 112 ms | 100 ms | 124 ms |

Included: monitor delay, camera exposure + readout, ISP, detection + pose, hand-over to the main loop. Not included: render + SPI to the TFT (about 15 ms more, measured earlier).

### 6.3 Pipeline (unchanged structure, now with audio)
camera thread → tracker thread (newest frame) → main thread (render + caption + HUD) → display process (SPI, own core); audio thread → `aplay`. Queues never grow: each stage takes the newest item.

---

## 7. Other changes
- `renderer/ar_tft.py` logs `[marker] #id appeared epoch T` when a marker comes into view (used by the latency test).
- Boot: `scripts/display_start.sh` starts `ar_tft` (AR guide) by default; `APP=viewport` for the plain camera.

---

## 7b. Real museum statues as example exhibits
- 7 new exhibits on markers **13–19** from free 3D scans (sources, terms and object data in `docs/CREDITS.md`):
  Seated Lion, Saint Hugh, Napoleon, Mars, Aphrodite (Lincoln 3D Scans, "without copyright restrictions"); Cosmic Buddha and Kneeling Winged Monster (Smithsonian, CC0). Smithsonian objects marked "Usage conditions apply" were not used.
- `authoring/import_scan.py` (new, PC): any STL/OBJ/PLY/GLB scan → quadric decimation to ~6 000 triangles (from 100 000–690 000), largest piece kept, smooth normals, OBJ.
- `authoring/make_museum_examples.py` (new): writes the packages (title, info, colour, credits under `"source"`, `"narration_script"`); `make_test_narration.py` now also voices `narration_script` → placeholder narration with captions for all 7.
- Some scans are stored upside down: the manifest's `up` now also accepts `-y` and `-z` (renderer, authoring tool).
- Checked: table previews of all 7 by the guide's renderer (upright after the fix); live on the Pi with markers 15/16/17 and 13/18/19 on the monitor: 30.0 fps, CPU 39–40 %, narration and captions running.
- **OBJ loader vectorised:** loading all 10 exhibits (44 447 triangles) on the Pi took **11.3 s → 1.7 s**; output identical to the old loader (max difference 0.0, checked on two models). Boot to first AR frame is faster by the same amount.
- Printable sheet `docs/markers_10_19_A4.pdf` (30 mm markers, names).
- Coverage of the brief and rubric: `docs/COVERAGE.md`.

## 8. Not done / not verified (do not report as finished)

1. **Audio not heard.** No speaker or headphones were connected; playback was verified only at the ALSA level. Volume and sound quality not checked.
2. **Narration is placeholder TTS.** Real recordings (and their captions) are needed.
3. Exhibits 10–12 are generated shapes; 13–19 are real museum scans but **simplified** (~6 000 triangles, single colour, no texture).
4. **Real table test after the change to `mount: table`** was not done (tests used the upright monitor).
5. **Step 7 (handheld device):** no case, no battery (battery design discussed: 2S2P 18650 + BMS + 5 V/5 A buck, not built), no buttons; the screen has no touch.
6. **Power supply still sags** under load (under-voltage warning seen before this period); not fixed.
7. The authoring tool has **no login** by default and is meant for a trusted network.
8. Latency to the screen (glass-to-glass) and to sound was estimated from parts, not measured end to end.
9. UML diagrams, user guide, test report and demo video (Step 7) not started.
