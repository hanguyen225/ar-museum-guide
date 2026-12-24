#!/usr/bin/env python3
# ====================================================================================================
# FILE: systemc-model/run_experiments.py  -  runs all experiments with the simulation and writes the results
#
# 1. calibrate():  some numbers cannot be measured directly. They are changed until the simulation fits to a few
#                  measurements from the real Pi.
# 2. checks():     then the simulation is compared with OTHER measurements. Only this shows if it is any good.
# 3. whatifs():    what would happen with other designs?
# 4. report():     writes results/RESULTS.md
# ====================================================================================================
"""Calibrate the SystemC model, check it against the Pi measurements, then run the what-ifs.

  python run_experiments.py [path/to/model.exe]      # -> results/results.json + results/RESULTS.md  (about 1 minute)

Rule: a measurement is used EITHER to fit a parameter OR to check the model, never both.
Fitted:
  chunk_overhead_us  from the SPI frame time at 62.5 MHz
  gil, cam_ms        from the screen and tracker rates at the 60 fps cap with 0 markers
  view/render/show/track  so that the modelled 30 fps case shows the measured stage times
  cam_delay_ms       from the median latency at the 30 fps cap
Everything in CHECKS was measured on the Pi and is NOT used for fitting.
"""
# json: reads and writes JSON text (the manifest.json files)
import json
# os: files, folders, paths and environment variables
import os
# subprocess: starts other programs (aplay, ffmpeg, ...) and reads what they print
import subprocess
# sys: things about the running Python itself (program arguments, import path, exit)
import sys
# Runs several simulations at the same time
from concurrent.futures import ThreadPoolExecutor

# Folder of this file
HERE = os.path.dirname(os.path.abspath(__file__))
# The simulation program
EXE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "build", "model.exe")
# As many simulations at the same time as there are cores, minus one
POOL = ThreadPoolExecutor(max(1, (os.cpu_count() or 2) - 1))

# Measured on the Pi (docs/REPORT_PERIOD_3.md section 6, docs/CHECKPOINT_3B_SCREEN.md, logs/display.log)
# Measured on the real Pi: working time of the four steps in milliseconds
MEASURED = dict(view_ms=8.5, render_ms=5.4, show_ms=1.6, track_ms=16.5)
# Speed of the screen connection during those measurements
SPI_FAST = 83.3333                      # the AR view ran the screen at this clock when 6.1 / 6.2 were measured


# ----------------------------------------------------------------------------------------------------
# FUNCTION run(...): one simulation, returns its results as a table name -> value
# ----------------------------------------------------------------------------------------------------
def run(**kw):
    # Start model.exe with "name=value" and read what it prints
    out = subprocess.run([EXE] + [f"{k}={v}" for k, v in kw.items()], capture_output=True, text=True, check=True,
                         # (without the copyright text of SystemC)
                         env=dict(os.environ, SC_COPYRIGHT_MESSAGE="DISABLE")).stdout
    # Every line "name value" becomes an entry
    return {k: float(v) for k, v in (ln.split() for ln in out.splitlines() if len(ln.split()) == 2)}


# ----------------------------------------------------------------------------------------------------
# FUNCTION many(cases): several simulations at the same time
# ----------------------------------------------------------------------------------------------------
def many(cases):
    """Run a list of parameter dicts in parallel, results in the same order."""
    # Run all, keep the order
    return list(POOL.map(lambda c: run(**c), cases))


# ----------------------------------------------------------------------------------------------------
# FUNCTION avg(base, key, seeds): average of one result over three different random start values
# ----------------------------------------------------------------------------------------------------
def avg(base, key, seeds=(1, 2, 3)):
    # Three simulations
    r = many([dict(base, seed=s) for s in seeds])
    # Average
    return sum(x[key] for x in r) / len(r)


# ----------------------------------------------------------------------------------------------------
# FUNCTION calibrate(): finds the numbers that cannot be measured directly
# ----------------------------------------------------------------------------------------------------
def calibrate():
    # Result table
    cal = {}
    # 1) SPI: 38 writes of 4096 bytes; measured 20.55 ms per frame at 62.5 MHz (20.5 / 20.6 in two notes)
    # Extra time per piece: measured time - pure sending time, divided by 38 pieces, in microseconds
    cal["chunk_overhead_us"] = round((20.55 - 153600 * 8 / 62.5e3) / 38 * 1000, 2)

    # 2) stage times without contention, for a given GIL share and camera-thread work
    # ------------------------------------------------------------------------------------------------
    # INNER FUNCTION fit_stages(gil, cam): adjusts the four working times
    # ------------------------------------------------------------------------------------------------
    def fit_stages(gil, cam):
        # Start with the measured values
        w = {k: MEASURED[k] for k in ("view_ms", "render_ms", "show_ms", "track_ms")}
        # Four times:
        for _ in range(4):
            # simulate
            r = run(sim_s=10, cam_fps=30, spi_mhz=SPI_FAST, gil=gil, cam_ms=cam, **{**cal, **w})
            # correct every value by "measured / simulated"
            w = {k: w[k] * MEASURED[k] / r[k] for k in w}
        # Return them
        return w

    # ------------------------------------------------------------------------------------------------
    # INNER FUNCTION at60(gc): result at 60 pictures per second for one pair (gil, cam_ms)
    # ------------------------------------------------------------------------------------------------
    def at60(gc):
        # Working times for this pair
        w = fit_stages(*gc)
        # Simulate
        r = run(sim_s=30, cam_fps=60, spi_mhz=SPI_FAST, gil=gc[0], cam_ms=gc[1], **{**cal, **w})
        # Pictures per second, tracker rate, working times
        return r["screen_fps"], r["tracker_hz"], w

    # ------------------------------------------------------------------------------------------------
    # INNER FUNCTION error(r): how far is this from the measurement (48.8 and 53.8)?
    # ------------------------------------------------------------------------------------------------
    def error(r):
        # Sum of the squared differences
        return ((r[0] - 48.8) / 48.8) ** 2 + ((r[1] - 53.8) / 53.8) ** 2

    # Pairs to try: gil from 0.1 to 0.9, cam_ms from 0 to 10
    grid = [(g / 100, c) for g in range(10, 91, 10) for c in (0, 2, 4, 6, 8, 10)]
    # Simulate all of them
    res = list(POOL.map(at60, grid))
    # The best one
    best = min(range(len(grid)), key=lambda k: error(res[k]))
    # Its values
    g0, c0 = grid[best]                                                 # then a finer grid around the best point
    # More pairs close to it
    grid2 = [(g0 + dg / 100, c0 + dc) for dg in (-6, -3, 0, 3, 6) for dc in (-1.5, -1, -0.5, 0, 0.5, 1, 1.5) if c0 + dc >= 0]
    # Simulate them
    res2 = list(POOL.map(at60, grid2))
    # The best one
    k = min(range(len(grid2)), key=lambda k: error(res2[k]))
    # Remember its values
    cal["gil"], cal["cam_ms"] = round(grid2[k][0], 2), round(grid2[k][1], 2)
    # and the working times
    cal.update({n: round(v, 3) for n, v in res2[k][2].items()})
    # How well did it fit?
    fit = dict(screen_fps=round(res2[k][0], 1), tracker_hz=round(res2[k][1], 1))

    # 3) camera delay: latency grows 1:1 with it
    # Camera delay: first guess 60 ms
    d = 60.0
    # Three times:
    for _ in range(3):
        # simulate the reaction time
        m = avg(dict(cal, sim_s=120, cam_fps=30, spi_mhz=SPI_FAST, cam_delay_ms=d), "to_pose_ms_median")
        # correct the delay by the difference to the measured 130 ms
        d += 130 - m
    # Remember it
    cal["cam_delay_ms"] = round(d, 1)
    # Return everything
    return cal, fit


# ----------------------------------------------------------------------------------------------------
# FUNCTION checks(cal): compares the simulation with measurements that were not used above
# ----------------------------------------------------------------------------------------------------
def checks(cal):
    """(what, measured on the Pi, model, unit) -- none of these were used for fitting."""
    # Fitted values, 60 seconds
    base = dict(cal, sim_s=60)
    # 30 pictures per second with 0, 1 and 3 markers
    v = [dict(base, cam_fps=30, markers=n, spi_mhz=SPI_FAST) for n in (0, 1, 3)]
    # 60 pictures per second with 1 and 3 markers
    f = [dict(base, cam_fps=60, markers=n, spi_mhz=SPI_FAST) for n in (1, 3)]
    # Two speeds of the screen connection
    spi = [dict(base, sim_s=5, spi_mhz=x) for x in (SPI_FAST, 125)]
    # Simulate all
    a0, a1, a3, b1, b3, s83, s125 = many(v + f + spi)
    # Reaction time at 60 pictures per second
    lat60 = avg(dict(cal, sim_s=120, cam_fps=60, spi_mhz=SPI_FAST), "to_pose_ms_median")
    # Reaction time at 30 pictures per second
    lat = many([dict(cal, sim_s=120, cam_fps=30, spi_mhz=SPI_FAST, seed=s) for s in (1, 2, 3)])
    # The way the guide runs now
    now = run(**dict(base, cam_fps=30, spi_mhz=62.5))
    # The list: what, measured, simulated, unit
    return [
        # time for one picture
        ("SPI time per frame, 83.3 MHz", 15.7, s83["spi_ms"], "ms"),
        ("SPI time per frame, 125 MHz", 10.8, s125["spi_ms"], "ms"),
        # pictures per second on the screen
        ("Screen rate, 30 fps cap, 0 markers", 30.0, a0["screen_fps"], "fps"),
        ("Screen rate, 30 fps cap, 1 marker", 30.0, a1["screen_fps"], "fps"),
        ("Screen rate, 30 fps cap, 3 markers", 30.0, a3["screen_fps"], "fps"),
        ("Screen rate, 30 fps cap, 62.5 MHz screen", 30.0, now["screen_fps"], "fps"),
        ("Screen rate, 60 fps cap, 1 marker", 39.7, b1["screen_fps"], "fps"),
        ("Screen rate, 60 fps cap, 3 markers", 33.4, b3["screen_fps"], "fps"),
        # tracker rate
        ("Tracker rate, 30 fps cap, 1 marker", 29.7, a1["tracker_hz"], "Hz"),
        ("Tracker rate, 60 fps cap, 1 marker", 53.3, b1["tracker_hz"], "Hz"),
        ("Tracker rate, 60 fps cap, 3 markers", 50.9, b3["tracker_hz"], "Hz"),
        # reaction time from marker to position
        ("Latency marker -> pose, 30 fps cap, shortest", 103, min(x["to_pose_ms_min"] for x in lat), "ms"),
        ("Latency marker -> pose, 30 fps cap, longest", 150, max(x["to_pose_ms_max"] for x in lat), "ms"),
        ("Latency marker -> pose, 60 fps cap, median", 112, lat60, "ms"),
    ]


# ----------------------------------------------------------------------------------------------------
# FUNCTION whatifs(cal): what would happen if ...?
# ----------------------------------------------------------------------------------------------------
def whatifs(cal):
    # Fitted values, 60 seconds
    b = dict(cal, sim_s=60)
    # Result table
    w = {}
    # Speeds of the screen connection
    clocks = [41.6667, 50, 55.5556, 62.5, 71.4286, 83.3333, 125]
    # ... it had another speed? One entry per speed and camera rate
    w["spi"] = [dict(mhz=c, cap=cap, fps=r["screen_fps"], spi_ms=r["spi_ms"])
                # (all combinations)
                for (c, cap), r in zip([(c, cap) for cap in (30, 60) for c in clocks],
                                       # (simulate them)
                                       many([dict(b, spi_mhz=c, cam_fps=cap) for cap in (30, 60) for c in clocks]))]
    # Results that are interesting for a design
    keys = ("screen_fps", "tracker_hz", "picture_age_ms", "pose_lag_frames", "to_screen_ms_median")
    # ... we had built it differently? First: as it is now
    cases = [("now: newest frame, 30 fps, 62.5 MHz", dict(cam_fps=30)),
             # a queue instead of the newest picture
             ("queue of 4 frames, 30 fps", dict(cam_fps=30, queue=4)),
             # busier: 60 pictures per second and a marker
             ("newest frame, 60 fps cap, 1 marker", dict(cam_fps=60, markers=1)),
             # the same with a queue
             ("queue of 4 frames, 60 fps cap, 1 marker", dict(cam_fps=60, markers=1, queue=4)),
             # wait for the marker position before drawing
             ("draw after this frame's pose is ready, 30 fps", dict(cam_fps=30, pose_wait=1)),
             # no separate screen process
             ("screen written by the main loop (no display process), 30 fps", dict(cam_fps=30, same_process=1)),
             # slower tracker
             ("tracker twice as slow, 30 fps", dict(cam_fps=30, track_ms=2 * cal["track_ms"]))]
    # Simulate them and keep the interesting results
    w["design"] = [dict(name=n, **{k: r[k] for k in keys})
                   for (n, _), r in zip(cases, many([dict(b, spi_mhz=62.5, **c) for n, c in cases]))]
    # Sizes of the pipe for the sound
    pages = (1, 2, 4, 8, 16)
    # ... the pipe was smaller?
    w["audio"] = [dict(pages=p, **r) for p, r in zip(pages, many([dict(mode="audio", pipe_pages=p) for p in pages]))]
    # Interruptions from 20 to 1000 ms
    stalls = list(range(20, 1001, 20))
    # Result list
    w["stall"] = []
    # For every size:
    for p in pages:
        # simulate all interruptions
        r = many([dict(mode="audio", pipe_pages=p, stall_ms=s) for s in stalls])
        # the longest one that you cannot hear
        w["stall"].append(dict(pages=p, survives_ms=max([s for s, x in zip(stalls, r) if x["underruns"] == 0] or [0])))
    # Return everything
    return w


# ----------------------------------------------------------------------------------------------------
# FUNCTION report(cal, fit, chk, w): writes all results as a text with tables
# ----------------------------------------------------------------------------------------------------
def report(cal, fit, chk, w):
    # Heading
    o = ["# Results of the SystemC model", "", "Written by `run_experiments.py`. Explanation: `../README.md`.", "",
         # Table 1: fitted values
         "## Fitted parameters", "", "| Parameter | Value |", "|---|---|"]
    # one row each
    o += [f"| `{k}` | {v} |" for k, v in cal.items()]
    # How well they fit
    o += ["", f"Best fit at the 60 fps cap with 0 markers: {fit['screen_fps']} fps on screen (measured 48.8) and "
          f"{fit['tracker_hz']} Hz tracking (measured 53.8).", "",
          # Table 2: comparison with other measurements
          "## Check against measurements that were not used for fitting", "",
          # its heading
          "| What | Measured on the Pi | Model | Difference |", "|---|---|---|---|"]
    # one row each, with the difference in percent
    o += [f"| {n} | {m:g} {u} | {x:.1f} {u} | {100 * (x - m) / m:+.0f} % |" for n, m, x, u in chk]
    # Table 3: speed of the screen connection
    o += ["", "## What if: screen clock", "", "| SPI clock | Time per frame | 30 fps cap | 60 fps cap |", "|---|---|---|---|"]
    # first half = 30 pictures per second, second half = 60
    half = len(w["spi"]) // 2
    # one row each
    o += [f"| {a['mhz']:.1f} MHz | {a['spi_ms']:.1f} ms | {a['fps']:.1f} fps | {c['fps']:.1f} fps |"
          for a, c in zip(w["spi"][:half], w["spi"][half:])]
    # Table 4: other designs
    o += ["", "## What if: design choices", "",
          # its heading
          "| Design | Screen | Tracker | Picture age on screen | 3D model behind the picture | Marker -> screen |",
          "|---|---|---|---|---|---|"]
    # one row each
    o += [f"| {d['name']} | {d['screen_fps']:.1f} fps | {d['tracker_hz']:.1f} Hz | {d['picture_age_ms']:.0f} ms |"
          f" {d['pose_lag_frames']:.1f} frames | {d['to_screen_ms_median']:.0f} ms |" for d in w["design"]]
    # Table 5: size of the pipe for the sound
    o += ["", "## Audio path: size of the pipe in front of aplay", "",
          # its heading
          "| Pipe | play() -> sound | Clock ahead of the sound | Sound after pause() | Longest stall without a gap |",
          "|---|---|---|---|---|"]
    # one row each
    o += [f"| {a['pages']} page{'s' if a['pages'] > 1 else ''} ({a['pages'] * 4} KB)"
          f"{' = Linux default, our code' if a['pages'] == 16 else ''} | {a['play_to_sound_ms']:.0f} ms |"
          f" {a['clock_ahead_ms']:.0f} ms | {a['pause_tail_ms']:.0f} ms | {s['survives_ms']} ms |"
          for a, s in zip(w["audio"], w["stall"])]
    # Everything as one text
    return "\n".join(o) + "\n"


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Folder for the results
    out = os.path.join(HERE, "results")
    # create it if necessary
    os.makedirs(out, exist_ok=True)
    # Step 1
    cal, fit = calibrate()
    # tell the user
    print("calibrated:", cal, flush=True)
    # Step 2
    chk = checks(cal)
    # Step 3
    w = whatifs(cal)
    # Save all numbers
    with open(os.path.join(out, "results.json"), "w", encoding="utf-8", newline="\n") as f:
        # as results.json
        json.dump(dict(calibration=cal, fit_60fps=fit, checks=chk, whatifs=w), f, indent=1)
    # Step 4
    txt = report(cal, fit, chk, w)
    # Save the text
    with open(os.path.join(out, "RESULTS.md"), "w", encoding="utf-8", newline="\n") as f:
        # as RESULTS.md
        f.write(txt)
    # and print it
    print(txt)


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
