#!/usr/bin/env python3
"""Wiring check for the ILI9341 TFT: ask the chip for its status over MISO.

Bit-bangs the SPI pins through /dev/gpiomem (no sudo, no rewiring), then puts
them back into SPI mode. MISO gets a pull-up first, so:
  all 0xFF  -> nothing drives MISO: chip has no power / SDO not wired / CS or SCK wrong
  real data -> the chip is alive and talking (power, CS, SCK, MOSI, DC, MISO OK)
"""
import mmap
import os
import struct
import subprocess
import time

import sys
CS, MISO, MOSI, SCK, DC, RST = (9, 8, 10, 11, 24, 25) if "--swapped" in sys.argv else (8, 9, 10, 11, 24, 25)
fd = os.open("/dev/gpiomem", os.O_RDWR | os.O_SYNC)
m = mmap.mmap(fd, 4096)


def rd(off):
    return struct.unpack_from("<I", m, off)[0]


def wr(off, v):
    struct.pack_into("<I", m, off, v)


def fsel(pin, mode):
    off = (pin // 10) * 4
    sh = (pin % 10) * 3
    wr(off, (rd(off) & ~(7 << sh)) | (mode << sh))


def setp(pin, v):
    wr(0x1C if v else 0x28, 1 << pin)


def get(pin):
    return (rd(0x34) >> pin) & 1


def clk_byte(out=0):
    val = 0
    for b in range(7, -1, -1):
        setp(MOSI, (out >> b) & 1)
        setp(SCK, 0)
        time.sleep(2e-6)
        setp(SCK, 1)              # ILI9341 samples MOSI / we sample MISO on the rising edge
        time.sleep(2e-6)
        val = (val << 1) | get(MISO)
    setp(SCK, 0)
    return val


def command(cmd, nread, dummy_bit=False):
    setp(CS, 0)
    setp(DC, 0)
    clk_byte(cmd)
    setp(DC, 1)
    if dummy_bit:                 # multi-byte reads have one dummy clock first
        setp(SCK, 1); time.sleep(2e-6); setp(SCK, 0)
    out = [clk_byte(0) for _ in range(nread)]
    setp(CS, 1)
    return out


saved = [rd(0), rd(4), rd(8)]
subprocess.run(["pinctrl", "set", str(MISO), "pu"], check=True)
try:
    fsel(CS, 1)                   # output (normally already, but not if wires are swapped)
    fsel(DC, 1)
    fsel(RST, 1)
    setp(RST, 1)
    fsel(MISO, 0)                 # input
    fsel(MOSI, 1)                 # output
    fsel(SCK, 1)
    setp(CS, 1); setp(SCK, 0)
    tests = [
        ("0x0A power mode (alive+display on = 0x9C)", 0x0A, 1, False),
        ("0x0C pixel format (16-bit = 0x05 or 0x55)", 0x0C, 1, False),
        ("0x0B MADCTL (rotation set by driver)", 0x0B, 1, False),
        ("0x04 display ID (3 bytes)", 0x04, 3, True),
    ]
    for name, cmd, n, dummy in tests:
        r = command(cmd, n, dummy)
        print(f"{name:45s} -> " + " ".join(f"0x{x:02X}" for x in r))
finally:
    wr(0, saved[0])
    wr(4, saved[1])               # restore SPI alt functions on GPIO 9/10/11
    wr(8, saved[2])
    subprocess.run(["pinctrl", "set", str(MISO), "pd"])
    print("pins restored:", subprocess.run(["pinctrl", "get", "9-11"], capture_output=True, text=True).stdout.strip())
