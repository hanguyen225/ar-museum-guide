#!/usr/bin/env python3
# ====================================================================================================
# FILE: tests/test_guide.py  -  AUTOMATIC TESTS. They run on any PC, without camera, screen or sound.
#
# Each function that starts with "test_" checks one thing. assertEqual(a, b) means "a must be equal to b, otherwise the
# test has failed". Instead of the real sound player there is a FakePlayer that only writes down what it was told to do.
# Groups: GuideTest (when does the narration start, pause, stop), VolumeTest, AudioOutTest (finding the jack),
#         SettingsTest (settings.conf), ScreenTurnTest (upside down), ContentTest (exhibits), ObjTest (3D file)
# ====================================================================================================
"""Unit tests that run without the Pi (no camera, screen, GPU or sound card).

Idea and most cases from Tran Gia Huy's tests/test_wp3.py (WP3 branch, 2026-12-23), rewritten for
our modules: the narration state machine (renderer/narration.py Guide, with a fake player), the
buttons' effect on it, exhibit packages (renderer/content.py), the OBJ loader, the jack finder.

  python -m unittest discover -s tests -v          # on the PC or the Pi
"""
# glob: finds files by a pattern such as *.png
import glob
# json: reads and writes JSON text (the manifest.json files)
import json
# os: files, folders, paths and environment variables
import os
# sys: things about the running Python itself (program arguments, import path, exit)
import sys
# tempfile: temporary files and folders
import tempfile
# types: SimpleNamespace, a tiny object with any fields we like (used as a stand-in in tests)
import types
# unittest: Python's built-in test framework
import unittest

# Folder of this file
HERE = os.path.dirname(os.path.abspath(__file__))
# Project folder
ROOT = os.path.join(HERE, "..")
# Let Python find our program files
sys.path.insert(0, os.path.join(ROOT, "renderer"))

# numpy, for comparing arrays
import numpy as np  # noqa: E402

# Try ...
try:
    # ... to load the library of the screen connection
    import spidev  # noqa: F401
# A PC does not have it:
except ImportError:                             # PC: tft_spi.py only needs the name, no screen is opened here
    # use an empty replacement
    sys.modules["spidev"] = types.ModuleType("spidev")
# The file that finds the audio jack
import audio_out  # noqa: E402
# The file that reads settings.conf
import settings  # noqa: E402
# The screen driver
import tft_spi  # noqa: E402
# The exhibits
from content import ContentLibrary, load_obj  # noqa: E402
# The narration
from narration import Guide, NarrationPlayer  # noqa: E402


# ----------------------------------------------------------------------------------------------------
# CLASS FakePlayer: pretends to be the sound player
# ----------------------------------------------------------------------------------------------------
class FakePlayer:
    """Stands in for NarrationPlayer: records the calls, position set by the test."""

    # ------------------------------------------------------------------------------------------------
    # __init__(ids, dur): ids = exhibits with sound, dur = length in seconds
    # ------------------------------------------------------------------------------------------------
    def __init__(self, ids=(20, 21), dur=30.0):
        # Remember both
        self.ids, self.dur = set(ids), dur
        # List of the orders it got, position, "finished?"
        self.calls, self.pos, self.done = [], 0.0, False

    # ------------------------------------------------------------------------------------------------
    # has(i): does the exhibit i have a sound?
    # ------------------------------------------------------------------------------------------------
    def has(self, i):
        # Look into the list
        return i in self.ids

    # ------------------------------------------------------------------------------------------------
    # duration(i): length of the sound
    # ------------------------------------------------------------------------------------------------
    def duration(self, i):
        # Always the same
        return self.dur

    # ------------------------------------------------------------------------------------------------
    # play(i, start): order "play"
    # ------------------------------------------------------------------------------------------------
    def play(self, i, start=0.0):
        # Write it down
        self.calls.append(("play", i, start))
        # Set the position
        self.pos, self.done = start, False

    # ------------------------------------------------------------------------------------------------
    # pause(): order "pause"
    # ------------------------------------------------------------------------------------------------
    def pause(self):
        # Write it down
        self.calls.append(("pause",))

    # ------------------------------------------------------------------------------------------------
    # resume(): order "continue"
    # ------------------------------------------------------------------------------------------------
    def resume(self):
        # Write it down
        self.calls.append(("resume",))

    # ------------------------------------------------------------------------------------------------
    # stop(): order "stop"
    # ------------------------------------------------------------------------------------------------
    def stop(self):
        # Write it down
        self.calls.append(("stop",))

    # ------------------------------------------------------------------------------------------------
    # ended(): is the sound finished?
    # ------------------------------------------------------------------------------------------------
    def ended(self):
        # The test decides
        return self.done

    # ------------------------------------------------------------------------------------------------
    # position(): where is the voice?
    # ------------------------------------------------------------------------------------------------
    def position(self):
        # The test decides
        return self.pos


# ----------------------------------------------------------------------------------------------------
# FUNCTION lib_with_cues(cues): a pretend exhibit collection in which every exhibit has these captions
# ----------------------------------------------------------------------------------------------------
def lib_with_cues(cues):
    # The pretend exhibit
    ex = types.SimpleNamespace(cues=cues)
    # get() always returns it
    return types.SimpleNamespace(get=lambda i: ex)


# ----------------------------------------------------------------------------------------------------
# CLASS GuideTest: when does the narration start, pause and stop? (the states in renderer/narration.py)
# ----------------------------------------------------------------------------------------------------
class GuideTest(unittest.TestCase):
    # ------------------------------------------------------------------------------------------------
    # setUp(): runs before every test: a fresh player and a fresh guide
    # ------------------------------------------------------------------------------------------------
    def setUp(self):
        # The fake player
        self.p = FakePlayer()
        # The real Guide, without captions and without messages
        self.g = Guide(lib_with_cues([]), self.p, log=lambda m: None)

    # ------------------------------------------------------------------------------------------------
    # start(i, t): helper: look at the marker i long enough, so that the narration starts
    # ------------------------------------------------------------------------------------------------
    def start(self, i=20, t=0.0):
        # See it at the time t; {20: 0.3} = marker 20, 0.3 m away
        self.g.update({i: 0.3}, t)
        # See it again a little later than the waiting time DWELL
        self.g.update({i: 0.3}, t + Guide.DWELL + 0.01)
        # Now it must play
        self.assertEqual(self.g.state, "PLAYING")

    # ------------------------------------------------------------------------------------------------
    # TEST: the marker must be visible for 0.4 seconds before the sound starts
    # ------------------------------------------------------------------------------------------------
    def test_start_needs_dwell(self):
        # Seen for the first time
        self.g.update({20: 0.3}, 0.0)
        # Only observing
        self.assertEqual(self.g.state, "TRACKING")
        # 0.2 seconds later
        self.g.update({20: 0.3}, 0.2)
        # No order to the player yet
        self.assertEqual(self.p.calls, [])
        # 0.41 seconds after the first time
        self.g.update({20: 0.3}, 0.41)
        # Now it plays from the beginning
        self.assertEqual(self.p.calls, [("play", 20, 0.0)])
        # and the delay was written down
        self.assertEqual(self.g.trigger_delays, [0.41])

    # ------------------------------------------------------------------------------------------------
    # TEST: a short look does not start anything
    # ------------------------------------------------------------------------------------------------
    def test_glance_does_not_start(self):
        # Seen
        self.g.update({20: 0.3}, 0.0)
        # Gone after 0.2 seconds
        self.g.update({}, 0.2)
        # Waiting again
        self.assertEqual(self.g.state, "IDLE")
        # No order to the player
        self.assertEqual(self.p.calls, [])

    # ------------------------------------------------------------------------------------------------
    # TEST: with two markers the nearer one wins
    # ------------------------------------------------------------------------------------------------
    def test_nearest_exhibit_wins(self):
        # 20 is 0.5 m away, 21 only 0.2 m
        self.g.update({20: 0.5, 21: 0.2}, 0.0)
        # the same half a second later
        self.g.update({20: 0.5, 21: 0.2}, 0.5)
        # 21 plays
        self.assertEqual(self.p.calls, [("play", 21, 0.0)])

    # ------------------------------------------------------------------------------------------------
    # TEST: a marker without sound does nothing
    # ------------------------------------------------------------------------------------------------
    def test_marker_without_narration_is_ignored(self):
        # Marker 99 is unknown
        self.g.update({99: 0.3}, 0.0)
        # one second later
        self.g.update({99: 0.3}, 1.0)
        # Still waiting
        self.assertEqual(self.g.state, "IDLE")

    # ------------------------------------------------------------------------------------------------
    # TEST: if the marker disappears for a short time, the sound continues
    # ------------------------------------------------------------------------------------------------
    def test_short_loss_keeps_playing(self):
        # It plays
        self.start()
        # gone, but less than a second
        self.g.update({}, 0.9)                       # inside the 1 s grace
        # back again
        self.g.update({20: 0.3}, 1.2)
        # Still playing
        self.assertEqual(self.g.state, "PLAYING")
        # and it was never paused
        self.assertNotIn(("pause",), self.p.calls)

    # ------------------------------------------------------------------------------------------------
    # TEST: longer loss = pause; seen again = continue
    # ------------------------------------------------------------------------------------------------
    def test_long_loss_pauses_then_resumes(self):
        # It plays
        self.start()
        # gone for more than a second
        self.g.update({}, 1.5)
        # State LOST
        self.assertEqual(self.g.state, "LOST")
        # Paused
        self.assertEqual(self.p.calls[-1], ("pause",))
        # Seen again
        self.g.update({20: 0.3}, 5.0)
        # Playing
        self.assertEqual(self.g.state, "PLAYING")
        # Continued, not started from the beginning
        self.assertEqual(self.p.calls[-1], ("resume",))

    # ------------------------------------------------------------------------------------------------
    # TEST: after a very long loss the exhibit is forgotten
    # ------------------------------------------------------------------------------------------------
    def test_lost_too_long_is_forgotten(self):
        # It plays
        self.start()
        # lost
        self.g.update({}, 1.5)
        # still lost after the time FORGET
        self.g.update({}, 1.5 + Guide.FORGET + 0.1)
        # Waiting
        self.assertEqual(self.g.state, "IDLE")
        # Player stopped
        self.assertEqual(self.p.calls[-1], ("stop",))

    # ------------------------------------------------------------------------------------------------
    # TEST: if you go to another exhibit and come back, the first one continues where it was
    # ------------------------------------------------------------------------------------------------
    def test_switch_keeps_old_position(self):
        # 20 plays
        self.start(20)
        # at the position 7.5 s
        self.p.pos = 7.5
        # 20 is lost and pauses
        self.g.update({}, 1.5)                       # 20 lost -> paused at 7.5 s
        # 21 is seen
        self.g.update({21: 0.3}, 2.0)
        # long enough
        self.g.update({21: 0.3}, 2.5)
        # Now 21 is the current one
        self.assertEqual(self.g.cur, 21)
        # and plays from the beginning
        self.assertEqual(self.p.calls[-1], ("play", 21, 0.0))
        # 21 is lost
        self.g.update({}, 4.0)                       # 21 lost too, then back to 20
        # 20 is seen again
        self.g.update({20: 0.3}, 4.5)
        # long enough
        self.g.update({20: 0.3}, 5.0)
        # 20 continues at 7.5 s
        self.assertEqual(self.p.calls[-1], ("play", 20, 7.5))

    # ------------------------------------------------------------------------------------------------
    # TEST: another marker nearby does not interrupt while the current one is visible
    # ------------------------------------------------------------------------------------------------
    def test_no_switch_while_current_in_view(self):
        # 20 plays
        self.start(20)
        # Three moments:
        for t in (1.0, 2.0, 3.0):
            # 21 is even nearer than 20
            self.g.update({21: 0.2, 20: 0.4}, t)
        # 20 stays the current one
        self.assertEqual(self.g.cur, 20)

    # ------------------------------------------------------------------------------------------------
    # TEST: after the end you must walk away and come back to hear it again
    # ------------------------------------------------------------------------------------------------
    def test_done_then_walk_away_and_back_replays(self):
        # It plays
        self.start()
        # The sound is finished
        self.p.done = True
        # update
        self.g.update({20: 0.3}, 10.0)
        # State DONE
        self.assertEqual(self.g.state, "DONE")
        # Still looking at it
        self.g.update({20: 0.3}, 11.0)               # still looking: no restart
        # Nothing starts
        self.assertEqual(self.g.state, "DONE")
        # Gone
        self.g.update({}, 12.0)
        # for long enough
        self.g.update({}, 12.0 + Guide.REPLAY_GAP + 0.1)
        # Waiting
        self.assertEqual(self.g.state, "IDLE")
        # Seen again
        self.g.update({20: 0.3}, 20.0)
        # long enough
        self.g.update({20: 0.3}, 20.5)
        # It plays from the beginning
        self.assertEqual(self.p.calls[-1], ("play", 20, 0.0))

    # ------------------------------------------------------------------------------------------------
    # TEST: the pause button holds the sound, whatever the camera sees
    # ------------------------------------------------------------------------------------------------
    def test_pause_button_holds(self):
        # It plays
        self.start()
        # Button pressed
        self.g.toggle_pause(1.0)
        # State HELD, paused
        self.assertEqual((self.g.state, self.p.calls[-1]), ("HELD", ("pause",)))
        # marker gone
        self.g.update({}, 5.0)                       # held: losing the marker changes nothing
        # marker back
        self.g.update({20: 0.3}, 6.0)                # nor seeing it again
        # Still held
        self.assertEqual(self.g.state, "HELD")
        # Button pressed again
        self.g.toggle_pause(7.0)
        # Playing, continued
        self.assertEqual((self.g.state, self.p.calls[-1]), ("PLAYING", ("resume",)))

    # ------------------------------------------------------------------------------------------------
    # TEST: while held, another exhibit can still be started
    # ------------------------------------------------------------------------------------------------
    def test_held_then_walk_to_other_exhibit(self):
        # 20 plays
        self.start(20)
        # Pause button
        self.g.toggle_pause(1.0)
        # 21 is seen
        self.g.update({21: 0.3}, 3.0)
        # long enough
        self.g.update({21: 0.3}, 3.5)
        # 21 plays
        self.assertEqual((self.g.cur, self.p.calls[-1]), (21, ("play", 21, 0.0)))

    # ------------------------------------------------------------------------------------------------
    # TEST: the replay button
    # ------------------------------------------------------------------------------------------------
    def test_replay_button(self):
        # Nothing to repeat
        self.g.replay(0.0)                           # nothing current, nothing in view
        # No order
        self.assertEqual(self.p.calls, [])
        # A marker is visible
        self.g.replay(0.0, visible={21: 0.4})        # nothing current: nearest in view
        # It plays
        self.assertEqual(self.p.calls[-1], ("play", 21, 0.0))
        # Finished
        self.p.pos, self.p.done = 30.0, True
        # update
        self.g.update({21: 0.4}, 1.0)
        # State DONE
        self.assertEqual(self.g.state, "DONE")
        # Replay button
        self.g.replay(2.0)
        # It plays again from the beginning
        self.assertEqual((self.g.state, self.p.calls[-1]), ("PLAYING", ("play", 21, 0.0)))

    # ------------------------------------------------------------------------------------------------
    # TEST: the captions follow the position of the voice
    # ------------------------------------------------------------------------------------------------
    def test_caption_follows_audio_clock(self):
        # Three captions with their start times
        cues = [{"t": 0.0, "text": "one"}, {"t": 2.0, "text": "two"}, {"t": 5.0, "text": "three"}]
        # A guide with these captions
        g = Guide(lib_with_cues(cues), self.p, log=lambda m: None)
        # Marker seen
        g.update({20: 0.3}, 0.0)
        # long enough
        g.update({20: 0.3}, 0.5)
        # List of the shown captions
        out = []
        # Four positions:
        for pos in (0.5, 1.99, 2.0, 9.0):
            # set the position
            self.p.pos = pos
            # remember the caption
            out.append(g.caption(20)[1])
        # Right caption at each position?
        self.assertEqual(out, ["one", "one", "two", "three"])
        # Pause button
        g.toggle_pause(1.0)
        # The caption shows the state HELD
        self.assertEqual(g.caption(20)[0], "HELD")


# ----------------------------------------------------------------------------------------------------
# CLASS VolumeTest: limits of the volume
# ----------------------------------------------------------------------------------------------------
class VolumeTest(unittest.TestCase):
    # ------------------------------------------------------------------------------------------------
    # TEST: the volume stays between 0 and 1
    # ------------------------------------------------------------------------------------------------
    def test_volume_is_clamped(self):
        # Pretend player with the volume 0.8
        p = types.SimpleNamespace(volume=0.8)
        # 1.1 becomes 1.0
        self.assertEqual(NarrationPlayer.set_volume(p, 0.8 + 0.1 + 0.1 + 0.1), 1.0)
        # -0.2 becomes 0.0
        self.assertEqual(NarrationPlayer.set_volume(p, -0.2), 0.0)


# ----------------------------------------------------------------------------------------------------
# CLASS AudioOutTest: finding the headphone jack
# ----------------------------------------------------------------------------------------------------
class AudioOutTest(unittest.TestCase):
    # ------------------------------------------------------------------------------------------------
    # TEST: the headphone jack is found among the sound cards
    # ------------------------------------------------------------------------------------------------
    def test_finds_the_jack(self):
        # Remember the real function
        orig = audio_out.list_cards
        # Try:
        try:
            # pretend there are two cards: HDMI and headphones
            audio_out.list_cards = lambda: [(1, "vc4hdmi0", "vc4-hdmi-0"), (0, "Headphones", "bcm2835 Headphones")]
            # the headphones are chosen
            self.assertEqual(audio_out.find_jack(), ("plughw:CARD=Headphones,DEV=0", "Headphones"))
            # pretend there is only HDMI
            audio_out.list_cards = lambda: [(1, "vc4hdmi0", "vc4-hdmi-0")]
            # then nothing is chosen
            self.assertEqual(audio_out.find_jack(), (None, None))
        # In any case:
        finally:
            # put the real function back
            audio_out.list_cards = orig


# ----------------------------------------------------------------------------------------------------
# CLASS SettingsTest: reading and writing settings.conf
# ----------------------------------------------------------------------------------------------------
class SettingsTest(unittest.TestCase):
    # ------------------------------------------------------------------------------------------------
    # read(data, env): helper: writes `data` into a temporary file and reads it as settings
    # ------------------------------------------------------------------------------------------------
    def read(self, data, env=None):
        # Temporary folder, deleted afterwards
        with tempfile.TemporaryDirectory() as d:
            # File name
            p = os.path.join(d, "settings.conf")
            # Create the file
            with open(p, "wb") as f:
                # with this content
                f.write(data)
            # Read it with our function: values and problems
            return settings.load(p, env or {})

    # ------------------------------------------------------------------------------------------------
    # TEST: our own settings.conf is fine
    # ------------------------------------------------------------------------------------------------
    def test_shipped_file_has_no_problems(self):
        # It exists
        self.assertTrue(os.path.isfile(settings.PATH))
        # No problems
        self.assertEqual(settings.load(env={})[1], [])

    # ------------------------------------------------------------------------------------------------
    # TEST: without a file the normal values are used
    # ------------------------------------------------------------------------------------------------
    def test_missing_file_gives_defaults(self):
        # All four normal values, no problems
        self.assertEqual(settings.load("no_such_file.conf", {}),
                         ({"SCREEN_ROTATE": 0, "CAM_ROTATE": 90, "SPIN_DPS": 0.0, "VOLUME_PERCENT": 30.0}, []))

    # ------------------------------------------------------------------------------------------------
    # TEST: comments, spaces and files from Windows are understood
    # ------------------------------------------------------------------------------------------------
    def test_values_comments_and_windows_file(self):
        # A file with many special cases
        v, bad = self.read(b"\xef\xbb\xbfSCREEN_ROTATE=180\r\n# CAM_ROTATE = 0\r\nCAM_ROTATE = 270 # both\r\nSPIN_DPS = -12.5\r\nVOLUME_PERCENT = 55\r\n")
        # All values are right
        self.assertEqual((v, bad), ({"SCREEN_ROTATE": 180, "CAM_ROTATE": 270, "SPIN_DPS": -12.5,
                                     "VOLUME_PERCENT": 55.0}, []))

    # ------------------------------------------------------------------------------------------------
    # TEST: wrong lines are reported and ignored
    # ------------------------------------------------------------------------------------------------
    def test_bad_lines_are_reported_and_ignored(self):
        # Six wrong lines
        v, bad = self.read(b"SCREEN_ROTATE = 90\nCAM_ROTATE = left\nSPIN_DPS = nan\nVOLUME = 3\nhello\nVOLUME_PERCENT = 101\n")
        # Normal values are used
        self.assertEqual(v, {"SCREEN_ROTATE": 0, "CAM_ROTATE": 90, "SPIN_DPS": 0.0, "VOLUME_PERCENT": 30.0})
        # Six reports
        self.assertEqual(len(bad), 6, bad)
        # A damaged file
        v, bad = self.read(b"SPIN_DPS = 20\n\xff\xfe\n")            # not a text file any more
        # does not stop the program
        self.assertEqual((v["CAM_ROTATE"], len(bad)), (90, 1))

    # ------------------------------------------------------------------------------------------------
    # TEST: save() changes only the one line
    # ------------------------------------------------------------------------------------------------
    def test_save_changes_one_line_only(self):
        # Temporary folder
        with tempfile.TemporaryDirectory() as d:
            # File name
            p = os.path.join(d, "settings.conf")
            # Three cases: content before, content afterwards
            for before, after in (
                    # case 1: with comments
                    (b"# VOLUME_PERCENT = 1\nVOLUME_PERCENT = 30 # quiet\nSPIN_DPS = 5\n",
                     b"# VOLUME_PERCENT = 1\nVOLUME_PERCENT = 65  # quiet\nSPIN_DPS = 5\n"),
                    # case 2: Windows line ends
                    (b"SPIN_DPS = 5\r\nVOLUME_PERCENT=30\r\n", b"SPIN_DPS = 5\r\nVOLUME_PERCENT = 65\r\n"),
                    # case 3: the setting is missing and is added
                    (b"SPIN_DPS = 5", b"SPIN_DPS = 5\nVOLUME_PERCENT = 65\n")):
                # Create the file
                with open(p, "wb") as f:
                    # with the content "before"
                    f.write(before)
                # Save the volume 65
                settings.save("VOLUME_PERCENT", 65, p)
                # Read it again
                with open(p, "rb") as f:
                    # Exactly as expected?
                    self.assertEqual(f.read(), after)
            # Impossible values
            for bad in (101, -1, float("nan"), "loud"):
                # must cause an error
                with self.assertRaises(ValueError):
                    # when saving
                    settings.save("VOLUME_PERCENT", bad, p)
            # and the old value is still there
            self.assertEqual(settings.load(p, {})[0]["VOLUME_PERCENT"], 65.0)
            # Delete the file
            os.remove(p)
            # Saving creates a new one
            settings.save("VOLUME_PERCENT", 40.0, p)                      # no file yet
            # with the right value
            self.assertEqual(settings.load(p, {})[0]["VOLUME_PERCENT"], 40.0)
            # and leaves no other file behind
            self.assertEqual(os.listdir(d), ["settings.conf"])            # no temporary file left

    # ------------------------------------------------------------------------------------------------
    # TEST: environment variables are stronger than the file
    # ------------------------------------------------------------------------------------------------
    def test_environment_wins(self):
        # File says 270, environment says 0
        v, bad = self.read(b"CAM_ROTATE = 270\nSPIN_DPS = 5\n", {"CAM_ROTATE": "0", "SPIN_DPS": ""})
        # 0 wins; an empty variable is ignored
        self.assertEqual((v["CAM_ROTATE"], v["SPIN_DPS"], bad), (0, 5.0, []))


# ----------------------------------------------------------------------------------------------------
# CLASS ScreenTurnTest: "upside down" on the screen
# ----------------------------------------------------------------------------------------------------
class ScreenTurnTest(unittest.TestCase):
    """SCREEN_ROTATE = 180 must be exactly the normal picture with all pixels in reverse order."""

    # ------------------------------------------------------------------------------------------------
    # setUp(): test pictures
    # ------------------------------------------------------------------------------------------------
    def setUp(self):
        # A picture with random colours
        self.bgr = np.random.default_rng(1).integers(0, 256, (240, 320, 3), np.uint8)
        # The same picture in the format of the GPU
        self.gl = np.dstack([self.bgr[::-1, :, ::-1], np.full((240, 320), 255, np.uint8)])   # RGBA, bottom-up

    # ------------------------------------------------------------------------------------------------
    # px(data): helper: bytes for the screen -> list of pixels
    # ------------------------------------------------------------------------------------------------
    def px(self, data):
        # Two bytes per pixel
        a = np.frombuffer(data, ">u2")
        # Right number of pixels?
        self.assertEqual(a.size, 320 * 240)
        # Return them
        return a

    # ------------------------------------------------------------------------------------------------
    # TEST: both ways to the screen (GPU picture, OpenCV picture)
    # ------------------------------------------------------------------------------------------------
    def test_both_ways_to_the_panel(self):
        # For both functions:
        for f, img in ((tft_spi.gl_to_panel565, self.gl), (tft_spi.bgr_to_panel565, self.bgr)):
            # normal and upside down
            normal, turned = self.px(f(img)), self.px(f(img, True))
            # they are different
            self.assertFalse(np.array_equal(normal, turned))
            # upside down = all pixels in reverse order
            np.testing.assert_array_equal(turned, normal[::-1])
        # Both functions give the same bytes
        np.testing.assert_array_equal(self.px(tft_spi.gl_to_panel565(self.gl, True)),
                                      self.px(tft_spi.bgr_to_panel565(self.bgr, True)))

    # ------------------------------------------------------------------------------------------------
    # TEST: the slower way in the class TFT does the same
    # ------------------------------------------------------------------------------------------------
    def test_direct_driver(self):
        # Results
        out = {}
        # normal, upside down
        for turn in (False, True):
            # a TFT object without starting a screen
            t = tft_spi.TFT.__new__(tft_spi.TFT)                     # no screen: catch the bytes instead
            # set its values by hand
            t.flip, t.rot, t.w, t.h, t.turn180 = "v", 90, 240, 320, turn
            # here the sent bytes are collected
            sent = []
            # commands do nothing
            t._cmd = lambda c, d=None: None
            # pins do nothing
            t.gpio = types.SimpleNamespace(set=lambda *a: None)
            # "sending" adds to the list
            t.spi = types.SimpleNamespace(writebytes2=sent.append)
            # Show the OpenCV picture
            t.show(self.bgr)
            # Show the GPU picture
            t.show_gl(self.gl)
            # Remember the pixels
            out[turn] = [self.px(s) for s in sent]
        # Compare both
        for normal, turned in zip(out[False], out[True]):
            # reverse order again
            np.testing.assert_array_equal(turned, normal[::-1])


# ----------------------------------------------------------------------------------------------------
# CLASS ContentTest: the exhibits
# ----------------------------------------------------------------------------------------------------
class ContentTest(unittest.TestCase):
    # ------------------------------------------------------------------------------------------------
    # TEST: our own exhibits are complete
    # ------------------------------------------------------------------------------------------------
    def test_shipped_content_is_valid(self):
        # Load all
        lib = ContentLibrary(os.path.join(ROOT, "content"))
        # No problems
        self.assertEqual(lib.errors, [])
        # Exhibits that were untagged with tag.py
        off = glob.glob(os.path.join(ROOT, "content", "*", "untagged.json"))      # taken off with authoring/tag.py
        # Together at least 13
        self.assertGreaterEqual(len(lib.ids()) + len(off), 13)
        # For every exhibit:
        for i in lib.ids():
            # get it
            ex = lib.get(i)
            # its sound file exists
            self.assertTrue(os.path.isfile(os.path.join(ex.folder, ex.narration)), ex.folder)
            # times of its captions
            ts = [c["t"] for c in ex.cues]
            # there are captions, in the right order
            self.assertTrue(ts and ts == sorted(ts), ex.folder)
            # the model does not turn (fails if a spin was set for it in the web tool)
            self.assertEqual(ex.spin, 0.0, ex.folder)            # models stand still

    # ------------------------------------------------------------------------------------------------
    # TEST: turning speed from settings.conf, unless the exhibit has its own
    # ------------------------------------------------------------------------------------------------
    def test_spin_from_settings_unless_the_exhibit_has_its_own(self):
        # Temporary folder
        with tempfile.TemporaryDirectory() as d:
            # Two pretend exhibits: without and with their own speed
            for name, mid, spin in (("a", 1, 0), ("b", 2, -35)):
                # Create the folder
                os.mkdir(os.path.join(d, name))
                # with a tiny 3D model ...
                with open(os.path.join(d, name, "m.obj"), "w") as f:
                    # ... of one triangle
                    f.write("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
                # and a manifest
                with open(os.path.join(d, name, "manifest.json"), "w") as f:
                    # with this content
                    json.dump({"marker_id": mid, "model": "m.obj", "mount": "table", "spin_dps": spin}, f)
            # Two general speeds
            for given, want in ((0.0, 0.0), (20.0, 20.0)):
                # load the exhibits
                lib = ContentLibrary(d, given)
                # no problems
                self.assertEqual(lib.errors, [])
                # the first one uses the general speed
                self.assertAlmostEqual(float(np.degrees(lib.get(1).spin)), want)
                # the second one keeps its own
                self.assertAlmostEqual(float(np.degrees(lib.get(2).spin)), -35.0)
            # Change the speed while running ...
            lib.get(1).set_default_spin(-10.0)                       # settings.conf saved while running
            # ... for both
            lib.get(2).set_default_spin(-10.0)
            # Only the first one changes
            np.testing.assert_allclose(np.degrees([lib.get(1).spin, lib.get(2).spin]), [-10.0, -35.0])
            # 20 degrees per second
            lib.get(1).set_default_spin(20.0)
            # after 4.5 seconds
            turned = lib.get(1).model_matrix(4.5, 0.05)[:2, :2] / lib.get(1).size     # 20 deg/s * 4.5 s = 90 deg
            # that is a quarter turn
            np.testing.assert_allclose(turned, [[0, -1], [1, 0]], atol=1e-9)

    # ------------------------------------------------------------------------------------------------
    # TEST: a marker that is used twice, and an exhibit with a missing file
    # ------------------------------------------------------------------------------------------------
    def test_duplicate_marker_and_broken_package(self):
        # Temporary folder
        with tempfile.TemporaryDirectory() as d:
            # A tiny 3D model
            obj = "v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n"
            # Three exhibits: a and b use the same marker, c has no model
            for name, m in (("a", {"marker_id": 5, "model": "m.obj"}), ("b", {"marker_id": 5, "model": "m.obj"}),
                            ("c", {"marker_id": 6, "model": "missing.obj"})):
                # create the folder
                os.makedirs(os.path.join(d, name))
                # the 3D model
                with open(os.path.join(d, name, "m.obj"), "w") as f:
                    # write it
                    f.write(obj)
                # the manifest
                with open(os.path.join(d, name, "manifest.json"), "w") as f:
                    # write it
                    json.dump(m, f)
            # Load them
            lib = ContentLibrary(d)
            # Only marker 5 is usable
            self.assertEqual(lib.ids(), {5})
            # Two problems are reported
            self.assertEqual(len(lib.errors), 2)


# ----------------------------------------------------------------------------------------------------
# CLASS ObjTest: reading a 3D file
# ----------------------------------------------------------------------------------------------------
class ObjTest(unittest.TestCase):
    # ------------------------------------------------------------------------------------------------
    # TEST: a square becomes two triangles with size 1
    # ------------------------------------------------------------------------------------------------
    def test_quad_is_normalised_z_up(self):
        # Temporary folder
        with tempfile.TemporaryDirectory() as d:
            # File name
            p = os.path.join(d, "q.obj")
            # Create the file
            with open(p, "w") as f:
                # with one square
                f.write("v 0 0 0\nv 2 0 0\nv 2 0 -4\nv 0 0 -4\nf 1 2 3 4\n")     # flat quad in x/z, y up
            # Load it; "y" is up in this file
            t = load_obj(p, "y")
        # 2 triangles = 6 corners with 6 numbers each
        self.assertEqual(t.shape, (6, 6))                         # quad -> 2 triangles
        # The longest side is 1
        self.assertAlmostEqual(float(np.ptp(t[:, :3], 0).max()), 1.0, places=5)
        # The surface points up
        np.testing.assert_allclose(np.abs(t[:, 5]), 1.0, atol=1e-6)   # normal along z after the y -> z turn


# Only when this file is started directly (not when another file imports it):
if __name__ == "__main__":
    # run all tests
    unittest.main()
