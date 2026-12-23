"""Push buttons on GPIO (the 2.8" TFT has no touch controller).

Each button connects a GPIO pin to GND; the pin's internal pull-up keeps it high, a press
reads low. Read through /dev/gpiomem like tft_spi.py (no sudo at run time).

    Button   GPIO   Pi pin   (GND: pin 30, 34 or 39)
    REPLAY    5      29
    PAUSE     6      31      play / pause
    VOL_DOWN  13     33
    VOL_UP    26     37

Pins chosen to stay clear of the TFT (SPI0 GPIO 7-11, DC 24, RESET 25).
Override with env BUTTONS="REPLAY=5,PAUSE=6,VOL_DOWN=13,VOL_UP=26".

A polling thread (100 Hz, 30 ms debounce) puts button names in a queue; the main loop
takes them with events(), so the guide state is only ever changed from one thread.
"""
import mmap
import os
import queue
import struct
import threading
import time

DEFAULT = {"REPLAY": 5, "PAUSE": 6, "VOL_DOWN": 13, "VOL_UP": 26}
GPLEV0 = 0x34
PUD_REG0 = 0xE4                # BCM2711: GPIO_PUP_PDN_CNTRL_REG0, 2 bits per pin, 01 = pull-up


def pins_from_env():
    txt = os.environ.get("BUTTONS")
    if not txt:
        return dict(DEFAULT)
    out = {}
    for part in txt.split(","):
        name, pin = part.split("=")
        out[name.strip().upper()] = int(pin)
    return out


class Buttons:
    def __init__(self, pins=None, debounce_s=0.03, period_s=0.01):
        self.pins = pins or pins_from_env()
        self.q = queue.Queue()
        self.ok = False
        try:
            self.m = mmap.mmap(os.open("/dev/gpiomem", os.O_RDWR | os.O_SYNC), 4096)
        except OSError as e:
            print(f"buttons: no /dev/gpiomem ({e}), buttons disabled", flush=True)
            return
        for pin in self.pins.values():
            off, sh = (pin // 10) * 4, (pin % 10) * 3            # function select: 000 = input
            v = struct.unpack_from("<I", self.m, off)[0]
            struct.pack_into("<I", self.m, off, v & ~(7 << sh))
            off, sh = PUD_REG0 + (pin // 16) * 4, (pin % 16) * 2  # pull-up
            v = struct.unpack_from("<I", self.m, off)[0]
            struct.pack_into("<I", self.m, off, (v & ~(3 << sh)) | (1 << sh))
        self.ok = True
        self.debounce_s, self.period_s = debounce_s, period_s
        threading.Thread(target=self._run, daemon=True).start()

    def _levels(self):
        v = struct.unpack_from("<I", self.m, GPLEV0)[0]
        return {name: not (v >> pin) & 1 for name, pin in self.pins.items()}   # True = pressed

    def _run(self):
        time.sleep(0.05)                         # let the pull-ups settle
        stable = self._levels()
        changed_at = {n: 0.0 for n in self.pins}
        raw_prev = dict(stable)
        while True:
            now = time.monotonic()
            raw = self._levels()
            for n, pressed in raw.items():
                if pressed != raw_prev[n]:
                    changed_at[n] = now
                elif pressed != stable[n] and now - changed_at[n] >= self.debounce_s:
                    stable[n] = pressed
                    if pressed:
                        self.q.put(n)
            raw_prev = raw
            time.sleep(self.period_s)

    def events(self):
        """Button names pressed since the last call."""
        out = []
        while True:
            try:
                out.append(self.q.get_nowait())
            except queue.Empty:
                return out


if __name__ == "__main__":
    b = Buttons()
    print("press the buttons (Ctrl+C to stop):", b.pins, flush=True)
    try:
        while True:
            for e in b.events():
                print(time.strftime("%H:%M:%S"), e, flush=True)
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
