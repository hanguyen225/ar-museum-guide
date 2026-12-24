# ====================================================================================================
# FILE: renderer/narration.py  -  THE SOUND: plays the narration and decides when to play it
#
# Two classes:
#   NarrationPlayer   the "tape player": play, pause, resume, stop, volume. It sends the sound to the sound card in
#                     small pieces of 20 ms and always knows which second is being heard ("the clock").
#   Guide             the "brain": looks at which markers are visible and tells the player what to do.
# Functions: decode = sound file -> numbers in memory, load_narrations = decode all exhibits at the start
#
# Way of the sound: narration.m4a -> decode() -> NarrationPlayer._run() -> pipe -> aplay -> ALSA -> headphone jack
# Used by: ar_tft.py.  Uses: audio_out.py (finds the headphone jack)
# ====================================================================================================

"""Step 4: synchronized narration (WP3).

NarrationPlayer  decodes each exhibit's AAC file once (PyAV / FFmpeg) into 48 kHz mono PCM and
                 streams it in 20 ms blocks to ALSA through `aplay`. It is the MASTER CLOCK:
                 position() = audio actually handed to the sound card minus what is still in the
                 ALSA buffer, so captions and animation follow what is being heard.
                 Paused = it keeps feeding silence (the device stays open, resume is instant).
Guide            the state machine from the Week 1 design:
                     IDLE -> TRACKING (marker seen, dwell 0.4 s) -> PLAYING
                     PLAYING -> LOST (marker gone > 1 s grace: pause) -> PLAYING (marker back: resume)
                     LOST > 20 s -> forget the position;  PLAYING -> DONE (end) -> IDLE when the marker
                     has been away > 3 s (looking again replays it)
                 Another exhibit in view while the current one is lost/done switches to it
                 (the old one keeps its position for later).
                 Buttons (ui/buttons.py): PAUSE -> HELD (stays paused even with the marker in view,
                 until PAUSE again), REPLAY -> current exhibit from 0 s, VOL -/+ -> software gain.

Output device (audio_out.py, from Tran Gia Huy's WP3 work): --audio-device / AR_AUDIO, else
AUDIO_DEVICE, else the 3.5 mm jack found in `aplay -l` (its hardware level is set once, env
AUDIO_HW_VOLUME, default 85 %), else ALSA default. If the device cannot be opened (busy, missing)
the player tries ALSA default, then falls back to the software clock.

If no sound card can be opened the player still runs on a software clock, so captions and the
state machine work without audio hardware.
"""
# os: files, folders, paths and environment variables
import os
# subprocess: starts other programs (aplay, ffmpeg, ...) and reads what they print
import subprocess
# threading: runs several jobs at the same time inside one program
import threading
# time: clocks and waiting
import time

# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np

# From audio_out.py: which sound output to use, and how to set its hardware level
from audio_out import output_device, set_hw_volume

# 48,000 sound values ("samples") per second
RATE = 48000
# One block = 960 samples = 20 milliseconds (960 / 48000)
BLOCK = 960                 # 20 ms
# aplay may hold 0.1 seconds of sound that is not heard yet; position() subtracts it
ALSA_BUFFER_S = 0.10        # aplay --buffer-time; the part of the written audio not heard yet


# ----------------------------------------------------------------------------------------------------
# FUNCTION decode(path): unpacks a sound file into plain numbers
# In:  path of an AAC, MP3, WAV ... file    Out: array of 16-bit numbers, one channel, 48,000 per second
# ----------------------------------------------------------------------------------------------------
def decode(path):
    """Any FFmpeg-readable audio file (AAC/M4A, MP3, WAV, ...) -> int16 mono 48 kHz numpy array."""
    # PyAV = the FFmpeg libraries for Python; loaded here so that the file can also be used without it
    import av
    # The pieces are collected in this list
    out = []
    # Open the file; "with" closes it again automatically
    with av.open(path) as f:
        # The resampler converts every piece to our format: 16 bit, one channel, 48 kHz
        res = av.AudioResampler(format="s16", layout="mono", rate=RATE)
        # Unpack the file piece by piece ("frame")
        for fr in f.decode(audio=0):
            # Convert the frame (the result can be several small pieces)
            for r in res.resample(fr):
                # Store the numbers as a flat list
                out.append(r.to_ndarray().reshape(-1))
        # At the end: ask the converter for the rest that it still holds
        for r in res.resample(None):
            # and store that too
            out.append(r.to_ndarray().reshape(-1))
    # Join all pieces to one long array (or an empty one if there was no sound)
    return np.concatenate(out).astype(np.int16) if out else np.zeros(0, np.int16)


# ----------------------------------------------------------------------------------------------------
# CLASS NarrationPlayer: plays one narration at a time, in its own thread
# ----------------------------------------------------------------------------------------------------
class NarrationPlayer:
    # ------------------------------------------------------------------------------------------------
    # __init__(device, volume): opens the sound output and starts the thread
    # ------------------------------------------------------------------------------------------------
    def __init__(self, device=None, volume=0.8):
        # All decoded narrations: marker ID -> array of samples
        self.tracks = {}                # key -> int16 array
        # A lock, because the main loop and the sound thread use the same variables
        self.lock = threading.Lock()
        # Which narration, at which sample, and is it playing?
        self.key, self.pos, self.playing = None, 0, False   # pos in samples (written)
        # Time when the last sample was handed over (None = not at the end yet)
        self.t_end = None                                    # when the last sample was written
        # Volume from 0.0 to 1.0
        self.volume = volume
        # One block of silence, ready to be sent
        self.silent = np.zeros(BLOCK, np.int16)
        # The running aplay program (none yet)
        self.proc = None
        # The sound card whose hardware level we may set
        card = None
        # No output given:
        if not device:
            # let audio_out.py find the headphone jack
            device, card = output_device()               # the 3.5 mm jack, see audio_out.py
        # Remember the name of the output
        self.device = device
        # If the card is known:
        if card:
            # set its hardware level (85 %) and write it into the log
            print(f"narration: hardware level {set_hw_volume(card) or 'not set'}", flush=True)
        # Try the chosen output first and ALSA's "default" second (dict.fromkeys removes a double entry)
        for dev in dict.fromkeys([device, "default"]):   # the chosen device, then ALSA default
            # Try to open it
            self.proc = self._open(dev)
            # It worked:
            if self.proc:
                # remember which one it was
                self.device = dev
                # tell the log
                print(f"narration: output {dev}, volume {round(100 * volume)} %", flush=True)
                # and stop trying
                break
            # It did not work: tell the log and try the next one
            print(f"narration: cannot open {dev}", flush=True)
        # This "else" belongs to the "for": it runs only if no output could be opened
        else:
            # There is no output
            self.device = None
            # The guide goes on without sound; captions use the computer clock
            print("narration: no sound output, software clock only", flush=True)
        # The switch that keeps the thread running
        self.running = True
        # Not used at the moment
        self.t_soft = None
        # Start the sound thread (_run); daemon = it ends together with the program
        threading.Thread(target=self._run, daemon=True).start()

    # ------------------------------------------------------------------------------------------------
    # _open(dev): starts the program aplay for one sound output
    # Out: the running program, or None if the output cannot be used.  (@staticmethod: needs no "self")
    # ------------------------------------------------------------------------------------------------
    @staticmethod
    def _open(dev):
        """aplay reading raw PCM from our pipe, or None if the device cannot be opened."""
        # The command: quiet, raw samples, 16 bit, 48,000 per second, 1 channel, output device ...
        cmd = ["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-r", str(RATE), "-c", "1", "-D", dev,
               # ... with a buffer of 100 ms, handled in steps of 20 ms
               f"--buffer-time={int(ALSA_BUFFER_S * 1e6)}", "--period-time=20000"]
        # Try ...
        try:
            # ... to start it. stdin=PIPE: we can write sound into it; its error messages are thrown away
            ap = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
            # Send 20 ms of silence (960 samples x 2 bytes) so that it opens the device now
            ap.stdin.write(bytes(2 * BLOCK))             # a little silence makes aplay open the device now
            # Really send it, do not keep it in our own buffer
            ap.stdin.flush()
            # Wait up to 0.3 s to see if the program ends
            ap.wait(timeout=0.3)                         # exited within 0.3 s = could not open it
        # It did NOT end in that time:
        except subprocess.TimeoutExpired:
            # good, that means the sound output is open
            return ap                                    # still running = device open
        # The program could not be started, or it closed the pipe:
        except OSError:
            # go on to the last line
            pass
        # Tell the caller that it did not work
        return None

    # ------------------------------------------------------------------------------------------------
    # set_volume(v): sets the volume; used by the buttons, settings.conf and the web page
    # ------------------------------------------------------------------------------------------------
    def set_volume(self, v):
        # Keep it between 0 and 1, with two decimals
        self.volume = round(min(1.0, max(0.0, v)), 2)
        # Return the value that is really used
        return self.volume

    # ---- loading -------------------------------------------------------------------------
    # ------------------------------------------------------------------------------------------------
    # load(key, path): decodes one file and stores it under the marker ID
    # Out: length in seconds, and how long the decoding took
    # ------------------------------------------------------------------------------------------------
    def load(self, key, path):
        # Start the stopwatch
        t = time.perf_counter()
        # Unpack the file
        pcm = decode(path)
        # Lock, because the sound thread may be reading
        with self.lock:
            # Store the samples
            self.tracks[key] = pcm
        # Number of samples / 48000 = seconds; and the time used
        return len(pcm) / RATE, time.perf_counter() - t

    # ------------------------------------------------------------------------------------------------
    # has(key): is there a narration for this marker ID?
    # ------------------------------------------------------------------------------------------------
    def has(self, key):
        # True or False
        return key in self.tracks

    # ------------------------------------------------------------------------------------------------
    # duration(key): length of a narration in seconds
    # ------------------------------------------------------------------------------------------------
    def duration(self, key):
        # 0 if there is none
        return len(self.tracks.get(key, ())) / RATE

    # ---- control (called from the guide) ----------------------------------------------------
    # ------------------------------------------------------------------------------------------------
    # play(key, start_s): starts a narration at the given second
    # It only sets variables; the sound thread sees them within 20 ms
    # ------------------------------------------------------------------------------------------------
    def play(self, key, start_s=0.0):
        # Lock the variables
        with self.lock:
            # Which one, from which sample, playing = yes, end not reached
            self.key, self.pos, self.playing, self.t_end = key, int(start_s * RATE), True, None

    # ------------------------------------------------------------------------------------------------
    # pause(): stop, but keep the position
    # ------------------------------------------------------------------------------------------------
    def pause(self):
        # Lock the variables
        with self.lock:
            # The thread now sends silence instead
            self.playing = False

    # ------------------------------------------------------------------------------------------------
    # resume(): continue at the same position
    # ------------------------------------------------------------------------------------------------
    def resume(self):
        # Lock the variables
        with self.lock:
            # Only if a narration is loaded:
            if self.key is not None:
                # play again
                self.playing = True

    # ------------------------------------------------------------------------------------------------
    # stop(): stop and forget the position
    # ------------------------------------------------------------------------------------------------
    def stop(self):
        # Lock the variables
        with self.lock:
            # Nothing selected, position 0, not playing
            self.key, self.pos, self.playing = None, 0, False

    # ------------------------------------------------------------------------------------------------
    # ended(): is the narration finished?
    # ------------------------------------------------------------------------------------------------
    def ended(self):
        """True once the whole track has been written AND has had time to come out of the speaker."""
        # Lock the variables
        with self.lock:
            # Everything was handed over, and the sound card had 0.1 s to play the rest
            return self.t_end is not None and time.monotonic() - self.t_end >= ALSA_BUFFER_S

    # ------------------------------------------------------------------------------------------------
    # position(): which second is being heard right now?  THIS IS THE CLOCK for captions and animation
    # ------------------------------------------------------------------------------------------------
    def position(self):
        """Seconds of the current track that have been HEARD (master clock)."""
        # Lock the variables
        with self.lock:
            # Samples sent so far / 48000 = seconds
            p = self.pos / RATE
            # Part of it still waits in the sound card: subtract 0.1 s while playing.
            # (Measured: about 0.7 s are really waiting, see demo/6_UML_SYSTEMC.md, so captions are a little early.)
            lag = ALSA_BUFFER_S if (self.playing and self.proc) else 0.0
        # Never smaller than 0
        return max(0.0, p - lag)

    # ---- audio thread ------------------------------------------------------------------------
    # ------------------------------------------------------------------------------------------------
    # _run(): the sound thread. Repeats: take 20 ms, set the volume, send it
    # ------------------------------------------------------------------------------------------------
    def _run(self):
        # Time for the next block, used only if there is no sound card
        next_t = time.perf_counter()
        # Until close() is called:
        while self.running:
            # Lock the variables while we take the next block
            with self.lock:
                # The samples of the current narration, or None if paused / stopped
                tr = self.tracks.get(self.key) if self.playing else None
                # If there is something left to play:
                if tr is not None and self.pos < len(tr):
                    # cut out the next 960 samples
                    blk = tr[self.pos:self.pos + BLOCK]
                    # and move the position forward
                    self.pos += len(blk)
                    # Was this the end?
                    if self.pos >= len(tr) and self.t_end is None:
                        # Then remember the time
                        self.t_end = time.monotonic()
                    # Is the last piece shorter than a full block?
                    if len(blk) < BLOCK:
                        # Fill it up with silence
                        blk = np.concatenate([blk, self.silent[:BLOCK - len(blk)]])
                    # If the volume is not 100 %:
                    if self.volume != 1.0:
                        # multiply every sample by the volume; clip keeps the numbers in the 16-bit range
                        blk = np.clip(blk * self.volume, -32768, 32767).astype(np.int16)
                # Nothing to play:
                else:
                    # send silence. The sound card stays open, so "resume" works at once
                    blk = self.silent
            # If aplay is running:
            if self.proc:
                # Try ...
                try:
                    # ... to send the block. If the pipe is full this waits, and that keeps the right speed
                    self.proc.stdin.write(blk.tobytes())      # blocks once the ALSA buffer is full = real-time pacing
                    # Really send it now
                    self.proc.stdin.flush()
                    # Done, go to the next block
                    continue
                # aplay has stopped (for example the sound card is gone):
                except (BrokenPipeError, OSError):
                    # tell the log
                    print("narration: sound card closed, software clock only", flush=True)
                    # and work without sound from now on
                    self.proc = None
            # Without a sound card: the next block is due 20 ms later
            next_t += BLOCK / RATE                            # software clock
            # Sleep until then, so the clock runs at the normal speed
            time.sleep(max(0.0, next_t - time.perf_counter()))

    # ------------------------------------------------------------------------------------------------
    # close(): ends the sound output when the program stops
    # ------------------------------------------------------------------------------------------------
    def close(self):
        # Tells the thread to stop
        self.running = False
        # If aplay is running:
        if self.proc:
            # Try ...
            try:
                # ... to close the pipe
                self.proc.stdin.close()
                # and end the program
                self.proc.terminate()
            # It has already ended:
            except OSError:
                # that is fine
                pass


# ----------------------------------------------------------------------------------------------------
# CLASS Guide: decides when the narration plays. It is always in exactly ONE of these states:
#   IDLE      nothing to do
#   TRACKING  a marker is visible, we wait 0.4 s to be sure
#   PLAYING   the narration plays
#   LOST      the marker is gone, the narration is paused
#   HELD      paused with the PAUSE button
#   DONE      the narration is finished
# ----------------------------------------------------------------------------------------------------
class Guide:
    # The times in seconds: wait before starting, wait before pausing, forget the position after, time away before a replay
    DWELL, GRACE, FORGET, REPLAY_GAP = 0.4, 1.0, 20.0, 3.0

    # ------------------------------------------------------------------------------------------------
    # __init__(lib, player, log)
    # lib = all exhibits, player = the NarrationPlayer above, log = function that prints a message
    # ------------------------------------------------------------------------------------------------
    def __init__(self, lib, player, log=print):
        # Remember the three helpers
        self.lib, self.player, self.log = lib, player, log
        # Start state; cur = exhibit that is playing, cand = "candidate", the one we are waiting for
        self.state, self.cur, self.cand = "IDLE", None, None
        # Times: start of the state, first and last time the marker was seen
        self.since = self.first_seen = self.last_seen = 0.0
        # Positions of narrations that were left in the middle
        self.resume_at = {}             # exhibit id -> seconds, for exhibits left half-way
        # How long each start took (written into the log at the end)
        self.trigger_delays = []        # marker first seen -> audio starts (s), for the report

    # ------------------------------------------------------------------------------------------------
    # _say(msg): writes a message with the time into the log
    # ------------------------------------------------------------------------------------------------
    def _say(self, msg):
        # For example "[narration 14:03:22] #15 PLAYING from 0.0 s"
        self.log(f"[narration {time.strftime('%H:%M:%S')}] {msg}")

    # ------------------------------------------------------------------------------------------------
    # update(visible, now): called for every picture; here all automatic state changes happen
    # visible = marker ID -> distance; now = time (tests give their own time, normally the computer clock is used)
    # ------------------------------------------------------------------------------------------------
    def update(self, visible, now=None):
        """visible: {marker_id: distance_m} of exhibits in view this frame."""
        # Current time
        now = time.monotonic() if now is None else now
        # Only the exhibits that have a narration
        with_audio = {i: d for i, d in visible.items() if self.player.has(i)}
        # The nearest one of them is our target (None if there is none)
        target = min(with_audio, key=with_audio.get) if with_audio else None
        # Is the marker of the current exhibit visible?
        cur_vis = self.cur in visible
        # If yes:
        if cur_vis:
            # remember when we saw it last
            self.last_seen = now
        # Short name for the current state
        st = self.state

        # STATE IDLE or TRACKING: nothing is playing yet
        if st in ("IDLE", "TRACKING"):
            # No marker visible:
            if target is None:
                # (back) to IDLE
                self.state, self.cand = "IDLE", None
            # A new marker:
            elif target != self.cand:
                # start waiting; remember the time
                self.state, self.cand, self.since, self.first_seen = "TRACKING", target, now, now
            # Still the same marker, and 0.4 s are over:
            elif now - self.since >= self.DWELL:
                # start its narration
                self._start(target, now)
        # STATE PLAYING
        elif st == "PLAYING":
            # Is the narration at its end?
            if self.player.ended():
                # Then it is finished
                self.state = "DONE"
                # No position to remember any more
                self.resume_at.pop(self.cur, None)
                # Log message
                self._say(f"#{self.cur} finished")
            # Marker gone for more than 1 second?
            elif not cur_vis and now - self.last_seen > self.GRACE:
                # Pause the sound
                self.player.pause()
                # New state LOST, starting now
                self.state, self.since = "LOST", now
                # Log message with the position
                self._say(f"#{self.cur} lost > {self.GRACE:.0f} s -> paused at {self.player.position():.1f} s")
        # STATE LOST: paused because the marker is gone
        elif st == "LOST":
            # The marker is back:
            if cur_vis:
                # continue at the same position
                self.player.resume()
                # New state
                self.state = "PLAYING"
                # Log message
                self._say(f"#{self.cur} back -> resumed at {self.player.position():.1f} s")
            # Another exhibit is visible instead:
            elif target is not None and target != self.cur:
                # remember how far we were with the old one
                self.resume_at[self.cur] = self.player.position()
                # stop it
                self.player.stop()
                # and start waiting for the new one
                self.state, self.cur, self.cand, self.since, self.first_seen = "TRACKING", None, target, now, now
            # Away for more than 20 seconds:
            elif now - self.since > self.FORGET:
                # forget the position
                self.resume_at.pop(self.cur, None)
                # stop
                self.player.stop()
                # log message
                self._say(f"#{self.cur} gone > {self.FORGET:.0f} s -> forgotten")
                # back to IDLE
                self.state, self.cur = "IDLE", None
        # STATE HELD: paused with the button
        elif st == "HELD":                               # PAUSE button: stays paused until PAUSE again
            # The visitor walked on to another exhibit (and the old marker is gone for more than 1 second):
            if target is not None and target != self.cur and not cur_vis and now - self.last_seen > self.GRACE:
                # remember the position of the old one
                self.resume_at[self.cur] = self.player.position()     # walked on to another exhibit
                # stop it
                self.player.stop()
                # and start waiting for the new one
                self.state, self.cur, self.cand, self.since, self.first_seen = "TRACKING", None, target, now, now
        # STATE DONE: the narration was played to the end
        elif st == "DONE":
            # Another exhibit is visible:
            if target is not None and target != self.cur:
                # stop
                self.player.stop()
                # and start waiting for it
                self.state, self.cur, self.cand, self.since, self.first_seen = "TRACKING", None, target, now, now
            # The same marker was away for more than 3 seconds:
            elif not cur_vis and now - self.last_seen > self.REPLAY_GAP:
                # reset the player ...
                self.player.stop()
                # ... and go to IDLE, so looking at it again plays it again
                self.state, self.cur, self.cand = "IDLE", None, None

    # ---- buttons (ui/buttons.py) ------------------------------------------------------------
    # ------------------------------------------------------------------------------------------------
    # toggle_pause(now): the PAUSE button
    # ------------------------------------------------------------------------------------------------
    def toggle_pause(self, now=None):
        # Current time
        now = time.monotonic() if now is None else now
        # If it is playing (or paused because the marker is gone):
        if self.state in ("PLAYING", "LOST"):
            # pause
            self.player.pause()
            # state HELD: stays paused even with the marker in view
            self.state = "HELD"
            # log message
            self._say(f"#{self.cur} PAUSE button -> held at {self.player.position():.1f} s")
        # If it is already held:
        elif self.state == "HELD":
            # continue
            self.player.resume()
            # state PLAYING; set the "last seen" time so that it does not pause again at once
            self.state, self.last_seen = "PLAYING", now
            # log message
            self._say(f"#{self.cur} PAUSE button -> resumed at {self.player.position():.1f} s")

    # ------------------------------------------------------------------------------------------------
    # replay(now, visible): the REPLAY button, plays from the start
    # ------------------------------------------------------------------------------------------------
    def replay(self, now=None, visible=None):
        """Current exhibit from the start; with none current, the nearest exhibit in view."""
        # Current time
        now = time.monotonic() if now is None else now
        # The current exhibit
        i = self.cur
        # There is none, but something is visible:
        if i is None and visible:
            # exhibits with a narration
            with_audio = {k: d for k, d in visible.items() if self.player.has(k)}
            # take the nearest one
            i = min(with_audio, key=with_audio.get) if with_audio else None
        # Still nothing to play:
        if i is None or not self.player.has(i):
            # do nothing
            return
        # Forget an old position
        self.resume_at.pop(i, None)
        # Play from second 0
        self.player.play(i, 0.0)
        # State PLAYING with this exhibit
        self.state, self.cur, self.cand, self.last_seen = "PLAYING", i, None, now
        # Log message
        self._say(f"#{i} REPLAY button -> from 0 s")

    # ------------------------------------------------------------------------------------------------
    # _start(i, now): starts exhibit i after the 0.4 s waiting time
    # ------------------------------------------------------------------------------------------------
    def _start(self, i, now):
        # Start at the remembered position, or at 0
        start = self.resume_at.pop(i, 0.0)
        # Tell the player
        self.player.play(i, start)
        # New state
        self.state, self.cur, self.last_seen = "PLAYING", i, now
        # Time from the first sight of the marker until now
        delay = now - self.first_seen
        # Keep it for the summary
        self.trigger_delays.append(delay)
        # Log message
        self._say(f"#{i} PLAYING from {start:.1f} s (marker first seen {delay * 1000:.0f} ms ago;"
                  f" + {ALSA_BUFFER_S * 1000:.0f} ms ALSA buffer until it is heard)")

    # ---- what the screen shows ----------------------------------------------------------
    # ------------------------------------------------------------------------------------------------
    # audio_time(i): position of the voice for exhibit i, used as the clock of its animation
    # ------------------------------------------------------------------------------------------------
    def audio_time(self, i):
        """Animation clock for exhibit i: its narration position while it is the current one."""
        # Only the exhibit that is playing or paused has such a clock
        if i == self.cur and self.state in ("PLAYING", "LOST", "HELD"):
            # Its position in seconds
            return self.player.position()
        # All others: None
        return None

    # ------------------------------------------------------------------------------------------------
    # caption(i): what the caption bar shows for exhibit i
    # Out: (state, text, progress 0..1), or None if this exhibit is not talking
    # ------------------------------------------------------------------------------------------------
    def caption(self, i):
        """(state, current cue text, progress 0..1) for exhibit i, or None if it is not narrating."""
        # Is this not the exhibit that is talking?
        if i != self.cur or self.state not in ("PLAYING", "LOST", "HELD", "DONE"):
            # Perhaps we are just waiting for it (0.4 s):
            if i == self.cand and self.state == "TRACKING":
                # then show only the state, without text
                return ("TRACKING", "", 0.0)
            # Otherwise there is nothing to show
            return None
        # The data of the exhibit
        ex = self.lib.get(i)
        # Its length in seconds (never 0, because we divide by it)
        dur = max(self.player.duration(i), 1e-6)
        # Finished:
        if self.state == "DONE":
            # show a hint how to hear it again
            return ("DONE", "Narration finished. Press REPLAY, or look away and back.", 1.0)
        # Current second
        p = self.player.position()
        # Text to show; empty before the first caption
        text = ""
        # Go through all captions, sorted by time
        for c in (ex.cues if ex else []):
            # Has its time come?
            if c["t"] <= p:
                # Then take it; the last one that fits stays
                text = c["text"]
        # Return state, text and progress
        return (self.state, text, min(p / dur, 1.0))


# ----------------------------------------------------------------------------------------------------
# FUNCTION load_narrations(lib, player, log): decodes the narration files of all exhibits at the start
# ----------------------------------------------------------------------------------------------------
def load_narrations(lib, player, log=print):
    # For every marker ID:
    for i in sorted(lib.ids()):
        # the exhibit
        ex = lib.get(i)
        # Does it have a narration?
        if ex.narration:
            # Full path of the file
            path = os.path.join(ex.folder, ex.narration)
            # Try ...
            try:
                # ... to decode it
                dur, dt = player.load(i, path)
                # Log: name, length, number of captions, time used
                log(f"narration #{i}: {os.path.basename(path)} {dur:.1f} s, {len(ex.cues)} cues (decoded in {dt * 1000:.0f} ms)")
            # Any error (broken or missing file):
            except Exception as e:                      # a bad file must not stop the guide
                # only write it into the log
                log(f"narration #{i}: cannot decode {path}: {e}")
