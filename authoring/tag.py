#!/usr/bin/env python3
# ====================================================================================================
# FILE: authoring/tag.py  -  TAG a 3D model and a sound to a marker, or take the tag off (made for the demonstration)
#
# "Tagging" means: the manifest.json of an exhibit says which marker, which model and which sound belong together.
# Without a tag the file is called untagged.json. The guide only looks for manifest.json, so the marker does nothing.
# ====================================================================================================
"""Tag a 3D model and its audio to an ArUco marker, or take the tag off again.

  python3 authoring/tag.py                      list every marker and what is tagged to it
  python3 authoring/tag.py untag 17             marker 17 shows and says nothing any more
  python3 authoring/tag.py tag 17 aphrodite     model + audio of content/exhibit_17_aphrodite on marker 17
  python3 authoring/tag.py tag 30 aphrodite     ... or on any other free marker (0-249)

The tag is three lines in the exhibit's manifest.json: marker_id, model, narration. Without a tag the settings wait
in untagged.json; the model and audio files are never touched. A running guide follows in about 5 seconds
(it loads all exhibits again; the picture stands still meanwhile).
"""
# glob: finds files by a pattern such as *.png
import glob
# json: reads and writes JSON text (the manifest.json files)
import json
# os: files, folders, paths and environment variables
import os
# sys: things about the running Python itself (program arguments, import path, exit)
import sys
# time: clocks and waiting
import time

# Folder with all exhibits
CONTENT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "content")
# The three fields that make the connection
TAG = ("marker_id", "model", "narration")


# ----------------------------------------------------------------------------------------------------
# FUNCTION load(name): reads all files with this name (manifest.json or untagged.json)
# ----------------------------------------------------------------------------------------------------
def load(name):
    """{folder: settings} for all exhibits that have this file."""
    # Empty table
    out = {}
    # For every exhibit folder that has this file:
    for p in sorted(glob.glob(os.path.join(CONTENT, "*", name))):
        # open it
        with open(p, encoding="utf-8") as f:
            # store: folder name -> content
            out[os.path.basename(os.path.dirname(p))] = json.load(f)
    # Return the table
    return out


# ----------------------------------------------------------------------------------------------------
# FUNCTION swap(folder, m, new, old): writes the settings m into the file `new` and removes the file `old`
# ----------------------------------------------------------------------------------------------------
def swap(folder, m, new, old):
    """Write the settings as `new`, then remove `old`, and tell the running guide."""
    # Folder of the exhibit
    d = os.path.join(CONTENT, folder)
    # First write a temporary file ...
    with open(os.path.join(d, new + ".tmp"), "w", encoding="utf-8") as f:
        # ... with the content
        json.dump(m, f, indent=2, ensure_ascii=False)
    # ... and rename it when it is complete, so there is never a half-written file
    os.replace(os.path.join(d, new + ".tmp"), os.path.join(d, new))
    # Is the old file there?
    if os.path.exists(os.path.join(d, old)):
        # Remove it
        os.remove(os.path.join(d, old))
    # The small file content/.changed ...
    with open(os.path.join(CONTENT, ".changed"), "w") as f:
        # ... gets the current time: the running guide loads the exhibits again
        f.write(str(time.time()))


# ----------------------------------------------------------------------------------------------------
# FUNCTION show(marker, folder, m): prints a small picture of the connection
# ----------------------------------------------------------------------------------------------------
def show(marker, folder, m):
    # Marker, 3D model
    print(f"\n  ArUco marker {marker}\n    |-- 3D model : {folder}/{m['model']}\n    '-- audio    : "
          # and sound
          f"{folder + '/' + m['narration'] if m['narration'] else '(none)'}\n")


# ----------------------------------------------------------------------------------------------------
# FUNCTION untag(marker): takes model and sound off a marker
# ----------------------------------------------------------------------------------------------------
def untag(marker):
    # For every tagged exhibit:
    for folder, m in load("manifest.json").items():
        # is it this marker?
        if m["marker_id"] == marker:
            # Show what was connected
            show(marker, folder, m)
            # Empty the three fields and rename manifest.json to untagged.json
            swap(folder, {**m, **dict.fromkeys(TAG)}, "untagged.json", "manifest.json")
            # Tell the user, finished
            return print(f"UNTAGGED: marker {marker} is now just a printed square.")
    # No exhibit with this marker: stop with a message
    sys.exit(f"nothing is tagged to marker {marker}")


# ----------------------------------------------------------------------------------------------------
# FUNCTION tag(marker, name): puts an exhibit on a marker
# ----------------------------------------------------------------------------------------------------
def tag(marker, name):
    # All tagged exhibits
    tagged = load("manifest.json")
    # All untagged ones
    free = {f: m for f, m in load("untagged.json").items() if f not in tagged}
    # Valid marker ID?
    if not 0 <= marker <= 249:
        # stop if not
        sys.exit("the marker must be 0 to 249")
    # For every tagged exhibit:
    for folder, m in tagged.items():
        # does it use this marker already?
        if m["marker_id"] == marker:
            # Then stop
            sys.exit(f"marker {marker} already has {folder}; untag it first")
    # Untagged exhibits whose folder name contains the typed word
    hits = [f for f in free if name.lower() in f.lower()]
    # Not exactly one?
    if len(hits) != 1:
        # Stop and show the list
        sys.exit(f"'{name}' fits {len(hits)} untagged exhibits; untagged now: {', '.join(free) or 'none'}")
    # Folder name and path
    folder, d = hits[0], os.path.join(CONTENT, hits[0])
    # Is the 3D model there?
    if not os.path.isfile(os.path.join(d, "model.obj")):
        # stop if not
        sys.exit(f"{folder} has no model.obj")
    # The sound, if there is one
    audio = "narration.m4a" if os.path.isfile(os.path.join(d, "narration.m4a")) else None
    # Fill in the three fields again
    m = {**free[folder], "marker_id": marker, "model": "model.obj", "narration": audio}
    # Write manifest.json, remove untagged.json
    swap(folder, m, "manifest.json", "untagged.json")
    # Show the connection
    show(marker, folder, m)
    # Tell the user
    print(f"TAGGED: point the guide at marker {marker} to see and hear \"{m.get('title', folder)}\".")


# ----------------------------------------------------------------------------------------------------
# FUNCTION main(a): a = the words after the program name
# ----------------------------------------------------------------------------------------------------
def main(a):
    # No words: list everything
    if not a:
        # all tagged exhibits, sorted by marker
        for folder, m in sorted(load("manifest.json").items(), key=lambda x: x[1]["marker_id"]):
            # print marker and title
            print(f"marker {m['marker_id']:3d}  ->  {m.get('title', folder)}")
        # all untagged exhibits
        for folder, m in load("untagged.json").items():
            # print them too
            print(f"no marker   ->  {m.get('title', folder)}   ({folder})")
    # "untag <number>"
    elif len(a) == 2 and a[0] == "untag" and a[1].isdigit():
        # take it off
        untag(int(a[1]))
    # "tag <number> <name>"
    elif len(a) == 3 and a[0] == "tag" and a[1].isdigit():
        # put it on
        tag(int(a[1]), a[2])
    # Anything else:
    else:
        # show the help text from the top of this file
        sys.exit(__doc__)


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function with the typed words
    main(sys.argv[1:])
