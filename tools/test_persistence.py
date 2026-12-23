"""Save and purchase regressions without third-party dependencies.

Run with: python -B tools/test_persistence.py
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from breakowt.engine.persistence import pending_purchases, read_json, record_purchase, write_json  # noqa: E402


class SaveTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix="breakowt-save-test-")
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "save.json"
        self.backup = self.path.with_suffix(".json.bak")

    def test_latest_save_and_previous_backup_are_readable(self):
        first = {"day": 1, "flags": {"d1_page": True}}
        latest = {"day": 2, "flags": {"bell_off": True}}
        write_json(self.path, first)
        write_json(self.path, latest)
        self.assertEqual(read_json(self.path), latest)
        self.assertEqual(read_json(self.backup), first)
        self.assertEqual(list(self.path.parent.glob("*.tmp")), [])

    def test_corrupt_primary_recovers_previous_good_save(self):
        first = {"day": 1}
        write_json(self.path, first)
        write_json(self.path, {"day": 2})
        self.path.write_text('{"day":', encoding="utf-8")
        self.assertEqual(read_json(self.path), first)

    def test_saving_over_corrupt_primary_preserves_good_backup(self):
        first = {"day": 1}
        write_json(self.path, first)
        write_json(self.path, {"day": 2})
        self.path.write_text("truncated", encoding="utf-8")
        write_json(self.path, {"day": 3})
        self.assertEqual(read_json(self.path), {"day": 3})
        self.assertEqual(read_json(self.backup), first)

    def test_failed_primary_replace_keeps_original_and_cleans_temp(self):
        original = {"day": 4, "inv": {"items": {"shells": 2}}}
        write_json(self.path, original)
        original_bytes = self.path.read_bytes()
        real_replace = os.replace

        def fail_primary(source, destination):
            if Path(destination) == self.path:
                raise OSError("simulated replacement failure")
            return real_replace(source, destination)

        with patch("breakowt.engine.persistence.os.replace", side_effect=fail_primary):
            with self.assertRaises(OSError):
                write_json(self.path, {"day": 5})
        self.assertEqual(self.path.read_bytes(), original_bytes)
        self.assertEqual(read_json(self.path), original)
        self.assertEqual(read_json(self.backup), original)
        self.assertEqual(list(self.path.parent.glob("*.tmp")), [])

    def test_a_file_windows_wont_let_go_of_yet_is_tried_again(self):
        real, refusals = os.replace, [PermissionError(13, "Access is denied")] * 3

        def busy(src, dst):
            if refusals:
                raise refusals.pop()
            return real(src, dst)
        with patch("breakowt.engine.persistence.os.replace", side_effect=busy), \
                patch("breakowt.engine.persistence.time.sleep"):
            write_json(self.path, {"day": 3})
        self.assertEqual(read_json(self.path), {"day": 3})
        self.assertEqual(list(self.path.parent.glob("*.tmp")), [])

    def test_failed_first_save_leaves_no_partial_files(self):
        with patch("breakowt.engine.persistence.os.replace", side_effect=OSError("full disk")):
            with self.assertRaises(OSError):
                write_json(self.path, {"day": 1})
        self.assertFalse(self.path.exists())
        self.assertEqual(list(self.path.parent.iterdir()), [])

    def test_non_dict_primary_json_falls_back_to_good_backup(self):
        good = {"day": 2}
        write_json(self.path, good)
        write_json(self.path, {"day": 3})
        for invalid in ([], "save", 3, None, True):
            with self.subTest(primary=invalid):
                self.path.write_text(json.dumps(invalid), encoding="utf-8")
                self.assertEqual(read_json(self.path), good)

    def test_missing_or_invalid_files_return_none(self):
        self.assertIsNone(read_json(self.path))
        self.path.write_text("invalid", encoding="utf-8")
        self.backup.write_text("[]", encoding="utf-8")
        self.assertIsNone(read_json(self.path))


class PurchaseTests(unittest.TestCase):
    def test_debit_and_delivery_receipt_are_saved_in_one_profile(self):
        with tempfile.TemporaryDirectory(prefix="breakowt-purchase-test-") as folder:
            path = Path(folder) / "moodals.json"
            data = {"purse": {"found": 10, "spent": 1}}
            receipt = record_purchase(data, 6, "shells", keep=False, run_id="run-a", day=6)
            write_json(path, data)
            saved = read_json(path)
            self.assertEqual(saved["purse"]["spent"], 7)
            self.assertEqual(saved["purse"]["purchases"], [receipt])
            self.assertEqual(receipt["run"], "run-a")
            self.assertEqual(receipt["day"], 6)
            self.assertEqual(receipt["key"], "shells")
            self.assertTrue(receipt["id"])
            self.assertNotIn("shells", saved["purse"].get("owned", []))
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_pending_receipts_filter_run_applied_ids_and_invalid_entries(self):
        data = {"purse": {}}
        applied = record_purchase(data, 6, "shells", False, "run-a", 6)
        pending = record_purchase(data, 2, "coffee", False, "run-a", 6)
        record_purchase(data, 6, "shells", False, "run-b", 6)
        data["purse"]["purchases"].extend([
            None, "bad", {"id": 42, "run": "run-a", "key": "shells"},
            {"id": "unknown-item", "run": "run-a", "key": "tractor"},
        ])
        flags = {"_run_id": "run-a", "_purchases": [applied["id"]]}
        self.assertEqual(pending_purchases(data, flags), [pending])

    def test_multiple_purchases_replay_only_after_the_restored_snapshot(self):
        data = {"purse": {}}
        old_flags = {"_run_id": "run-a", "_purchases": []}
        first = record_purchase(data, 6, "shells", False, "run-a", 6)
        checkpoint_flags = copy.deepcopy(old_flags)
        checkpoint_flags["_purchases"].append(first["id"])
        second = record_purchase(data, 6, "shells", False, "run-a", 6)
        coffee = record_purchase(data, 2, "coffee", False, "run-a", 6)
        self.assertEqual(pending_purchases(data, old_flags), [first, second, coffee])
        self.assertEqual(pending_purchases(data, checkpoint_flags), [second, coffee])
        self.assertEqual(data["purse"]["spent"], 14)
        self.assertEqual(len({r["id"] for r in data["purse"]["purchases"]}), 3)
        latest_flags = {"_run_id": "run-a", "_purchases": [first["id"], second["id"], coffee["id"]]}
        self.assertEqual(pending_purchases(data, latest_flags), [])

    def test_permanent_purchase_records_ownership_without_consumable_receipt(self):
        data = {"purse": {}}
        self.assertIsNone(record_purchase(data, 3, "rubber_chicken", True, "run-a", 3))
        self.assertEqual(data["purse"]["owned"], ["rubber_chicken"])
        self.assertEqual(data["purse"]["spent"], 3)
        self.assertEqual(pending_purchases(data, {"_run_id": "run-a"}), [])


class StockTests(unittest.TestCase):
    """Things bought from Epicowrus: one stock in the profile, shared by single player and co-op (stock.py)."""

    def setUp(self):
        from breakowt import stock
        self.stock = stock

    def test_buy_use_restart_gives_it_back(self):
        st = self.stock
        data = {"purse": {"found": 10}}
        self.assertEqual(st.buy(data, 3, "rubber_chicken"), 1)
        self.assertEqual(st.buy(data, 6, "shells"), 2)
        self.assertEqual(data["purse"]["spent"], 9)
        self.assertEqual(st.stock(data), {"rubber_chicken": 1, "shells": 2})
        self.assertEqual(st.use(data, "rubber_chicken"), 1)
        self.assertEqual(st.count(data, "rubber_chicken"), 0)
        self.assertEqual(st.refund(data), {"rubber_chicken": 1})     # the level (or day) starts again
        self.assertEqual(st.count(data, "rubber_chicken"), 1)
        self.assertEqual(st.used(data), {})
        self.assertEqual(st.refund(data), {})                         # once only

    def test_use_then_next_level_keeps_it_used(self):
        st = self.stock
        data = {"purse": {}}
        st.buy(data, 5, "tincan")
        st.use(data, "tincan")
        self.assertTrue(st.commit(data))                              # level cleared / checkpoint saved
        self.assertEqual(st.refund(data), {})                         # a later restart doesn't bring it back
        self.assertEqual(st.count(data, "tincan"), 0)

    def test_cannot_use_more_than_the_stock_and_unuse_is_bounded(self):
        st = self.stock
        data = {"purse": {}}
        st.buy(data, 6, "shells")
        self.assertEqual(st.use(data, "shells", 5), 2)
        self.assertEqual(st.unuse(data, "shells", 5), 2)
        self.assertEqual(st.count(data, "shells"), 2)
        self.assertEqual(st.use(data, "rock", 1), 0)                  # rocks are never in the stock

    def test_old_owned_items_become_one_each_once(self):
        st = self.stock
        data = {"purse": {"owned": ["rock_pouch", "rubber_chicken", "moustache"], "spent": 9}}
        self.assertTrue(st.migrate(data))
        self.assertEqual(st.stock(data), {"rubber_chicken": 1, "moustache": 1})
        self.assertEqual(data["purse"]["owned"], ["rock_pouch"])
        st.use(data, "rubber_chicken")
        st.commit(data)
        self.assertFalse(st.migrate(data))                            # never again: a used one stays used
        self.assertEqual(st.count(data, "rubber_chicken"), 0)

    def test_bad_profile_values_are_read_as_nothing(self):
        st = self.stock
        data = {"purse": {"stock": {"tincan": "x", "shells": -3, "rubber_chicken": 2}, "attempt": []}}
        self.assertEqual(st.stock(data), {"rubber_chicken": 2})
        self.assertEqual(st.refund(data), {})

    def test_clover_found_adds_to_the_purse(self):
        st = self.stock
        data = {"purse": {"found": 2}}
        st.add_found(data)
        self.assertEqual(data["purse"]["found"], 3)
        self.assertEqual(data["purse"]["coop_found"], 1)


class InventoryBoughtTests(unittest.TestCase):
    """The inventory keeps which of each count were bought: found ones are used first, bought ones leave the stock."""

    def make(self):
        from types import SimpleNamespace
        from breakowt.items import Inventory
        used = []
        g = SimpleNamespace(refresh_hotbar=lambda: None, ui=SimpleNamespace(toast=lambda *a, **k: None),
                            audio=SimpleNamespace(play=lambda *a, **k: None),
                            on_bought_used=lambda key, n: used.append((key, n)))
        return Inventory(g), used

    def test_found_first_then_bought(self):
        inv, used = self.make()
        inv.add("shells", 2, silent=True, bought=True)
        inv.add("shells", 2, silent=True)                 # Chuck's, from the deer stand
        self.assertEqual(inv.count("shells"), 4)
        self.assertEqual(inv.remove("shells"), 0)
        self.assertEqual(inv.remove("shells"), 0)
        self.assertEqual(used, [])
        self.assertEqual(inv.remove("shells"), 1)
        self.assertEqual(used, [("shells", 1)])
        self.assertEqual(inv.bought, {"shells": 1})

    def test_rocks_never_touch_the_stock(self):
        inv, used = self.make()
        inv.add("rock", 3, silent=True)
        inv.remove("rock")
        self.assertEqual(used, [])

    def test_sync_and_old_saves(self):
        inv, _ = self.make()
        inv.from_dict({"items": {"rubber_chicken": 1, "shells": 2, "rock": 1}, "order": ["rock", "shells", "rubber_chicken"]})
        self.assertEqual(inv.bought, {"rubber_chicken": 1})           # an old save: only the shop sold chickens
        inv.sync_bought({"tincan": 1, "shells": 2}, ("rubber_chicken", "tincan", "shells", "moustache"))
        self.assertEqual(inv.items, {"shells": 4, "rock": 1, "tincan": 1})
        self.assertEqual(inv.bought, {"tincan": 1, "shells": 2})
        again = type(inv)(inv.g)
        again.from_dict(inv.to_dict())
        self.assertEqual(again.bought, inv.bought)


if __name__ == "__main__":
    unittest.main()
