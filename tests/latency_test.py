#!/usr/bin/env python3
# ====================================================================================================
# FILE: tests/latency_test.py  -  HOW FAST DOES THE GUIDE REACT? Runs on a PC, the Pi camera looks at the PC monitor
#
# 1. The PC shows a marker and remembers the time.  2. The guide on the Pi writes into its log when it saw the marker.
# 3. The difference is the reaction time. The clocks of the PC and the Pi are not the same, so the program first
#    measures the difference between both clocks.
# ====================================================================================================
"""Marker-to-detection latency, measured with the marker on a PC monitor (run on the PC).

  python tests/latency_test.py --pi 192.168.1.253 --trials 8

1. starts a tiny UDP time server on the Pi (over ssh) and measures the PC<->Pi clock offset
   (best of 30 round trips; error <= half the best round trip, printed)
2. shows a blank screen, then a marker, several times, noting the PC time each marker went up
3. reads "[marker] #id appeared epoch T" from the running guide's log on the Pi
latency = Pi time the guide's main loop first had the pose - PC time the marker was drawn
It includes the monitor's own delay (one refresh + panel response), camera exposure, ISP,
detection + pose, hand-over to the main loop. It does not include the TFT output (~15 ms more).
"""
# argparse: reads the options typed after the program name, such as --seconds 30
import argparse
# socket: network connections
import socket
# statistics: median, mean, ...
import statistics
# subprocess: starts other programs (aplay, ffmpeg, ...) and reads what they print
import subprocess
# time: clocks and waiting
import time

# cv2: OpenCV, the image library (markers, resizing, drawing text, saving pictures)
import cv2
# numpy: fast arrays and matrix mathematics; everybody shortens it to np
import numpy as np

# A tiny program for the Pi, as text: it answers every network packet with its current time
SERVER = ("import socket,time\ns=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.bind(('',9999));s.settimeout(90)\n"
          "while True:\n d,a=s.recvfrom(64);s.sendto(repr(time.time()).encode(),a)\n")


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Options:
    ap = argparse.ArgumentParser()
    # address of the Pi
    ap.add_argument("--pi", default="192.168.1.253")
    # number of measurements
    ap.add_argument("--trials", type=int, default=8)
    # marker IDs to show
    ap.add_argument("--ids", default="10,11,12")
    # log file of the guide on the Pi
    ap.add_argument("--log", default="~/ar-museum-guide/logs/display.log")
    # Read the options
    a = ap.parse_args()
    # The IDs as numbers
    ids = [int(x) for x in a.ids.split(",")]

    # Start Python on the Pi over ssh, for at most 120 seconds
    srv = subprocess.Popen(["ssh", f"pi@{a.pi}", "timeout 120 python3 -c \"$(cat)\""], stdin=subprocess.PIPE)
    # Send it the tiny program
    srv.stdin.write(SERVER.encode()); srv.stdin.close()
    # Wait until it runs
    time.sleep(2)
    # Network connection of the type UDP (single packets), wait at most 0.5 seconds for an answer
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.settimeout(0.5)
    # Best measurement so far
    best = None
    # 30 times:
    for _ in range(30):
        # remember the time and ask the Pi for its time
        t0 = time.time(); u.sendto(b"t", (a.pi, 9999))
        # try ...
        try:
            # ... to receive the answer
            d, _ = u.recvfrom(64)
        # no answer:
        except socket.timeout:
            # next try
            continue
        # Time of the answer
        t1 = time.time()
        # Travel time there and back; clock difference = time of the Pi - middle of our two times
        rtt, off = t1 - t0, float(d) - (t0 + t1) / 2
        # The shortest travel time is the most exact measurement
        if best is None or rtt < best[0]:
            # remember it
            best = (rtt, off)
        # Short pause
        time.sleep(0.05)
    # Take the best one
    rtt, off = best
    # Print it
    print(f"clock offset Pi-PC {off * 1000:+.1f} ms (best round trip {rtt * 1000:.1f} ms -> +-{rtt * 500:.1f} ms)")

    # Our marker family
    dic = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_6X6_250)
    # Name of the window
    win = "latency"
    # Create the window
    cv2.namedWindow(win, cv2.WND_PROP_FULLSCREEN)
    # Full screen
    cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    # In front of all other windows
    cv2.setWindowProperty(win, cv2.WND_PROP_TOPMOST, 1)
    # A white picture
    blank = np.full((1080, 1920), 255, np.uint8)
    # List: which marker was shown when
    shown = []
    # For every measurement:
    for k in range(a.trials):
        # next ID
        i = ids[k % len(ids)]
        # copy of the white picture
        img = blank.copy()
        # draw the marker in the middle, 648 pixels wide
        img[216:864, 636:1284] = cv2.aruco.generateImageMarker(dic, i, 648, borderBits=1)
        # for 2.5 seconds
        t_end = time.time() + 2.5
        # ...
        while time.time() < t_end:
            # show only white
            cv2.imshow(win, blank); cv2.waitKey(20)
        # Now show the marker
        cv2.imshow(win, img); cv2.waitKey(1)
        # and remember the time
        shown.append((i, time.time()))
        # For 2.5 seconds
        t_end = time.time() + 2.5
        # ...
        while time.time() < t_end:
            # keep showing it
            cv2.imshow(win, img); cv2.waitKey(20)
    # Close the window
    cv2.destroyAllWindows()

    # Read the lines "[marker]" from the log of the guide, over ssh
    log = subprocess.run(["ssh", f"pi@{a.pi}", f"grep -a '\\[marker\\]' {a.log} | tail -200"],
                         capture_output=True, text=True).stdout
    # List: which marker was seen when
    seen = []
    # For every line:
    for line in log.splitlines():
        # split it at the spaces
        p = line.split()
        # marker ID and time, converted to the clock of the PC
        seen.append((int(p[1][1:]), float(p[-1]) - off))
    # List of the reaction times
    lat = []
    # For every shown marker:
    for i, t in shown:
        # when was it seen after that?
        after = [s for j, s in seen if j == i and t - 0.2 < s < t + 2.0]
        # If it was seen:
        if after:
            # reaction time = first time seen - time shown
            lat.append(min(after) - t)
            # print it
            print(f"marker {i}: {1000 * lat[-1]:6.0f} ms")
        # Otherwise:
        else:
            # say so
            print(f"marker {i}: not seen")
    # If there are results:
    if lat:
        # print the median, the shortest and the longest time
        print(f"\nmarker -> pose in the guide: median {1000 * statistics.median(lat):.0f} ms, "
              f"min {1000 * min(lat):.0f}, max {1000 * max(lat):.0f} ms over {len(lat)} trials")
    # Stop the program on the Pi
    srv.terminate()


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
