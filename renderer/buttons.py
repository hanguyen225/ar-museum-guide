# ====================================================================================================
# FILE: renderer/buttons.py  -  reads the four push buttons (REPLAY, PAUSE, VOL -, VOL +)
#
# How a button works: the pin is pulled up to 3.3 V inside the chip (reads 1). Pressing connects it to ground (reads 0).
# The chip registers are read directly through /dev/gpiomem: a register is a 32-bit number inside the chip, where every
# few bits belong to one pin. That is why there are shifts (<<, >>) and masks (&, |, ~) below.
# Used by: ar_tft.py.  Started directly it prints every button press.
# ====================================================================================================

"""Push buttons on GPIO (the 2.8" TFT has no touch controller).

From Tran Gia Huy's WP3 branch (github ar-museum-guide, 2026-12-23). Used by ar_tft.py:
REPLAY = current exhibit from the start, PAUSE = hold / resume, VOL_DOWN / VOL_UP = 10 % steps.
ar_tft.py creates Buttons before the TFT process, so the two never rewrite the GPIO function
registers at the same moment (GPIO 26 shares GPFSEL2 with the screen's DC 24 / RESET 25).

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
# mmap: maps a device or file into memory so it can be used like an array
import mmap
# os: files, folders, paths and environment variables
import os
# queue: a safe waiting line between threads
import queue
# struct: packs numbers into raw bytes and back
import struct
# threading: runs several jobs at the same time inside one program
import threading
# time: clocks and waiting
import time

# Button -> GPIO number (not the number of the pin on the connector)
DEFAULT = {"REPLAY": 5, "PAUSE": 6, "VOL_DOWN": 13, "VOL_UP": 26}
# Address of the register with the current levels of pins 0-31
GPLEV0 = 0x34
# Address of the first pull-up register (Raspberry Pi 4 chip)
PUD_REG0 = 0xE4                # BCM2711: GPIO_PUP_PDN_CNTRL_REG0, 2 bits per pin, 01 = pull-up


# ----------------------------------------------------------------------------------------------------
# FUNCTION pins_from_env(): other pin numbers can be given in the environment variable BUTTONS
# ----------------------------------------------------------------------------------------------------
def pins_from_env():
    # Read the variable, for example "REPLAY=5,PAUSE=6"
    txt = os.environ.get("BUTTONS")
    # Not set:
    if not txt:
        # use the normal pins (a copy of the table)
        return dict(DEFAULT)
    # Result table
    out = {}
    # Split at the commas
    for part in txt.split(","):
        # Split "NAME=number"
        name, pin = part.split("=")
        # Store it; the name in capital letters
        out[name.strip().upper()] = int(pin)
    # Return the table
    return out


# ----------------------------------------------------------------------------------------------------
# CLASS Buttons: watches the pins in its own thread and collects the presses
# ----------------------------------------------------------------------------------------------------
class Buttons:
    # ------------------------------------------------------------------------------------------------
    # __init__(pins, debounce_s, period_s)
    # debounce_s = a level must be stable for 30 ms (buttons "bounce"), period_s = look every 10 ms
    # ------------------------------------------------------------------------------------------------
    def __init__(self, pins=None, debounce_s=0.03, period_s=0.01):
        # Use the given pins, or the normal ones
        self.pins = pins or pins_from_env()
        # Waiting line for the pressed buttons
        self.q = queue.Queue()
        # Not ready yet
        self.ok = False
        # Try ...
        try:
            # ... to map the chip registers into our memory (4096 bytes)
            self.m = mmap.mmap(os.open("/dev/gpiomem", os.O_RDWR | os.O_SYNC), 4096)
        # Not on a Raspberry Pi, or no permission:
        except OSError as e:
            # tell the log
            print(f"buttons: no /dev/gpiomem ({e}), buttons disabled", flush=True)
            # and work without buttons
            return
        # For each pin:
        for pin in self.pins.values():
            # Which register and which bits set its function? (10 pins per register, 3 bits each)
            off, sh = (pin // 10) * 4, (pin % 10) * 3            # function select: 000 = input
            # Read the register ("<I" = 32-bit number)
            v = struct.unpack_from("<I", self.m, off)[0]
            # Set the 3 bits of this pin to 000 = input, keep all others
            struct.pack_into("<I", self.m, off, v & ~(7 << sh))
            # Which register and bits set its pull-up? (16 pins per register, 2 bits each)
            off, sh = PUD_REG0 + (pin // 16) * 4, (pin % 16) * 2  # pull-up
            # Read it
            v = struct.unpack_from("<I", self.m, off)[0]
            # Set the 2 bits to 01 = pull-up on
            struct.pack_into("<I", self.m, off, (v & ~(3 << sh)) | (1 << sh))
        # Ready
        self.ok = True
        # Remember the two times
        self.debounce_s, self.period_s = debounce_s, period_s
        # Start the thread
        threading.Thread(target=self._run, daemon=True).start()

    # ------------------------------------------------------------------------------------------------
    # _levels(): which buttons are pressed right now?
    # ------------------------------------------------------------------------------------------------
    def _levels(self):
        # Read the levels of all pins at once
        v = struct.unpack_from("<I", self.m, GPLEV0)[0]
        # Take the bit of each pin; 0 means pressed, so "not" turns it around
        return {name: not (v >> pin) & 1 for name, pin in self.pins.items()}   # True = pressed

    # ------------------------------------------------------------------------------------------------
    # _run(): the thread. Looks at the pins 100 times per second
    # ------------------------------------------------------------------------------------------------
    def _run(self):
        # Wait 50 ms
        time.sleep(0.05)                         # let the pull-ups settle
        # stable = the accepted state of each button
        stable = self._levels()
        # When each pin changed last
        changed_at = {n: 0.0 for n in self.pins}
        # Levels of the previous look
        raw_prev = dict(stable)
        # For ever:
        while True:
            # current time
            now = time.monotonic()
            # current levels
            raw = self._levels()
            # For each button:
            for n, pressed in raw.items():
                # Different from the last look?
                if pressed != raw_prev[n]:
                    # Then remember the time; it may still bounce
                    changed_at[n] = now
                # The same for at least 30 ms, and different from the accepted state:
                elif pressed != stable[n] and now - changed_at[n] >= self.debounce_s:
                    # accept the new state
                    stable[n] = pressed
                    # Was it pressed (not released)?
                    if pressed:
                        # Put its name into the waiting line
                        self.q.put(n)
            # Remember the levels for the next look
            raw_prev = raw
            # Wait 10 ms
            time.sleep(self.period_s)

    # ------------------------------------------------------------------------------------------------
    # events(): the main loop takes the pressed buttons from here
    # ------------------------------------------------------------------------------------------------
    def events(self):
        """Button names pressed since the last call."""
        # Result list
        out = []
        # Repeat:
        while True:
            # Try ...
            try:
                # ... to take the next name, without waiting
                out.append(self.q.get_nowait())
            # Nothing left:
            except queue.Empty:
                # return the list
                return out


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # Start watching
    b = Buttons()
    # Tell the user what to do
    print("press the buttons (Ctrl+C to stop):", b.pins, flush=True)
    # Until Ctrl+C:
    try:
        # for ever:
        while True:
            # each pressed button:
            for e in b.events():
                # print the time and the name
                print(time.strftime("%H:%M:%S"), e, flush=True)
            # Wait 50 ms
            time.sleep(0.05)
    # Ctrl+C:
    except KeyboardInterrupt:
        # just end
        pass
