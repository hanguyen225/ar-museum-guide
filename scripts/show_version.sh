#!/usr/bin/env bash
# ====================================================================================================
# FILE: scripts/show_version.sh  -  switches between the version from the final report and our newer version
# ====================================================================================================
# Choose which version of the guide the screen shows until the next restart of the Pi.
#   scripts/show_version.sh report   the version described in the final report (3 exhibits, ~/teammate-wp3)
#   scripts/show_version.sh new      our newer version (13 exhibits, 30 fps); this one also starts at boot
# Sound level for "report": VOLUME=0.5 scripts/show_version.sh report   (0 to 1, default 0.3)
# The project folder (the folder above this file)
HERE="$(cd "$(dirname "$0")/.." && pwd)"
# Folder with the version from the report
REPORT="$HOME/teammate-wp3"
# What was typed after the name of this script?
case "$1" in
    # "report":
    report)
        # is that version there? If not, stop
        [ -f "$REPORT/renderer/guide_tft.py" ] || { echo "not found: $REPORT/renderer/guide_tft.py"; exit 1; }
        # stop the running guide
        "$HERE/scripts/display_stop.sh"; sleep 1
        # go to that folder
        cd "$REPORT" || exit 1
        # start it in the background, so that it continues after we log out: volume 0.3 unless VOLUME was given,
        # with our camera calibration; messages go into a log file
        setsid nohup python3 renderer/guide_tft.py --volume "${VOLUME:-0.3}" --camera "$HERE/calib/camera.yaml" \
            > /tmp/report-guide.log 2>&1 < /dev/null &
        # tell the user
        echo "starting the version from the report, about 10 seconds (log: /tmp/report-guide.log)" ;;
    # "new":
    new)
        # stop the running guide
        "$HERE/scripts/display_stop.sh"; sleep 1
        # start our version in the background
        setsid nohup "$HERE/scripts/display_start.sh" > /dev/null 2>&1 < /dev/null &
        # tell the user
        echo "starting the newer version, about 10 seconds" ;;
    # Anything else: show how to use it
    *)  echo "use: $0 report|new"; exit 1 ;;
esac
