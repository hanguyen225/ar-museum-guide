"""Tests for the WP3 logic that needs no Pi hardware (run on any PC with numpy):

    python -m unittest discover -s tests -v
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
for d in ("authoring", "narration", "renderer"):
    sys.path.insert(0, os.path.join(ROOT, d))
import package as P  # noqa: E402
from guide_state import DONE, HELD, IDLE, LOST, PAUSED, PLAYING, TRACKING, GuideState  # noqa: E402


class GuideStateTest(unittest.TestCase):
    def run_seq(self, g, steps):
        out = []
        for t, vis, *fin in steps:
            out.append(g.update(vis, t, finished=bool(fin and fin[0])))
        return out

    def test_start_needs_dwell(self):
        g = GuideState(dwell_s=0.3)
        self.assertEqual(g.update([2], 0.0), [])
        self.assertEqual(g.state, TRACKING)
        self.assertEqual(g.update([2], 0.2), [])
        self.assertEqual(g.update([2], 0.31), [("play", 2, 0.0)])
        self.assertEqual(g.state, PLAYING)

    def test_glance_does_not_start(self):
        g = GuideState()
        g.update([2], 0.0)
        g.update([], 0.1)
        self.assertEqual(g.state, IDLE)

    def test_short_loss_keeps_playing(self):
        g = GuideState(grace_s=1.0)
        self.run_seq(g, [(0, [2]), (0.4, [2])])
        self.assertEqual(g.update([], 0.5), [])
        self.assertEqual(g.state, LOST)
        self.assertEqual(g.update([2], 1.2), [])
        self.assertEqual(g.state, PLAYING)

    def test_long_loss_pauses_then_resumes(self):
        g = GuideState(grace_s=1.0)
        self.run_seq(g, [(0, [2]), (0.4, [2]), (0.5, [])])
        self.assertEqual(g.update([], 1.3), [])
        self.assertEqual(g.update([], 1.41), [("pause",)])
        self.assertEqual(g.state, PAUSED)
        self.assertEqual(g.update([2], 5.0), [("resume",)])
        self.assertEqual(g.state, PLAYING)

    def test_switch_to_other_exhibit(self):
        g = GuideState()
        self.run_seq(g, [(0, [2]), (0.4, [2])])
        g.update([3], 1.0)
        self.assertEqual(g.update([3], 1.31), [("stop",), ("play", 3, 0.0)])
        self.assertEqual(g.current, 3)

    def test_no_switch_while_current_in_view(self):
        g = GuideState()
        self.run_seq(g, [(0, [2]), (0.4, [2])])
        for t in (1.0, 1.5, 2.0):
            self.assertEqual(g.update([3, 2], t), [])
        self.assertEqual(g.current, 2)

    def test_done_then_walk_away_and_back_replays(self):
        g = GuideState(grace_s=1.0)
        self.run_seq(g, [(0, [2]), (0.4, [2])])
        g.update([2], 10.0, finished=True)
        self.assertEqual(g.state, DONE)
        self.assertEqual(g.update([2], 11.0), [])          # still looking: no restart
        g.update([], 11.1)
        g.update([], 12.5)
        self.assertEqual(g.state, IDLE)
        g.update([2], 13.0)
        self.assertEqual(g.update([2], 13.4), [("play", 2, 0.0)])

    def test_buttons(self):
        g = GuideState()
        self.assertEqual(g.replay(0), [])                   # nothing loaded yet
        self.run_seq(g, [(0, [2]), (0.4, [2])])
        self.assertEqual(g.toggle_pause(1.0), [("pause",)])
        self.assertEqual(g.state, HELD)
        self.assertEqual(g.update([], 5.0), [])             # held: losing the marker changes nothing
        self.assertEqual(g.toggle_pause(6.0), [("resume",)])
        self.assertEqual(g.replay(7.0), [("play", 2, 0.0)])


class PackageTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_normalize_sorts_and_fills(self):
        m = P.normalize({"id": "a_1", "marker_id": "7", "cues": [{"t": 3, "text": "b"}, {"t": 1, "text": "a"}]})
        self.assertEqual(m["marker_id"], 7)
        self.assertEqual([c["t"] for c in m["cues"]], [1.0, 3.0])
        self.assertEqual(m["cues"][0]["action"], "none")
        self.assertEqual(m["model_transform"]["scale"], 1.0)

    def test_rejects_bad_values(self):
        for bad in ({"id": "Bad Id", "marker_id": 1}, {"id": "a", "marker_id": 400},
                    {"id": "a", "marker_id": 1, "cues": [{"t": -1}]},
                    {"id": "a", "marker_id": 1, "cues": [{"t": 1, "action": "dance"}]},
                    {"id": "a", "marker_id": 1, "model_transform": {"scale": 0}}):
            with self.assertRaises(P.PackageError):
                P.normalize(bad)

    def test_missing_file_and_duplicate_marker(self):
        f = os.path.join(self.dir, "ex_a")
        os.makedirs(f)
        with open(os.path.join(f, "manifest.json"), "w") as fh:
            json.dump({"id": "ex_a", "marker_id": 5, "model": "model.obj"}, fh)
        pkgs, errors = P.load_all(self.dir)
        self.assertEqual(pkgs, {})
        self.assertEqual(len(errors), 1)
        os.remove(os.path.join(f, "manifest.json"))
        P.save(f, {"id": "ex_a", "marker_id": 5})
        P.save(os.path.join(self.dir, "ex_b"), {"id": "ex_b", "marker_id": 5})
        with self.assertRaises(P.PackageError):
            P.load_all(self.dir)

    def test_cue_at(self):
        cues = [{"t": 0.5}, {"t": 2.0}, {"t": 4.0}]
        self.assertEqual([P.cue_at(cues, t) for t in (0.0, 0.5, 1.9, 2.0, 9.0)], [-1, 0, 0, 1, 2])

    def test_sample_content_is_valid(self):
        pkgs, errors = P.load_all(os.path.join(ROOT, "content"), strict=True)
        self.assertEqual(errors, [])
        self.assertGreaterEqual(len(pkgs), 3)
        for m in pkgs.values():
            self.assertTrue(m["model"] and m["narration"] and m["cues"])


class ObjTest(unittest.TestCase):
    def test_load_quad_and_sample_models(self):
        import numpy as np
        from objmodel import load_obj, model_matrix
        with tempfile.NamedTemporaryFile("w", suffix=".obj", delete=False) as f:
            f.write("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nf 1 2 3 4\n")
        try:
            d = load_obj(f.name)
        finally:
            os.unlink(f.name)
        self.assertEqual(d.shape, (6, 6))                       # quad -> 2 triangles
        np.testing.assert_allclose(d[:, 3:], [[0, 0, 1]] * 6)    # flat normal up
        for name in ("bronze_drum", "ceramic_vase", "stone_stele"):
            d = load_obj(os.path.join(ROOT, "content", name, "model.obj"))
            self.assertGreater(d[:, 2].max(), 0.01)              # stands on the marker, a few cm tall
            self.assertGreaterEqual(d[:, 2].min(), -1e-6)
        M = model_matrix({"scale": 2, "offset": [0, 0, 0.01], "rotate_deg": [0, 0, 90]})
        np.testing.assert_allclose(M @ [1, 0, 0, 1], [0, 2, 0.01, 1], atol=1e-9)


if __name__ == "__main__":
    unittest.main()
