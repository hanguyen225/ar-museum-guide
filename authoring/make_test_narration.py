#!/usr/bin/env python3
# ====================================================================================================
# FILE: authoring/make_test_narration.py  -  makes the spoken texts with the computer voice of Windows (run on a PC)
#
# Every sentence is spoken into its own file. All files are joined with short pauses. Because we know how long every
# sentence is, we also know when each caption must appear.
# ====================================================================================================
"""PLACEHOLDER narration for the example exhibits, made with a text-to-speech voice.

Only for testing the narration engine (step 4) until real recordings exist. Real
exhibits get their audio through the authoring tool (authoring/server.py).

Runs on a Windows PC (uses the built-in SAPI voice through PowerShell) with ffmpeg on
the PATH. Per exhibit: one WAV per sentence -> joined with short pauses -> AAC
(narration.m4a, mono 48 kHz, 64 kbit/s). The start time of each sentence becomes a cue,
so captions follow the speech exactly. Writes "narration" and "cues" into manifest.json.

  python authoring/make_test_narration.py                      # all packages
  python authoring/make_test_narration.py exhibit_13_seated_lion  # only these folders
Packages may carry their own sentences in "narration_script" (see make_museum_examples.py).
"""
# json: reads and writes JSON text (the manifest.json files)
import json
# os: files, folders, paths and environment variables
import os
# sys: things about the running Python itself (program arguments, import path, exit)
import sys
# subprocess: starts other programs (aplay, ffmpeg, ...) and reads what they print
import subprocess
# tempfile: temporary files and folders
import tempfile
# wave: reads and writes WAV sound files
import wave

# Folder of this file
HERE = os.path.dirname(os.path.abspath(__file__))
# Folder with all exhibits
CONTENT = os.path.join(HERE, "..", "content")
# Pause between two sentences
GAP = 0.45            # pause between sentences (s)

# Sentences for the first three exhibits (the others have theirs in manifest.json)
SCRIPTS = {
    # vase
    "exhibit_10_vase": [
        "This is a test narration for the ceramic vase.",
        "The vase is turned on a potter's wheel, which gives it a round body.",
        "Notice the narrow neck and the wide rim at the top.",
        "Real recordings will replace this placeholder voice.",
    ],
    # column
    "exhibit_11_column": [
        "This is a test narration for the stone column.",
        "A column has three parts: the base, the shaft, and the capital.",
        "The shaft carries the weight of the roof above it.",
        "Real recordings will replace this placeholder voice.",
    ],
    # pyramid
    "exhibit_12_pyramid": [
        "This is a test narration for the step pyramid.",
        "It is built from stacked layers, each one smaller than the one below.",
        "Count the steps as the model turns.",
        "Real recordings will replace this placeholder voice.",
    ],
}

# A small PowerShell program as text. It loads the speech part of Windows, sets normal speed and the sound format
# (48,000 samples per second, 16 bit, one channel), speaks the text $args[1] into the file $args[0], and ends.
PS = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.Rate = 0
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(48000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$s.SetOutputToWaveFile($args[0], $fmt)
$s.Speak($args[1])
$s.Dispose()
"""


# ----------------------------------------------------------------------------------------------------
# FUNCTION say(text, path, ps1): speaks one sentence into a WAV file
# ----------------------------------------------------------------------------------------------------
def say(text, path, ps1):
    # Run the PowerShell program
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1, path, text], check=True)


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Temporary folder
    tmp = tempfile.mkdtemp()
    # File for the PowerShell program
    ps1 = os.path.join(tmp, "say.ps1")
    # Open it
    with open(ps1, "w", encoding="utf-8") as f:
        # and write the program
        f.write(PS)
    # List of the work: folder -> sentences
    jobs = dict(SCRIPTS)
    # For every exhibit folder:
    for mf in sorted(os.listdir(CONTENT)):                      # packages that carry their own script
        # its description
        p = os.path.join(CONTENT, mf, "manifest.json")
        # is there one?
        if os.path.isfile(p):
            # does it contain sentences?
            scr = json.load(open(p, encoding="utf-8")).get("narration_script")
            # yes:
            if scr:
                # use them
                jobs[mf] = scr
    # Folder names typed by the user (nothing = all)
    only = set(sys.argv[1:])                                     # optional: folder names to (re)make
    # For every exhibit:
    for folder, lines in jobs.items():
        # not wanted now?
        if only and folder not in only:
            # skip it
            continue
        # Its folder
        d = os.path.join(CONTENT, folder)
        # its description
        mf = os.path.join(d, "manifest.json")
        # not there?
        if not os.path.exists(mf):
            # tell the user
            print("skip (no package):", folder)
            # and skip it
            continue
        # Empty sound, no captions, time 0
        pcm, cues, t = b"", [], 0.0
        # Silence for the pause (0 = no sound)
        silence = b"\0\0" * int(48000 * GAP)
        # For every sentence:
        for k, text in enumerate(lines):
            # name of its WAV file
            w = os.path.join(tmp, f"{folder}_{k}.wav")
            # speak it
            say(text, w, ps1)
            # open the file
            with wave.open(w) as wf:
                # read the sound
                data = wf.readframes(wf.getnframes())
            # delete the file
            os.remove(w)
            # caption: this text starts at the time t
            cues.append({"t": round(t, 2), "text": text})
            # add sound and pause
            pcm += data + silence
            # new time = old time + length of the sentence + pause (2 bytes per sample)
            t += len(data) / 2 / 48000 + GAP
        # File for the complete sound
        raw = os.path.join(tmp, folder + ".raw")
        # open it
        with open(raw, "wb") as f:
            # write it
            f.write(pcm)
        # Final file
        out = os.path.join(d, "narration.m4a")
        # Convert it with ffmpeg
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "s16le", "-ar", "48000", "-ac", "1", "-i", raw,
                        # to AAC, 64 kbit/s
                        "-c:a", "aac", "-b:a", "64k", out], check=True)
        # Delete the temporary file
        os.remove(raw)
        # Open the description
        with open(mf, encoding="utf-8") as f:
            # read it
            m = json.load(f)
        # enter the sound
        m["narration"] = "narration.m4a"
        # remark: this is only a computer voice
        m["narration_note"] = "PLACEHOLDER text-to-speech, replace with a real recording"
        # enter the captions
        m["cues"] = cues
        # Open the description again
        with open(mf, "w", encoding="utf-8") as f:
            # and save it
            json.dump(m, f, indent=2)
        # Tell the user
        print(f"{folder}: {t:.1f} s, {len(cues)} cues -> {out}")


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
