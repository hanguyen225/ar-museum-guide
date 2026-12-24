# The whole project, start to finish (2026-12-22)

One walk-through: what the device is, the parts, wiring, setting up the Pi, calibration, content, daily use,
the demo, fixing problems, and the work still to do. Each part says **what you need**, **what to do** and
**how you know it worked**. Deeper detail: `docs/CODEBASE.md` (code), `docs/REMAINING_WORK.md` (open work),
`docs/COVERAGE.md` (vs. the brief), `docs/REPORT_PERIOD_3.md` (results).

Status markers: ✅ done on our Pi · 🔧 still to do · ⓘ only needed if you set up a new Pi.

---

## Part 1 — What the device does

You hold it like a phone camera and point it at an exhibit. Beside (or under) each exhibit is a printed
**ArUco marker** (a black-and-white square). When the camera sees one:

1. the screen shows the live camera picture with that exhibit's **3D model** standing on the marker, its name above it;
2. after ~0.4 s of looking, its **narration** starts, with **captions** at the bottom and a progress bar;
3. look away → after 1 s it pauses; look back within 20 s → it continues where it stopped;
4. at the end: "Narration finished. Press REPLAY, or look away and back."
5. buttons: REPLAY (from the start), PAUSE (hold / continue), VOL − / VOL + (10 % steps, shown on screen).

13 exhibits exist: markers **10–12** (vase, column, pyramid — generated shapes), **13–19** (real museum scans:
Seated Lion, Saint Hugh, Napoleon, Mars, Aphrodite, Cosmic Buddha, Kneeling Winged Monster) and **20–22**
(Dong Son bronze drum, blue and white vase, stone stele — Tran Gia Huy's WP3 samples).

---

## Part 2 — Parts list

| Part | We have | Notes |
|---|---|---|
| Raspberry Pi 4B 1 GB | ✅ | Rev 1.5 |
| microSD card | ✅ | 64 GB, Raspberry Pi OS Lite 64-bit (Debian 13), 50 GB free |
| Camera OV5647 (Pi camera v1 type) | ✅ | ribbon cable to the CAMERA connector |
| 2.8" ILI9341 SPI screen 320×240 | ✅ | **no touch** chip on this module |
| Fan | ✅ | keeps it ~44–48 °C under AR load |
| Power: USB-C supply | ✅ (weak) | must be **5.1 V 3 A** (official Pi 4 supply); ours shows under-voltage at boot |
| Printed markers | ✅ | exhibit sheet `docs/markers_A4.pdf` (2 pages: IDs 10–19 and 20–22, **50 mm**); the calibration sheet (IDs 0–34, 30 mm) is only for calibration |
| Speaker + small amplifier | 🔧 | e.g. PAM8403 board + 3 W 4 Ω speaker, or any powered speaker on the 3.5 mm jack |
| 4 push buttons | 🔧 wiring (code ✅) | replace the missing touch (replay, pause, volume −, volume +) |
| Battery pack | 🔧 | 4× 18650 (2S2P) + 2S BMS + 5 V/5 A buck converter + switch + fuse |
| Case | 🔧 | holds everything; camera looks out the back, screen at the front |

---

## Part 3 — Wiring

**Always wire with the power off.** Pin 1 is the header corner nearest the SD card.

### 3.1 Screen (9 wires) ✅

| Screen pin | Pi pin | Pi signal |
|---|---|---|
| VCC | 2 | 5 V |
| GND | 6 | GND |
| CS | 24 | GPIO 8 (CE0) |
| RESET | 22 | GPIO 25 |
| DC | 18 | GPIO 24 |
| SDI (MOSI) | 19 | GPIO 10 |
| SCK | 23 | GPIO 11 |
| LED | 17 | 3.3 V |
| SDO (MISO) | 21 | GPIO 9 (optional) |

Keep wires ≤ 15 cm and firmly seated: the screen runs at 62.5 MHz SPI in the AR view (83 MHz in the 60 fps camera view); a loose wire shows as noise. Full notes: `docs/SCREEN_WIRING.md`.

### 3.2 Camera ✅
Ribbon into the CAMERA connector (between HDMI and audio jack), blue side toward the audio jack. The picture
is turned in software (ISP flip + 90°) to match how the camera is mounted; if you remount it differently,
set `CAM_ROTATE` in `settings.conf` (0, 90, 180 or 270).

### 3.3 Fan ✅
Red wire on 5 V (pin 4, or pin 2 next to the screen's VCC), black on any GND (e.g. pin 14). A 5 V fan runs full speed all the time; that is fine.

### 3.4 Speaker 🔧
- Simplest: a powered speaker into the 3.5 mm jack.
- Handheld: 3.5 mm jack → PAM8403 input (L + GND), PAM8403 power from 5 V/GND, speaker on its output.
  Share GND with the Pi; keep amp wires away from the camera ribbon (noise).
- Test: `speaker-test -c1 -t sine -f 440 -l1` then let the guide play a narration.

### 3.5 Buttons 🔧
Each button between a GPIO and GND (internal pull-up, no resistor needed). Free pins, not used by the screen:

| Button | GPIO | Pi pin | GND pin |
|---|---|---|---|
| REPLAY (current exhibit from the start) | 5 | 29 | 30 |
| PAUSE (hold / continue, even with the marker in view) | 6 | 31 | 34 |
| VOL − (10 % steps) | 13 | 33 | 39 |
| VOL + | 26 | 37 | 39 |

Code: `renderer/buttons.py` (from Tran Gia Huy's WP3 work; reads `/dev/gpiomem`, 30 ms debounce), used by the
guide. Test the wiring alone: `scripts/display_stop.sh; python3 renderer/buttons.py` (prints each press).
Other pins: `BUTTONS="REPLAY=5,PAUSE=6,VOL_DOWN=13,VOL_UP=26"`. Tested without buttons by pulling the pins low in
software (`pinctrl set 26 ip pd`, then `ip pu`): the volume changed and showed on screen.

### 3.6 Battery 🔧 (design, not built)
```
 4× 18650 as 2S2P (2 in parallel, twice in series) → 7.4 V nominal, 8.4 V full
   → 2S BMS (protection + balancing, ≥ 5 A) → fuse 5 A → switch
   → buck converter 5.1 V / 5 A output → Pi 5 V (pin 2 + GND pin 6, or a USB-C pigtail)
 Charging: a 2S charger (8.4 V) on the BMS charge pads — never charge 18650 cells without the BMS.
```
Before connecting the Pi: set the buck to **5.1–5.2 V** with a multimeter, under some load.
With 4× 2500 mAh cells: ~37 Wh → about 4–5 h of AR use. **Still needed from you:** the cells' mAh and the BMS model.

---

## Part 4 — Pi setup

On our Pi everything here is ✅ done. Follow it only for a new SD card / new Pi (ⓘ).

1. ⓘ Flash **Raspberry Pi OS Lite 64-bit** with Raspberry Pi Imager: user `pi`, SSH on, your Wi-Fi. (Never needed on our Pi — do not reflash it.)
2. ⓘ Copy the project folder to `/home/pi/ar-museum-guide` (e.g. `scp -r ar-museum-guide pi@<ip>:`).
3. ⓘ `bash scripts/00_check_env.sh` — read-only check (camera, OpenCV, GPU, audio).
4. ⓘ `bash scripts/01_install.sh` — installs OpenCV, NumPy, Picamera2, PyAV, spidev, ffmpeg, alsa-utils (asks for sudo).
5. ⓘ SPI on: `dtparam=spi=on` in `/boot/firmware/config.txt` (the install script tells you), then `sudo reboot`.
6. ⓘ `sudo bash scripts/set_performance.sh` — CPU at full clock (screen speed).
7. ⓘ `sudo bash scripts/set_static_ip.sh` — fixed IPs; asks for the Wi-Fi password. Edit the SSID/IPs at the top for another network.
8. ⓘ Boot start: `crontab -e`, add
   `@reboot sleep 5 && /home/pi/ar-museum-guide/scripts/display_start.sh >/dev/null 2>&1`

**How you know it worked:** after a reboot the screen shows the camera picture with the status bar within ~20 s.

### Getting in (our Pi)
- Wi-Fi: `ssh pi@192.168.1.253` (home network) · cable: `ssh pi@192.168.1.252`.
- On a laptop hotspot the Pi gets another subnet; give the laptop's hotspot adapter a second address `192.168.1.50/24` to reach it. The Pi has no internet that way (no `apt`).
- `sudo` asks for the Pi password: type it yourself.

### Restore point
`~/restore-points/latest/` holds a full copy of the project, crontab and boot config (latest: 2026-12-22).
`bash ~/restore-points/latest/restore.sh` puts it back.

---

## Part 5 — Camera calibration ✅ (only redo if the camera, lens or focus changes)

What you need: the printed 5×7 marker sheet (30 mm squares, A4) taped flat.

1. `scripts/display_stop.sh`
2. `python3 calib/capture_calib.py` — move the sheet slowly (near, far, corners, tilted). It saves 25 sharp, different views
   by itself and flashes green on each (4 min max).
3. `python3 calib/calibrate.py` → writes `calib/camera.yaml`.
4. Good result: RMS **under 1 px** (ours: 0.85 px, fx 686.9).
5. `setsid nohup scripts/display_start.sh >/dev/null 2>&1 &` to bring the guide back.

---

## Part 6 — Content: exhibits, models, narration

### 6.1 What an exhibit is
```
content/exhibit_15_napoleon/
  manifest.json   marker_id, title, info, model, up, size_mm, mount, colour, spin_dps, narration, cues, source
  model.obj       the 3D model
  narration.m4a   the narration (AAC)
```
Fields explained at the top of `renderer/content.py`. Key ones:
- `marker_id` 0–249 (DICT_6X6_250), unique.
- `size_mm` — how big the model looks (largest side). Our models use 60–90 mm on 50 mm markers.
- `mount` — `table` (marker flat, model stands on it: **the demo setup**), `wall`, or `auto`.
- `up` — which axis is "up" in the model file: `y`, `z`, `-y`, `-z` (use `-y`/`-z` if it appears upside down).
- `cues` — captions: `[{"t": 0.0, "text": "…"}, {"t": 4.2, "text": "…"}]`.

### 6.2 Add or edit an exhibit with the web tool (no code)
1. On the Pi: `python3 authoring/server.py --token SECRET`
2. On a laptop/phone on the same network: `http://192.168.1.253:8000/?token=SECRET`
3. New exhibit → folder name, marker ID, title, info, size, mount.
4. Upload the model (OBJ). Check the preview; change "Up" if it lies down or stands on its head.
5. Upload the narration (any audio format; converted to AAC mono 48 kHz).
6. Captions: play the audio, add a row at each sentence, double-click a time to jump there.
7. Save. The running guide reloads it in about 5 seconds (the picture stands still meanwhile). Download the marker PNG from the tool and print it at 50 mm (or rerun `python authoring/make_marker_sheet.py`, which puts every exhibit on one A4 page).
8. Stop the tool (Ctrl+C) when done — it is not needed for the demo.

### 6.3 Make a model from a museum scan (PC)
1. Download a free scan (STL/OBJ/PLY/GLB). Use only ones marked CC0 / no copyright restrictions; note the source in `docs/CREDITS.md`.
2. `pip install trimesh fast_simplification numpy networkx scipy`
3. `python authoring/import_scan.py scan.stl model.obj --faces 6000`
4. Upload `model.obj` in the web tool (6.2).

### 6.4 Record real narration 🔧
- Quiet room, phone voice recorder, 20–40 s per exhibit, 15–20 cm from the mouth.
- Script: 3–4 sentences (what it is, who made it and when, one interesting fact). The current placeholder texts are in each
  `manifest.json` under `narration_script` — a good starting point.
- Upload in the web tool and re-time the captions.

### 6.5 Check all exhibits without the camera
`python3 renderer/content_preview.py` → `tests/content_preview.jpg`.

---

## Part 7 — Daily use (on the Pi, in `~/ar-museum-guide`)

| What | Command |
|---|---|
| The guide starts by itself at boot | — |
| Stop it (before any other camera or screen program) | `scripts/display_stop.sh` |
| Start it again | `setsid nohup scripts/display_start.sh >/dev/null 2>&1 &` |
| Plain camera only (no AR) | `scripts/display_stop.sh; APP=viewport setsid nohup scripts/display_start.sh >/dev/null 2>&1 &` |
| Louder / quieter | slider **Handheld volume** on the authoring tool's web page, or `nano settings.conf` → `VOLUME_PERCENT = 60` (0-100); heard ~2 s later, stays after a reboot |
| Models turn slowly (all exhibits) | `nano settings.conf` → `SPIN_DPS = 20` (degrees per second, 0 = still); works ~1 s after saving |
| Device held upside down | `nano settings.conf` → `SCREEN_ROTATE = 180` and `CAM_ROTATE = 270`, then stop and start the guide |
| 60 fps instead of 30 (more heat/CPU) | `scripts/display_stop.sh; AR_FPS=60 setsid nohup scripts/display_start.sh >/dev/null 2>&1 &` |
| Camera picture darker / brighter (camera only, not the screen) | `scripts/display_stop.sh; AR_BRIGHTNESS=-0.2 setsid nohup scripts/display_start.sh >/dev/null 2>&1 &` (default −0.1; 0 = camera's normal; positive = brighter) |
| Live log (fps, CPU, temp, narration events) | `tail -f logs/display.log` |
| Save the current screen as a picture | `touch /tmp/ar_snap` → `tests/ar_tft_req.jpg` |
| Health | `vcgencmd measure_temp; vcgencmd get_throttled` (`0x0` = good) |
| Shut down safely | `sudo shutdown now` (wait for the green LED to stop before pulling power) |
| Syntax check of all code | `python3 -m py_compile $(find . -name "*.py" -not -path "./content/*")` |

**The status bar** (top of the screen): fps · temperature · CPU % · GPU % · clock; a warning appears on under-voltage
or throttling. **The caption bar** (bottom): exhibit name, state icon (`...` getting ready, `>` playing, `||` paused, `ok` finished), progress, caption text.

### Testing without printing (PC)
Point the Pi camera at the laptop screen:
`python tests/show_markers.py --ids 13,15,18 --seconds 60` (several side by side), or a schedule
`python tests/show_markers.py "--schedule=13:8,-:3,13:5,15:8"` ("-" = blank screen).

---

## Part 8 — Demo day checklist

**The day before**
- [ ] Print `docs/markers_A4.pdf` at **100 % / actual size**; check the 50 mm ruler and one square with a real ruler. Matte paper (no glossy reflections).
- [ ] Cut the markers out with a white border of at least 5 mm around each (the white border is part of the marker).
- [ ] Decide 3–4 exhibits to show (suggestion: 15 Napoleon, 17 Aphrodite, 18 Cosmic Buddha, 10 Vase).
- [ ] Charge / check the power: proper 5.1 V 3 A supply or the battery.
- [ ] Speaker connected and loud enough at arm's length.
- [ ] Run it 10 min at home: `vcgencmd get_throttled` should stay `0x0`.

**At the table**
1. Lay the markers **flat on the table**, 15–20 cm apart, good even light (no strong lamp reflecting on them).
2. Power on. Wait ~20 s for the camera picture.
3. Hold the device 20–50 cm above the marker, looking down at about 30–60°.
4. The model appears on the marker; keep looking ~0.5 s → narration starts.
5. Show: pause (look away), resume (look back), switching to another exhibit, replay after the end.
6. Point at the status bar to show fps and temperature (30 fps, ~45 °C).

**What to say about design choices (co-design points)**
- own GPU renderer (OpenGL ES through ctypes) and own SPI screen driver (50–83 MHz) in a separate process;
- newest-frame pipeline across 4 threads/processes, so delay never builds up; 130 ms marker → pose;
- audio as the master clock: captions follow what you hear;
- 30 fps cap chosen from measurements (CPU 40 % and ~44 °C vs. 70 % and ~48 °C at 60);
- buttons instead of touch because the screen module has no touch controller.

---

## Part 9 — When something goes wrong

| Problem | Cause | Fix |
|---|---|---|
| Screen stays white after boot | guide not started / crashed | `ssh` in, `tail -30 logs/display.log`; it restarts itself every 2 s |
| Screen noisy (speckles, coloured snow, stripes) | wire contact / speed at the edge of what the module takes | push all 9 screen wires in firmly, keep them short; keep the clock in the middle of the working range (62.5 MHz, the AR default) |
| Screen white but the log shows 30 fps | SPI clock outside the module's working range (ours: 55.6–83.4 MHz; **50 MHz and slower = white**) | `scripts/display_stop.sh; TFT_SPI_HZ=62500000 setsid nohup scripts/display_start.sh >/dev/null 2>&1 &` |
| "camera busy" / "failed to acquire camera" | two programs want the camera | `scripts/display_stop.sh` first |
| No model on the marker | wrong ID, marker too small/far, glare, or no package for that ID | check the ID in `docs/CREDITS.md` / content; move closer (20–50 cm); tilt to avoid glare |
| Model jitters or flips | marker far away or seen almost edge-on | closer, less steep angle; or print the marker bigger (`markers/`, one image each). No setting is needed: the model grows with the marker |
| Model upside down / lying down | wrong `up` in the manifest | change `up` (`y`, `z`, `-y`, `-z`) in the web tool |
| No sound / too quiet | no speaker / volume / wrong device | log line `narration: output ...` (start volume = `VOLUME_PERCENT`, 30); raise it in `settings.conf` or on the web page; still too quiet at 100: start the guide with `AUDIO_HW_VOLUME=95` (jack level, default 85; careful with headphones); `AR_AUDIO=plughw:0` |
| Screen goes white while running | screen chip reset (power dip, RESET wire glitch, static) | recovers by itself within 1 s (setup re-sent every second); if it stays white: reseat the screen wires, check power |
| ⚠ under-voltage on the status bar | weak supply or cable | official 5.1 V 3 A supply, short thick cable, or the battery with buck at 5.1 V |
| Slow fps / hot | throttling | fan connected? `vcgencmd get_throttled`; keep 30 fps |
| Can't ssh | different network | try .253 (Wi-Fi), .252 (cable); on a hotspot add 192.168.1.50/24 to the laptop's hotspot adapter |
| New exhibit not showing | manifest error | the web tool shows the error; or `grep "content problem" logs/display.log` |
| Broke something | — | `bash ~/restore-points/latest/restore.sh` |

---

## Part 10 — What is still to do, in order 🔧

Details, effort and the 3-person split: `docs/REMAINING_WORK.md`.

1. **Speaker** (Part 3.4) and listen to all narrations. *Done when:* clear at arm's length.
2. **Real table test** with the printed sheet (Part 8). Write down: fps, distance range where it works, angle range,
   time until sound starts, in normal room light. *Done when:* a small table of numbers + 2–3 photos.
3. **Buttons** (Part 3.5): the code is done; solder/wire the 4 buttons. *Done when:* all four work during the AR
   view. Still an idea: long-press = safe shutdown (needs a sudoers line for `shutdown`).
4. **Real narration** for 3+ exhibits (Part 6.4).
5. **Battery** (Part 3.6) — needs your cell mAh + BMS model first. *Done when:* 30 min of AR with `get_throttled` = `0x0`.
6. **Case** — fits Pi + screen + camera + fan + speaker + battery + buttons, with air holes for the fan.
7. **Final documents (Step 7):** UML is done (`docs/uml/`); still to do: 1-page user guide
   (Parts 1, 7, 8 of this file are most of it), test report (numbers from step 2 + `REPORT_PERIOD_3.md` §6),
   demo video 1–2 min.

---

## Part 11 — Which document is for what

| File | For |
|---|---|
| `README.md` | first look: what it is, folder map, quick commands |
| `docs/GUIDE.md` | this walk-through |
| `demo/` | demo + audit pack: talk script, how it works, code tour, evidence, Q&A, diagrams |
| `docs/CODEBASE.md` | how the code is organised, dependencies, setup, code quality |
| `docs/REMAINING_WORK.md` | open work with priorities, effort, team split |
| `docs/COVERAGE.md` | what the brief and rubric ask vs. what exists |
| `docs/REPORT_PERIOD_2.md`, `docs/REPORT_PERIOD_3.md` | progress reports with measurements (give these to whoever writes the report) |
| `docs/PROJECT_REPORT_SOURCE.md` | long source text for the final report |
| `docs/CHECKPOINT_*.md`, `docs/LOG.md` | step-by-step record and dates |
| `docs/CREDITS.md` | sources and licences of the museum models |
| `docs/SCREEN_WIRING.md` | screen pins |
| `docs/markers_A4.pdf` | printable 50 mm markers for the demo |
