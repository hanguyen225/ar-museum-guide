#!/usr/bin/env python3
# ====================================================================================================
# FILE: systemc-model/make_charts.py  -  draws the two charts of the simulation results as SVG files
# SVG = a picture described as text: <line>, <circle>, <text>, ... Browsers can show it.
# ====================================================================================================
"""results/results.json -> results/spi_clock.svg and results/audio_pipe.svg (plain SVG, no libraries needed).

  python make_charts.py
For a PNG, open the SVG in a browser or use headless Edge (see README.md).
"""
# json: reads and writes JSON text (the manifest.json files)
import json
# os: files, folders, paths and environment variables
import os

# Folder of this file
HERE = os.path.dirname(os.path.abspath(__file__))
# Colours: dark text, grey text, grid lines, blue, orange
INK, INK2, GRID, BLUE, ORANGE = "#191919", "#666666", "#e7e7e7", "#257de0", "#f47230"
# Size of the picture, and margins left, right, top, bottom
W, H, L, R, T, B = 760, 440, 64, 128, 92, 62          # canvas and plot margins


# ----------------------------------------------------------------------------------------------------
# FUNCTION text(x, y, s, ...): one piece of text at a position
# ----------------------------------------------------------------------------------------------------
def text(x, y, s, size=12, color=INK2, anchor="start", weight=400):
    # Replace characters that have a meaning in SVG
    s = str(s).replace("&", "&amp;").replace("<", "&lt;")
    # Return the SVG command
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" text-anchor="{anchor}" '
            f'font-weight="{weight}">{s}</text>')


# ----------------------------------------------------------------------------------------------------
# FUNCTION frame(title, sub, ymax, step, ylab): title, grid lines and numbers at the left side
# ----------------------------------------------------------------------------------------------------
def frame(title, sub, ymax, step, ylab):
    # y(v): value -> height in the picture (0 is at the bottom)
    y = lambda v: H - B - v / ymax * (H - T - B)  # noqa: E731
    # Start of the picture, white background
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
         f'font-family="Segoe UI, Arial, sans-serif"><rect width="{W}" height="{H}" fill="#ffffff"/>',
         # Title and second line
         text(L - 44, 28, title, 17, INK, weight=600), text(L - 44, 48, sub, 12.5)]
    # Start at 0
    v = 0
    # Up to the biggest value:
    while v <= ymax + 1e-9:
        # grid line
        o.append(f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{GRID}"/>')
        # its number
        o.append(text(L - 8, y(v) + 4, f"{v:g}", anchor="end"))
        # next one
        v += step
    # Name of the axis
    o.append(text(L - 44, T - 14, ylab))
    # Return the drawing and the function y
    return o, y


# ----------------------------------------------------------------------------------------------------
# FUNCTION spi_chart(rows): chart 1: pictures per second for different speeds of the screen connection
# ----------------------------------------------------------------------------------------------------
def spi_chart(rows):
    # Title and grid
    o, y = frame("Screen frame rate for each SPI clock", "SystemC model, 0 markers, 320x240 at 16 bit per pixel",
                 60, 10, "Frames per second on the screen")
    # Range of the speeds
    lo, hi = 38, 128
    # x(m): speed -> position from the left
    x = lambda m: L + (m - lo) / (hi - lo) * (W - L - R)  # noqa: E731
    # For every speed:
    for m in sorted({r["mhz"] for r in rows}):
        # write its number below
        o.append(text(x(m), H - B + 18, f"{m:.1f}".rstrip("0").rstrip("."), anchor="middle"))
    # Name of the axis
    o.append(text((L + W - R) / 2, H - B + 42, "SPI clock (MHz)", anchor="middle"))
    # Dashed line: below this speed the real screen stays white
    o.append(f'<line x1="{x(52.8):.1f}" x2="{x(52.8):.1f}" y1="{T}" y2="{H - B}" stroke="{INK2}" stroke-width="1.5" '
             'stroke-dasharray="6 4"/>')
    # Text beside it, line 1
    o.append(text(x(52.8) - 6, H - B - 26, "real panel stays", anchor="end"))
    # line 2
    o.append(text(x(52.8) - 6, H - B - 11, "white at 50 and below", anchor="end"))
    # Two lines: camera with 60 and with 30 pictures per second
    for cap, col in ((60, ORANGE), (30, BLUE)):
        # their points
        pts = [(x(r["mhz"]), y(r["fps"])) for r in rows if r["cap"] == cap]
        # draw the line
        o.append(f'<polyline fill="none" stroke="{col}" stroke-width="2" stroke-linejoin="round" points="'
                 + " ".join(f"{a:.1f},{b:.1f}" for a, b in pts) + '"/>')
        # draw the points
        o += [f'<circle cx="{a:.1f}" cy="{b:.1f}" r="5" fill="{col}" stroke="#ffffff" stroke-width="2"/>' for a, b in pts]
        # last point
        last = [r for r in rows if r["cap"] == cap][-1]
        # name at the end of the line
        o.append(text(pts[-1][0] + 12, pts[-1][1] - 2, f"{cap} fps camera", color=INK, weight=600))
        # and its value
        o.append(text(pts[-1][0] + 12, pts[-1][1] + 14, f"{last['fps']:.0f} fps shown"))
    # Return the finished picture
    return "\n".join(o + ["</svg>"])


# ----------------------------------------------------------------------------------------------------
# FUNCTION bar(x, w, y0, y1, col): a bar with round corners at the top
# ----------------------------------------------------------------------------------------------------
def bar(x, w, y0, y1, col):
    # Height and radius
    h, r = y0 - y1, min(4, max(0, (y0 - y1) / 2))
    # Draw it as a path; nothing if the height is 0
    return (f'<path d="M{x:.1f} {y0:.1f} v{-(h - r):.1f} q0 {-r} {r} {-r} h{w - 2 * r} q{r} 0 {r} {r} v{h - r:.1f} z" '
            f'fill="{col}"/>') if h > 0 else ""


# ----------------------------------------------------------------------------------------------------
# FUNCTION audio_chart(audio, stall): chart 2: small or big pipe for the sound?
# ----------------------------------------------------------------------------------------------------
def audio_chart(audio, stall):
    # Biggest value
    top = max(max(a["clock_ahead_ms"] for a in audio), max(s["survives_ms"] for s in stall))
    # Rounded up to the next 200
    ymax = 200 * -(-top // 200)
    # Title and grid
    o, y = frame("Audio: a smaller pipe keeps captions in step, but forgives shorter stalls",
                 "SystemC model of audio thread -> pipe -> aplay -> 100 ms ALSA buffer", ymax, 200, "Milliseconds")
    # Position of the legend
    lx = L + 210
    # Two entries:
    for k, (col, name) in enumerate(((BLUE, "Captions ahead of the sound"), (ORANGE, "Longest stall without a gap"))):
        # coloured square
        o.append(f'<rect x="{lx + 190 * k}" y="{T - 25}" width="12" height="12" rx="2" fill="{col}"/>')
        # and name
        o.append(text(lx + 190 * k + 18, T - 14, name, color=INK))
    # Width for each pipe size
    slot = (W - L - 40) / len(audio)
    # For each pipe size:
    for k, (a, s) in enumerate(zip(audio, stall)):
        # middle of its place
        cx = L + slot * (k + 0.5)
        # two bars:
        for v, bx, col in ((a["clock_ahead_ms"], cx - 25, BLUE), (s["survives_ms"], cx + 1, ORANGE)):
            # draw the bar
            o.append(bar(bx, 24, y(0), y(max(v, 0)), col))
            # write its value above it
            o.append(text(bx + 12, y(max(v, 0)) - 6, f"{v:.0f}", color=INK, anchor="middle"))
        # size of the pipe below
        o.append(text(cx, H - B + 18, f"{a['pages'] * 4} KB", anchor="middle", color=INK))
        # 16 pages:
        if a["pages"] == 16:
            # this is what we have now
            o.append(text(cx, H - B + 34, "Linux default", anchor="middle"))
    # Name of the axis
    o.append(text(L + slot * 2.5, H - 12, "Size of the pipe in front of aplay", anchor="middle"))
    # Return the finished picture (grid lines a little longer)
    return "\n".join(o + ["</svg>"]).replace(f'x2="{W - R}"', f'x2="{W - 40}"')


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Open the results
    with open(os.path.join(HERE, "results", "results.json"), encoding="utf-8") as f:
        # and take the "what if" part
        w = json.load(f)["whatifs"]
    # For both charts:
    for name, svg in (("spi_clock", spi_chart(w["spi"])), ("audio_pipe", audio_chart(w["audio"], w["stall"]))):
        # open the file
        with open(os.path.join(HERE, "results", name + ".svg"), "w", encoding="utf-8", newline="\n") as f:
            # write it
            f.write(svg)
        # tell the user
        print("results/" + name + ".svg")


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
