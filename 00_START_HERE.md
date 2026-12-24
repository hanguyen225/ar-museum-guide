# Start here: every file explained

This folder is a copy of the code that was on the Pi on 24 December 2026, with an explanation above every line.
Only comments were added; the programs are the same. The Pi itself still runs the short version without these comments.

**How to read a file**
- The box at the top says what the file does and who uses it.
- The box above a function says what the function does, what goes in and what comes out.
- The comment above a line explains the line **below** it. A longer comment to the right of the code was written earlier
  by the programmer and usually says *why* it is done like this.
- `# ...` starts a comment in Python, shell scripts and settings, `//` in C++ and JavaScript, `<!-- -->` in HTML, `'` in the UML files.
- Several comments that end with `...` belong together, because the code below them is one long command.

## 1. What happens when the guide runs

1. The Pi starts and runs `scripts/display_start.sh`, which starts `renderer/ar_tft.py`.
2. `renderer/viewport.py` takes pictures from the camera, 30 per second, and always keeps the newest one.
3. `Tracker` (in `ar_tft.py`) finds the markers with OpenCV; `tracker/pose.py` calculates where each marker is in space.
4. `renderer/content.py` knows which 3D model, name and sound belong to the marker number.
5. `renderer/narration.py` decides when the voice starts and sends the sound to the program `aplay`, which gives it to the jack.
6. `renderer/ar_renderer.py` draws the 3D model on the camera picture with the graphics chip.
7. `renderer/tft_spi.py` sends the finished picture to the small screen.

**Good order for reading:** `renderer/ar_tft.py` (function `main`) → `tracker/pose.py` → `renderer/content.py` →
`renderer/narration.py` → `renderer/ar_renderer.py` → `renderer/tft_spi.py`. The rest are helpers, tests and tools.

## 2. All code files

"Needed" = the guide needs it while it is running.

| File | What it does | Needed |
|---|---|---|
| **renderer/** | **the guide itself** | |
| `renderer/ar_tft.py` | main program: camera, markers, 3D, voice, screen, all in one loop | yes |
| `renderer/viewport.py` | camera thread that keeps the newest picture; alone it is a simple camera view | yes |
| `renderer/content.py` | loads the exhibits and 3D models, places a model on its marker | yes |
| `renderer/narration.py` | plays the voice; decides when it starts, pauses and stops | yes |
| `renderer/audio_out.py` | finds the headphone jack and sets its volume | yes |
| `renderer/ar_renderer.py` | draws the 3D models with the graphics chip | yes |
| `renderer/gles.py` | connection between Python and OpenGL ES | yes |
| `renderer/tft_spi.py` | driver for the small screen, in its own process | yes |
| `renderer/osd.py` | status bar: fps, temperature, processor load, power | yes |
| `renderer/buttons.py` | reads the four buttons | yes |
| `renderer/settings.py` | reads and checks `settings.conf` | yes |
| `renderer/content_preview.py` | picture of an exhibit without a camera (used by the web tool) | no |
| `renderer/ar_live.py` | older version that shows the AR picture in a browser | no |
| `renderer/fbscreen.py` | older way to use the screen | no |
| `renderer/screen_test.py`, `renderer/tft_orient_test.py` | screen tests | no |
| **tracker/** | **finding markers** | |
| `tracker/pose.py` | position of a marker in space, and smoothing | yes |
| `tracker/detect_live.py`, `tracker/pose_live.py` | tests of the first two steps | no |
| **calib/** | **camera calibration** | |
| `calib/board.py` | marker detector, reads `camera.yaml` | yes |
| `calib/camera.yaml` | the result of the calibration | yes |
| `calib/capture_calib.py`, `calib/calibrate.py` | take the pictures, calculate the result (done once) | no |
| `calib/camera_before_calib.yaml`, `calib/camera_spec.yaml` | older values without calibration, for comparison | no |
| **settings.conf** | the four settings: model turning speed, volume, screen turn, camera turn | yes |
| **scripts/** | **small helpers for the Pi** | |
| `scripts/display_start.sh`, `scripts/display_stop.sh` | start and stop the guide | yes |
| `scripts/show_version.sh` | switch between the version of the report and the newer one | no |
| `scripts/00_check_env.sh`, `scripts/01_install.sh` | check the Pi, install the libraries | no |
| `scripts/set_performance.sh`, `scripts/set_static_ip.sh` | full processor speed, fixed network address (done once) | no |
| `scripts/tft_probe.py` | checks the wires of the screen | no |
| **authoring/** | **making exhibits** | |
| `authoring/server.py` + `authoring/web/index.html` | web tool: server on the Pi + page in the browser | no |
| `authoring/tag.py` | tag a model and a voice to a marker, or take them off | no |
| `authoring/tts_narration.py`, `authoring/make_test_narration.py` | make a voice from text | no |
| `authoring/import_scan.py` | makes a museum scan small enough | no |
| `authoring/make_examples.py`, `authoring/make_museum_examples.py` | created exhibits 10–12 and 13–19 | no |
| `authoring/make_marker_sheet.py`, `authoring/make_model_pictures.py` | marker pages for printing, pictures of the models | no |
| **tests/** | **testing and measuring** | |
| `tests/test_guide.py` | 28 automatic tests, run on any PC | no |
| `tests/latency_test.py`, `tests/audio_lag_check.py` | measure the reaction time and the sound delay | no |
| `tests/show_markers.py` | shows markers on a monitor | no |
| **systemc-model/** | **simulation of the timing, only on a PC** | |
| `systemc-model/src/main.cpp` | start: settings, connecting the parts, results | no |
| `systemc-model/src/common.h` | settings, random numbers, statistics, the Python lock | no |
| `systemc-model/src/video.h` | simulation of the picture path | no |
| `systemc-model/src/audio.h` | simulation of the sound path | no |
| `systemc-model/CMakeLists.txt` | how to build `model.exe` | no |
| `systemc-model/demo.py` | demonstration in five steps | no |
| `systemc-model/run_experiments.py`, `systemc-model/make_charts.py` | all experiments, charts of the results | no |
| **docs/uml/** `*.puml` | text sources of the four UML diagrams | no |

## 3. Files that cannot hold comments

**`content/exhibit_…/manifest.json`** describes one exhibit (JSON does not allow comments):

| Field | Meaning |
|---|---|
| `marker_id` | number of the marker that shows this exhibit |
| `title`, `info` | the two lines of the name tag |
| `model` | file with the 3D model |
| `up` | which direction is "up" in that file: `y`, `z`, `-y` or `-z` |
| `size_mm` | length of the longest side in millimetres |
| `mount` | `table` = marker lies flat, `wall` = marker hangs on a wall, `auto` = guess |
| `offset_mm` | shift: right, up on the marker, away from the marker |
| `rotate_deg` | extra turn in degrees |
| `spin_dps` | turning speed in degrees per second; 0 = use `SPIN_DPS` from `settings.conf` |
| `color` | red, green, blue, each from 0 to 1 |
| `narration` | file with the voice, or `null` for none |
| `cues` | captions: `t` = second when it appears, `text` = the caption |
| `narration_script`, `narration_note`, `source` | not used by the guide: sentences for the computer voice, a remark, origin of the scan |

- `content/exhibit_17_aphrodite/untagged.json`: the same, but without a marker. The guide ignores it until `tag.py` tags it again.
- `content/.changed`: contains only a time. When it changes, the running guide loads the exhibits again.
- `model.obj`: 3D model as text. `v` = point, `vn` = direction of the surface, `f` = triangle.
- `narration.m4a`: the voice as compressed sound (AAC).
- `systemc-model/results/results.json`: numbers from the simulation. `calibration` = fitted values, `fit_60fps` = how well they
  fit, `checks` = comparison with the Pi, `whatifs` = other designs. `RESULTS.md` shows the same as tables.
- `systemc-model/bin/model.exe`: the finished simulation program for Windows.
- `tests/pts.txt`: a list of times in milliseconds from an old recording test. No program uses it. `calib/capture.log` is empty.

## 4. Documents and pictures

| Where | What |
|---|---|
| `README.md` | short description of the project |
| `demo/` | for the presentation: `1_TALK` (what to say), `2_HOW_IT_WORKS`, `3_CODE_TOUR` (nine important places in the code), `4_EVIDENCE` (measurements), `5_AUDIT_QA` (questions and answers), `6_UML_SYSTEMC`, `8_TAGGING` |
| `docs/GUIDE.md`, `docs/CODEBASE.md` | the whole project from start to end; guide to the code |
| `docs/SCREEN_WIRING.md` | which wire goes where |
| `docs/CHECKPOINT_*.md`, `docs/REPORT_PERIOD_*.md`, `docs/LOG.md`, `docs/PROJECT_REPORT_SOURCE.md` | what was done and measured, step by step |
| `docs/PLAN.md`, `docs/RESEARCH.md`, `docs/COVERAGE.md`, `docs/REMAINING_WORK.md`, `docs/CREDITS.md` | plan, research, comparison with the task, open work, origin of the models |
| `docs/markers_*.pdf`, `markers/` | markers for printing, pictures of the models |
| `calib/images/` | the 25 pictures used for the calibration |
| `tests/*.jpg`, `tests/detect*/`, `tests/pose/`, `tests/ar/` | pictures saved by the test programs |

References such as `ar_tft.py:353` in the `.md` documents of this folder were changed to the line numbers of these commented
files. The PDF files still have the old numbers.

## 5. All functions and classes

"Line" = line number in the commented file. Names with a dot belong to the class before the dot.


### `renderer/ar_tft.py`

| Line | Name | What it does |
|---|---|---|
| 91 | `view_transform(K, cw, ch, rot, W, H)` | The camera is mounted sideways and gives 640x480, the screen wants 320x240. This prepares "turn, cut, shrink". |
| 141 | `make_view(frame)` | Converts one camera picture to the 320x240 screen picture |
| 158 | `turn_pose(Rz, rvec, tvec)` | Turn a marker position (pose) the same way as the picture was turned. |
| 170 | `draw_label(img, x, y, title, info, taken)` | Draw the name tag of an exhibit above its model. |
| 219 | `_wrap(text, f, scale, width)` | Splits a long text into lines that fit into `width` pixels |
| 245 | `draw_banner(img, ex, dist_m, cap)` | The bar at the bottom with exhibit name, caption and progress |
| 304 | `draw_toast(img, text)` | A short message such as "Volume 60 %" below the status bar |
| 324 | `hud_on_top(raw, small, bottom_h, top_h)` | Makes sure texts are never covered by a 3D model |
| 353 | *class* `Tracker` | A thread that searches the newest camera picture for markers and keeps their positions |
| 358 | `Tracker.__init__` | Called once when the tracker is created |
| 377 | `Tracker.run` | The work of the thread (started by trk.start() in main) |
| 426 | `Tracker.poses` | Called by the main loop; returns the current markers, nearest first |
| 436 | `load_settings` | Reads settings.conf and writes values and mistakes into the log |
| 452 | `main` | Sets everything up, then runs the picture loop until the program is stopped |

### `renderer/viewport.py`

| Line | Name | What it does |
|---|---|---|
| 49 | *class* `LatestFrame` | The camera thread. It always keeps ONLY the newest picture. |
| 55 | `LatestFrame.__init__(cam)` | Starts the thread |
| 68 | `LatestFrame._run()` | The thread |
| 84 | `LatestFrame.wait_new(last_seen)` | Waits until there is a picture that the caller has not seen yet |
| 98 | `main` | The whole program |

### `renderer/content.py`

| Line | Name | What it does |
|---|---|---|
| 57 | *class* `Exhibit` | One exhibit |
| 61 | `Exhibit.__init__(folder, m, spin_dps)` | m = the content of manifest.json, spin_dps = turning speed from settings.conf |
| 106 | `Exhibit.set_default_spin(dps)` | Sets the turning speed |
| 115 | `Exhibit.update_up(up_m)` | Only for mount = "auto": guesses if the marker lies on a table or hangs on a wall |
| 147 | `Exhibit._base(marker_size)` | The place where the foot of the model stands, as a matrix |
| 173 | `Exhibit.model_matrix(t, marker_size)` | The complete matrix of the model at the time t |
| 187 | `Exhibit.label_anchor(marker_size)` | The point where the name tag is attached |
| 196 | `screen_up_in_marker(rvec)` | Which direction of the marker points up on the screen? |
| 210 | *class* `ContentLibrary` | All exhibits |
| 214 | `ContentLibrary.__init__(root, spin_dps)` | Reads all exhibits from the folder `root` |
| 247 | `ContentLibrary.get(marker_id)` | The exhibit of a marker, or None |
| 254 | `ContentLibrary.ids()` | All marker IDs that have an exhibit |
| 263 | `load_obj(path, up)` | Reads a 3D model |
| 379 | `_translate(x, y, z)` | Matrix that moves something |
| 391 | `_rot_x(a)` | Matrix that turns around the x axis |
| 401 | `_rot_z(a)` | Matrix that turns around the z axis |

### `renderer/narration.py`

| Line | Name | What it does |
|---|---|---|
| 66 | `decode(path)` | Unpacks a sound file into plain numbers |
| 93 | *class* `NarrationPlayer` | Plays one narration at a time, in its own thread |
| 97 | `NarrationPlayer.__init__(device, volume)` | Opens the sound output and starts the thread |
| 155 | `NarrationPlayer._open(dev)` | Starts the program aplay for one sound output |
| 186 | `NarrationPlayer.set_volume(v)` | Sets the volume; used by the buttons, settings.conf and the web page |
| 197 | `NarrationPlayer.load(key, path)` | Decodes one file and stores it under the marker ID |
| 212 | `NarrationPlayer.has(key)` | Is there a narration for this marker ID? |
| 219 | `NarrationPlayer.duration(key)` | Length of a narration in seconds |
| 228 | `NarrationPlayer.play(key, start_s)` | Starts a narration at the given second |
| 237 | `NarrationPlayer.pause()` | Stop, but keep the position |
| 246 | `NarrationPlayer.resume()` | Continue at the same position |
| 257 | `NarrationPlayer.stop()` | Stop and forget the position |
| 266 | `NarrationPlayer.ended()` | Is the narration finished? |
| 276 | `NarrationPlayer.position()` | Which second is being heard right now?  THIS IS THE CLOCK for captions and animation |
| 292 | `NarrationPlayer._run()` | The sound thread. Repeats: take 20 ms, set the volume, send it |
| 347 | `NarrationPlayer.close()` | Ends the sound output when the program stops |
| 373 | *class* `Guide` | Decides when the narration plays. It is always in exactly ONE of these states: |
| 381 | `Guide.__init__(lib, player, log)` | lib = all exhibits, player = the NarrationPlayer above, log = function that prints a message |
| 396 | `Guide._say(msg)` | Writes a message with the time into the log |
| 404 | `Guide.update(visible, now)` | Called for every picture; here all automatic state changes happen |
| 510 | `Guide.toggle_pause(now)` | The PAUSE button |
| 533 | `Guide.replay(now, visible)` | The REPLAY button, plays from the start |
| 561 | `Guide._start(i, now)` | Starts exhibit i after the 0.4 s waiting time |
| 580 | `Guide.audio_time(i)` | Position of the voice for exhibit i, used as the clock of its animation |
| 593 | `Guide.caption(i)` | What the caption bar shows for exhibit i |
| 628 | `load_narrations(lib, player, log)` | Decodes the narration files of all exhibits at the start |

### `renderer/audio_out.py`

| Line | Name | What it does |
|---|---|---|
| 45 | `list_cards()` | All sound cards of the Pi, taken from the output of "aplay -l" |
| 72 | `find_jack()` | Searches the list for the headphone jack |
| 87 | `output_device()` | Decides which output is used |
| 107 | `set_hw_volume(card_id, percent)` | Sets the level of the sound card itself |

### `renderer/ar_renderer.py`

| Line | Name | What it does |
|---|---|---|
| 48 | `SHADER 1a` | Background, for each corner of a rectangle that covers the whole screen |
| 62 | `SHADER 1b` | Background, for each pixel |
| 76 | `SHADER 2a` | 3D models, for each corner of a triangle |
| 94 | `SHADER 2b` | 3D models, for each pixel |
| 114 | `projection_from_K(K, w, h, near, far)` | Camera matrix K -> projection matrix for OpenGL |
| 132 | `view_from_pose(rvec, tvec)` | Position of a marker -> 4x4 matrix "marker to camera" |
| 146 | `_T(x, y, z)` | Matrix that moves something |
| 158 | `_S(s)` | Matrix that makes something s times bigger |
| 166 | `_Rz(a)` | Matrix that turns around the z axis by the angle a (in radians) |
| 180 | `_cube()` | The corner points of a box with side 1, standing on the marker (placeholder for unknown markers) |
| 206 | `_octahedron()` | A diamond shape with 8 sides, the turning "pin" above unknown markers |
| 230 | *class* `Mesh` | One 3D shape that is stored inside the GPU |
| 235 | `Mesh.__init__(data, mode)` | Sends the points to the GPU once |
| 268 | `Mesh.draw()` | Draws this shape |
| 278 | *class* `ARRenderer` | Draws one complete picture |
| 282 | `ARRenderer.__init__(K, w, h)` | Prepares everything that is needed only once |
| 339 | `ARRenderer.add_exhibit(exhibit)` | Sends the 3D model of one exhibit to the GPU |
| 347 | `ARRenderer._set(model_view, color, lit)` | Sends the values for the next shape to the shader |
| 364 | `ARRenderer.render(frame_bgr, items, t, raw)` | Draws one picture |

### `renderer/gles.py`

| Line | Name | What it does |
|---|---|---|
| 226 | `_load_gl()` | Gets every function of the table from the system |
| 242 | `create_context()` | Starts OpenGL without a monitor |
| 302 | `gen(fn)` | Creates one new OpenGL object (all "glGen..." functions work the same way) |
| 314 | `compile_program(vs_src, fs_src)` | Source text of two shaders -> program for the GPU |
| 318 | `shader(kind, src)` | Translates one shader |
| 369 | *class* `OffscreenTarget` | The picture inside the GPU that we draw into |
| 375 | `OffscreenTarget.__init__(w, h)` | Creates it |
| 408 | `OffscreenTarget.bind()` | From now on everything is drawn into this picture |
| 417 | `OffscreenTarget.read_raw()` | Copies the finished picture into normal memory (the fast way) |
| 427 | `OffscreenTarget.read_bgr()` | The same as a normal OpenCV picture |

### `renderer/tft_spi.py`

| Line | Name | What it does |
|---|---|---|
| 72 | *class* `_GPIO` | Switches pins through the chip registers (no sudo needed) |
| 78 | `_GPIO.__init__()` | Opens the registers |
| 85 | `_GPIO.output(pin)` | Makes a pin an output |
| 96 | `_GPIO.set(pin, val)` | Switches a pin on (1) or off (0) |
| 104 | *class* `TFT` | The screen itself |
| 108 | `TFT.__init__(madctl, size, speed_hz, rotate)` | Connects and starts the screen |
| 158 | `TFT._cmd(c, data)` | Sends one command, and its data bytes if there are any |
| 173 | `TFT.reset()` | Restarts the screen and sends the start-up commands |
| 195 | `TFT.refresh()` | Sends the setup again while running (once per second) |
| 214 | `TFT.configure(madctl, size)` | Tells the screen its orientation and which area we will fill |
| 227 | `TFT.show(bgr)` | Shows any OpenCV picture (slower way, used by test programs) |
| 276 | `TFT.write565(data)` | Sends a picture that is already in the format of the screen (fast way) |
| 288 | `TFT.show_gl(rgba_bottom_up)` | Shows a picture that comes directly from the GPU |
| 305 | `TFT.close()` | Ends the SPI connection |
| 313 | `gl_to_panel565(rgba_bottom_up, turn180)` | GPU picture -> bytes for the screen |
| 326 | `bgr_to_panel565(bgr, turn180)` | OpenCV picture -> bytes for the screen |
| 347 | `_display_proc(conn, core, parent_end, parent_pid)` | THE SCREEN PROCESS |
| 416 | *class* `TFTProcess` | The main program's side of the screen process |
| 428 | `TFTProcess.__init__(core)` | Starts the screen process on processor core 3 |
| 456 | `TFTProcess.show(bgr, block)` | Hands over an OpenCV picture |
| 476 | `TFTProcess.show_gl(rgba_bottom_up, block)` | The same for a picture from the GPU (used by the main program) |
| 496 | `TFTProcess.close()` | Ends the screen process |

### `renderer/osd.py`

| Line | Name | What it does |
|---|---|---|
| 40 | `_read(path)` | Content of a small text file, or None if it cannot be read |
| 57 | `_cpu_times()` | How long the processor has worked since the start |
| 69 | `_gpu_times()` | The same for the graphics chip |
| 95 | *class* `SysStats` | Collects the values in the background and draws the bar |
| 99 | `SysStats.__init__(period)` | Starts the thread; period = seconds between two measurements |
| 120 | `SysStats._run()` | The thread |
| 183 | `SysStats.power_text()` | Text and colour for the state of the power supply |
| 199 | `SysStats.warnings()` | List of heat warnings |
| 216 | `SysStats.draw(img, fps)` | Draws the bar into the picture |
| 221 | `f(v, fmt)` | Number as text, or "--" if it is not known yet |

### `renderer/buttons.py`

| Line | Name | What it does |
|---|---|---|
| 56 | `pins_from_env()` | Other pin numbers can be given in the environment variable BUTTONS |
| 78 | *class* `Buttons` | Watches the pins in its own thread and collects the presses |
| 83 | `Buttons.__init__(pins, debounce_s, period_s)` | debounce_s = a level must be stable for 30 ms (buttons "bounce"), period_s = look every 10 ms |
| 124 | `Buttons._levels()` | Which buttons are pressed right now? |
| 133 | `Buttons._run()` | The thread. Looks at the pins 100 times per second |
| 170 | `Buttons.events()` | The main loop takes the pressed buttons from here |

### `renderer/settings.py`

| Line | Name | What it does |
|---|---|---|
| 32 | `_one_of(*allowed)` | Makes a checker that accepts only the listed numbers |
| 48 | `_number(text)` | Text -> decimal number, or an error |
| 68 | `_percent(text)` | Like _number, but only 0 to 100 |
| 93 | `load(path, env)` | Reads all settings |
| 152 | `get(name)` | One single value, for example get("CAM_ROTATE") |
| 160 | `save(name, value, path)` | Changes one line of settings.conf (used by the volume slider on the web page) |
| 221 | `mtime()` | When settings.conf was saved last; the main program compares this once per second |

### `tracker/detect_live.py`

| Line | Name | What it does |
|---|---|---|
| 41 | `make_detector(name)` | Creates a marker detector for one family |
| 55 | `main` | The whole program |

### `tracker/pose.py`

| Line | Name | What it does |
|---|---|---|
| 25 | `marker_object_points(size)` | The 4 corners of a real marker, measured from its middle |
| 37 | `solve_marker(corners, K, dist, size)` | Pose of one marker |
| 49 | `_quat(rvec)` | Rotation as a quaternion (4 numbers). Two quaternions can be mixed easily, two rvecs cannot. |
| 65 | `_rvec(q)` | The way back, quaternion -> rvec |
| 83 | *class* `PoseFilter` | Makes the pose of every marker steady |
| 95 | `PoseFilter.__init__(alpha, hold_s, flip_deg)` | alpha = how much of the new value is used (small = steadier but slower), hold_s = seconds a lost marker stays, |
| 104 | `PoseFilter.update(mid, rvec, tvec, now)` | A new measurement of the marker mid. Returns the smoothed pose. |
| 136 | `PoseFilter.active(now)` | All markers that are visible, or were visible a moment ago |

### `tracker/pose_live.py`

| Line | Name | What it does |
|---|---|---|
| 48 | `draw_box(img, rvec, tvec, K, d, s, color)` | Draws a wire box that stands on the marker |
| 73 | `main` | The whole program |

### `calib/board.py`

| Line | Name | What it does |
|---|---|---|
| 39 | `dictionary()` | Loads the marker family |
| 47 | `detector()` | The marker detector that all our programs use |
| 60 | `board(marker_len, sep, first_id)` | Description of the printed sheet |
| 71 | `save_camera(path, K, dist, size, rms, extra)` | Writes the calibration into a file |
| 95 | `load_camera(path)` | Reads the calibration |

### `calib/calibrate.py`

| Line | Name | What it does |
|---|---|---|
| 41 | `collect(images, det)` | Finds the markers in all pictures |
| 61 | `run(views, size, sep, first_id, flags)` | One calibration with the assumed gap `sep` |
| 85 | `main` | The whole program |

### `calib/capture_calib.py`

| Line | Name | What it does |
|---|---|---|
| 48 | `screen_view(frame, cam_rotate)` | Camera picture -> picture for the small screen |
| 69 | `descriptor(corners, w, h)` | Describes a view of the sheet with 5 numbers, to compare two views |
| 96 | `main` | The whole program |

### `renderer/ar_live.py`

| Line | Name | What it does |
|---|---|---|
| 59 | *class* `Stream` | Holds the newest JPG picture and sends it to browsers |
| 65 | `Stream.__init__()` | Prepares the place for the picture |
| 72 | `Stream.put(jpg)` | A new picture is ready |
| 83 | `Stream.serve(port)` | Starts the web server |
| 90 | *class* `H` | Answers the requests of a browser |
| 94 | `Stream.log_message()` | Would print every request |
| 101 | `Stream.do_GET()` | The browser asks for an address |
| 164 | `main` | The whole program |

### `renderer/content_preview.py`

| Line | Name | What it does |
|---|---|---|
| 49 | `wall_pose(x_m, dist_m, yaw_deg, pitch_deg, roll_deg, table)` | Invents the position of a marker |
| 76 | `main` | The whole program |

### `renderer/fbscreen.py`

| Line | Name | What it does |
|---|---|---|
| 23 | `find_tft()` | Searches for the small screen among all screens |
| 50 | *class* `FBScreen` | The screen as a file |
| 61 | `FBScreen.__init__(dev, rotate)` | Opens it |
| 86 | `FBScreen.show(bgr)` | Shows a picture |

### `renderer/tft_orient_test.py`

| Line | Name | What it does |
|---|---|---|
| 55 | `picture(w, h, n, mad)` | Draws the test picture with the number n |

### `authoring/import_scan.py`

| Line | Name | What it does |
|---|---|---|
| 30 | `main` | The whole program |

### `authoring/make_examples.py`

| Line | Name | What it does |
|---|---|---|
| 36 | `lathe(profile, segments)` | Makes a round body, like a potter's wheel |
| 113 | `box(x0, y0, z0, x1, y1, z1)` | A box between two corners |
| 143 | `merge(parts)` | Puts several bodies together |
| 161 | `write_obj(path, V, N, F, comment)` | Saves a body as an .obj file |
| 183 | `vase()` | The example "vase", a round body |
| 194 | `column()` | Base, ring, shaft, ring, plate |
| 241 | `pyramid()` | Six steps and a small temple |
| 273 | `main` | The whole program |

### `authoring/make_marker_sheet.py`

| Line | Name | What it does |
|---|---|---|
| 45 | `exhibits(content)` | Marker ID and title of all exhibits |
| 63 | `main` | The whole program |
| 101 | `cell(k)` | Top left corner of the field number k |
| 117 | `text(...)` | Writes black text onto the page |

### `authoring/make_model_pictures.py`

| Line | Name | What it does |
|---|---|---|
| 49 | `project(pts, rv, tv, K)` | Where are these 3D points in the picture? |
| 57 | `picture(ren, ex, dic)` | Picture of one exhibit |
| 101 | `main` | The whole program |

### `authoring/make_museum_examples.py`

| Line | Name | What it does |
|---|---|---|
| 103 | `main` | The whole program |

### `authoring/make_test_narration.py`

| Line | Name | What it does |
|---|---|---|
| 83 | `say(text, path, ps1)` | Speaks one sentence into a WAV file |
| 91 | `main` | The whole program |

### `authoring/server.py`

| Line | Name | What it does |
|---|---|---|
| 82 | `touch_changed()` | Tells the running guide "something has changed" |
| 92 | `read_manifest(folder)` | Reads the manifest.json of one exhibit |
| 102 | `list_exhibits()` | List of all exhibits for the left side of the page |
| 140 | `validate(folder, m)` | Checks everything that comes from the browser and makes a clean manifest |
| 217 | `audio_duration(path)` | Length of a sound file in seconds |
| 234 | *class* `Handler` | Answers the requests. A new object is made for every request. |
| 242 | `Handler._send(code, body, ctype)` | Sends an answer. code = number (200 = OK), body = content, ctype = kind of content |
| 267 | `Handler._err(code, msg)` | Sends an error message |
| 274 | `Handler._body()` | Reads what the browser has sent |
| 288 | `Handler._route()` | Takes the address apart |
| 307 | `Handler._folder(name)` | Checks a folder name from the browser |
| 318 | `Handler.log_message()` | Python calls this for every request |
| 328 | `Handler.do_GET()` | The browser wants to have something |
| 399 | `Handler._marker_png(mid)` | A printable picture of one marker |
| 429 | `Handler._preview(folder)` | Picture of the exhibit, made by the real renderer |
| 465 | `Handler.do_PUT()` | The browser wants to save something |
| 594 | `Handler.do_DELETE()` | Remove an exhibit. It is only MOVED to content/.trash, so it can be brought back. |
| 628 | `main` | Starts the server |

### `authoring/tag.py`

| Line | Name | What it does |
|---|---|---|
| 39 | `load(name)` | Reads all files with this name (manifest.json or untagged.json) |
| 56 | `swap(folder, m, new, old)` | Writes the settings m into the file `new` and removes the file `old` |
| 79 | `show(marker, folder, m)` | Prints a small picture of the connection |
| 89 | `untag(marker)` | Takes model and sound off a marker |
| 107 | `tag(marker, name)` | Puts an exhibit on a marker |
| 149 | `main(a)` | a = the words after the program name |

### `authoring/tts_narration.py`

| Line | Name | What it does |
|---|---|---|
| 44 | `speak_to_wav(text, wav, voice, speed)` | Speaks one sentence into a WAV file |
| 78 | `to_pcm(wav)` | WAV file -> plain samples (one channel, 16 bit) |
| 88 | `make(folder, voice, speed, gap_s, lead_s)` | Makes the sound and the captions of one exhibit |
| 138 | `main` | The whole program |

### `authoring/web/index.html`

| Line | Name | What it does |
|---|---|---|
| 245 | `api(method, url, body, type)` | Sends a request to server.py and returns the answer |
| 261 | `loadList()` | Fills the list on the left |
| 296 | `showEditor()` | Shows an empty form and connects its buttons |
| 320 | `fill(m)` | Writes the values of a manifest into the form ("??" and "\|\|" = use this if there is no value) |
| 340 | `open(folder)` | Opens an exhibit in the editor |
| 369 | `newExhibit()` | Empty form for a new exhibit |
| 385 | `addCue(t, text, focus)` | Adds one row to the table of the captions |
| 406 | `folderName()` | Reads and checks the folder name |
| 418 | `uploadModel()` | Sends the chosen 3D model to the server |
| 442 | `uploadAudio()` | Sends the chosen sound to the server, which converts it |
| 468 | `collect()` | Reads the whole form and makes a manifest from it |
| 491 | `save()` | Button "Save" |
| 515 | `preview()` | Loads a new preview picture |
| 525 | `del()` | Button "Delete" |
| 542 | `loadVol()` | Asks the server for the current loudness |

### `scripts/tft_probe.py`

| Line | Name | What it does |
|---|---|---|
| 39 | `rd(off)` | Reads the register at the position off |
| 47 | `wr(off, v)` | Writes the value v into the register at the position off |
| 55 | `fsel(pin, mode)` | What a pin is used for: 0 = input, 1 = output |
| 67 | `setp(pin, v)` | Switches a pin on (1) or off (0) |
| 75 | `get(pin)` | Reads if a pin is on or off |
| 83 | `clk_byte(out)` | Sends one byte and receives one byte at the same time |
| 109 | `command(cmd, nread, dummy_bit)` | Sends a command and reads nread bytes as the answer |

### `tests/audio_lag_check.py`

| Line | Name | What it does |
|---|---|---|
| 41 | `aplay_pid()` | Finds the process number of the running program aplay |
| 63 | `alsa_ms()` | Milliseconds of sound in the buffer of the sound card |
| 81 | `main` | The whole program |

### `tests/latency_test.py`

| Line | Name | What it does |
|---|---|---|
| 45 | `main` | The whole program |

### `tests/show_markers.py`

| Line | Name | What it does |
|---|---|---|
| 33 | `frame_for(ids, W, H, frac)` | A white picture with the markers side by side |
| 65 | `main` | The whole program |

### `tests/test_guide.py`

| Line | Name | What it does |
|---|---|---|
| 66 | *class* `FakePlayer` | Pretends to be the sound player |
| 72 | `FakePlayer.__init__(ids, dur)` | ids = exhibits with sound, dur = length in seconds |
| 81 | `FakePlayer.has(i)` | Does the exhibit i have a sound? |
| 88 | `FakePlayer.duration(i)` | Length of the sound |
| 95 | `FakePlayer.play(i, start)` | Order "play" |
| 104 | `FakePlayer.pause()` | Order "pause" |
| 111 | `FakePlayer.resume()` | Order "continue" |
| 118 | `FakePlayer.stop()` | Order "stop" |
| 125 | `FakePlayer.ended()` | Is the sound finished? |
| 132 | `FakePlayer.position()` | Where is the voice? |
| 140 | `lib_with_cues(cues)` | A pretend exhibit collection in which every exhibit has these captions |
| 150 | *class* `GuideTest` | When does the narration start, pause and stop? (the states in renderer/narration.py) |
| 154 | `GuideTest.setUp()` | Runs before every test: a fresh player and a fresh guide |
| 163 | `GuideTest.start(i, t)` | Helper: look at the marker i long enough, so that the narration starts |
| 174 | `GuideTest.test_start_needs_dwell` | TEST: the marker must be visible for 0.4 seconds before the sound starts |
| 193 | `GuideTest.test_glance_does_not_start` | TEST: a short look does not start anything |
| 206 | `GuideTest.test_nearest_exhibit_wins` | TEST: with two markers the nearer one wins |
| 217 | `GuideTest.test_marker_without_narration_is_ignored` | TEST: a marker without sound does nothing |
| 228 | `GuideTest.test_short_loss_keeps_playing` | TEST: if the marker disappears for a short time, the sound continues |
| 243 | `GuideTest.test_long_loss_pauses_then_resumes` | TEST: longer loss = pause; seen again = continue |
| 262 | `GuideTest.test_lost_too_long_is_forgotten` | TEST: after a very long loss the exhibit is forgotten |
| 277 | `GuideTest.test_switch_keeps_old_position` | TEST: if you go to another exhibit and come back, the first one continues where it was |
| 304 | `GuideTest.test_no_switch_while_current_in_view` | TEST: another marker nearby does not interrupt while the current one is visible |
| 317 | `GuideTest.test_done_then_walk_away_and_back_replays` | TEST: after the end you must walk away and come back to hear it again |
| 346 | `GuideTest.test_pause_button_holds` | TEST: the pause button holds the sound, whatever the camera sees |
| 367 | `GuideTest.test_held_then_walk_to_other_exhibit` | TEST: while held, another exhibit can still be started |
| 382 | `GuideTest.test_replay_button` | TEST: the replay button |
| 405 | `GuideTest.test_caption_follows_audio_clock` | TEST: the captions follow the position of the voice |
| 433 | *class* `VolumeTest` | Limits of the volume |
| 437 | `VolumeTest.test_volume_is_clamped` | TEST: the volume stays between 0 and 1 |
| 449 | *class* `AudioOutTest` | Finding the headphone jack |
| 453 | `AudioOutTest.test_finds_the_jack` | TEST: the headphone jack is found among the sound cards |
| 475 | *class* `SettingsTest` | Reading and writing settings.conf |
| 479 | `SettingsTest.read(data, env)` | Helper: writes `data` into a temporary file and reads it as settings |
| 494 | `SettingsTest.test_shipped_file_has_no_problems` | TEST: our own settings.conf is fine |
| 503 | `SettingsTest.test_missing_file_gives_defaults` | TEST: without a file the normal values are used |
| 511 | `SettingsTest.test_values_comments_and_windows_file` | TEST: comments, spaces and files from Windows are understood |
| 521 | `SettingsTest.test_bad_lines_are_reported_and_ignored` | TEST: wrong lines are reported and ignored |
| 536 | `SettingsTest.test_save_changes_one_line_only` | TEST: save() changes only the one line |
| 580 | `SettingsTest.test_environment_wins` | TEST: environment variables are stronger than the file |
| 590 | *class* `ScreenTurnTest` | "upside down" on the screen |
| 596 | `ScreenTurnTest.setUp()` | Test pictures |
| 605 | `ScreenTurnTest.px(data)` | Helper: bytes for the screen -> list of pixels |
| 616 | `ScreenTurnTest.test_both_ways_to_the_panel` | TEST: both ways to the screen (GPU picture, OpenCV picture) |
| 632 | `ScreenTurnTest.test_direct_driver` | TEST: the slower way in the class TFT does the same |
| 664 | *class* `ContentTest` | The exhibits |
| 668 | `ContentTest.test_shipped_content_is_valid` | TEST: our own exhibits are complete |
| 693 | `ContentTest.test_spin_from_settings_unless_the_exhibit_has_its_own` | TEST: turning speed from settings.conf, unless the exhibit has its own |
| 734 | `ContentTest.test_duplicate_marker_and_broken_package` | TEST: a marker that is used twice, and an exhibit with a missing file |
| 763 | *class* `ObjTest` | Reading a 3D file |
| 767 | `ObjTest.test_quad_is_normalised_z_up` | TEST: a square becomes two triangles with size 1 |

### `systemc-model/demo.py`

| Line | Name | What it does |
|---|---|---|
| 39 | `run(cases)` | Runs several simulations, returns their results as tables name -> value |
| 44 | `one(c)` | One simulation |
| 60 | `video(...)` | Settings for a simulation of the picture; the given ones replace the normal ones |
| 68 | `audio(pages)` | Settings for a simulation of the sound; pages = size of the pipe |
| 76 | `table(head, rows)` | Prints a table |
| 88 | `step1` | STEP 1: compare the simulation with the measurements on the real Pi |
| 113 | `step2` | STEP 2: what if the main program sent the picture to the screen itself? |
| 125 | `step3` | STEP 3: newest picture, or a queue? |
| 139 | `step4` | STEP 4: different speeds of the screen connection |
| 156 | `step5` | STEP 5: the problem that the simulation found: too much sound is waiting |
| 177 | `main` | The whole program |

### `systemc-model/make_charts.py`

| Line | Name | What it does |
|---|---|---|
| 27 | `text(x, y, s, ...)` | One piece of text at a position |
| 38 | `frame(title, sub, ymax, step, ylab)` | Title, grid lines and numbers at the left side |
| 65 | `spi_chart(rows)` | Chart 1: pictures per second for different speeds of the screen connection |
| 108 | `bar(x, w, y0, y1, col)` | A bar with round corners at the top |
| 119 | `audio_chart(audio, stall)` | Chart 2: small or big pipe for the sound? |
| 162 | `main` | The whole program |

### `systemc-model/run_experiments.py`

| Line | Name | What it does |
|---|---|---|
| 51 | `run(...)` | One simulation, returns its results as a table name -> value |
| 63 | `many(cases)` | Several simulations at the same time |
| 72 | `avg(base, key, seeds)` | Average of one result over three different random start values |
| 82 | `calibrate()` | Finds the numbers that cannot be measured directly |
| 93 | `fit_stages(gil, cam)` | Adjusts the four working times |
| 108 | `at60(gc)` | Result at 60 pictures per second for one pair (gil, cam_ms) |
| 119 | `error(r)` | How far is this from the measurement (48.8 and 53.8)? |
| 162 | `checks(cal)` | Compares the simulation with measurements that were not used above |
| 206 | `whatifs(cal)` | What would happen if ...? |
| 259 | `report(cal, fit, chk, w)` | Writes all results as a text with tables |
| 307 | `main` | The whole program |

### `systemc-model/src/audio.h`

| Line | Name | What it does |
|---|---|---|
| 31 | *class* `Pipe` | The pipe between our program and aplay |
| 83 | *class* `SoundCard` | The program aplay and the sound card |
| 172 | *class* `AudioThread` | Our own sound thread and the visitor who starts and pauses |

### `systemc-model/src/common.h`

| Line | Name | What it does |
|---|---|---|
| 37 | *class* `Params` | All settings with their normal values (they can be changed when starting the program) |
| 91 | *class* `Rng` | Random numbers |
| 110 | *class* `Stats` | Collects measured values under a name |
| 141 | *class* `Cpu` | Working time of a Python thread, with the "GIL" |

### `systemc-model/src/main.cpp`

| Line | Name | What it does |
|---|---|---|
| 21 | `set_param(p, k, v)` | Changes one setting, for example k = "cam_fps", v = "60". false = unknown name |
| 58 | `sc_main` | SystemC starts here (instead of the usual main) |

### `systemc-model/src/video.h`

| Line | Name | What it does |
|---|---|---|
| 28 | *class* `Frame` | One camera picture. Only facts about it are needed, not the pixels. |
| 43 | *class* `Scene` | When do markers appear? |
| 67 | *class* `frame_if` | What every "place between two threads" must be able to do |
| 78 | *class* `LatestFrame` | Our solution, only one place; a new picture replaces the old one |
| 100 | *class* `FrameFifo` | The other solution, for comparison: a queue |
| 130 | *class* `Camera` | Gives a picture to the main program and to the tracker 30 (or 60) times per second |
| 182 | *class* `PoseStore` | The last marker position found by the tracker |
| 192 | *class* `TrackerThread` | Finds the markers (class Tracker in renderer/ar_tft.py) |
| 241 | *class* `Panel` | The screen, the receiver of the bytes |
| 274 | *class* `Display` | The screen process (_display_proc in renderer/tft_spi.py) |
| 354 | *class* `MainLoop` | The main loop (function main in renderer/ar_tft.py) |
