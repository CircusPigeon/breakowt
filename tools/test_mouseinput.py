"""Regression checks for Mac drift, diagonal motion, focus and resize jumps."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from breakowt.engine.mouseinput import RelativeMotion  # noqa: E402


class RelativeMotionTests(unittest.TestCase):
    def setUp(self):
        self.motion = RelativeMotion()
        self.size = (1440, 900)

    def test_stationary_off_center_pointer_never_rotates_camera(self):
        for _ in range(300):
            self.assertEqual(self.motion.sample((1100, 700), self.size), (0, 0))

    def test_diagonal_motion_and_finger_lift(self):
        self.motion.sample((1100, 700), self.size)
        self.assertEqual(self.motion.sample((1190, 610), self.size), (0.1, 0.1))
        self.assertEqual(self.motion.sample((1190, 610), self.size), (0, 0))

    def test_coordinates_can_move_beyond_window_without_recentring(self):
        self.motion.sample((10000, -10000), self.size)
        self.assertEqual(self.motion.sample((9910, -9910), self.size), (-0.1, -0.1))

    def test_focus_and_lock_changes_drop_stale_motion(self):
        self.motion.sample((1100, 700), self.size)
        self.assertEqual(self.motion.sample((5, 5), self.size, active=False), (0, 0))
        self.assertEqual(self.motion.sample((900, 500), self.size), (0, 0))
        self.motion.reset()
        self.assertEqual(self.motion.sample((50, 60), self.size), (0, 0))

    def test_resize_does_not_become_mouse_motion(self):
        self.motion.sample((1100, 700), self.size)
        self.assertEqual(self.motion.sample((500, 400), (1080, 675)), (0, 0))


if __name__ == "__main__":
    unittest.main()
