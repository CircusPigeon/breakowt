"""The pictures and sounds the game makes for itself: two copies started together just after an update make them at the same
time, and neither may ever read one that's half written."""
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

from breakowt.engine import assets  # noqa: E402


class MakeTest(unittest.TestCase):
    def test_nobody_reads_half_a_picture(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sign.png"
            im = Image.effect_noise((700, 700), 60).convert("RGB")
            assets._make(path, lambda q: im.save(q))
            stop, bad = threading.Event(), []

            def reader():
                while not stop.is_set():
                    try:
                        with Image.open(path) as got:
                            got.load()
                    except PermissionError:
                        pass                        # (Windows, in the moment it's swapped: the game's loader waits its turn)
                    except Exception as e:          # noqa: BLE001
                        bad.append(repr(e))
            t = threading.Thread(target=reader)
            t.start()
            for _ in range(12):
                assets._make(path, lambda q: im.save(q))
            stop.set()
            t.join()
            self.assertEqual(bad, [])
            self.assertEqual([p.name for p in Path(d).iterdir()], ["sign.png"], "nothing's left lying about")

    def test_a_failed_one_leaves_the_old_one(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "moo.wav"
            path.write_bytes(b"old")

            def broken(q):
                q.write_bytes(b"ha")
                raise OSError("disk full")
            with self.assertRaises(OSError):
                assets._make(path, broken)
            self.assertEqual(path.read_bytes(), b"old")
            self.assertEqual(len(list(Path(d).iterdir())), 1)


if __name__ == "__main__":
    unittest.main()
