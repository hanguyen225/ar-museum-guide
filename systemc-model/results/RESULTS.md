# Results of the SystemC model

Written by `run_experiments.py`. Explanation: `../README.md`.

## Fitted parameters

| Parameter | Value |
|---|---|
| `chunk_overhead_us` | 23.4 |
| `gil` | 0.47 |
| `cam_ms` | 7.5 |
| `view_ms` | 8.165 |
| `render_ms` | 5.202 |
| `show_ms` | 1.461 |
| `track_ms` | 16.469 |
| `cam_delay_ms` | 47.8 |

Best fit at the 60 fps cap with 0 markers: 53.5 fps on screen (measured 48.8) and 49.5 Hz tracking (measured 53.8).

## Check against measurements that were not used for fitting

| What | Measured on the Pi | Model | Difference |
|---|---|---|---|
| SPI time per frame, 83.3 MHz | 15.7 ms | 15.6 ms | -0 % |
| SPI time per frame, 125 MHz | 10.8 ms | 10.7 ms | -1 % |
| Screen rate, 30 fps cap, 0 markers | 30 fps | 30.0 fps | +0 % |
| Screen rate, 30 fps cap, 1 marker | 30 fps | 30.0 fps | +0 % |
| Screen rate, 30 fps cap, 3 markers | 30 fps | 30.0 fps | +0 % |
| Screen rate, 30 fps cap, 62.5 MHz screen | 30 fps | 30.0 fps | +0 % |
| Screen rate, 60 fps cap, 1 marker | 39.7 fps | 46.8 fps | +18 % |
| Screen rate, 60 fps cap, 3 markers | 33.4 fps | 37.4 fps | +12 % |
| Tracker rate, 30 fps cap, 1 marker | 29.7 Hz | 30.0 Hz | +1 % |
| Tracker rate, 60 fps cap, 1 marker | 53.3 Hz | 49.4 Hz | -7 % |
| Tracker rate, 60 fps cap, 3 markers | 50.9 Hz | 49.4 Hz | -3 % |
| Latency marker -> pose, 30 fps cap, shortest | 103 ms | 112.9 ms | +10 % |
| Latency marker -> pose, 30 fps cap, longest | 150 ms | 147.1 ms | -2 % |
| Latency marker -> pose, 60 fps cap, median | 112 ms | 114.0 ms | +2 % |

## What if: screen clock

| SPI clock | Time per frame | 30 fps cap | 60 fps cap |
|---|---|---|---|
| 41.7 MHz | 30.4 ms | 30.0 fps | 32.9 fps |
| 50.0 MHz | 25.5 ms | 30.0 fps | 39.3 fps |
| 55.6 MHz | 23.0 ms | 30.0 fps | 43.5 fps |
| 62.5 MHz | 20.6 ms | 30.0 fps | 48.6 fps |
| 71.4 MHz | 18.1 ms | 30.0 fps | 53.1 fps |
| 83.3 MHz | 15.6 ms | 30.0 fps | 53.6 fps |
| 125.0 MHz | 10.7 ms | 30.0 fps | 53.6 fps |

## What if: design choices

| Design | Screen | Tracker | Picture age on screen | 3D model behind the picture | Marker -> screen |
|---|---|---|---|---|---|
| now: newest frame, 30 fps, 62.5 MHz | 30.0 fps | 30.0 Hz | 108 ms | 1.0 frames | 156 ms |
| queue of 4 frames, 30 fps | 30.0 fps | 30.0 Hz | 108 ms | 1.0 frames | 156 ms |
| newest frame, 60 fps cap, 1 marker | 46.4 fps | 49.5 Hz | 116 ms | 1.2 frames | 149 ms |
| queue of 4 frames, 60 fps cap, 1 marker | 46.4 fps | 49.5 Hz | 186 ms | 0.9 frames | 210 ms |
| draw after this frame's pose is ready, 30 fps | 30.0 fps | 30.0 Hz | 116 ms | 0.0 frames | 129 ms |
| screen written by the main loop (no display process), 30 fps | 27.9 fps | 30.0 Hz | 124 ms | 0.3 frames | 151 ms |
| tracker twice as slow, 30 fps | 30.0 fps | 29.9 Hz | 108 ms | 1.5 frames | 179 ms |

## Audio path: size of the pipe in front of aplay

| Pipe | play() -> sound | Clock ahead of the sound | Sound after pause() | Longest stall without a gap |
|---|---|---|---|---|
| 1 page (4 KB) | 173 ms | 60 ms | 177 ms | 140 ms |
| 2 pages (8 KB) | 213 ms | 100 ms | 217 ms | 180 ms |
| 4 pages (16 KB) | 293 ms | 180 ms | 297 ms | 260 ms |
| 8 pages (32 KB) | 453 ms | 340 ms | 457 ms | 420 ms |
| 16 pages (64 KB) = Linux default, our code | 773 ms | 660 ms | 777 ms | 740 ms |
