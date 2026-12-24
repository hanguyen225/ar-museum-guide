# ====================================================================================================
# FILE: renderer/osd.py  -  the green status bar at the top (fps, temperature, processor load, power)
#
# Linux shows such values as small text files in /sys and /proc. A thread reads them once per second.
# Used by: ar_tft.py, viewport.py
# ====================================================================================================

"""On-screen display: fps, SoC temperature, CPU load + clock, GPU load, throttling flags.

All values come from cheap kernel files, read once a second in a background thread:
  temp      /sys/class/thermal/thermal_zone0/temp
  CPU load  /proc/stat (busy jiffies / total jiffies since last read)
  CPU clock /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq
  GPU load  /sys/bus/platform/devices/fec00000.v3d/gpu_stats (busy ns per queue / elapsed ns)
  throttle  `vcgencmd get_throttled` (bit0 under-voltage now, bit1 freq capped, bit2 throttled, bit3 soft temp limit;
            bits 16-19 = the same events "has happened since boot")
  power     the Pi 4 has NO current or input-voltage sensor (the Pi 5 has one). Available: CPU core voltage
            (`vcgencmd measure_volts core`) and the live under-voltage alarm of the 5 V input
            (/sys/class/hwmon/*rpi_volt*/in0_lcrit_alarm, trips below ~4.63 V).
"""
# glob: finds files by a pattern such as *.png
import glob
# subprocess: starts other programs (aplay, ffmpeg, ...) and reads what they print
import subprocess
# threading: runs several jobs at the same time inside one program
import threading
# time: clocks and waiting
import time

# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2

# File with the working time of the graphics chip
GPU_STATS = "/sys/bus/platform/devices/fec00000.v3d/gpu_stats"


# ----------------------------------------------------------------------------------------------------
# FUNCTION _read(path): content of a small text file, or None if it cannot be read
# ----------------------------------------------------------------------------------------------------
def _read(path):
    # Try ...
    try:
        # ... to open it
        with open(path) as f:
            # and return everything
            return f.read()
    # Not possible:
    except OSError:
        # None
        return None


# ----------------------------------------------------------------------------------------------------
# FUNCTION _cpu_times(): how long the processor has worked since the start
# Out: (busy time, total time)
# ----------------------------------------------------------------------------------------------------
def _cpu_times():
    # First line of /proc/stat: times for different kinds of work
    v = [int(x) for x in _read("/proc/stat").split("\n", 1)[0].split()[1:]]
    # Values 3 and 4 = doing nothing / waiting
    idle = v[3] + v[4]
    # Busy = everything minus idle
    return sum(v) - idle, sum(v)


# ----------------------------------------------------------------------------------------------------
# FUNCTION _gpu_times(): the same for the graphics chip
# ----------------------------------------------------------------------------------------------------
def _gpu_times():
    # Read the file
    txt = _read(GPU_STATS)
    # Not there:
    if not txt:
        # None
        return None
    # Time stamp and sum
    ts, busy = None, 0
    # One line per kind of GPU work (the first line is the heading)
    for line in txt.strip().split("\n")[1:]:
        # Split it at the spaces
        parts = line.split()
        # Is the line complete?
        if len(parts) >= 4:
            # Time stamp of the measurement
            ts = int(parts[1])
            # Add the working time
            busy += int(parts[3])
    # Return both
    return ts, busy


# ----------------------------------------------------------------------------------------------------
# CLASS SysStats: collects the values in the background and draws the bar
# ----------------------------------------------------------------------------------------------------
class SysStats:
    # ------------------------------------------------------------------------------------------------
    # __init__(period): starts the thread; period = seconds between two measurements
    # ------------------------------------------------------------------------------------------------
    def __init__(self, period=1.0):
        # Nothing known yet
        self.temp = self.cpu = self.gpu = self.mhz = None
        # Warning bits of the Pi
        self.throttled = 0
        # Voltage of the processor
        self.vcore = None
        # Is the supply voltage too low at this moment?
        self.low_now = False
        # Find the voltage alarm of the Pi among all sensors
        alarm = [h for h in glob.glob("/sys/class/hwmon/hwmon*") if (_read(h + "/name") or "").strip() == "rpi_volt"]
        # Path of the alarm, or None
        self.alarm_path = alarm[0] + "/in0_lcrit_alarm" if alarm else None
        # Remember the period
        self.period = period
        # Start the thread
        threading.Thread(target=self._run, daemon=True).start()

    # ------------------------------------------------------------------------------------------------
    # _run(): the thread
    # ------------------------------------------------------------------------------------------------
    def _run(self):
        # First measurement; k = counter
        c0, g0, k = _cpu_times(), _gpu_times(), 0
        # For ever:
        while True:
            # Wait one second
            time.sleep(self.period)
            # Temperature in thousandths of a degree
            t = _read("/sys/class/thermal/thermal_zone0/temp")
            # -> degrees
            self.temp = int(t) / 1000 if t else None
            # Clock speed in kHz
            f = _read("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq")
            # -> MHz
            self.mhz = int(f) // 1000 if f else None
            # Processor times now
            c1 = _cpu_times()
            # Has time passed?
            if c1[1] > c0[1]:
                # Load = busy time / total time since the last measurement, in percent
                self.cpu = 100.0 * (c1[0] - c0[0]) / (c1[1] - c0[1])
            # Remember for the next time
            c0 = c1
            # The same for the graphics chip
            g1 = _gpu_times()
            # Both measurements worked?
            if g0 and g1 and g1[0] > g0[0]:
                # Load in percent, at most 100
                self.gpu = min(100.0, 100.0 * (g1[1] - g0[1]) / (g1[0] - g0[0]))
            # Remember for the next time
            g0 = g1
            # If there is a voltage alarm:
            if self.alarm_path:
                # "1" = too low now
                self.low_now = (_read(self.alarm_path) or "0").strip() == "1"
            # Count
            k += 1
            # Every second time:
            if k % 2 == 0:                       # vcgencmd is a process spawn: every 2 s is enough
                # Try ...
                try:
                    # ... to ask the program vcgencmd for the warnings
                    out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=1)
                    # The answer looks like "throttled=0x50005": convert the part after "="
                    self.throttled = int(out.stdout.strip().split("=")[1], 16)
                # Did not work:
                except Exception:
                    # never mind
                    pass
                # Try ...
                try:
                    # ... to ask for the voltage of the processor
                    out = subprocess.run(["vcgencmd", "measure_volts", "core"], capture_output=True, text=True, timeout=1)
                    # The answer looks like "volt=0.9400V"
                    self.vcore = float(out.stdout.strip().split("=")[1].rstrip("V"))
                # Did not work:
                except Exception:
                    # never mind
                    pass

    # ------------------------------------------------------------------------------------------------
    # power_text(): text and colour for the state of the power supply
    # ------------------------------------------------------------------------------------------------
    def power_text(self):
        """(text, BGR colour) describing the supply: red = sagging now, yellow = sagged earlier."""
        # Too low right now (alarm, or bit 0 of the warnings)?
        if self.low_now or self.throttled & 0x1:
            # red warning
            return "PWR LOW <4.63V NOW", (0, 0, 255)
        # Too low some time since the start (bit 16)?
        if self.throttled & 0x10000:
            # yellow
            return "PWR OK (sagged earlier)", (0, 220, 255)
        # Everything fine: green
        return "PWR OK", (0, 255, 0)

    # ------------------------------------------------------------------------------------------------
    # warnings(): list of heat warnings
    # ------------------------------------------------------------------------------------------------
    def warnings(self):
        # Empty list
        w = []
        # Bit 2: the processor was slowed down
        if self.throttled & 0x4:
            # add it
            w.append("THROTTLED")
        # Bit 3: temperature limit
        if self.throttled & 0x8:
            # add it
            w.append("TEMP LIMIT")
        # Return the list
        return w

    # ------------------------------------------------------------------------------------------------
    # draw(img, fps): draws the bar into the picture
    # ------------------------------------------------------------------------------------------------
    def draw(self, img, fps):
        """Draw a one-line status bar on a 320-wide BGR image (in place)."""
        # --------------------------------------------------------------------------------------------
        # INNER FUNCTION f(v, fmt): number as text, or "--" if it is not known yet
        # --------------------------------------------------------------------------------------------
        def f(v, fmt):
            # Choose one of both
            return "--" if v is None else fmt % v
        # First line: fps, temperature, processor load, clock, GPU load
        line = (f"{fps:4.1f}fps  {f(self.temp, '%.0fC')}  CPU {f(self.cpu, '%2.0f%%')} "
                f"{f(self.mhz, '%d')}MHz  GPU {f(self.gpu, '%2.0f%%')}")
        # The bar is 30 pixels high
        h = 30
        # These rows of the picture
        bar = img[:h]
        # Make them dark (35 %)
        bar[:] = (bar * 0.35).astype(bar.dtype)       # darken the strip so the text stays readable
        # 75 degrees or more?
        hot = self.temp is not None and self.temp >= 75
        # Write the first line: green, orange when hot
        cv2.putText(img, line, (4, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 140, 255) if hot else (0, 255, 0), 1,
                    cv2.LINE_AA)
        # Text and colour for the power supply
        ptxt, pcol = self.power_text()
        # Write the voltage of the processor in the second line
        cv2.putText(img, f"Vcore {f(self.vcore, '%.2fV')}", (4, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 255, 0), 1,
                    cv2.LINE_AA)
        # and the state of the power supply
        cv2.putText(img, ptxt, (100, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.38, pcol, 1, cv2.LINE_AA)
        # Heat warnings?
        w = self.warnings()
        # If there are any:
        if w:
            # write them in red below the bar
            cv2.putText(img, " ".join(w), (4, h + 13), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 255), 1, cv2.LINE_AA)
