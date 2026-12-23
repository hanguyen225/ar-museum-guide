#!/usr/bin/env bash
# Start the screen app at boot (from cron @reboot) and keep it running.
# Default app: camera viewport. Override with: APP=ar_tft (AR only) or APP=guide_tft (full guide:
# AR + exhibit models + narration on the 3.5 mm jack + buttons) scripts/display_start.sh
cd "$(dirname "$0")/.." || exit 1
APP="${APP:-viewport}"
mkdir -p logs
echo $$ > /tmp/ar-display.pid
while true; do
    echo "$(date '+%F %T') starting $APP" >> logs/display.log
    python3 "renderer/$APP.py" --seconds 0 >> logs/display.log 2>&1
    echo "$(date '+%F %T') $APP exited ($?), restarting in 2 s" >> logs/display.log
    sleep 2
done
