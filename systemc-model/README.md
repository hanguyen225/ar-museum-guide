# SystemC timing model of the AR museum guide

A small C++/SystemC program that simulates **when** things happen in the guide: camera, tracker, main loop, screen
link and audio path. It runs on the PC only; the Pi does not use it. It answers design questions without touching the
device, and shows whether we understand our own timing: a wrong idea gives a number that does not match the Pi.

It models time, not pictures: no image is processed and no sound is played.

## What is modelled

| SystemC module | Real part | How |
|---|---|---|
| `Camera` | camera thread (`viewport.LatestFrame`) | a frame every 1/30 s: exposure, delay, copy out |
| `LatestFrame` / `FrameFifo` (channels) | hand-off between threads | newest frame only (our design), or a queue (what-if) |
| `TrackerThread` | ArUco + solvePnP thread | measured 14-19 ms per frame |
| `MainLoop` | `ar_tft.main()` | view 8.5 ms, read poses, render 5.4 ms, hand-off 1.6 ms |
| `Cpu` | Python's global lock (GIL) | a shared mutex, handed over every 0.5 ms |
| `Display` -> `Panel` | display process -> SPI -> ILI9341 | TLM-2.0 transactions of 4096 bytes at the SPI clock |
| `AudioThread` -> `Pipe` -> `SoundCard` | `narration.py` -> Linux pipe -> `aplay` + ALSA | 20 ms blocks, 16-page pipe, 100 ms buffer |

## Does it match the real device?

A measurement was used either to fit a parameter or to check the model, never both. All numbers: [results/RESULTS.md](results/RESULTS.md).

| Checked against the Pi (not used for fitting) | Pi | Model |
|---|---|---|
| SPI time per frame at 83.3 / 125 MHz | 15.7 / 10.8 ms | 15.6 / 10.7 ms |
| Screen rate at the 30 fps cap, 0-3 markers | 30 fps | 30 fps |
| Marker -> pose, 60 fps cap, median | 112 ms | 114 ms |
| Marker -> pose, 30 fps cap, shortest to longest | 103-150 ms | 113-147 ms |
| Screen rate at the 60 fps cap, 1 / 3 markers | 39.7 / 33.4 fps | 46.8 / 37.4 fps |

**Good** for the SPI link, the 30 fps mode we use, and latency. **Rough** (3-18 % off) at the 60 fps cap, where the
Python threads compete for the CPU; use those numbers for direction only. The 30 fps rows are an easy test: any
design that keeps up shows 30.

A lesson from building it: the first version ignored the camera thread's own work and predicted 35-42 % too many
frames at 60 fps. Adding that work brought it to 12-18 %. The amount (7.5 ms per frame) is fitted, not measured.

## What it tells us

1. **The narration clock runs about 0.66 s ahead of the sound** (predicted here, then confirmed on the Pi). The Linux pipe
   between our program and `aplay` holds up to 64 KB, about 0.64 s of sound, and `narration.py` counts only the 100 ms
   ALSA buffer. So captions would change early, sound would start ~0.77 s after `play()`, and go on ~0.78 s after a pause.
   A 16 KB pipe plus the right offset in the clock would keep captions in step and still survive a 260 ms stall
   (the longest hold-up in our notes is 213 ms, from an early single-process version).
   Measured on the Pi on 2026-12-24 with `python3 tests/audio_lag_check.py`: 630 ms in the pipe + 90 ms in ALSA = **719 ms**
   queued, where `narration.py` assumes 100. The model says 760; it also counts up to two 20 ms blocks that the two
   programs hold in their hands, which the check cannot see. Not yet confirmed by ear or microphone.
2. **The 3D model is drawn one frame behind the picture.** The main loop reads the pose after 8.5 ms, the tracker needs
   about 16.5 ms. Waiting for this frame's pose would remove the lag and show a new marker ~27 ms sooner
   (129 instead of 156 ms), still at 30 fps; the picture itself would be ~8 ms older.
3. **Newest-frame hand-off was the right choice.** With a queue of 4 frames, the picture would be ~70 ms older as soon
   as the main loop cannot keep up (60 fps cap). At 30 fps there is no difference.
4. **The screen clock is not the limit at 30 fps.** 62.5 MHz needs 20.6 ms of the 33 ms available. A faster clock only
   helps at the 60 fps cap, and stops helping above ~71 MHz.
5. **The display process is needed.** Writing to the screen from the main loop would drop below 30 fps.

![Frame rate for each SPI clock](results/spi_clock.png)
![Audio pipe size](results/audio_pipe.png)

## Limits

- Stage times are averages with an 8 % spread; rare long hiccups are not modelled.
- `cam_delay_ms` also contains the delay of the PC monitor used in the latency test, so real marker-to-screen times
  should be a little shorter than the model's.
- The screen turning white at 50 MHz and below is **not** explained: the model has no electrical signals.

## Show it to somebody

`python demo.py` runs five short experiments step by step (Enter = next). It needs only Python and Windows 10 or newer:
`bin/model.exe` is a ready-made copy. What to say at each step: `../demo/6_UML_SYSTEMC.md`.

## Build and run (Windows; tools are on D:)

GCC 16.2 (WinLibs), CMake 4.5.2 and SystemC 3.0.3 (built with C++17) are in `D:\tools`. In PowerShell, from this folder:

```powershell
$env:PATH = "D:\tools\mingw64\bin;D:\tools\cmake-4.5.2-windows-x86_64\bin;$env:PATH"
cmake -S . -B build -G Ninja -DCMAKE_PREFIX_PATH=D:/tools/systemc
cmake --build build
python run_experiments.py     # about 30 s: fit, checks, what-ifs -> results/
python make_charts.py         # results/*.svg
```

One case by hand: `build\model.exe cam_fps=60 markers=3 spi_mhz=83.3` or `build\model.exe mode=audio pipe_pages=4`.
All parameters are in `src/common.h`. (`model.exe` alone uses the unfitted defaults; the fitted values are in
`results/results.json`.) On Linux, install SystemC and use the same CMake commands.
