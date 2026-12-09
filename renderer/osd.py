"""On-screen display: fps, SoC temperature, CPU load + clock, GPU load, throttling flags.

All values come from cheap kernel files, read once a second in a background thread:
  temp      /sys/class/thermal/thermal_zone0/temp
  CPU load  /proc/stat (busy jiffies / total jiffies since last read)
  CPU clock /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq
  GPU load  /sys/bus/platform/devices/fec00000.v3d/gpu_stats (busy ns per queue / elapsed ns)
  throttle  `vcgencmd get_throttled` (bit0 under-voltage now, bit1 freq capped, bit2 throttled, bit3 soft temp limit)
"""
import subprocess
import threading
import time

import cv2

GPU_STATS = "/sys/bus/platform/devices/fec00000.v3d/gpu_stats"


def _read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


def _cpu_times():
    v = [int(x) for x in _read("/proc/stat").split("\n", 1)[0].split()[1:]]
    idle = v[3] + v[4]
    return sum(v) - idle, sum(v)


def _gpu_times():
    txt = _read(GPU_STATS)
    if not txt:
        return None
    ts, busy = None, 0
    for line in txt.strip().split("\n")[1:]:
        parts = line.split()
        if len(parts) >= 4:
            ts = int(parts[1])
            busy += int(parts[3])
    return ts, busy


class SysStats:
    def __init__(self, period=1.0):
        self.temp = self.cpu = self.gpu = self.mhz = None
        self.throttled = 0
        self.period = period
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        c0, g0, k = _cpu_times(), _gpu_times(), 0
        while True:
            time.sleep(self.period)
            t = _read("/sys/class/thermal/thermal_zone0/temp")
            self.temp = int(t) / 1000 if t else None
            f = _read("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq")
            self.mhz = int(f) // 1000 if f else None
            c1 = _cpu_times()
            if c1[1] > c0[1]:
                self.cpu = 100.0 * (c1[0] - c0[0]) / (c1[1] - c0[1])
            c0 = c1
            g1 = _gpu_times()
            if g0 and g1 and g1[0] > g0[0]:
                self.gpu = min(100.0, 100.0 * (g1[1] - g0[1]) / (g1[0] - g0[0]))
            g0 = g1
            k += 1
            if k % 2 == 0:                       # vcgencmd is a process spawn: every 2 s is enough
                try:
                    out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=1)
                    self.throttled = int(out.stdout.strip().split("=")[1], 16)
                except Exception:
                    pass

    def warnings(self):
        w = []
        if self.throttled & 0x1:
            w.append("UNDER-VOLT")
        if self.throttled & 0x4:
            w.append("THROTTLED")
        if self.throttled & 0x8:
            w.append("TEMP LIMIT")
        return w

    def draw(self, img, fps):
        """Draw a one-line status bar on a 320-wide BGR image (in place)."""
        def f(v, fmt):
            return "--" if v is None else fmt % v
        line = (f"{fps:4.1f}fps  {f(self.temp, '%.0fC')}  CPU {f(self.cpu, '%2.0f%%')} "
                f"{f(self.mhz, '%d')}MHz  GPU {f(self.gpu, '%2.0f%%')}")
        h = 16
        bar = img[:h]
        bar[:] = (bar * 0.35).astype(bar.dtype)       # darken the strip so the text stays readable
        hot = self.temp is not None and self.temp >= 75
        cv2.putText(img, line, (4, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 140, 255) if hot else (0, 255, 0), 1,
                    cv2.LINE_AA)
        w = self.warnings()
        if w:
            cv2.putText(img, " ".join(w), (4, h + 13), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 255), 1, cv2.LINE_AA)
