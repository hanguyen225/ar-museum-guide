# UML diagrams

Drawn from the code as it is now (2026-12-24), not from the first design. Each diagram has an editable text source
(`.puml`, PlantUML) and two pictures made from it (`.png` for documents, `.svg` for sharp zooming).

| Diagram | Shows | Main code |
|---|---|---|
| [1 Use case](1_use_case.png) | What a visitor and a curator can do | whole project |
| [2 Component](2_component.png) | Threads, processes, files and hardware, and what flows between them | `renderer/ar_tft.py` `main()` |
| [3 Sequence](3_sequence_marker_to_sound.png) | One frame, from marker to picture and sound, with measured times | `renderer/ar_tft.py`, `renderer/narration.py` |
| [4 State machine](4_state_machine.png) | When the narration starts, pauses, resumes and ends | `renderer/narration.py`, class `Guide` |

Change a `.puml` file, then remake the pictures (needs Java and `plantuml.jar`):

```
cd docs/uml
java -jar D:/tools/plantuml/plantuml.jar -tpng *.puml
java -jar D:/tools/plantuml/plantuml.jar -tsvg *.puml
```
