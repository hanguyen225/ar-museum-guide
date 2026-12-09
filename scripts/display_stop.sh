#!/usr/bin/env bash
# Stop the boot screen app (needed before running another camera/screen test).
[ -f /tmp/ar-display.pid ] && kill "$(cat /tmp/ar-display.pid)" 2>/dev/null
pkill -f '^python3 renderer/' 2>/dev/null
rm -f /tmp/ar-display.pid
echo "display app stopped"
