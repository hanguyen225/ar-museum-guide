# Credits for the 3D models

## Real museum scans (exhibits 13–19)
Simplified to about 6 000 triangles each with `authoring/import_scan.py`; package files made by `authoring/make_museum_examples.py`. Each `manifest.json` also carries its source under `"source"`.

| Marker | Exhibit | Holding museum | Scan source | Licence / terms |
|---|---|---|---|---|
| 13 | Seated Lion (stone) | The Collection, Lincoln | Lincoln 3D Scans / threedscans.com, Oliver Laric | "can be downloaded and used without copyright restrictions" (lincoln3dscans.co.uk/info) |
| 14 | Saint Hugh (stone, Victorian) | St Hugh's, Lincoln | same | same |
| 15 | Napoleon (marble, Antoine-Denis Chaudet) | The Usher Gallery, Lincoln | same | same |
| 16 | Mars (John Bacon, 18th century) | The Usher Gallery, Lincoln | same | same |
| 17 | Aphrodite (Roman copy after Praxiteles) | The Usher Gallery, Lincoln | same | same |
| 18 | Cosmic Buddha ("Buddha draped in robes portraying the Realms of Desire"), limestone, Northern Qi 550–577, F1923.15 | Freer Gallery of Art, Smithsonian | Smithsonian 3D (3d.si.edu) | CC0 (record: usage access "CC0") |
| 19 | Kneeling winged monster, limestone, 550–577, F1916.345 | Freer Gallery of Art, Smithsonian | Smithsonian 3D (3d.si.edu) | CC0 (record: usage access "CC0") |

Lincoln scans were taken from the unofficial mirror `huggingface.co/datasets/alecjacobson/threedscans` (files unchanged from threedscans.com). That mirror notes that threedscans.com itself carries no licence text; the explicit statement is on the Lincoln project, which these five scans belong to.

Smithsonian objects whose record said "Usage conditions apply" (e.g. George Washington, Greek Slave) were **not** used.

## Narration
All narration audio is a **placeholder** made with the Windows text-to-speech voice (`authoring/make_test_narration.py`) from the sentences in each manifest's `narration_script` (facts taken only from the catalogue data above). Replace it with real recordings.

## Exhibits 20–22 (team)
Dong Son bronze drum, blue and white vase and stone stele: generated models and text-to-speech narration made by
**Tran Gia Huy** for WP3 (team repository, 2026-12-23), converted to our package format and 50 mm markers
(originally markers 2–4 at 30 mm). His `audio_out.py`, `buttons.py`, TTS tool and unit-test cases were merged too.

## Exhibits 10–12
Vase, column and step pyramid are generated geometry (`authoring/make_examples.py`), not real objects.
