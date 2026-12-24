# Showing the UML diagrams and the SystemC model

A script for presenting the **design side** of the project to others. About 10 minutes, or 3 with the short version
at the end. Lines marked **SAY** can be read out as they are or put in your own words.

**The whole idea in one line:** UML is the *map* of the guide (which parts there are and how they talk).
SystemC is the *stopwatch* (when things happen, and what would happen if we changed the design).

| Part | Who | Time | On the screen |
|---|---|---|---|
| 1. Opening | A | 0.5 min | the guide itself, or `1_use_case` |
| 2. UML: four diagrams | A (1, 4), B (2, 3) | 5 min | the four pictures in `docs/uml/` |
| 3. SystemC: five live steps | C | 4 min | a terminal with `python demo.py` |
| 4. Closing | C | 0.5 min | step 5 still on the screen |

## Before you start (5 minutes, on the laptop you will use)

You need the project folder and a Windows 10 or newer laptop with Python. No internet, no Raspberry Pi, nothing else to
install.

1. Drag the four `.svg` files from `docs/uml/` into an Edge or Chrome window, one tab each (Ctrl + wheel zooms). Do not
   double-click them: some laptops open them in Internet Explorer.
2. Open a terminal in the project folder and run the live part once, so you know it works on this laptop:
   ```
   cd systemc-model
   python demo.py
   ```
   Press Enter for each step. You should see the same numbers as in part 3 below.
3. Make the terminal text bigger (Ctrl + plus), then start `python demo.py` again and leave it at step 1.
4. Best with the real guide next to you, switched on, with one printed marker. It is not required.

---

## 1. Opening (A)

**SAY:**
> You have seen what the guide does. Now we show how it is built and how we checked our design decisions. We used two tools.
> UML diagrams show the parts and how they work together. A SystemC model simulates the timing on a PC, so we can try
> a change without touching the device.

---

## 2. The UML diagrams

### 2.1 Use case: who uses it, and for what (A, 45 s)

![Use case diagram](../docs/uml/1_use_case.svg)

**POINT AT:** the two stick figures at the top, then the two boxes under them.

**SAY:**
> There are two kinds of people. The visitor, on the left, only points the guide at an exhibit. The 3D model and the
> narration follow by themselves: that is what "include" means. The curator, on the right, adds exhibits in a web
> page, without writing code.

**If the guide is next to you:** point it at a marker now.

### 2.2 Component: what is inside (B, 1.5 min)

![Component diagram](../docs/uml/2_component.svg)

**POINT AT, in this order:** Camera thread → Tracker thread → Main loop → display process → Hardware box.

**SAY:**
> This is everything that runs on the Raspberry Pi. Follow one picture: the camera thread takes it, the tracker finds
> the marker, the main loop draws the 3D model with the graphics chip, and the display process sends it to the screen.
>
> Two decisions are visible here. First, the arrows from the camera say "newest frame": nobody works through old
> pictures, so there is no growing delay. Second, the display has its own process on its own processor core, because
> sending a picture to the screen takes 20 milliseconds. We will test both decisions with SystemC in a moment.

**POINT AT:** the bottom, NarrationPlayer → aplay → jack.

> The sound takes its own way out, at the bottom. Remember this pipe, we come back to it at the end.

### 2.3 Sequence: what happens in one picture (B, 1.5 min)

![Sequence diagram](../docs/uml/3_sequence_marker_to_sound.svg)

**POINT AT:** time runs from top to bottom. Follow the numbers on the arrows.

**SAY:**
> This happens 30 times per second. Arrows 1 to 3: picture in, marker found, in 14 to 19 milliseconds. Arrows 4 to 8: the
> main loop prepares the view and tells the state machine which exhibits are visible. The box in the middle happens
> only when you have looked at an exhibit for 0.4 seconds: then the narration starts. Arrows 13 to 16 fetch the right
> caption by asking the sound player how far it is. Arrows 17 to 20 draw the picture and send it to the screen.
>
> From a marker appearing to knowing its position takes 130 milliseconds, measured on the device.

### 2.4 State machine: when the voice plays (A, 1.5 min)

![State machine diagram](../docs/uml/4_state_machine.svg)

**POINT AT:** start at the black dot (IDLE), then TRACKING, PLAYING, LOST.

**SAY:**
> The narration is always in exactly one of these six states. It waits in IDLE. When it sees an exhibit it goes to
> TRACKING, and after 0.4 seconds to PLAYING, so walking past does not start anything. Look away for more than a second:
> LOST, it pauses and remembers the place. Look back: it continues. Stay away for 20 seconds and it forgets.

**If the guide is next to you, do it live while you point:**

| Do this | The caption bar shows | State |
|---|---|---|
| Point at the marker | `...`, then `>` | TRACKING, then PLAYING |
| Turn away for 2 seconds | `\|\|` | LOST |
| Turn back | `>` again, from the same place | PLAYING |

The PAUSE and REPLAY buttons are in the diagram and in the code, but **not wired yet**. Say so.

---

## 3. The SystemC model, live (C)

**SAY:**
> SystemC is a C++ library, an IEEE standard, for simulating hardware and software together. Our model
> has the main parts of the component diagram: camera, tracker, main loop, screen and sound. It does not process
> pictures or play sound. It only simulates how long everything takes. One minute of the guide takes less than a
> second to simulate.

Now press Enter through `python demo.py`. For each step: read the question at the top, let people look at the table,
then say the line.

### Step 1: Does the model match the real device?

| | Pi (measured) | Model |
|---|---|---|
| Send one picture to the screen, 83.3 MHz | 15.7 ms | 15.6 ms |
| Screen rate, 30 fps cap (how we run it) | 30.0 fps | 30.0 fps |
| Marker appears → position known, 60 fps cap | 112 ms | 114 ms |
| Sound waiting in the queue | 719 ms | 760 ms |
| Screen rate, 60 fps cap, 1 marker (weak spot) | 39.7 fps | 46.8 fps |

> First: can we trust it? None of these measurements was used to tune the model. Four of the five rows are close.
> The last row is 18 percent too high, so at 60 frames per second we only trust the direction, not the exact number.
> We run at 30.

### Step 2: Why does the screen have its own process?

| | Screen rate |
|---|---|
| Own process on its own core (our design) | 30.0 fps |
| Main program writes to the screen itself | 27.9 fps |

> This is the first decision from the component diagram. Without the separate process we would miss our 30 frames per
> second.

### Step 3: Why keep only the newest picture instead of a queue?

| Age of the picture you see | 30 fps | 60 fps, busy |
|---|---|---|
| Newest picture only (our design) | 108 ms | 116 ms |
| Queue of 4 pictures | 108 ms | 186 ms |

> This is the second decision. As long as the Pi keeps up there is no difference. When it is busy, a queue makes
> everything you see 70 milliseconds older, and the model would lag behind your hand.

### Step 4: Would a faster screen connection help?

| Screen clock | One picture | 30 fps cap | 60 fps cap |
|---|---|---|---|
| 41.7 MHz | 30.4 ms | 30.0 fps | 32.9 fps |
| 62.5 MHz (ours) | 20.6 ms | 30.0 fps | 48.6 fps |
| 83.3 MHz | 15.6 ms | 30.0 fps | 53.6 fps |
| 125 MHz | 10.7 ms | 30.0 fps | 53.6 fps |

(The program prints two more rows: 50 and 71.4 MHz.)

> No. At 30 frames per second every speed is enough. Even at 60, going above about 70 megahertz brings nothing,
> because then the processor is the limit. So the screen connection is not what holds us back.

If someone asks why we did not just take the slowest clock: our screen module only shows a picture between 55.6 and
83.4 MHz (measured). The model does not know that; it has no electrical signals.

### Step 5: What did the model find that we had missed?

| Queue in front of the sound card | Sound starts after | Captions early by |
|---|---|---|
| 64 KB (Linux default, what we have) | 773 ms | 660 ms |
| 16 KB (possible fix) | 293 ms | 180 ms |

> This is why the model was worth building. Remember the pipe at the bottom of the component diagram? Our program
> assumed 100 milliseconds of sound were waiting. The model said about 760, because Linux puts a large buffer into
> that pipe. Then we measured it on the Raspberry Pi: 719 milliseconds. So the model found a real mistake in our own
> understanding.

**To show the measurement live** (Pi switched on, guide running; type it in a second terminal, about 3 seconds):
```
ssh pi@192.168.1.253 "python3 ar-museum-guide/tests/audio_lag_check.py"
```

---

## 4. Closing (C)

**SAY:**
> So the UML diagrams show where the design decisions are. The SystemC model supports two of them, and it found one
> thing to improve. And we checked that finding on the real device.

---

## Same part, three views (if someone wants to see code)

| Part | Box in the component diagram | Real code on the Pi | SystemC model |
|---|---|---|---|
| Newest-picture hand-off | Camera thread | `renderer/viewport.py:49` | `systemc-model/src/video.h:78` |
| Finding the marker | Tracker thread | `renderer/ar_tft.py:353` | `systemc-model/src/video.h:192` |
| Drawing and captions | Main loop | `renderer/ar_tft.py:452` | `systemc-model/src/video.h:354` |
| Sending to the screen | ILI9341 driver → screen | `renderer/tft_spi.py:347` | `systemc-model/src/video.h:274` and `:122` |
| Sound | NarrationPlayer → aplay → jack | `renderer/narration.py:292` | `systemc-model/src/audio.h:31`, `:42` and `:90` |

Best one to open: `video.h:256`. It is the screen in a few lines: the bytes come in as a TLM-2.0 transaction, and the
time is simply bytes × 8 ÷ clock speed.

## Questions you may get

**Did you draw the UML before or after coding?** These four were drawn from the finished code, so they match it. The
state machine was planned in week 1 and extended later (buttons).

**Does SystemC run on the Raspberry Pi?** No, only on the PC. The guide itself is Python, with OpenCV and the graphics chip
doing the heavy work.

**Why simulate if you have the real device?** To try things we do not have or do not want to build, such as another
screen clock or another design. It takes seconds instead of a rebuild, and a wrong idea shows up as a wrong number.

**Which numbers did you put into the model?** The measured time of each work step, plus a few values fitted so that the model
matches one set of measurements. Then we checked it against other measurements. All are in
`systemc-model/results/RESULTS.md`.

**Why is the 60 fps row 18 percent off?** Several Python threads compete for the processor there, and our model of that
is simple.

**In step 2 the difference is only 2 frames. Is that worth a process?** On the real device it was worse: writing to the
screen inside the main program took 30 to 200 ms at times. The model has only average times, not such rare hiccups.

**Are the captions really too early?** By the numbers yes, about 0.6 seconds. It is small enough that we left it for
now; the change is described in `docs/REMAINING_WORK.md` (B9).

**What is TLM?** Transaction-level modelling: we simulate "send 4096 bytes" as one step instead of every single bit. It
is much faster and still gives the right time.

## Do not say

- that SystemC runs on the guide, or that the guide is written in C++;
- that the model is exact (it is close at 30 fps, rough at 60);
- that the sound delay was measured by ear or microphone: we counted the sound waiting in the queue;
- that the sound queue is fixed, or that the buttons are wired. Both are still open.

## If something goes wrong

| Problem | Do this |
|---|---|
| `demo.py` does not start | Use the tables in part 3: they are the same output. Or show `systemc-model/results/spi_clock.png` and `audio_pipe.png` |
| `python` is not found | Try `py demo.py` |
| Windows or the antivirus blocks `model.exe` | Use the tables. This is why you try it before the talk |
| Text in the component diagram is too small | Zoom in on the SVG in the browser and follow the arrows |
| The Pi is off or not reachable | Skip the live measurement and say the number: 719 ms, measured on 24 December 2026 |

## Short version (3 minutes, one person)

1. **Component diagram:** follow one picture from the camera to the screen. Point at "newest frame" and at the separate display process.
2. **`python demo.py 1`:** the model matches the real device.
3. **`python demo.py 5`:** it found something we had missed, and we confirmed it on the Pi.
4. Say the closing line.
