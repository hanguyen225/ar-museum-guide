#!/usr/bin/env bash
# ====================================================================================================
# FILE: scripts/display_stop.sh  -  stops the guide until the next start
# ====================================================================================================
# Stop the boot screen app (needed before running another camera/screen test).
# First stop display_start.sh (otherwise it would start the guide again); its number is in this file
[ -f /tmp/ar-display.pid ] && kill "$(cat /tmp/ar-display.pid)" 2>/dev/null
# Then stop the running Python program
pkill -f '^python3 renderer/' 2>/dev/null
# Remove the file with the number
rm -f /tmp/ar-display.pid
# Tell the user
echo "display app stopped"
