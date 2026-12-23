"""Audio output: the Pi 4's 3.5 mm headphone jack (wired headphones).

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

  python3 narration/audio_out.py           # show the chosen device, set the level, play a test tone
"""
import os
import re
import subprocess

JACK_NAMES = ("headphones", "bcm2835 headphones", "bcm2835 alsa")


def list_cards():
    """[(card_index, card_id, description)] from `aplay -l`."""
    try:
        out = subprocess.run(["aplay", "-l"], capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    cards = []
    for m in re.finditer(r"^card (\d+): (\S+) \[([^\]]*)\]", out, re.M):
        c = (int(m.group(1)), m.group(2), m.group(3))
        if c not in cards:
            cards.append(c)
    return cards


def find_jack():
    """(alsa_device, card_id) of the 3.5 mm jack, or (None, None)."""
    for idx, cid, desc in list_cards():
        if cid.lower() in JACK_NAMES or desc.lower() in JACK_NAMES:
            return f"plughw:CARD={cid},DEV=0", cid
    return None, None


def output_device():
    """ALSA device for aplay, and the card id whose mixer we may set (None = leave the mixer alone)."""
    env = os.environ.get("AUDIO_DEVICE")
    if env:
        m = re.search(r"CARD=([^,]+)", env)
        return env, (m.group(1) if m else None)
    dev, cid = find_jack()
    return (dev, cid) if dev else ("default", None)


def set_hw_volume(card_id, percent=None):
    """Unmute the jack and set its PCM control. Returns the amixer reply line, or None."""
    if not card_id:
        return None
    percent = int(os.environ.get("AUDIO_HW_VOLUME", 85)) if percent is None else percent
    for control in ("PCM", "Headphone", "Master"):
        r = subprocess.run(["amixer", "-q", "-c", card_id, "sset", control, f"{percent}%", "unmute"],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return f"{card_id}/{control} = {percent}%"
    return None


if __name__ == "__main__":
    print("cards:", list_cards() or "none (is aplay installed? dtparam=audio=on?)")
    dev, cid = output_device()
    print("output device:", dev)
    print("hardware level:", set_hw_volume(cid) or "not set")
    print("test tone: 2 x 2 s (left, right) ...", flush=True)
    subprocess.run(["speaker-test", "-D", dev, "-c", "2", "-t", "sine", "-f", "440", "-l", "1", "-s", "1"],
                   capture_output=True)
    subprocess.run(["speaker-test", "-D", dev, "-c", "2", "-t", "sine", "-f", "660", "-l", "1", "-s", "2"],
                   capture_output=True)
    print("done. Heard both sides? If not: AUDIO_DEVICE=... (see `aplay -l`)")
