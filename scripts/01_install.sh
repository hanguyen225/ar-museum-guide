#!/usr/bin/env bash
# ====================================================================================================
# FILE: scripts/01_install.sh  -  installs all programs and libraries that the guide needs (run once on a new Pi)
# ====================================================================================================
# Step 1: install the libraries (needs sudo, run it yourself on the Pi). Safe to run again.
# Also needed once: SPI on (`dtparam=spi=on` in /boot/firmware/config.txt, or raspi-config -> Interface -> SPI), then reboot.
# Stop at the first error
set -e
# Get the newest list of packages
sudo apt-get update
# Install: OpenCV, numpy, camera library, audio decoder (av), SPI library, ffmpeg, sound programs (aplay)
sudo apt-get install -y python3-opencv python3-numpy python3-picamera2 python3-av python3-spidev ffmpeg alsa-utils
# Test: can Python load all of them? Print the versions.
python3 -c "import cv2, numpy, picamera2, av, spidev; print('OpenCV', cv2.__version__, '| ArucoDetector:', hasattr(cv2.aruco, 'ArucoDetector'))"
# Is the connection for the small screen (SPI) switched on in the settings of the Pi?
grep -q '^dtparam=spi=on' /boot/firmware/config.txt && echo "SPI: on" || echo "SPI: OFF - add dtparam=spi=on to /boot/firmware/config.txt and reboot"
