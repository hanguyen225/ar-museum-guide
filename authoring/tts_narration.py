#!/usr/bin/env python3
# ====================================================================================================
# FILE: authoring/tts_narration.py  -  makes the spoken text for ONE exhibit, on the Pi or on a PC (tts = text to speech)
#
# On the Pi it uses the program espeak-ng, on Windows the computer voice of Windows. Captions get their exact times.
# ====================================================================================================
"""Text-to-speech narration for one exhibit package, with exact caption times.

Based on Tran Gia Huy's tts_narration.py (WP3 branch, 2026-12-23), adapted to our package format.
Each sentence is spoken separately, the pieces are joined with a short pause, and every caption's
`t` is set to where its sentence starts, so captions follow the voice without hand timing.
A real recording can replace narration.m4a later (upload it in the authoring tool, then fix the
cue times there).

Sentences come from the manifest's "narration_script" list, else from the existing cue texts.
TTS engine: espeak-ng if installed (Pi: `sudo apt install espeak-ng`; voice "en", or "vi" for
Vietnamese), else the Windows SAPI voice on a Windows PC. Needs ffmpeg.
Output: narration.m4a (AAC-LC 64 kbit/s, mono 48 kHz), "narration" + "cues" in manifest.json.

  python authoring/tts_narration.py content/exhibit_20_bronze_drum
  python3 authoring/tts_narration.py content/exhibit_20_bronze_drum --voice vi --speed 140
  touch content/.changed            # the running guide reloads the packages
"""
# argparse: reads the options typed after the program name, such as --seconds 30
import argparse
# json: reads and writes JSON text (the manifest.json files)
import json
# os: files, folders, paths and environment variables
import os
# shutil: copies, moves and deletes files and folders
import shutil
# subprocess: starts other programs (aplay, ffmpeg, ...) and reads what they print
import subprocess
# tempfile: temporary files and folders
import tempfile

# 48,000 samples per second
RATE = 48000


# ----------------------------------------------------------------------------------------------------
# FUNCTION speak_to_wav(text, wav, voice, speed): speaks one sentence into a WAV file
# ----------------------------------------------------------------------------------------------------
def speak_to_wav(text, wav, voice, speed):
    # Is espeak-ng installed?
    if shutil.which("espeak-ng"):
        # Use it
        subprocess.run(["espeak-ng", "-v", voice, "-s", str(speed), "-w", wav, text], check=True)
        # finished
        return
    # Is this Windows?
    if os.name == "nt":
        # Name of a text file
        txt = wav + ".txt"
        # open it
        with open(txt, "w", encoding="utf-8") as f:
            # and write the sentence
            f.write(text)
        # Words per minute -> speed value of Windows (-10 to 10)
        rate = max(-10, min(10, round((speed - 160) / 15)))     # SAPI rate -10..10, ~160 wpm = 0
        # PowerShell commands: start the voice,
        ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              # set speed and file,
              f"$s.Rate = {rate}; $s.SetOutputToWaveFile('{wav}'); "
              # speak the text
              f"$s.Speak([IO.File]::ReadAllText('{txt}', [Text.Encoding]::UTF8)); $s.Dispose()")
        # Run them
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
        # finished
        return
    # No voice at all: stop with an explanation
    raise RuntimeError("no TTS engine: install espeak-ng (sudo apt install espeak-ng)")


# ----------------------------------------------------------------------------------------------------
# FUNCTION to_pcm(wav): WAV file -> plain samples (one channel, 16 bit)
# ----------------------------------------------------------------------------------------------------
def to_pcm(wav):
    # ffmpeg does it
    return subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", wav, "-f", "s16le", "-ac", "1",
                           "-ar", str(RATE), "-"], capture_output=True, check=True).stdout


# ----------------------------------------------------------------------------------------------------
# FUNCTION make(folder, voice, speed, gap_s, lead_s): makes the sound and the captions of one exhibit
# gap_s = pause between sentences, lead_s = silence at the beginning
# ----------------------------------------------------------------------------------------------------
def make(folder, voice="en", speed=150, gap_s=0.45, lead_s=0.3):
    # Its description
    mf = os.path.join(folder, "manifest.json")
    # open it
    with open(mf, encoding="utf-8") as f:
        # read it
        m = json.load(f)
    # The sentences: from "narration_script", otherwise from the captions
    lines = [t for t in (m.get("narration_script") or [c.get("text", "") for c in m.get("cues", [])]) if t.strip()]
    # None?
    if not lines:
        # Stop with an explanation
        raise SystemExit(f"{folder}: no sentences (add \"narration_script\" or cue texts first)")
    # Silence for the pauses
    gap = b"\0\0" * int(RATE * gap_s)
    # The sound starts with a short silence; no captions yet
    pcm, cues = bytearray(b"\0\0" * int(RATE * lead_s)), []
    # Temporary folder
    with tempfile.TemporaryDirectory() as tmp:
        # For every sentence:
        for k, text in enumerate(lines):
            # name of its file
            wav = os.path.join(tmp, f"s{k}.wav")
            # speak it
            speak_to_wav(text, wav, voice, speed)
            # caption: starts where the sound ends now (2 bytes per sample)
            cues.append({"t": round(len(pcm) / 2 / RATE, 3), "text": text})
            # add the sentence and a pause
            pcm += to_pcm(wav) + gap
    # Convert everything with ffmpeg
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "s16le", "-ac", "1", "-ar", str(RATE),
                    # to AAC, 64 kbit/s, into narration.m4a
                    "-i", "-", "-c:a", "aac", "-b:a", "64k", os.path.join(folder, "narration.m4a")],
                   # the samples are given to ffmpeg directly
                   input=bytes(pcm), check=True)
    # Enter sound, captions and sentences
    m["narration"], m["cues"], m["narration_script"] = "narration.m4a", cues, lines
    # Remark: only a computer voice
    m["narration_note"] = "PLACEHOLDER text-to-speech, replace with a real recording"
    # Open the description
    with open(mf, "w", encoding="utf-8", newline="\n") as f:
        # and save it
        json.dump(m, f, indent=2, ensure_ascii=False)
    # Return length and captions
    return len(pcm) / 2 / RATE, cues


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Options:
    ap = argparse.ArgumentParser()
    # folder of the exhibit
    ap.add_argument("folder", help="content/<exhibit folder>")
    # voice, for example en or vi
    ap.add_argument("--voice", default="en", help="espeak-ng voice, e.g. en, en-us, vi (SAPI: system voice)")
    # words per minute
    ap.add_argument("--speed", type=int, default=150, help="words per minute")
    # pause between sentences
    ap.add_argument("--gap", type=float, default=0.45, help="pause between sentences, s")
    # Read the options
    a = ap.parse_args()
    # Do the work
    dur, cues = make(a.folder, a.voice, a.speed, a.gap)
    # Print the length
    print(f"{a.folder}: {dur:.1f} s narration, {len(cues)} cues")
    # For every caption:
    for c in cues:
        # print time and text
        print(f"  {c['t']:6.2f} s  {c['text'][:70]}")


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
