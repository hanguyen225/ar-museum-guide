# Showing how a model and a voice are tagged to a marker

About 3 minutes. The idea in one line: **a marker is only a number; the tag decides which 3D model and which voice belong to it.**

Marker 17 (Aphrodite) is **untagged on the Pi** right now, ready for this demo. Her model and audio are still there; only the tag is
missing.

## Before you start

- Print `markers/17_Aphrodite.png`, and `markers/30_Spare.png` if you also do step 4.
- Use the version that starts by itself with the Pi, not the one from the final report.
- Open a terminal on the laptop, on the same network as the Pi.
- See what is tagged: marker 17 must be missing, with Aphrodite under "no marker".
  ```
  ssh pi@192.168.1.253 "python3 ~/ar-museum-guide/authoring/tag.py"
  ```

## The demo

**1. Point at marker 17.** Only the camera picture is visible.

> The device sees this marker, but nothing is tagged to it. For now it is just a printed square.

**2. Tag it.** Keep the device on the marker. The picture stands still for about 5 seconds, then Aphrodite appears and the voice starts.

```
ssh pi@192.168.1.253 "python3 ~/ar-museum-guide/authoring/tag.py tag 17 aphrodite"
```

> Now I tag a 3D model and an audio file to marker 17. The guide notices the change by itself and loads it. No restart, no
> programming.

**3. Show the tag itself.** It is three lines of text:

```
ssh pi@192.168.1.253 "grep -E 'marker_id|model.obj|m4a' ~/ar-museum-guide/content/exhibit_17_aphrodite/manifest.json"
```

> This is the whole tag: marker 17, this model, this audio.

**4. Optional: move her to another marker.** Run these two, then point at marker 30.

```
ssh pi@192.168.1.253 "python3 ~/ar-museum-guide/authoring/tag.py untag 17"
```
```
ssh pi@192.168.1.253 "python3 ~/ar-museum-guide/authoring/tag.py tag 30 aphrodite"
```

> The same statue, now on a different marker. The marker itself knows nothing about her.

**Ready for the next time:** `untag 30` if you did step 4, otherwise `untag 17`.

## The same thing in the web tool

This is how a museum would do it, without a terminal. Start it, and leave this window open:

```
ssh -t pi@192.168.1.253 "python3 ~/ar-museum-guide/authoring/server.py"
```

Then open `http://192.168.1.253:8000` in a browser. Aphrodite is in the list only while she is tagged.

![The web tool with Aphrodite open](images/web_tool.jpg)

- **Change a tag:** pick an exhibit, change **Marker ID**, press **Save**.
- **New exhibit:** **+ New exhibit**, a folder name, a free Marker ID, a title, an OBJ model, an audio file, captions, **Save**.
- **Marker to print:** the **Printable marker** button.
- An ID that is already in use is refused.

## Questions you may get

**Is the model stored in the marker?** No. The marker only holds a number from 0 to 249. The model and audio are on the Pi.

**How many exhibits are possible?** 250 different numbers with this kind of marker.

**Why does it take 5 seconds?** After a change, the guide loads all exhibits again. While you walk around, nothing has to load.

## If something goes wrong

| Problem | Do this |
|---|---|
| Nothing appears after 10 seconds | Run the list command. If 17 shows Aphrodite, look away and back at the marker |
| "marker 17 already has ..." | It is already tagged. Run `untag 17` first |
| "nothing is tagged to marker 17" | It is already untagged. Go on with step 1 |
| A box flashes on the marker after untagging | Normal, it lasts a moment |
