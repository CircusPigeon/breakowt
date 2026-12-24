"""What shows top left: only what there is to do now, one plain line each.

    python -m unittest discover -s tools -p "test_todo.py"
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from breakowt.ui import to_do  # noqa: E402


class ToDoTest(unittest.TestCase):
    def test_done_things_and_the_goal_go(self):
        self.assertEqual(to_do([("Goal: out", None), ("Open the doors", True), ("Cut the wire (1/3)", False)]), ["Cut the wire (1/3)"])

    def test_two_at_once_are_two_lines(self):
        self.assertEqual(to_do([("Find the key", False), ("Find some diesel", False)]), ["Find the key", "Find some diesel"])

    def test_names_join_the_thing_theyre_under(self):
        self.assertEqual(to_do([("Tell the others (1/3)", False), ("   Moozart", True), ("   Moomaw", False), ("   Mooriarty", False)]),
                         ["Tell the others (1/3): Moomaw, Mooriarty"])

    def test_notes_come_last(self):
        self.assertEqual(to_do([("Goal: out", None), ("  6:48 till the truck comes", None), ("Slip out", False)]),
                         ["Slip out", "6:48 till the truck comes"])
        self.assertEqual(to_do([("Get into the farmhouse", False), ("   A note says: under the flowerpot", False)]),
                         ["Get into the farmhouse", "A note says: under the flowerpot"])

    def test_nothing_left(self):
        self.assertEqual(to_do([("Eat", True)]), [])


if __name__ == "__main__":
    unittest.main()
