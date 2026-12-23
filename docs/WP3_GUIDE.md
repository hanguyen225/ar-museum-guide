# WP3: narration, content packages, authoring tool, buttons (PLAN steps 4-5)

Status (2026-12-23): code written and the hardware-free parts tested on a PC
(`python -m unittest discover -s tests`, 14 tests: state machine, package format, OBJ loader,
sample content). **Not yet run on the Pi**: the numbers for Checkpoints 4 and 5 are still to be measured
(table at the end).

## What was added

| File | What it does |
|---|---|
| `authoring/package.py` | Exhibit package format `content/<id>/manifest.json`, checks it, loads all packages (one exhibit per marker) |
| `content/bronze_drum`, `ceramic_vase`, `stone_stele` | 3 sample exhibits on markers **2, 3, 4** of the printed sheet: OBJ model + AAC narration + 4 timed captions each |
| `narration/audio_out.py` | Finds the **3.5 mm headphone jack** (ALSA card `Headphones`), sets its hardware level |
| `narration/player.py` | AAC → PCM (ffmpeg) → `aplay`, in its own process; playback position = master clock |
| `narration/guide_state.py` | State machine IDLE → TRACKING → PLAYING → LOST → PAUSED, DONE, HELD (pure logic, unit-tested) |
| `renderer/objmodel.py` | OBJ loader + model matrix from the manifest |
| `renderer/ar_renderer.py` | Draws the exhibit's model on its marker (instead of the placeholder box + pin) |
| `renderer/guide_tft.py` | The full guide on the TFT: AR + models + narration + captions + buttons |
| `ui/buttons.py` | 4 GPIO push buttons through `/dev/gpiomem` |
| `authoring/server.py`, `authoring/static/index.html` | Web authoring tool on port 8090 |
| `authoring/tts_narration.py` | Narration from the caption texts by text-to-speech, cue times set exactly |
| `tests/test_wp3.py` | Unit tests that run without the Pi |

## Audio: wired headphones on the 3.5 mm jack
- The Pi 4 jack is the ALSA card **`Headphones`** (bcm2835, PWM analogue output). Needs `dtparam=audio=on`
  in `/boot/firmware/config.txt` (the Raspberry Pi OS default). Check with `aplay -l`.
- ALSA `default` is often HDMI, so `audio_out.py` picks the jack itself: `plughw:CARD=Headphones,DEV=0`.
  Override with env `AUDIO_DEVICE=...` (for example a USB sound card, `default`).
- Hardware level: the jack's `PCM` control is set once to **85 %** and unmuted (env `AUDIO_HW_VOLUME`).
  The VOL buttons change a software gain (0-100 %, steps of 10 %, start 80 %) on top of it.
  **Start with the headphones away from your ears.** The jack can be loud on sensitive in-ear headphones.
- If the device can't be opened (for example PipeWire holds it on a desktop image), the player falls back to
  ALSA `default`. With no output at all the guide keeps running without sound.
- The stream stays open and plays silence while paused or idle, so there's no click when narration starts or
  resumes, and resume is instant.
- The jack has no plug detection, so sound always goes there.
- The user running the guide must be in group `audio` (user `pi` is by default).

Test the jack:
```
python3 narration/audio_out.py                                   # device, level, 440/660 Hz tone
python3 narration/player.py content/bronze_drum/narration.aac    # one narration, prints the position
```

## Clock and synchronisation
- `aplay` reads raw PCM from a pipe shrunk to one page (4 KiB = 1024 frames = 21 ms, `F_SETPIPE_SZ`), so the
  player's blocking writes are paced by the sound card itself. Narration written but not heard yet =
  pipe + ALSA buffer (80 ms). The player keeps the narration index of its last 5 writes, and the oldest one
  is what is playing now.
- Every frame the guide reads `player.position()` and takes the caption (`cue_at`) and the 3D animation
  (`spin` / `pulse` / `lift`, timed from the cue start) from it. A pause or a slow frame can't make captions
  drift from the voice.

## Guide behaviour
- A marker with a package must be in view for **0.3 s** before narration starts, so glancing past it does
  nothing.
- Marker lost: narration keeps playing for **1 s** (LOST), then pauses (PAUSED). Marker back: it resumes
  where it stopped.
- Another exhibit in view for 0.3 s (and the current one not in view): switch to it.
- Narration ended (DONE): it doesn't restart while you keep looking. Walk away for 1 s and come back, or
  press REPLAY.
- PAUSE button: HELD, which stays paused even with the marker in view, until PAUSE again.

## Buttons (no touch on this screen)
Each button connects a GPIO pin to GND. Internal pull-ups, so no resistors are needed.

| Button | GPIO | Pi pin |
|---|---|---|
| REPLAY | 5 | 29 |
| PAUSE (play/pause) | 6 | 31 |
| VOL_DOWN | 13 | 33 |
| VOL_UP | 26 | 37 |
| GND | – | 30, 34 or 39 |

The pins don't overlap the TFT (SPI0 GPIO 7-11, DC 24, RESET 25). Test with `python3 ui/buttons.py`.

## Content package
```
content/bronze_drum/
  manifest.json   {id, marker_id, title, subtitle, model, model_transform{scale, offset, rotate_deg},
                   color, narration, cues[{t, text, action}]}
  model.obj       metres, marker frame: origin = marker centre, z = up out of the paper
  narration.aac
```
- Titles and captions are shown with the OpenCV font, which is ASCII only. Vietnamese accents are dropped
  (`ascii_text`), and the narration itself can still be Vietnamese (`--voice vi`).
- OBJ was chosen over glTF because it needs no extra library on the Pi and Blender exports it. The animation
  is done in the renderer from the cues. Limit: 20 000 triangles.

## Authoring tool
```
python3 authoring/server.py        # then open http://pi4.local:8090/ on a laptop/phone on the same network
```
- New exhibit: folder id + marker id. Using the same marker twice is refused.
- "Print this marker" gives a PNG of the marker (print it 30 mm wide).
- Upload an `.obj` model. Scale, offset and rotation have a live 3D preview on the marker, and the preview
  plays the same spin/pulse/lift animation as the guide while the narration plays.
- Upload a recording (any format, converted to AAC 64 kbit/s), or **Generate** the narration from the
  captions (espeak-ng, English or Vietnamese).
- Captions table: text, action, and time `t`. "now" sets `t` to the current narration time while listening.
- Save writes `manifest.json`, and the guide loads it at its next start. Delete moves the folder to
  `content/.trash/`.
- There's no login, so run it only on the museum's own network.

## Run the guide
```
scripts/display_stop.sh
python3 renderer/guide_tft.py                   # Ctrl+C to stop; prints state changes and start delays
APP=guide_tft setsid nohup scripts/display_start.sh >/dev/null 2>&1 &   # in the background, as at boot
```
Processes and cores: display process on core 3 (as in Checkpoint 3b), narration process on core 2, camera,
tracker and render threads on the rest.

## Still to measure on the Pi (Checkpoints 4 and 5)
| Measurement | How | Result |
|---|---|---|
| Marker → narration start delay | printed by `guide_tft.py` (`narration start delay`), plus 0.3 s dwell | _to do_ |
| Pause after loss | cover the marker, time until the sound stops (expected 1.0 s + ~0.1 s buffer) | _to do_ |
| Resume | uncover: sound continues from the same word | _to do_ |
| Caption vs voice | watch for 5 min: does each caption change at its sentence? | _to do_ |
| Screen fps with narration on | `guide_tft.py` OSD (was 38 fps without audio) | _to do_ |
| CPU / temperature | OSD | _to do_ |
| Curator test | someone else creates a new exhibit with the authoring tool only | _to do_ |
