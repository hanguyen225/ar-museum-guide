#!/usr/bin/env python3
# ====================================================================================================
# FILE: scripts/tft_probe.py  -  checks the wires of the small screen by asking its chip for its status
#
# Normally we only send to the screen. Here we also listen on the wire MISO. We switch every pin by hand ("bit-bang")
# instead of using the SPI hardware. Needed only when the screen stays dark. Stop the guide before using it.
# ====================================================================================================
"""Wiring check for the ILI9341 TFT: ask the chip for its status over MISO.

Bit-bangs the SPI pins through /dev/gpiomem (no sudo, no rewiring), then puts
them back into SPI mode. MISO gets a pull-up first, so:
  all 0xFF  -> nothing drives MISO: chip has no power / SDO not wired / CS or SCK wrong
  real data -> the chip is alive and talking (power, CS, SCK, MOSI, DC, MISO OK)
"""
# mmap: maps a device or file into memory so it can be used like an array
import mmap
# os: files, folders, paths and environment variables
import os
# struct: packs numbers into raw bytes and back
import struct
# subprocess: starts other programs (aplay, ffmpeg, ...) and reads what they print
import subprocess
# time: clocks and waiting
import time

# sys: things about the running Python itself (program arguments, import path, exit)
import sys
# GPIO numbers of the six wires; --swapped tries exchanged wires for CS and MISO
CS, MISO, MOSI, SCK, DC, RST = (9, 8, 10, 11, 24, 25) if "--swapped" in sys.argv else (8, 9, 10, 11, 24, 25)
# Open the GPIO registers of the Pi
fd = os.open("/dev/gpiomem", os.O_RDWR | os.O_SYNC)
# Use them like an array in memory
m = mmap.mmap(fd, 4096)


# ----------------------------------------------------------------------------------------------------
# FUNCTION rd(off): reads the register at the position off
# ----------------------------------------------------------------------------------------------------
def rd(off):
    # One 32-bit number
    return struct.unpack_from("<I", m, off)[0]


# ----------------------------------------------------------------------------------------------------
# FUNCTION wr(off, v): writes the value v into the register at the position off
# ----------------------------------------------------------------------------------------------------
def wr(off, v):
    # One 32-bit number
    struct.pack_into("<I", m, off, v)


# ----------------------------------------------------------------------------------------------------
# FUNCTION fsel(pin, mode): what a pin is used for: 0 = input, 1 = output
# ----------------------------------------------------------------------------------------------------
def fsel(pin, mode):
    # Every register is responsible for 10 pins
    off = (pin // 10) * 4
    # 3 bits per pin
    sh = (pin % 10) * 3
    # Clear these 3 bits and set the new mode
    wr(off, (rd(off) & ~(7 << sh)) | (mode << sh))


# ----------------------------------------------------------------------------------------------------
# FUNCTION setp(pin, v): switches a pin on (1) or off (0)
# ----------------------------------------------------------------------------------------------------
def setp(pin, v):
    # One register switches on, another one switches off
    wr(0x1C if v else 0x28, 1 << pin)


# ----------------------------------------------------------------------------------------------------
# FUNCTION get(pin): reads if a pin is on or off
# ----------------------------------------------------------------------------------------------------
def get(pin):
    # Take the bit of this pin out of the register
    return (rd(0x34) >> pin) & 1


# ----------------------------------------------------------------------------------------------------
# FUNCTION clk_byte(out): sends one byte and receives one byte at the same time
# ----------------------------------------------------------------------------------------------------
def clk_byte(out=0):
    # Received value
    val = 0
    # 8 bits, the highest one first
    for b in range(7, -1, -1):
        # put the bit on the wire MOSI
        setp(MOSI, (out >> b) & 1)
        # clock low
        setp(SCK, 0)
        # wait 2 microseconds
        time.sleep(2e-6)
        # clock high: now the screen reads our bit
        setp(SCK, 1)              # ILI9341 samples MOSI / we sample MISO on the rising edge
        # wait
        time.sleep(2e-6)
        # and we read one bit from the screen
        val = (val << 1) | get(MISO)
    # Clock low again
    setp(SCK, 0)
    # Return the received byte
    return val


# ----------------------------------------------------------------------------------------------------
# FUNCTION command(cmd, nread, dummy_bit): sends a command and reads nread bytes as the answer
# ----------------------------------------------------------------------------------------------------
def command(cmd, nread, dummy_bit=False):
    # CS low: "screen, this is for you"
    setp(CS, 0)
    # DC low: "this is a command"
    setp(DC, 0)
    # Send the command
    clk_byte(cmd)
    # DC high: now data
    setp(DC, 1)
    # Some answers begin after one extra clock:
    if dummy_bit:                 # multi-byte reads have one dummy clock first
        # give this clock
        setp(SCK, 1); time.sleep(2e-6); setp(SCK, 0)
    # Read the answer
    out = [clk_byte(0) for _ in range(nread)]
    # CS high: finished
    setp(CS, 1)
    # Return it
    return out


# THE PROGRAM. Remember how the pins were set
saved = [rd(0), rd(4), rd(8)]
# Pull MISO up a little, so that an unconnected wire reads as 1
subprocess.run(["pinctrl", "set", str(MISO), "pu"], check=True)
# Try:
try:
    # CS is an output
    fsel(CS, 1)                   # output (normally already, but not if wires are swapped)
    # DC is an output
    fsel(DC, 1)
    # RST is an output
    fsel(RST, 1)
    # RST high: the screen is not in reset
    setp(RST, 1)
    # MISO is an input
    fsel(MISO, 0)                 # input
    # MOSI is an output
    fsel(MOSI, 1)                 # output
    # SCK is an output
    fsel(SCK, 1)
    # Start position: not selected, clock low
    setp(CS, 1); setp(SCK, 0)
    # The questions: text, command number, length of the answer, extra clock?
    tests = [
        # Is the screen awake?
        ("0x0A power mode (alive+display on = 0x9C)", 0x0A, 1, False),
        # Colour format
        ("0x0C pixel format (16-bit = 0x05 or 0x55)", 0x0C, 1, False),
        # Orientation
        ("0x0B MADCTL (rotation set by driver)", 0x0B, 1, False),
        # Type of the chip
        ("0x04 display ID (3 bytes)", 0x04, 3, True),
    ]
    # For each question:
    for name, cmd, n, dummy in tests:
        # ask
        r = command(cmd, n, dummy)
        # print the answer as hexadecimal numbers
        print(f"{name:45s} -> " + " ".join(f"0x{x:02X}" for x in r))
# In any case, also after an error:
finally:
    # put the pins back ...
    wr(0, saved[0])
    # ... as they were ...
    wr(4, saved[1])               # restore SPI alt functions on GPIO 9/10/11
    # ... so that the guide can use the screen again
    wr(8, saved[2])
    # Pull MISO down again
    subprocess.run(["pinctrl", "set", str(MISO), "pd"])
    # Show the final state
    print("pins restored:", subprocess.run(["pinctrl", "get", "9-11"], capture_output=True, text=True).stdout.strip())
