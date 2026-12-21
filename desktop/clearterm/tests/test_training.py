"""No desktop is read by these tests."""
import json
from pathlib import Path
import tempfile
import threading
import unittest

from PIL import Image

from helpers import ROOT  # noqa: F401
from clearterm import training as tr
from clearterm.recorder import allowed, Recorder
from clearterm.studio import demo, paper


class Target:
    active, exists, safe_edit = False, True, True
    calls = 0
    down = ()
    image = Image.new("RGB", (400, 180), "black")

    def foreground(self):
        return self.active

    def valid(self):
        return self.exists

    def safe(self):
        return self.safe_edit

    def navigation(self):
        self.calls += 1
        return self.down

    def picture(self):
        return self.image


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.src = Target()
        self.now = 0.
        self.rec = Recorder(self.src, clock=lambda: self.now)

    def test_select_only_expected_windows(self):
        self.assertTrue(allowed("wIntegrate: demo"))
        self.assertTrue(allowed("Trade Counter Test Terminal"))
        for title in ("wIntegrate: Password", "wIntegrate: Login", "Notepad - wIntegrate", "Other"):
            self.assertFalse(allowed(title))

    def test_held_keys_do_not_repeat_or_leak_across_focus(self):
        r, s = self.rec, self.src
        r.tick()
        r.arm()
        r.tick()
        self.assertEqual(s.calls, 0)
        s.active = True
        for down in (["Enter"], [], ["Tab"], ["Tab"], [], ["1", "A", "Alt", "Ctrl+C", "F3"]):
            s.down = down
            r.tick()
        self.assertEqual([m[1] for m in r.clip.markers], ["Tab", "F3"])
        s.active = False
        r.tick()
        self.assertEqual(r.state, "paused")
        s.active, s.down = True, ["Enter"]
        r.tick()
        self.assertEqual(s.calls, 6)
        r.arm()
        r.tick()
        s.safe_edit = False
        r.tick()
        self.assertEqual(r.state, "paused")
        self.assertEqual(len(r.clip.markers), 2)
        s.exists = False
        r.arm()
        r.tick()
        self.assertEqual(r.state, "stopped")
        r.arm()
        self.assertEqual(r.state, "stopped")

    def test_timeouts(self):
        r = self.rec
        r.arm()
        self.now = 16.
        r.tick()
        self.assertEqual(r.state, "paused")
        self.now = tr.MAX_SECONDS
        r.tick()
        self.assertEqual(r.state, "stopped")

    def test_late_frame_dropped_on_pause(self):
        block, start = threading.Event(), threading.Event()
        def picture():
            start.set()
            block.wait(2)
            return self.src.image
        self.src.picture = picture
        self.src.active = True
        self.rec.arm()
        self.rec.tick()
        self.assertTrue(start.wait(1))
        self.src.active = False
        self.rec.tick()
        block.set()
        self.rec._worker.join(1)
        self.assertIsNone(self.rec._result)
        self.assertEqual(self.rec.clip.frames, [])

    def test_capture_error_pauses(self):
        self.src.active, self.src.image = True, None
        self.rec.arm()
        self.rec.tick()
        self.rec._worker.join(1)
        self.rec.tick()
        self.assertEqual(self.rec.state, "paused")
        self.assertEqual(self.rec.clip.frames, [])


class WorkflowTests(unittest.TestCase):
    def test_mask_change_and_identical_frames(self):
        c = tr.Clip()
        img = Image.new("RGB", (960, 540))
        c.add(img, 0)
        img.paste("#00fe11", (120, 30, 200, 53))
        c.add(img, .2)
        c.add(img, .4)
        self.assertEqual(len(c.frames), 2)
        mask = c.frames[-1].image()
        self.assertEqual(mask.size, (96, 54))
        self.assertEqual(len(mask.getcolors()), 2)
        c.mark("Tab", .5)
        self.assertIsNotNone(c.steps()[0].area)
        c.boundary()
        c.add(img, .6)
        c.mark("Enter", .7)
        self.assertEqual([(s.before, s.after) for s in c.steps()], [(1, 1), (2, 2)])
        c.clear()
        self.assertFalse(c.frames or c.markers or c.size or c._previous or c._breaks)

    def test_masked_replay_tracks_typing_inside_a_solid_highlight(self):
        example, _ = demo()
        masked = tr.Clip()
        for f in example.frames:
            masked.add(f.image(), f.at)
        self.assertEqual(len(masked.frames), 4)
        for frame in masked.frames[1:3]:
            self.assertIsNotNone(frame.changed)
            self.assertEqual(frame.picture, masked.frames[0].picture)
        self.assertLess(masked.frames[1].changed[3], masked.frames[2].changed[1])

    def test_replay_contrast_preserves_original(self):
        image = Image.new("RGB", (20, 20))
        image.putpixel((0, 0), (0, 255, 0))
        image.putpixel((1, 0), (255, 100, 0))
        white = paper(image)
        self.assertEqual(white.getpixel((0, 0)), 0)
        self.assertEqual(white.getpixel((1, 0)), 0)
        self.assertEqual(white.getpixel((5, 5)), 255)
        self.assertEqual(image.getpixel((0, 0)), (0, 255, 0))

    def test_demo_sequence_and_privacy(self):
        clip, steps = demo()
        self.assertEqual(len(clip.frames), 4)
        self.assertEqual([s.before for s in steps], [1, 2])
        steps[0].value = "SECRET"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "order.json"
            tr.save(path, steps+[tr.Step("F3", phase="Ignore")])
            data = json.loads(path.read_bytes())
            self.assertEqual(set(data), {"format", "steps"})
            for step in data["steps"]:
                self.assertEqual(set(step), {"key", "field", "phase", "area"})
            for secret in ("SECRET", "DR-0110", "F3", "PNG"):
                self.assertNotIn(secret, path.read_text())
            again = tr.load(path)
            self.assertEqual(tr.encode(again), tr.encode(steps))
            self.assertEqual(again[0].before, -1)
            data["steps"][0]["value"] = "wrong"
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                tr.load(path)

    def test_invalid_workflows(self):
        for step in (tr.Step("Z"), tr.Step("Enter", "Free text"), tr.Step("Tab", phase="always"),
                     tr.Step("Up", area=(10, 20, 1, 2)), tr.Step("Up", area=(1, 1, 1001, 5)),
                     tr.Step("Up", area=(True, 1, 10, 10))):
            with self.assertRaises(ValueError):
                tr.encode([step])
        with self.assertRaises(ValueError):
            tr.encode([tr.Step("Esc")]*301)

    def test_expand_only_reviewed_line(self):
        before = tr.Step("Enter", "Customer", "Before lines")
        after = tr.Step("F3", "Check price", "After lines")
        line = [tr.Step("Tab", "Product code"), tr.Step("Enter", "Quantity")]
        items = [("000003", "5"), ("B-3", "2.5")]
        plan = tr.rehearse([before]+line+[tr.Step("Esc", phase="Ignore"), after], items)
        self.assertEqual([v[2] for v in plan], ["Manual", "000003", "5", "B-3", "2.5", "Manual"])
        for steps in (line+line, line+[before], line[:1], [after]+line, []):
            with self.assertRaises(ValueError):
                tr.rehearse(steps, items)
