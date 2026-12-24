# Evidence: every claim, how it was measured, where the proof is

Rule we followed: a number is only claimed if it was measured on the Pi; estimates are marked as such.

## 1. Performance (Checkpoint 6, `docs/REPORT_PERIOD_3.md` §6.1)
Markers shown on a PC monitor, 16 s per case, averages of the guide's once-per-second log, fan on, CPU at 1.8 GHz.

| Cap | Markers | Screen fps | Tracker | CPU | SoC temp |
|---|---|---|---|---|---|
| 30 fps | 0 | 30.0 | 29.4 Hz | 28 % | 42.9 °C |
| 30 fps | 1 | 30.0 | 29.7 Hz | 37 % | 43.5 °C |
| 30 fps | 3 | 30.0 | 29.8 Hz | 40 % | 43.8 °C |
| 60 fps | 0 | 48.8 | 53.8 Hz | 69 % | 47.1 °C |
| 60 fps | 1 | 39.7 | 53.3 Hz | 74 % | 48.2 °C |
| 60 fps | 3 | 33.4 | 50.9 Hz | 70 % | 48.0 °C |

- Per frame (main loop, from the log): view scaling + 2D ~8.6 ms, GPU render ~5.7 ms, hand-off to the screen ~1.8 ms;
  detection + pose 14–19 ms in the tracker thread.
- **Live proof:** `tail -f ~/ar-museum-guide/logs/display.log` on the Pi prints these every second.
- Photo: `images/live_museum_statues.jpg` (status bar: 30.0 fps, 45 °C, CPU 39–40 %, three statues tracked).

## 2. Latency (`tests/latency_test.py`, §6.2)
PC shows blank → marker and notes the time; the guide logs when it first has the pose; PC/Pi clocks synced over UDP
(best of 30 round trips, error ±2.6 ms). 9 trials.

| Cap | Median | Min | Max |
|---|---|---|---|
| 30 fps | **130 ms** | 103 | 150 |
| 60 fps | 112 ms | 100 | 124 |

Includes the monitor's own delay, exposure, ISP, detection, pose. Not included: render + SPI (~15 ms, measured
separately) → **~145 ms marker → on screen** (estimate from parts, not measured glass-to-glass).

## 3. Narration timing (Checkpoint 4, §4.5)
- Pose available → narration starts: **0.40–0.44 s** (0.4 s is the deliberate dwell). Log lines like
  `#10 PLAYING from 0.0 s (marker first seen 433 ms ago)`.
- Marker appearing → sound: **not measured**. Our SystemC model (`systemc-model/`) says **~1.3 s** = 0.13 s pose + 0.4 s dwell
  + ~0.77 s audio queue. Our earlier figure of 0.65 s was wrong: it left out the 64 KB Linux pipe in front of `aplay`. The
  same pipe makes captions run ~0.66 s early in the model. The queue itself **is** measured on the Pi (2026-12-24,
  `python3 tests/audio_lag_check.py`): 630 ms in the pipe + 90 ms in ALSA = **719 ms** (model: 760 ms; our code assumes 100 ms).
- Pause after 1 s lost, resume at the same position, replay after end: seen in the log
  (`#10 lost > 1 s -> paused at 7.8 s`, `back -> resumed at …`). Photos: `images/p3_caption.jpg`, `images/p3_paused.jpg`.
- Audio path checked at driver level: ALSA substream `RUNNING`, owned by `aplay`, mixer 96 %. **Not yet heard
  through a speaker.**

## 4. Tracking quality (Checkpoints 1–2)
| What | Result | Source |
|---|---|---|
| Dictionary | DICT_6X6_250 (identified from our prints) | `docs/CHECKPOINT_1.md` |
| Detection stability | 30 of 31 markers in 100 % of frames (1 partly hidden: 79 %) | `docs/CHECKPOINT_1.md`, `images/detection.jpg` |
| False positives | none with one fixed dictionary | `docs/CHECKPOINT_1.md` |
| Jitter (position std, still) | 2.37 mm raw → **1.18 mm** filtered | `docs/CHECKPOINT_2.md`, `images/pose_axes.jpg` |
| Calibration | 25 views, reprojection **0.85 px**, fx 686.9 px | `calib/camera.yaml`, `images/calibration_view.png` |

## 5. Screen
| What | Result | Source |
|---|---|---|
| SPI clock | AR view **62.5 MHz** (core 500 / 8), 30 fps steady; camera-only view 83.3 MHz (/6). Speed sweep on 2026-12-23: picture at 55.6–83.4 MHz, **white at 50 MHz and below**, noise seen at 83.4 MHz → middle of the window chosen. Why slow speeds fail is not confirmed (suspect: the data/command pin changing before the last bits are clocked out) | `scripts/display_start.sh`, `renderer/tft_spi.py:143` |
| Frame transfer | 150 KB → ~20 ms at 62.5 MHz, 15.7 ms at 83.3 MHz | same |
| Plain camera view | **60.1 fps** = camera rate, CPU 18 % | `docs/CHECKPOINT_3B_SCREEN.md` |
| SPI write in main process vs own process | 30–200 ms (GIL) vs ~2 ms hand-off | `tft_spi.py:416` docstring, `docs/CHECKPOINT_3B_SCREEN.md` |

## 6. Content and authoring
| What | Result | Source |
|---|---|---|
| Exhibits | 10 (3 generated, 7 museum scans) | `content/`, `images/preview_museum_statues.jpg` |
| Scan simplification | 100k–690k → ~6 000 triangles each | `authoring/import_scan.py`, `docs/CREDITS.md` |
| Load time, all 10 | 11.3 s → **1.7 s** after vectorising the OBJ reader; identical output (max diff 0.0) | `docs/REPORT_PERIOD_3.md` §7b |
| Authoring tool tests | upload, duplicate-ID rejected, preview, marker PNG, path traversal blocked, delete to trash, live reload | `docs/REPORT_PERIOD_3.md` §5, `images/p3_authoring_preview.jpg`, `images/p3_authored_exhibit.jpg` |
| Licences | Lincoln 3D Scans "without copyright restrictions"; Smithsonian CC0 only | `docs/CREDITS.md` |

## 7. Thermal and power
| What | Result | Source |
|---|---|---|
| Temperature with fan | ~43–48 °C under AR load (was ~60–64 °C before the fan) | `docs/CHECKPOINT_3B_SCREEN.md`, §6.1 |
| Under-voltage | flag seen with our USB-C supply (boot peaks); `0x0` in later runs | `vcgencmd get_throttled`, `docs/CHECKPOINT_0.md` |

## 8. What is NOT measured (say so if asked)
- Glass-to-glass latency (camera to TFT) and marker-to-sound with a microphone — estimated from parts only.
- Real room / real table with printed markers after the table-mount change — tests used the monitor.
- Battery runtime — no battery yet.
- Distance accuracy against a tape measure — not recorded.
