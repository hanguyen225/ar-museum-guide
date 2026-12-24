#!/usr/bin/env python3
# ====================================================================================================
# FILE: authoring/make_museum_examples.py  -  creates the exhibits 13 to 19 from real museum scans
#
# It contains the texts and settings of seven exhibits and writes their folders. It was used once; now the exhibits
# are changed with the web tool. CAREFUL: running it again would overwrite changes that were made there.
# ====================================================================================================
"""Exhibit packages from REAL museum scans (markers 13-19).

Sources (free to use; credit kept in each manifest under "source"):
  - Lincoln 3D Scans / threedscans.com (Oliver Laric with The Collection and The Usher Gallery,
    Lincoln): "all models can be downloaded and used without copyright restrictions"
    (lincoln3dscans.co.uk/info). Files taken from the mirror huggingface.co/datasets/alecjacobson/threedscans.
  - Smithsonian 3D (3d.si.edu), objects whose record says usage access "CC0" (public domain).

Step 1 (PC): download the scans and simplify them with authoring/import_scan.py into one folder
             (file names as in SCANS below), e.g. --faces 6000.
Step 2 (PC): python authoring/make_museum_examples.py <folder with the simplified .obj files>
Step 3 (PC, optional): python authoring/make_test_narration.py  -> placeholder TTS from "narration_script"

Facts in titles, info lines and narration scripts come only from the catalogue data of the
source (maker, date, material, holding museum). Narration audio is a PLACEHOLDER voice.
"""
# json: reads and writes JSON text (the manifest.json files)
import json
# os: files, folders, paths and environment variables
import os
# shutil: copies, moves and deletes files and folders
import shutil
# sys: things about the running Python itself (program arguments, import path, exit)
import sys

# Folder of this file
HERE = os.path.dirname(os.path.abspath(__file__))
# Folder with all exhibits
CONTENT = os.path.join(HERE, "..", "content")

# Origin and permission of the scans from Lincoln
LINCOLN = {"collection": "Lincoln 3D Scans / threedscans.com (Oliver Laric)",
           "license": "no copyright restrictions (lincoln3dscans.co.uk/info)"}
# Origin and permission of the scans from the Smithsonian
SI = {"collection": "Smithsonian 3D Digitization (3d.si.edu)", "license": "CC0 (public domain)"}

# The seven exhibits. For each: marker ID, folder, scan file, "up" direction, size, title, second line, colour,
# origin, and the sentences that are spoken
SCANS = [
    # Exhibit 13
    dict(marker_id=13, folder="exhibit_13_seated_lion", scan="Lion.obj", up="-z", size_mm=75,
         title="Seated Lion", info="Stone, The Collection, Lincoln", color=[0.72, 0.68, 0.6],
         source=dict(LINCOLN, url="https://threedscans.com/lincoln/leon/", museum="The Collection, Lincoln"),
         script=["This is a seated lion carved in stone.",
                 "It belongs to The Collection, a museum in Lincoln, England.",
                 "The model you see was made from a 3D scan of the real sculpture."]),
    # Exhibit 14
    dict(marker_id=14, folder="exhibit_14_saint_hugh", scan="St_Hugh.obj", up="y", size_mm=90,
         title="Saint Hugh", info="Stone, Victorian, Lincoln", color=[0.7, 0.66, 0.58],
         source=dict(LINCOLN, url="https://threedscans.com/lincoln/saint-hughs/", museum="St Hugh's, Lincoln"),
         script=["This stone figure shows Saint Hugh.",
                 "It dates from the Victorian period and stands at St Hugh's in Lincoln.",
                 "The model was made from a 3D scan of the real statue."]),
    # Exhibit 15
    dict(marker_id=15, folder="exhibit_15_napoleon", scan="Napoleon.obj", up="-y", size_mm=75,
         title="Napoleon", info="Marble, after Antoine-Denis Chaudet", color=[0.9, 0.88, 0.84],
         source=dict(LINCOLN, url="https://threedscans.com/lincoln/napoleon/", museum="The Usher Gallery, Lincoln"),
         script=["This marble portrait shows Napoleon.",
                 "The catalogue names the French sculptor Antoine-Denis Chaudet as its artist.",
                 "It is kept at The Usher Gallery in Lincoln."]),
    # Exhibit 16
    dict(marker_id=16, folder="exhibit_16_mars", scan="Mars.obj", up="-y", size_mm=90,
         title="Mars", info="John Bacon, 18th century", color=[0.88, 0.86, 0.82],
         source=dict(LINCOLN, url="https://threedscans.com/lincoln/mars/", museum="The Usher Gallery, Lincoln"),
         script=["This figure shows Mars, the Roman god of war.",
                 "It was made by the English sculptor John Bacon in the eighteenth century.",
                 "It is kept at The Usher Gallery in Lincoln."]),
    # Exhibit 17
    dict(marker_id=17, folder="exhibit_17_aphrodite", scan="aphrodite.obj", up="-y", size_mm=90,
         title="Aphrodite", info="Roman copy after Praxiteles", color=[0.9, 0.88, 0.84],
         source=dict(LINCOLN, url="https://threedscans.com/lincoln/aphrodite/", museum="The Usher Gallery, Lincoln"),
         script=["This marble figure shows Aphrodite, the Greek goddess of love.",
                 "It is a Roman copy of a Greek sculpture by Praxiteles.",
                 "It is kept at The Usher Gallery in Lincoln."]),
    # Exhibit 18
    dict(marker_id=18, folder="exhibit_18_cosmic_buddha", scan="buddha.obj", up="y", size_mm=90,
         title="Cosmic Buddha", info="Limestone, Northern Qi, 550-577", color=[0.6, 0.55, 0.48],
         source=dict(SI, url="https://3d.si.edu/", museum="Freer Gallery of Art, Smithsonian (F1923.15)",
                     object="Buddha draped in robes portraying the Realms of Desire"),
         script=["This limestone Buddha wears robes carved with scenes of the Realms of Desire.",
                 "It was made during the Northern Qi dynasty, between 550 and 577.",
                 "It belongs to the Freer Gallery of Art at the Smithsonian."]),
    # Exhibit 19
    dict(marker_id=19, folder="exhibit_19_winged_monster", scan="monster.obj", up="y", size_mm=75,
         title="Kneeling Winged Monster", info="Limestone, 550-577", color=[0.66, 0.6, 0.5],
         source=dict(SI, url="https://3d.si.edu/", museum="Freer Gallery of Art, Smithsonian (F1916.345)"),
         script=["This kneeling winged monster is carved from limestone.",
                 "It dates from between 550 and 577, in the Period of Division.",
                 "It was a gift of Charles Lang Freer to the Freer Gallery of Art."]),
]


# ----------------------------------------------------------------------------------------------------
# FUNCTION main: the whole program
# ----------------------------------------------------------------------------------------------------
def main():
    # Folder with the reduced scans: the typed one, or "stage"
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "..", "stage")
    # For every exhibit:
    for s in SCANS:
        # its folder
        d = os.path.join(CONTENT, s["folder"])
        # create it if necessary
        os.makedirs(d, exist_ok=True)
        # copy the 3D model
        shutil.copyfile(os.path.join(src, s["scan"]), os.path.join(d, "model.obj"))
        # its description
        mf = os.path.join(d, "manifest.json")
        # does it exist already? Then read it
        old = json.load(open(mf, encoding="utf-8")) if os.path.exists(mf) else {}
        # Make the new description:
        m = dict(marker_id=s["marker_id"], title=s["title"], info=s["info"], model="model.obj", up=s["up"],
                 # size, placement on a table
                 size_mm=s["size_mm"], mount="table", offset_mm=[0, 0, 0],
                 # keep an older turn
                 rotate_deg=old.get("rotate_deg", 0), spin_dps=0, color=s["color"],
                 # keep sound and captions
                 narration=old.get("narration"), cues=old.get("cues", []),
                 # add the sentences and the origin
                 narration_script=s["script"], source=s["source"])
        # Is there a remark about the sound?
        if old.get("narration_note"):
            # keep it
            m["narration_note"] = old["narration_note"]
        # Open manifest.json
        with open(mf, "w", encoding="utf-8") as f:
            # and write it
            json.dump(m, f, indent=2, ensure_ascii=False)
        # Tell the user
        print("wrote", d)


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run the main function
    main()
