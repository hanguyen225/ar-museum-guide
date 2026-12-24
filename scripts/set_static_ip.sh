#!/usr/bin/env bash
# ====================================================================================================
# FILE: scripts/set_static_ip.sh  -  gives the Pi network addresses that never change (run once with sudo)
# nmcli = the program that controls the network settings of the Pi.
# ====================================================================================================
# Give the Pi fixed addresses (run once, with sudo):
#   cable (eth0)  -> 192.168.1.252
#   wifi  (wlan0) -> 192.168.1.253
# Asks for the wifi password (typed by you, not shown, not saved in shell history).
# Change the values below if your network is different.
# Stop at the first error
set -e
# Name of the wifi network
WIFI_SSID="${WIFI_SSID:-YOUR_WIFI_NAME}"
# Address for the cable
ETH_IP=192.168.1.252
# Address for the wifi
WIFI_IP=192.168.1.253
# Address of the router
GATEWAY=192.168.1.1
# Name servers (they translate names into addresses): the router, and one from Google as a reserve
DNS="192.168.1.1 8.8.8.8"
# Name of the cable connection in the network settings
ETH_CON="Wired connection 1"
# Name for our wifi connection
WIFI_CON="wifi-static"

# Are we the administrator? If not, say how to do it and stop
[ "$(id -u)" = 0 ] || { echo "run with sudo: sudo bash $0"; exit 1; }

# Ask for the wifi password; -s = it is not shown while typing
read -rsp "Wifi password for \"$WIFI_SSID\": " PSK; echo
# Nothing typed: stop
[ -n "$PSK" ] || { echo "no password given, stopping"; exit 1; }

# 1) wifi: saved profile with a fixed address, starts at boot
# Remove our old wifi setting, if there is one
nmcli con delete "$WIFI_CON" >/dev/null 2>&1 || true
# Create the new one, all in one long command ("\" = continues in the next line): network name, password,
# fixed address with router and name servers, lower priority than the cable (600), connect at every start
nmcli con add type wifi ifname wlan0 con-name "$WIFI_CON" ssid "$WIFI_SSID" \
    wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$PSK" \
    ipv4.method manual ipv4.addresses "$WIFI_IP/24" ipv4.gateway "$GATEWAY" ipv4.dns "$DNS" \
    ipv4.route-metric 600 connection.autoconnect yes >/dev/null
# Forget the password
unset PSK
# Tell the user
echo "wifi profile saved, connecting..."
# Try to connect
if nmcli con up "$WIFI_CON" >/dev/null; then
    # It worked
    echo "wifi OK: $WIFI_IP"
# It did not work:
else
    # say so
    echo "wifi did not connect (wrong password?). Cable setting NOT changed. Run this script again."
    # and stop, the cable setting is still the old one
    exit 1
fi

# 2) cable: fixed address. Applied last, in the background: your ssh session on the old
#    address will freeze; reconnect with: ssh pi@$ETH_IP  (or ssh pi@$WIFI_IP)
# Give the cable connection its fixed address, with a higher priority than wifi (100)
nmcli con mod "$ETH_CON" ipv4.method manual ipv4.addresses "$ETH_IP/24" ipv4.gateway "$GATEWAY" \
    ipv4.dns "$DNS" ipv4.route-metric 100 connection.autoconnect yes
# Tell the user what happens next
echo "cable set to $ETH_IP. Switching now; this ssh window will stop responding (close it)."
# Switch the cable to the new address in the background; "nohup" = continue even if this window is closed
nohup nmcli con up "$ETH_CON" >/dev/null 2>&1 &
# Give it a moment
sleep 1
