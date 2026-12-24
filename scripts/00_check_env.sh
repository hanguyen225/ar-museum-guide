#!/usr/bin/env bash
# ====================================================================================================
# FILE: scripts/00_check_env.sh  -  shows what the Pi has: system, camera, Python packages, GPU, screen, sound
# It only reads, it changes nothing. Start it on the Pi:  bash scripts/00_check_env.sh
# Shell words: "|" gives the output of one program to the next one, "2>/dev/null" throws error messages away,
# "||" means "if that failed, do this instead", "grep" shows only the matching lines, "head -N" only the first N lines.
# ====================================================================================================
# Step 0: read-only check of the Pi. Changes nothing.
# Function s: prints an empty line and a heading
s() { echo; echo "=== $1"; }
# Name and version of the system, and the kernel
s "OS";        cat /etc/os-release | grep -E 'PRETTY_NAME|VERSION_CODENAME'; uname -a
# Which Raspberry Pi is it, and how much memory does it have?
s "Model";     tr -d '\0' < /proc/device-tree/model; echo; free -h | head -2
# Free space on the SD card
s "Disk";      df -h / | tail -1
# Temperature of the processor
s "Temp";      vcgencmd measure_temp 2>/dev/null || echo "vcgencmd n/a"
# Is a camera connected? (the program has two names, depending on the version)
s "Camera";    (rpicam-hello --list-cameras || libcamera-hello --list-cameras) 2>&1 | head -20; ls /dev/video* 2>/dev/null | head
# Version of Python
s "Python";    python3 --version
# Start a small Python program; it is written here, up to the line EOF
python3 - <<'EOF'
# For each package that is interesting for us:
for m in ("cv2", "numpy", "picamera2", "moderngl", "pygame", "OpenGL", "av"):
    # try ...
    try:
        # ... to load it
        mod = __import__(m)
        # no extra text
        extra = ""
        # For OpenCV:
        if m == "cv2":
            # does it have the marker functions?
            extra = " aruco=" + str(hasattr(mod, "aruco")) + " ArucoDetector=" + str(hasattr(getattr(mod, "aruco", None), "ArucoDetector"))
        # print the name, "OK" and the version
        print(f"{m:10s} OK  {getattr(mod, '__version__', '')}{extra}")
    # Not possible to load it:
    except Exception as e:
        # print "MISSING"
        print(f"{m:10s} MISSING ({type(e).__name__})")
EOF
# Name and version of the graphics chip
s "GPU / GL";  (eglinfo -B 2>/dev/null || glxinfo -B 2>/dev/null) | grep -iE 'renderer|version' | head -6 || echo "eglinfo/glxinfo not installed"
# Which monitor connectors are there, and is something plugged in?
s "Display";   echo "XDG_SESSION_TYPE=$XDG_SESSION_TYPE"; ls /sys/class/drm/ | grep -E 'card.-' ; for f in /sys/class/drm/card*-*/status; do echo "$f: $(cat $f)"; done 2>/dev/null
# Are the connections for the small screen (SPI) and for I2C switched on?
s "I2C/SPI";   ls /dev/i2c-* /dev/spidev* 2>/dev/null
# Sound cards, and are the sound programs installed?
s "Audio";     aplay -l 2>&1 | grep -E '^card' ; command -v ffmpeg gst-launch-1.0
