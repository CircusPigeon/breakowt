"""What shows top left: only what there is to do now, one plain line each. In co-op, the last thing done as well, and the
how-to's on Tab's page.

    python -m unittest discover -s tools -p "test_todo.py"
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from breakowt.ui import checklist, in_short, to_do  # noqa: E402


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


CO_OP = [("Goal: out", None), ("  6:48 till the truck comes", None), ("Open the doors", True), ("Push the bales off, in the barn (3/3)", True),
         ("Carry them to the fence, past the silo (1/3): Chuck takes away any he finds", False), ("  The power's on", None),
         ("  Nobody's carrying the cutters", None)]


class CoopListTest(unittest.TestCase):
    def test_the_corner_is_short(self):
        self.assertEqual([t for t, _ in in_short(CO_OP)],
                         ["[x] Push the bales off", "[ ] Carry them to the fence, past the silo (1/3)", "Nobody's carrying the cutters"])

    def test_tabs_page_has_it_all(self):
        said = [t for t, _ in checklist(CO_OP)]
        self.assertEqual(said[:3], ["[x] Open the doors", "[x] Push the bales off, in the barn (3/3)",
                                    "[ ] Carry them to the fence, past the silo (1/3): Chuck takes away any he finds"])
        self.assertEqual(len(said), 6)

    def test_two_colours(self):
        for rows in (in_short(CO_OP), checklist(CO_OP)):
            self.assertEqual(len({str(c) for _, c in rows}), 2)


if __name__ == "__main__":
    unittest.main()
