# Demo + audit pack — Project 13, Marker-Based AR Museum Guide

Everything needed to **present** the project and to **answer questions** about it, in the order you would use it.
All file paths are relative to the project folder; `file.py:123` means line 123 of that file.

| # | File | Use it for |
|---|---|---|
| 1 | `1_TALK.md` | The presentation: what to say, in what order, what to show on screen at each point (~8 min) |
| 2 | `2_HOW_IT_WORKS.md` | The technical explanation: pipeline, math, sync, screen path — with links into the code |
| 3 | `3_CODE_TOUR.md` | The 9 pieces of code worth opening during the talk, each explained line by line |
| 4 | `4_EVIDENCE.md` | Every number we claim, how it was measured, and where the proof is |
| 5 | `5_AUDIT_QA.md` | ~40 likely questions with short answers, incl. the hard ones (what is not done, why Python, licences) |
| 6 | `6_UML_SYSTEMC.md` (and `.pdf` to print) | Presenting the design side: the four UML diagrams and the SystemC model live, with what to say (~10 min, short version 3 min) |
| 8 | `8_TAGGING.md` (and `.pdf` to print) | Showing live how a 3D model and its audio are tagged to a marker, with `authoring/tag.py` and in the web tool (~3 min) |
| — | `diagrams/` | `pipeline.svg`, `state_machine.svg`, `transforms.svg` (open in a browser; also PNG) |
| — | `images/` | Photos from the tests (captions, pause, authoring tool, museum statues, previews) |

## Files to have open during the demo (laptop)
1. `demo/diagrams/pipeline.svg` — the one picture that explains the system.
2. `renderer/ar_tft.py` — main program (threads + main loop).
3. `tracker/pose.py` — pose + smoothing.
4. `renderer/ar_renderer.py` — shaders + projection from the calibration.
5. `renderer/narration.py` — audio master clock + state machine.
6. `content/exhibit_15_napoleon/manifest.json` — what an exhibit is.
7. `docs/REPORT_PERIOD_3.md` §6 — the measurement tables.
8. An ssh window on the Pi with `tail -f ~/ar-museum-guide/logs/display.log` — live proof (fps, narration events).

## The 30-second version
A Raspberry Pi 4 with a camera and a 2.8" screen. It finds printed ArUco markers with OpenCV, works out each
marker's 3D position from a calibrated camera, and draws that exhibit's 3D model on the marker with OpenGL ES on the
Pi's GPU. Looking at an exhibit for 0.4 s starts its AAC narration; captions and the model's motion follow the
**audio clock**, and looking away pauses it. A web tool lets a curator add exhibits without code.
30 fps at ~40 % CPU, 130 ms from a marker appearing to its pose.

## Be upfront about (see `5_AUDIT_QA.md` §8)
Not yet a finished handheld (no case/battery, buttons coded but not wired), screen has no touch, narration is placeholder text-to-speech,
audio checked at driver level but not yet by ear, tests done with markers on a monitor. Saying this first is better
than being caught on it.
