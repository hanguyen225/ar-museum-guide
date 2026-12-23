"""WP3: narration player. AAC -> PCM (ffmpeg) -> ALSA (aplay), in its own process.

Why a process: Checkpoint 3b showed that one busy Python thread can stretch a 20 ms
SPI write to 213 ms (GIL). A sound gap is much more noticeable than a dropped frame,
so audio gets its own process (and its own CPU core if asked), like the TFT output.

Clock: the playback position is the master clock for captions and 3D cues.
aplay reads raw PCM from a pipe that is shrunk to one page (4 KiB, fcntl F_SETPIPE_SZ),
so our blocking writes are paced by the sound card itself, and what we have written
is ahead of what is heard by only  pipe (~21 ms) + ALSA buffer (BUFFER_US).
    position = narration index we wrote LAG chunks ago (a short history of writes)
Paused or idle, silence keeps flowing, so the device never under-runs and resume is instant.

    p = NarrationPlayer(); p.preload(path); p.play(path); p.position(); p.pause(); p.resume()

Output: the 3.5 mm headphone jack, found by audio_out.py (env AUDIO_DEVICE overrides).
"""
import fcntl
import multiprocessing as mp
import os
import subprocess
import time
from collections import deque

import numpy as np

from audio_out import output_device, set_hw_volume

RATE, CH = 48000, 2
BUFFER_US = 80_000                 # ALSA buffer: enough slack for a busy Pi, short enough for a quick start
CHUNK = 1024                       # frames per write = one 4 KiB pipe page (21.3 ms)
F_SETPIPE_SZ = getattr(fcntl, "F_SETPIPE_SZ", 1031)
ST_IDLE, ST_PLAYING, ST_PAUSED, ST_ENDED = 0, 1, 2, 3


def decode(path):
    """Any file ffmpeg reads -> int16 array (frames, 2) at 48 kHz. os.devnull -> empty (no narration)."""
    if path == os.devnull:
        return np.zeros((0, CH), np.int16)
    out = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", path, "-f", "s16le", "-ac", str(CH),
                          "-ar", str(RATE), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(out, np.int16).reshape(-1, CH)


def _aplay(dev):
    """aplay reading raw PCM from stdin, or None if the device cannot be opened."""
    ap = subprocess.Popen(["aplay", "-q", "-D", dev, "-t", "raw", "-f", "S16_LE", "-c", str(CH), "-r", str(RATE),
                           f"--buffer-time={BUFFER_US}"], stdin=subprocess.PIPE)
    try:
        ap.stdin.write(bytes(CHUNK * CH * 2))     # a little silence: makes aplay open the device now
        ap.stdin.flush()
        ap.wait(timeout=0.3)                      # still running after 0.3 s = device opened
    except subprocess.TimeoutExpired:
        return ap
    except BrokenPipeError:
        pass
    return None


def _proc(conn, pos, dur, state, vol, gen, core):
    if core is not None:
        try:
            os.sched_setaffinity(0, {core})
        except OSError:
            pass
    try:
        os.nice(-5)                        # only works with permission; harmless otherwise
    except OSError:
        pass
    dev, card = output_device()
    if card:
        print(f"narration: {set_hw_volume(card) or 'jack mixer not set'}", flush=True)
    ap = _aplay(dev)
    if ap is None and dev != "default":
        # e.g. the jack is held by PipeWire/PulseAudio on a desktop image: go through it
        print(f"narration: cannot open {dev}, trying ALSA default", flush=True)
        dev, ap = "default", _aplay("default")
    if ap is None:
        print("narration: no audio output, narration disabled", flush=True)
        return
    print(f"narration: output {dev}", flush=True)
    try:
        fcntl.fcntl(ap.stdin.fileno(), F_SETPIPE_SZ, CHUNK * CH * 2)
    except OSError:
        pass
    lag = 1 + -(-RATE * BUFFER_US // 1_000_000 // CHUNK)   # chunks written but not heard yet (pipe + ALSA)
    hist = deque([0], maxlen=lag + 1)                      # narration index after each write
    cache, pcm, i, playing = {}, None, 0, False
    silence = np.zeros((CHUNK, CH), np.int16).tobytes()

    def get(path):
        if path not in cache:
            try:
                cache[path] = decode(path)
            except (OSError, subprocess.CalledProcessError) as e:
                print(f"narration: cannot decode {path}: {e}", flush=True)
                cache[path] = np.zeros((0, CH), np.int16)     # plays as "ended at once"
        return cache[path]

    while True:
        while conn.poll():
            msg = conn.recv()
            cmd = msg[0]
            if cmd == "quit":
                ap.stdin.close()
                ap.wait(timeout=2)
                return
            if cmd == "preload":
                get(msg[1])
            elif cmd == "play":
                path, start, g = msg[1], msg[2], msg[3]
                pcm = get(path)
                i = min(len(pcm), int(start * RATE))
                hist = deque([i] * (lag + 1), maxlen=lag + 1)
                dur.value = len(pcm) / RATE
                playing = True
                gen.value = g
            elif cmd == "pause":
                playing = False
            elif cmd == "resume" and pcm is not None:
                playing = i < len(pcm)
            elif cmd == "stop":
                pcm, i, playing = None, 0, False
                dur.value = 0.0
        if playing and pcm is not None and i < len(pcm):
            block = pcm[i:i + CHUNK]
            g = vol.value
            data = block if g >= 0.999 else (block * g).astype(np.int16)
            data = data.tobytes()
            if len(block) < CHUNK:
                data += silence[len(data):]
            i += len(block)
        else:
            data = silence
            if playing and pcm is not None and i >= len(pcm):
                playing = False
        try:
            ap.stdin.write(data)                     # blocks at the sound card's pace
            ap.stdin.flush()
        except (BrokenPipeError, ValueError):
            print("narration: aplay stopped", flush=True)
            return
        hist.append(i)
        if pcm is None:
            state.value, pos.value = ST_IDLE, 0.0
        else:
            heard = hist[0]                          # what the speaker is playing now
            pos.value = heard / RATE
            if heard >= len(pcm):
                state.value = ST_ENDED
            else:
                state.value = ST_PLAYING if playing else ST_PAUSED


class NarrationPlayer:
    def __init__(self, core=2, volume=0.8):
        self.pos, self.dur = mp.Value("d", 0.0), mp.Value("d", 0.0)
        self.st, self.vol = mp.Value("i", ST_IDLE), mp.Value("d", volume)
        self.gen, self.gen_ack = 0, mp.Value("i", 0)   # play() count, so a stale "ended" is ignored
        self.conn, child = mp.Pipe()
        self.proc = mp.get_context("fork").Process(
            target=_proc, args=(child, self.pos, self.dur, self.st, self.vol, self.gen_ack, core), daemon=True)
        self.proc.start()
        child.close()
        self.t_play = None             # when play() was called, to measure the start delay

    def _send(self, *msg):
        try:
            self.conn.send(msg)
        except (BrokenPipeError, OSError):
            pass                       # audio process gone (no output device): the guide runs silent

    def preload(self, path):
        self._send("preload", path)

    def play(self, path, start=0.0):
        self.t_play = time.monotonic()
        self.gen += 1
        self.pos.value = start
        self._send("play", path, start, self.gen)

    def pause(self):
        self._send("pause")

    def resume(self):
        self._send("resume")

    def stop(self):
        self._send("stop")

    def set_volume(self, v):
        self.vol.value = min(1.0, max(0.0, v))

    @property
    def volume(self):
        return self.vol.value

    def position(self):
        return self.pos.value

    def duration(self):
        return self.dur.value

    def ended(self):
        if not self.proc.is_alive():
            return True                # no audio output: do not wait for a narration that never plays
        return self.gen_ack.value == self.gen and self.st.value == ST_ENDED

    def close(self):
        self._send("quit")
        self.proc.join(timeout=3)
        if self.proc.is_alive():
            self.proc.terminate()


if __name__ == "__main__":
    # test on the headphones:  python3 narration/player.py content/bronze_drum/narration.aac
    import sys
    p = NarrationPlayer(core=None)
    p.play(sys.argv[1])
    t0 = time.monotonic()
    try:
        while not p.ended() and time.monotonic() - t0 < 600:
            time.sleep(0.5)
            print(f"\r{p.position():6.2f} / {p.duration():6.2f} s", end="", flush=True)
    except KeyboardInterrupt:
        pass
    print()
    p.close()
