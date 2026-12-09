#!/usr/bin/env bash
# Step 0: read-only check of the Pi. Changes nothing.
s() { echo; echo "=== $1"; }
s "OS";        cat /etc/os-release | grep -E 'PRETTY_NAME|VERSION_CODENAME'; uname -a
s "Model";     tr -d '\0' < /proc/device-tree/model; echo; free -h | head -2
s "Disk";      df -h / | tail -1
s "Temp";      vcgencmd measure_temp 2>/dev/null || echo "vcgencmd n/a"
s "Camera";    (rpicam-hello --list-cameras || libcamera-hello --list-cameras) 2>&1 | head -20; ls /dev/video* 2>/dev/null | head
s "Python";    python3 --version
python3 - <<'EOF'
for m in ("cv2", "numpy", "picamera2", "moderngl", "pygame", "OpenGL", "av"):
    try:
        mod = __import__(m)
        extra = ""
        if m == "cv2":
            extra = " aruco=" + str(hasattr(mod, "aruco")) + " ArucoDetector=" + str(hasattr(getattr(mod, "aruco", None), "ArucoDetector"))
        print(f"{m:10s} OK  {getattr(mod, '__version__', '')}{extra}")
    except Exception as e:
        print(f"{m:10s} MISSING ({type(e).__name__})")
EOF
s "GPU / GL";  (eglinfo -B 2>/dev/null || glxinfo -B 2>/dev/null) | grep -iE 'renderer|version' | head -6 || echo "eglinfo/glxinfo not installed"
s "Display";   echo "XDG_SESSION_TYPE=$XDG_SESSION_TYPE"; ls /sys/class/drm/ | grep -E 'card.-' ; for f in /sys/class/drm/card*-*/status; do echo "$f: $(cat $f)"; done 2>/dev/null
s "I2C/SPI";   ls /dev/i2c-* /dev/spidev* 2>/dev/null
s "Audio";     aplay -l 2>&1 | grep -E '^card' ; command -v ffmpeg gst-launch-1.0
