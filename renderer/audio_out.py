# ====================================================================================================
# FILE: renderer/audio_out.py  -  finds the headphone jack and sets its hardware level
#
# Why: the Pi has several sound outputs (2 x HDMI and the 3.5 mm jack). Without this file the sound could go to HDMI.
# ALSA = the part of Linux that talks to sound cards. aplay / amixer / speaker-test are small ALSA programs.
# Used by: narration.py.  Started directly it plays a test tone.
# ====================================================================================================

"""Audio output: the Pi 4's 3.5 mm headphone jack (wired headphones / small amplified speaker).

From Tran Gia Huy's WP3 branch (github ar-museum-guide, 2026-12-23), used by narration.py.
NarrationPlayer also accepts --audio-device / AR_AUDIO, which win over AUDIO_DEVICE.

On Raspberry Pi OS the jack is the ALSA card "Headphones" (driver bcm2835, analogue
PWM output). The ALSA "default" device is often HDMI instead, so we pick the jack
ourselves:
    AUDIO_DEVICE env  ->  used as given (e.g. "plughw:CARD=Headphones,DEV=0", "default", "hw:1,0")
    otherwise         ->  first card in `aplay -l` named Headphones / bcm2835 headphones
    nothing found     ->  "default"
`plughw` (not `hw`) so ALSA converts rate/format if needed.

The jack has a hardware mixer control "PCM" (range about -102..+4 dB). We set it once at
start (env AUDIO_HW_VOLUME, default 85 %, unmuted); the guide's VOL buttons change a
software gain on top of it, so the hardware level stays a safe maximum for headphones.

Needs in /boot/firmware/config.txt:  dtparam=audio=on   (Raspberry Pi OS default).
The jack has no plug detection: sound always goes there.

  python3 renderer/audio_out.py           # show the chosen device, set the level, play a test tone
"""
# os: files, folders, paths and environment variables
import os
# re: regular expressions, to search text by a pattern
import re
# subprocess: starts other programs (aplay, ffmpeg, ...) and reads what they print
import subprocess

# Names that the headphone jack can have
JACK_NAMES = ("headphones", "bcm2835 headphones", "bcm2835 alsa")


# ----------------------------------------------------------------------------------------------------
# FUNCTION list_cards(): all sound cards of the Pi, taken from the output of "aplay -l"
# ----------------------------------------------------------------------------------------------------
def list_cards():
    """[(card_index, card_id, description)] from `aplay -l`."""
    # Try ...
    try:
        # ... to run "aplay -l" and catch what it prints (3 seconds at most)
        out = subprocess.run(["aplay", "-l"], capture_output=True, text=True, timeout=3).stdout
    # Program missing or too slow:
    except (OSError, subprocess.TimeoutExpired):
        # no cards
        return []
    # Result list
    cards = []
    # Find lines such as "card 0: Headphones [bcm2835 Headphones]"; the brackets ( ) in the pattern cut out the 3 parts
    for m in re.finditer(r"^card (\d+): (\S+) \[([^\]]*)\]", out, re.M):
        # Number, short name and description of the card
        c = (int(m.group(1)), m.group(2), m.group(3))
        # Only once (a card can be listed several times)
        if c not in cards:
            # Add it
            cards.append(c)
    # Return the list
    return cards


# ----------------------------------------------------------------------------------------------------
# FUNCTION find_jack(): searches the list for the headphone jack
# ----------------------------------------------------------------------------------------------------
def find_jack():
    """(alsa_device, card_id) of the 3.5 mm jack, or (None, None)."""
    # For every card:
    for idx, cid, desc in list_cards():
        # does its short name or its description match?
        if cid.lower() in JACK_NAMES or desc.lower() in JACK_NAMES:
            # Then build the ALSA name; "plughw" also converts the sound format if necessary
            return f"plughw:CARD={cid},DEV=0", cid
    # Not found
    return None, None


# ----------------------------------------------------------------------------------------------------
# FUNCTION output_device(): decides which output is used
# ----------------------------------------------------------------------------------------------------
def output_device():
    """ALSA device for aplay, and the card id whose mixer we may set (None = leave the mixer alone)."""
    # Did somebody choose one with the environment variable AUDIO_DEVICE?
    env = os.environ.get("AUDIO_DEVICE")
    # Yes:
    if env:
        # take the card name out of the text, if there is one
        m = re.search(r"CARD=([^,]+)", env)
        # use exactly this output
        return env, (m.group(1) if m else None)
    # No: search for the jack
    dev, cid = find_jack()
    # Use the jack, or ALSA's "default" if there is none
    return (dev, cid) if dev else ("default", None)


# ----------------------------------------------------------------------------------------------------
# FUNCTION set_hw_volume(card_id, percent): sets the level of the sound card itself
# This is the first of two volumes. The second one is multiplied into the samples in narration.py.
# ----------------------------------------------------------------------------------------------------
def set_hw_volume(card_id, percent=None):
    """Unmute the jack and set its PCM control. Returns the amixer reply line, or None."""
    # Unknown card:
    if not card_id:
        # do nothing
        return None
    # 85 %, or the environment variable AUDIO_HW_VOLUME, or the given number
    percent = int(os.environ.get("AUDIO_HW_VOLUME", 85)) if percent is None else percent
    # The control has different names on different cards; try them one after the other
    for control in ("PCM", "Headphone", "Master"):
        # Run amixer: set the level and switch the sound on ("unmute")
        r = subprocess.run(["amixer", "-q", "-c", card_id, "sset", control, f"{percent}%", "unmute"],
                           capture_output=True, text=True)
        # Return code 0 = it worked:
        if r.returncode == 0:
            # return a text for the log
            return f"{card_id}/{control} = {percent}%"
    # No control worked
    return None


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # Print all sound cards
    print("cards:", list_cards() or "none (is aplay installed? dtparam=audio=on?)")
    # Choose the output
    dev, cid = output_device()
    # and print it
    print("output device:", dev)
    # Set the hardware level
    print("hardware level:", set_hw_volume(cid) or "not set")
    # Announce the test tone
    print("test tone: 2 x 2 s (left, right) ...", flush=True)
    # Play a 440 Hz tone on the left side
    subprocess.run(["speaker-test", "-D", dev, "-c", "2", "-t", "sine", "-f", "440", "-l", "1", "-s", "1"],
                   capture_output=True)
    # Play a 660 Hz tone on the right side
    subprocess.run(["speaker-test", "-D", dev, "-c", "2", "-t", "sine", "-f", "660", "-l", "1", "-s", "2"],
                   capture_output=True)
    # Ask the user
    print("done. Heard both sides? If not: AUDIO_DEVICE=... (see `aplay -l`)")
