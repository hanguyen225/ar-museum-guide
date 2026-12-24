# ====================================================================================================
# FILE: renderer/settings.py  -  reads and writes settings.conf
#
# settings.conf holds the few values that people want to change without touching code:
# screen rotation, camera rotation, turning speed of the models, volume.
# Used by: ar_tft.py, viewport.py, tft_spi.py (read) and authoring/server.py (the volume slider writes)
# Functions: load = read everything, get = read one value, save = change one value, mtime = "was it changed?"
# ====================================================================================================

"""Reads (and for the web page: changes) settings.conf in the project folder: the few things people want to change
without touching code.

Order: environment variable with the same name > settings.conf > default below.
A missing file, an unknown name or a bad value never stops the guide: the default is used and the
problem is reported (see `load`).
"""
# math: basic mathematics (sin, cos, pi, ...)
import math
# os: files, folders, paths and environment variables
import os
# shutil: copies, moves and deletes files and folders
import shutil

# Full path of settings.conf: one folder above this file
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "settings.conf")


# ----------------------------------------------------------------------------------------------------
# FUNCTION _one_of(*allowed): makes a checker that accepts only the listed numbers
# Example: _one_of(0, 180) gives a function that accepts "0" and "180" and refuses everything else
# ----------------------------------------------------------------------------------------------------
def _one_of(*allowed):
    # The checker that will be given back; it gets the text from the file
    def convert(text):
        # Is the text one of the allowed values?
        if text not in [str(v) for v in allowed]:
            # No: report an error with the allowed values
            raise ValueError("must be " + " or ".join(str(v) for v in allowed))
        # Yes: change the text into a number
        return int(text)
    # Give back the checker function itself
    return convert


# ----------------------------------------------------------------------------------------------------
# FUNCTION _number(text): text -> decimal number, or an error
# ----------------------------------------------------------------------------------------------------
def _number(text):
    # Try ...
    try:
        # ... to read it as a number
        v = float(text)
    # Not a number (for example "fast"):
    except ValueError:
        # use nan = "not a number", which is refused in the next step
        v = math.nan
    # nan and "infinite" are not useful values:
    if not math.isfinite(v):
        # report an error
        raise ValueError("must be a number")
    # Return the number
    return v


# ----------------------------------------------------------------------------------------------------
# FUNCTION _percent(text): like _number, but only 0 to 100
# ----------------------------------------------------------------------------------------------------
def _percent(text):
    # First check that it is a number
    v = _number(text)
    # Outside 0..100?
    if not 0 <= v <= 100:
        # Report an error
        raise ValueError("must be 0 to 100")
    # Return the number
    return v


# The table of all settings: name -> (value if nothing is set, checker function)
SETTINGS = {                                    # name: (default, text -> value)
    "SCREEN_ROTATE": (0, _one_of(0, 180)),      # picture on the TFT (tft_spi.py)
    "CAM_ROTATE": (90, _one_of(0, 90, 180, 270)),   # camera picture, clockwise (ar_tft.py, viewport.py)
    "SPIN_DPS": (0.0, _number),                 # turntable speed of exhibits without their own (content.py)
    "VOLUME_PERCENT": (30.0, _percent),         # loudness of the narration, 0-100 (narration.py)
}


# ----------------------------------------------------------------------------------------------------
# FUNCTION load(path, env): reads all settings
# Order: environment variable, then settings.conf, then the default from the table
# Out: (all values, list of problems). A mistake in the file never stops the program.
# ----------------------------------------------------------------------------------------------------
def load(path=None, env=None):
    """-> ({name: value} with every setting, [problem texts])"""
    # Use the normal file and the real environment, unless a test gives others
    path, env = path or PATH, os.environ if env is None else env
    # Start with all default values, no problems, and nothing found yet
    values, problems, found = {k: d for k, (d, _) in SETTINGS.items()}, [], []
    # Try to open and read the file
    try:
        # utf-8-sig also accepts files saved with Windows Notepad
        with open(path, encoding="utf-8-sig") as f:         # -sig: Windows Notepad may add a BOM
            # Go through all lines, counting from 1
            for n, line in enumerate(f, 1):
                # Cut away everything after "#" (comment) and the spaces around the rest
                line = line.split("#", 1)[0].strip()
                # Is anything left?
                if line:
                    # Split at the "=": name on the left, value on the right
                    name, eq, text = line.partition("=")
                    # Was there a "="?
                    if eq:
                        # Yes: remember where it was, the name and the value
                        found.append((f"settings.conf line {n}", name.strip(), text.strip()))
                    # No:
                    else:
                        # this line makes no sense, report it
                        problems.append(f"settings.conf line {n}: expected NAME = value, got {line!r}")
    # The file does not exist:
    except FileNotFoundError:
        # no problem, the defaults are used
        pass
    # The file cannot be read (no permission, not a text file, ...):
    except (OSError, UnicodeDecodeError) as e:
        # report it
        problems.append(f"settings.conf: {e}")
    # Add the environment variables with the same names; they come last, so they win
    found += [("environment", k, env[k].strip()) for k in SETTINGS if env.get(k, "").strip()]
    # Check everything that was found
    for where, name, text in found:
        # Unknown name (typing mistake)?
        if name not in SETTINGS:
            # Report it, with the list of known names
            problems.append(f"{where}: unknown setting {name!r} (known: {', '.join(SETTINGS)})")
            # and go on with the next one
            continue
        # Try ...
        try:
            # ... to run the checker from the table and store the value
            values[name] = SETTINGS[name][1](text)
        # The value is not allowed:
        except ValueError as e:
            # report it; the old value stays
            problems.append(f"{where}: {name} {e}, got {text!r}; using {values[name]}")
    # Give back values and problems
    return values, problems


# ----------------------------------------------------------------------------------------------------
# FUNCTION get(name): one single value, for example get("CAM_ROTATE")
# ----------------------------------------------------------------------------------------------------
def get(name):
    # load() returns (values, problems); [0] takes the values
    return load()[0][name]


# ----------------------------------------------------------------------------------------------------
# FUNCTION save(name, value, path): changes one line of settings.conf (used by the volume slider on the web page)
# ----------------------------------------------------------------------------------------------------
def save(name, value, path=None):
    """Change one setting in the file and keep everything else in it, comments included. ValueError = bad value.

    The new file replaces the old one in one step, so the running guide never reads half a file."""
    # Which file, and the value as text ("g" writes 65.0 as 65)
    path, text = path or PATH, f"{value:g}" if isinstance(value, float) else str(value)
    # Run the same check as when reading; a bad value stops here with an error
    SETTINGS[name][1](text)                                 # same check as when reading
    # Try to read the file
    try:
        # newline="" keeps the line ends exactly as they are
        with open(path, encoding="utf-8-sig", newline="") as f:
            # All lines as a list, each with its line end
            lines = f.read().splitlines(keepends=True)
    # There is no file yet:
    except FileNotFoundError:
        # start with an empty one
        lines = []
    # hit = number of the line with our setting (None = not found)
    hit = None
    # Look at every line
    for n, line in enumerate(lines):
        # Is the text before "=" our name? (comments are cut away first)
        if line.split("#", 1)[0].partition("=")[0].strip() == name:
            # Remember the line number
            hit = n                                         # the last one counts, as in load()
    # The setting is not in the file:
    if hit is None:
        # If the last line has no line end ...
        if lines and not lines[-1].endswith("\n"):
            # ... add one
            lines[-1] += "\n"
        # Add the setting as a new last line
        lines.append(f"{name} = {text}\n")
    # The setting is there:
    else:
        # the old line
        old = lines[hit]
        # its line end (Linux and Windows files are different)
        end = old[len(old.rstrip("\r\n")):]
        # the comment behind the value, if there is one
        comment = old.rstrip("\r\n").partition("#")[2]
        # Build the new line: name = value, the old comment, the old line end
        lines[hit] = f"{name} = {text}" + (f"  #{comment}" if comment else "") + end
    # Write into a temporary file first
    tmp = path + ".tmp"
    # Open it for writing
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        # Write all lines
        f.writelines(lines)
    # If the old file exists:
    if os.path.exists(path):
        # copy its access rights to the new one
        shutil.copymode(path, tmp)
    # Replace the old file in one step, so nobody can ever read a half-written file
    os.replace(tmp, path)


# ----------------------------------------------------------------------------------------------------
# FUNCTION mtime(): when settings.conf was saved last; the main program compares this once per second
# ----------------------------------------------------------------------------------------------------
def mtime():
    """Changes when the file is saved (0 = no file); ar_tft.py watches it."""
    # Try ...
    try:
        # ... to ask the file system
        return os.path.getmtime(PATH)
    # No such file:
    except OSError:
        # 0 means "never"
        return 0.0
