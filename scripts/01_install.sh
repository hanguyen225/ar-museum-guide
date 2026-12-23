#!/usr/bin/env bash
# Step 1: install the libraries (needs sudo, run it yourself on the Pi).
set -e
sudo apt-get update
sudo apt-get install -y python3-opencv python3-numpy python3-picamera2 python3-av ffmpeg
# WP3: aplay/amixer for the 3.5 mm jack, espeak-ng for generated narration
sudo apt-get install -y alsa-utils espeak-ng
python3 -c "import cv2, numpy, picamera2, av; print('OpenCV', cv2.__version__, '| ArucoDetector:', hasattr(cv2.aruco, 'ArucoDetector'))"
