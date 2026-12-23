"""The graphics check: what it remembers. (Whether a card can draw is the check itself; nothing's drawn here.)"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from breakowt.engine import gpuprobe


class Remembering(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.file = Path(d.name) / "gpu.json"
        for p in (mock.patch.object(gpuprobe, "_cache_path", lambda: self.file),
                  mock.patch.dict(gpuprobe.os.environ)):
            p.start()
            self.addCleanup(p.stop)
        gpuprobe.os.environ.pop("BREAKOWT_SHADOWS", None)

    def ask(self, answer):
        with mock.patch.object(gpuprobe, "_run_probe", return_value=answer) as m:
            return gpuprobe.supported("shadows"), m.called

    def test_yes_and_no_are_kept(self):
        for answer in (True, False):
            self.file.unlink(missing_ok=True)
            self.assertEqual(self.ask(answer), (answer, True))
            self.assertEqual(self.ask(not answer), (answer, False))

    def test_running_late_once_is_not_a_no(self):
        self.assertEqual(self.ask(None), (False, True))
        self.assertIsNone(gpuprobe.cached("shadows"))
        self.assertEqual(self.ask(True), (True, True))
        self.assertEqual(self.ask(False), (True, False))
        self.assertNotIn("shadows_late", json.loads(self.file.read_text()))

    def test_running_late_twice_is(self):
        self.ask(None)
        self.assertEqual(self.ask(None), (False, True))
        self.assertEqual(self.ask(True), (False, False))

    def test_a_slow_answer_from_windows_changes_nothing(self):
        self.ask(True)
        with mock.patch.object(gpuprobe.platform, "machine", return_value="something else"):
            if gpuprobe.sys.platform == "win32":
                self.assertEqual(self.ask(False), (True, False))


if __name__ == "__main__":
    unittest.main()
