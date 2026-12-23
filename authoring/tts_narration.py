#!/usr/bin/env python3
"""Make narration.aac for an exhibit from its cue texts, with exact cue times.

Each cue's text is spoken separately (text-to-speech), the pieces are joined with a short
pause, and every cue's `t` is set to where its piece starts. So captions and the 3D cue
actions line up with the voice without hand timing. A real recording can replace the
file later (then adjust the cue times in the authoring tool).

TTS engine: espeak-ng on the Pi (`sudo apt install espeak-ng`; voice "en", or "vi" for
Vietnamese), Windows SAPI on a Windows PC. Encoding: ffmpeg, AAC-LC 64 kbit/s mono.

  python3 authoring/tts_narration.py content/bronze_drum
  python3 authoring/tts_narration.py content/bronze_drum --voice vi --speed 140
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import package as P  # noqa: E402

RATE = 24000                   # mono s16 while joining; AAC output keeps this rate


def speak_to_wav(text, wav, voice, speed):
    if shutil.which("espeak-ng"):
        subprocess.run(["espeak-ng", "-v", voice, "-s", str(speed), "-w", wav, text], check=True)
        return
    if os.name == "nt":
        txt = wav + ".txt"
        with open(txt, "w", encoding="utf-8") as f:
            f.write(text)
        rate = max(-10, min(10, round((speed - 160) / 15)))     # SAPI rate -10..10, ~160 wpm = 0
        ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              f"$s.Rate = {rate}; $s.SetOutputToWaveFile('{wav}'); "
              f"$s.Speak([IO.File]::ReadAllText('{txt}', [Text.Encoding]::UTF8)); $s.Dispose()")
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
        return
    raise RuntimeError("no TTS engine: install espeak-ng")


def to_pcm(wav):
    return subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", wav, "-f", "s16le", "-ac", "1",
                           "-ar", str(RATE), "-"], capture_output=True, check=True).stdout


def make(folder, voice="en", speed=150, gap_s=0.5, lead_s=0.3, out_name="narration.aac"):
    m = P.load(folder)
    cues = [c for c in m["cues"] if c["text"].strip()]
    if not cues:
        raise P.PackageError("no cue texts to speak: add cues with text first")
    gap = b"\0\0" * int(RATE * gap_s)
    pcm = bytearray(b"\0\0" * int(RATE * lead_s))
    with tempfile.TemporaryDirectory() as tmp:
        for k, c in enumerate(cues):
            wav = os.path.join(tmp, f"cue{k}.wav")
            speak_to_wav(c["text"], wav, voice, speed)
            c["t"] = round(len(pcm) / 2 / RATE, 3)
            pcm += to_pcm(wav) + gap
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "s16le", "-ac", "1", "-ar", str(RATE),
                    "-i", "-", "-c:a", "aac", "-b:a", "64k", "-f", "adts", os.path.join(folder, out_name)],
                   input=bytes(pcm), check=True)
    m["cues"] = cues
    m["narration"] = out_name
    m.pop("folder", None)
    P.save(folder, m)
    return len(pcm) / 2 / RATE, cues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", help="content/<exhibit_id>")
    ap.add_argument("--voice", default="en", help="espeak-ng voice, e.g. en, en-us, vi")
    ap.add_argument("--speed", type=int, default=150, help="words per minute")
    ap.add_argument("--gap", type=float, default=0.5, help="pause between cues, s")
    a = ap.parse_args()
    dur, cues = make(a.folder, a.voice, a.speed, a.gap)
    print(f"{a.folder}: {dur:.1f} s narration, {len(cues)} cues")
    for c in cues:
        print(f"  {c['t']:6.2f}s  [{c['action']}] {c['text'][:60]}")


if __name__ == "__main__":
    main()
