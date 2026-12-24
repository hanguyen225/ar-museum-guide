#!/usr/bin/env bash
# ====================================================================================================
# FILE: scripts/set_performance.sh  -  keeps the processor at full speed (run once with sudo)
# ====================================================================================================
# Keep the CPU at full clock (no power-saving clock drops), now and at every boot. Run once with sudo.
# Why: at low load the default governor drops to 600-1100 MHz and the SPI screen loop slows from 60 to 40 fps.
# Undo: sudo rm /etc/systemd/system/cpu-performance.service && sudo reboot
# Stop at the first error
set -e
# Are we the administrator (user number 0)? If not, say how to do it and stop
[ "$(id -u)" = 0 ] || { echo "run with sudo: sudo bash $0"; exit 1; }
# Write a small system service into a file. The text goes up to the line UNIT:
#   [Unit]      Description   what it is
#   [Service]   oneshot       run once, then finished
#               ExecStart     write the word "performance" into the speed setting of each processor core
#   [Install]   WantedBy      start it at every normal start of the Pi
cat > /etc/systemd/system/cpu-performance.service <<UNIT
[Unit]
Description=CPU governor performance (AR museum guide screen speed)
[Service]
Type=oneshot
ExecStart=/bin/sh -c 'for c in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do echo performance > \$c; done'
[Install]
WantedBy=multi-user.target
UNIT
# Tell the system that there is a new service
systemctl daemon-reload
# Switch it on for every start, and run it now
systemctl enable --now cpu-performance.service
# Show the setting and the clock speed
echo "governor now: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor), clock $(( $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq) / 1000 )) MHz"
