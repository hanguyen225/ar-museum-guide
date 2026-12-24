#!/usr/bin/env python3
# ====================================================================================================
# FILE: systemc-model/demo.py  -  shows the simulation in five steps, for a presentation
#
# It starts model.exe with different settings and prints small tables. Runs on a Windows PC, not on the Pi.
# ====================================================================================================
"""Live demonstration of the SystemC model, step by step (script for the presenter: ../demo/6_UML_SYSTEMC.md).

  python demo.py          # all steps, press Enter to go on
  python demo.py 3        # only step 3

Runs build/model.exe if you built it, else the ready-made bin/model.exe (Windows 10 or newer, nothing to install).
Same fitted parameters as results/RESULTS.md, so the numbers are the same as in the documents.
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
# The simulation program: your own version in build/, otherwise the finished one in bin/
EXE = next((p for p in (os.path.join(HERE, d, "model.exe") for d in ("build", "bin")) if os.path.isfile(p)), None)
# Open the saved results
with open(os.path.join(HERE, "results", "results.json"), encoding="utf-8") as f:
    # and take the fitted settings from it
    FIT = json.load(f)["calibration"]


# ----------------------------------------------------------------------------------------------------
# FUNCTION run(cases): runs several simulations, returns their results as tables name -> value
# ----------------------------------------------------------------------------------------------------
def run(cases):
    """Simulate a list of parameter sets at the same time -> list of {result name: value}."""
    # ------------------------------------------------------------------------------------------------
    # INNER FUNCTION one(c): one simulation
    # ------------------------------------------------------------------------------------------------
    def one(c):
        # Start model.exe with the settings as "name=value" and read what it prints
        out = subprocess.run([EXE] + [f"{k}={v}" for k, v in c.items()], capture_output=True, text=True, check=True,
                             # (without the copyright text of SystemC)
                             env=dict(os.environ, SC_COPYRIGHT_MESSAGE="DISABLE")).stdout
        # Every line "name value" becomes an entry
        return {k: float(v) for k, v in (ln.split() for ln in out.splitlines() if len(ln.split()) == 2)}
    # As many at the same time as the processor has cores
    with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
        # Run all, keep the order
        return list(pool.map(one, cases))


# ----------------------------------------------------------------------------------------------------
# FUNCTION video(...): settings for a simulation of the picture; the given ones replace the normal ones
# ----------------------------------------------------------------------------------------------------
def video(**kw):
    # Fitted values + normal case (60 s, 62.5 MHz, 30 fps) + changes
    return dict(FIT, sim_s=60, spi_mhz=62.5, cam_fps=30) | kw


# ----------------------------------------------------------------------------------------------------
# FUNCTION audio(pages): settings for a simulation of the sound; pages = size of the pipe
# ----------------------------------------------------------------------------------------------------
def audio(pages):
    # Return them
    return dict(mode="audio", pipe_pages=pages)


# ----------------------------------------------------------------------------------------------------
# FUNCTION table(head, rows): prints a table
# ----------------------------------------------------------------------------------------------------
def table(head, rows):
    # Width of every column = its longest text
    w = [max(len(str(r[i])) for r in [head] + rows) for i in range(len(head))]
    # Heading, line, rows:
    for r in [head, ["-" * n for n in w]] + rows:
        # first column left, the others right
        print("  " + "  ".join(str(c).ljust(w[0]) if i == 0 else str(c).rjust(w[i]) for i, c in enumerate(r)))


# ----------------------------------------------------------------------------------------------------
# STEP 1: compare the simulation with the measurements on the real Pi
# ----------------------------------------------------------------------------------------------------
def step1():
    """Does the model match the real device?"""
    # Three simulations of the reaction time with different random numbers
    lat = [video(sim_s=120, cam_fps=60, spi_mhz=83.3333, seed=s) for s in (1, 2, 3)]
    # Run everything
    spi, now, hard, snd, *l60 = run([video(sim_s=5, spi_mhz=83.3333), video(),
                                     # (last one: the sound)
                                     video(cam_fps=60, markers=1, spi_mhz=83.3333), audio(16)] + lat)
    # Print the table: name, measured, simulated
    table(["", "Pi (measured)", "Model"], [
        # sending one picture
        ["Send one picture to the screen, 83.3 MHz", "15.7 ms", f"{spi['spi_ms']:.1f} ms"],
        # pictures per second
        ["Screen rate, 30 fps cap (how we run it)", "30.0 fps", f"{now['screen_fps']:.1f} fps"],
        # reaction time (average of the three)
        ["Marker appears -> position known, 60 fps cap", "112 ms", f"{sum(x['to_pose_ms_median'] for x in l60) / 3:.0f} ms"],
        # waiting sound (+ 100 ms, because our program already subtracts those)
        ["Sound waiting in the queue", "719 ms", f"{snd['clock_ahead_ms'] + 100:.0f} ms"],
        # the weakest point of the simulation, shown honestly
        ["Screen rate, 60 fps cap, 1 marker (weak spot)", "39.7 fps", f"{hard['screen_fps']:.1f} fps"]])


# ----------------------------------------------------------------------------------------------------
# STEP 2: what if the main program sent the picture to the screen itself?
# ----------------------------------------------------------------------------------------------------
def step2():
    """Why does the screen have its own process?"""
    # Both cases
    a, b = run([video(), video(same_process=1)])
    # Print the pictures per second
    table(["", "Screen rate"], [["Own process on its own core (our design)", f"{a['screen_fps']:.1f} fps"],
                                ["Main program writes to the screen itself", f"{b['screen_fps']:.1f} fps"]])


# ----------------------------------------------------------------------------------------------------
# STEP 3: newest picture, or a queue?
# ----------------------------------------------------------------------------------------------------
def step3():
    """Why keep only the newest camera picture instead of a queue?"""
    # Four cases: with and without a queue, normal and busy
    c = [video(), video(queue=4), video(cam_fps=60, markers=1), video(cam_fps=60, markers=1, queue=4)]
    # How old is the picture you see?
    a, b, d, e = (f"{r['picture_age_ms']:.0f} ms" for r in run(c))
    # Print the table
    table(["Age of the picture you see", "30 fps", "60 fps, busy"], [["Newest picture only (our design)", a, d],
                                                                    ["Queue of 4 pictures", b, e]])


# ----------------------------------------------------------------------------------------------------
# STEP 4: different speeds of the screen connection
# ----------------------------------------------------------------------------------------------------
def step4():
    """Would a faster screen connection help?"""
    # The speeds in MHz
    clocks = [41.6667, 50, 62.5, 71.4286, 83.3333, 125]
    # Each with 30 and 60 pictures per second
    r = run([video(spi_mhz=c, cam_fps=f) for f in (30, 60) for c in clocks])
    # Print the table
    table(["Screen clock", "One picture", "30 fps cap", "60 fps cap"],
          # speed, time per picture, pictures per second at 30 ...
          [[f"{c:.1f} MHz" + (" (ours)" if c == 62.5 else ""), f"{x['spi_ms']:.1f} ms", f"{x['screen_fps']:.1f} fps",
            # ... and at 60
            f"{y['screen_fps']:.1f} fps"] for c, x, y in zip(clocks, r, r[len(clocks):])])


# ----------------------------------------------------------------------------------------------------
# STEP 5: the problem that the simulation found: too much sound is waiting
# ----------------------------------------------------------------------------------------------------
def step5():
    """What did the model find that we had missed?"""
    # Pipe with 64 KB and with 16 KB
    r = run([audio(16), audio(4)])
    # Print the table
    table(["Queue in front of the sound card", "Sound starts after", "Captions early by"],
          # time until the first sound, captions too early by ...
          [[n, f"{x['play_to_sound_ms']:.0f} ms", f"{x['clock_ahead_ms']:.0f} ms"]
           # (two rows)
           for n, x in zip(("64 KB (Linux default, what we have)", "16 KB (possible fix)"), r)])
    # This was then really measured on the Pi
    print("\n  Checked on the Pi (tests/audio_lag_check.py): 719 ms of sound waiting, our code assumed 100 ms.")


# List of all steps
STEPS = [step1, step2, step3, step4, step5]


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # No simulation program there?
    if EXE is None:
        # Stop with an explanation
        sys.exit("model.exe not found: use the project zip (systemc-model/bin/) or build it, see README.md")
    # Was a number typed?
    only = sys.argv[1] if len(sys.argv) > 1 else None
    # Is it a valid step?
    if only is not None and only not in [str(n) for n in range(1, len(STEPS) + 1)]:
        # otherwise stop
        sys.exit(f"which step? 1 to {len(STEPS)}, or nothing for all")
    # The steps to show
    todo = [(n, s) for n, s in enumerate(STEPS, 1) if only in (None, str(n))]
    # For each:
    for n, s in todo:
        # print its title (the text at the top of the function)
        print(f"\n=== Step {n}: {s.__doc__}\n", flush=True)
        # run it
        s()
        # Not the last one?
        if (n, s) != todo[-1]:
            # Try ...
            try:
                # ... to wait for Enter
                input("\n  [Enter] for the next step ")
            # no keyboard:
            except EOFError:
                # just continue
                print()
    # Empty line at the end
    print()


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
