#!/usr/bin/env bash
# ====================================================================================================
# FILE: scripts/display_start.sh  -  STARTS THE GUIDE, and starts it again if it ever stops
# The Pi runs this file by itself after switching on (line "@reboot" in the list of the program cron).
# ====================================================================================================
# Start the screen app at boot (from cron @reboot) and keep it running.
# Default app: AR view (camera + markers + 3D exhibits). Plain camera: APP=viewport scripts/display_start.sh
# Go to the project folder (the folder above this file); stop if that does not work
cd "$(dirname "$0")/.." || exit 1
# Which program? ar_tft (= the guide), unless APP was given
APP="${APP:-ar_tft}"
# Screen SPI clock. Tested on our module (2026-12-23): 55.6-83.4 MHz show a picture, 50 MHz and slower show WHITE,
# and 83.4 MHz (the top) got noisy. 62.5 MHz (core 500 / 8) is the middle of the working range: ~20 ms per frame,
# fine for the 30 fps AR view. The 60 fps viewport keeps 83.4 MHz.
# Override: TFT_SPI_HZ=62500000 scripts/display_start.sh
# For the guide: speed of the screen connection 62.5 MHz, unless TFT_SPI_HZ was given
if [ "$APP" = ar_tft ]; then export TFT_SPI_HZ="${TFT_SPI_HZ:-62500000}"; fi
# Folder for the log file
mkdir -p logs
# Write our process number into a file, so that display_stop.sh can find us
echo $$ > /tmp/ar-display.pid
# For ever:
while true; do
    # write the time and the program name into the log
    echo "$(date '+%F %T') starting $APP (SPI ${TFT_SPI_HZ:-83400000} Hz)" >> logs/display.log
    # run the program; "--seconds 0" = without a time limit; everything it prints goes into the log
    python3 "renderer/$APP.py" --seconds 0 >> logs/display.log 2>&1
    # it ended (crash or stop): write that into the log
    echo "$(date '+%F %T') $APP exited ($?), restarting in 2 s" >> logs/display.log
    # wait 2 seconds
    sleep 2
# and start it again
done
