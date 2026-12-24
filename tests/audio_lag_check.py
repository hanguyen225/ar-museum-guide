#!/usr/bin/env python3
# ====================================================================================================
# FILE: tests/audio_lag_check.py  -  measures how much sound is waiting between the guide and the audio jack
#
# Way of the sound:  guide -> pipe -> aplay -> buffer of the sound card -> jack
# Sound that waits in the pipe or in the buffer is heard later. This program only looks, it changes nothing.
# ====================================================================================================
"""How much sound is waiting between the guide and the jack? Read-only; run on the Pi while the guide runs.

The guide writes raw PCM (48 kHz, 16 bit mono = 96 bytes per ms) into a Linux pipe, aplay moves it to the ALSA buffer.
narration.py counts only the ALSA buffer (100 ms) as "not heard yet". This prints what is really queued:
  pipe  = bytes in the pipe now (FIONREAD) and its size (F_GETPIPE_SZ)
  alsa  = frames in the sound card's buffer (/proc/asound)

  python3 tests/audio_lag_check.py
"""
# array: small typed list of numbers, used here as a buffer for a system call
import array
# fcntl: low-level control of open files and devices (Linux only)
import fcntl
# glob: finds files by a pattern such as *.png
import glob
# os: files, folders, paths and environment variables
import os
# re: regular expressions, to search text by a pattern
import re
# termios: low-level terminal / pipe constants (Linux only)
import termios
# time: clocks and waiting
import time

# 48,000 samples per second x 2 bytes = 96 bytes per millisecond
BYTES_PER_MS = 96
# Number of the system command "how big is this pipe?"
F_GETPIPE_SZ = 1032


# ----------------------------------------------------------------------------------------------------
# FUNCTION aplay_pid(): finds the process number of the running program aplay
# ----------------------------------------------------------------------------------------------------
def aplay_pid():
    # Linux shows every process as a folder /proc/<number>
    for d in glob.glob("/proc/[0-9]*"):
        # Try ...
        try:
            # ... to read its name
            with open(d + "/comm") as f:
                # Is it aplay?
                if f.read().strip() == "aplay":
                    # Return its number
                    return int(d.rsplit("/", 1)[1])
        # The process ended in the meantime:
        except OSError:
            # never mind
            pass
    # Not found: stop with a message
    raise SystemExit("no aplay process: is the guide running?")


# ----------------------------------------------------------------------------------------------------
# FUNCTION alsa_ms(): milliseconds of sound in the buffer of the sound card
# ----------------------------------------------------------------------------------------------------
def alsa_ms():
    # Every sound output has a status file
    for p in glob.glob("/proc/asound/card*/pcm*p/sub*/status"):
        # Open it
        with open(p) as f:
            # Find the line "delay : <number>"
            m = re.search(r"^delay\s*:\s*(\d+)", f.read(), re.M)
        # Found:
        if m:
            # samples -> milliseconds (48 per millisecond)
            return int(m.group(1)) / 48.0
    # No sound output active: "not a number"
    return float("nan")


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Open the input of aplay, which is our pipe; NONBLOCK = do not wait
    fd = os.open(f"/proc/{aplay_pid()}/fd/0", os.O_RDONLY | os.O_NONBLOCK)
    # Ask for the size of the pipe
    size = fcntl.fcntl(fd, F_GETPIPE_SZ)
    # Lists of measured values
    pipe, alsa = [], []
    # Measure 50 times:
    for _ in range(50):
        # place for the answer
        n = array.array("i", [0])
        # ask how many bytes are waiting in the pipe
        fcntl.ioctl(fd, termios.FIONREAD, n)
        # bytes -> milliseconds
        pipe.append(n[0] / BYTES_PER_MS)
        # milliseconds in the sound card
        alsa.append(alsa_ms())
        # wait 0.05 seconds
        time.sleep(0.05)
    # Close the pipe
    os.close(fd)
    # Averages
    mp, ma = sum(pipe) / len(pipe), sum(alsa) / len(alsa)
    # Print the size of the pipe,
    print(f"pipe size {size} bytes")
    # the time in the pipe,
    print(f"waiting in the pipe : {mp:6.0f} ms (min {min(pipe):.0f}, max {max(pipe):.0f})")
    # the time in the sound card,
    print(f"waiting in ALSA     : {ma:6.0f} ms")
    # and the sum
    print(f"total               : {mp + ma:6.0f} ms   (narration.py assumes 100 ms)")


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
