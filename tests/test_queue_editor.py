import gc
import json
import sqlite3
import sys
import tempfile
import tkinter as tk
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rh_wow_forever_sync.core.synchronization.engine import Store, SyncError
from rh_wow_forever_sync.core.synchronization.queue_editor import list_entries, save_edit
from rh_wow_forever_sync.core.synchronization.xpgoldtracker_engine import XPGoldTrackerOutbox
from rh_wow_forever_sync.ui.queue_dialog import QueueDialog

DEVICE = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
TASK = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
REQUEST = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
CHARACTER = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"


class QueueEditorTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(gc.collect)
        self.root = Path(self.temp.name)
        self.binding = {"device": DEVICE}
        store = Store(self.root / "queue.sqlite3", self.binding)
        store.state["outbox"] = {
            "requestId": REQUEST,
            "taskId": TASK,
            "baseRevision": 3,
            "deleted": False,
            "task": {
                "characterId": CHARACTER,
                "type": "item",
                "text": "test",
                "details": "",
                "tags": ["test", ""],
                "payload": {"id": 1, "count": 2},
                "location": "active",
                "done": False,
                "completedAt": None,
            },
        }
        store.save()
        store.close()
        self.xp = XPGoldTrackerOutbox(self.root / "xp_outbox.db")
        self.snapshot = {
            "character": {"guid": "Player-TEST", "name": "Test"},
            "_lua_file": "source.lua",
            "schemaVersion": 10,
            "capturedAt": 1700000000,
            "locale": "deDE",
            "totals": {},
            "session": {},
        }
        self.xp_id = self.xp.add_snapshot("Player-TEST", "Test", self.snapshot, CHARACTER)

    def entry(self, addon):
        return next(e for e in list_entries(self.root, self.binding) if e.addon == addon and e.status == "pending")

    def test_saga_edit_archives_original_and_rotates_request_id(self):
        entry = self.entry("SagaLog")
        task = dict(entry.payload, tags=["test"])
        backup = save_edit(self.root, self.binding, entry, json.dumps(task))
        store = Store(self.root / "queue.sqlite3", self.binding)
        self.assertEqual(store.state["outbox"]["task"], task)
        self.assertNotEqual(store.state["outbox"]["requestId"], REQUEST)
        self.assertEqual(store.state["outbox"]["baseRevision"], 3)
        archived = json.loads(store.db.execute("SELECT request_json FROM queue_edit_archive").fetchone()[0])
        self.assertEqual(archived["task"]["tags"], ["test", ""])
        store.close()
        with closing(sqlite3.connect(backup)) as db:
            original = json.loads(db.execute("SELECT body FROM state").fetchone()[0])
        self.assertEqual(original["outbox"]["requestId"], REQUEST)
        self.assertTrue(any(e.status == "archived" and not e.editable for e in list_entries(self.root, self.binding)))

    def test_xp_edit_archives_original_and_creates_new_snapshot(self):
        entry = self.entry("XPGoldTracker")
        snapshot = dict(entry.payload, locale="enUS")
        backup = save_edit(self.root, self.binding, entry, json.dumps(snapshot))
        with closing(sqlite3.connect(self.root / "xp_outbox.db")) as db:
            rows = db.execute("SELECT id, snapshot_json, status FROM xp_outbox").fetchall()
        self.assertEqual(len(rows), 2)
        self.assertEqual(next(row[2] for row in rows if row[0] == self.xp_id), "archived")
        new = next(row for row in rows if row[2] == "pending")
        self.assertNotEqual(new[0], self.xp_id)
        self.assertEqual(json.loads(new[1])["locale"], "enUS")
        with closing(sqlite3.connect(backup)) as db:
            self.assertEqual(db.execute("SELECT status FROM xp_outbox").fetchone()[0], "pending")

    def test_xp_capture_time_can_be_corrected_without_reusing_record_id(self):
        entry = self.entry("XPGoldTracker")
        snapshot = dict(entry.payload, capturedAt=1700000001)
        save_edit(self.root, self.binding, entry, json.dumps(snapshot))
        replacement = self.entry("XPGoldTracker")
        self.assertNotEqual(replacement.key, self.xp_id)
        self.assertEqual(replacement.payload["capturedAt"], 1700000001)

    def test_invalid_or_duplicate_json_never_changes_queue(self):
        entry = self.entry("SagaLog")
        for source in (
            '{"x": 1, "x": 2}',
            json.dumps(entry.payload),
            '{"x": NaN}',
            json.dumps(dict(entry.payload, tags=[""])),
        ):
            with self.subTest(source=source):
                with self.assertRaises(SyncError):
                    save_edit(self.root, self.binding, entry, source)
        self.assertEqual(self.entry("SagaLog").payload, entry.payload)

    def test_stale_saga_and_xp_edits_are_rejected(self):
        saga = self.entry("SagaLog")
        xp = self.entry("XPGoldTracker")
        store = Store(self.root / "queue.sqlite3", self.binding)
        store.state["ackThrough"] = 2
        store.save()
        store.close()
        with self.assertRaisesRegex(SyncError, "Queue changed"):
            save_edit(self.root, self.binding, saga, json.dumps(dict(saga.payload, tags=["test"])))
        with closing(sqlite3.connect(self.root / "xp_outbox.db")) as db, db:
            db.execute("UPDATE xp_outbox SET status='uploaded' WHERE id=?", (self.xp_id,))
        with self.assertRaisesRegex(SyncError, "Queue entry changed"):
            save_edit(self.root, self.binding, xp, json.dumps(dict(xp.payload, locale="enUS")))

    def test_wrong_binding_and_changed_identity_are_rejected(self):
        with self.assertRaisesRegex(SyncError, "another device"):
            list_entries(self.root, {"device": "another"})
        saga = self.entry("SagaLog")
        with self.assertRaisesRegex(SyncError, "identity"):
            save_edit(self.root, self.binding, saga, json.dumps(dict(saga.payload, characterId=DEVICE)))
        xp = self.entry("XPGoldTracker")
        with self.assertRaisesRegex(SyncError, "identity"):
            save_edit(self.root, self.binding, xp, json.dumps(dict(xp.payload, character={})))

    def test_tk_dialog_edits_a_saga_entry(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        window = tk.Toplevel(root)
        window.withdraw()
        dialog = QueueDialog(window, self.root, self.binding)
        index = next(i for i, entry in enumerate(dialog.entries) if entry.addon == "SagaLog")
        dialog.tree.selection_set(str(index))
        dialog.select()
        payload = json.loads(dialog.editor.get("1.0", "end"))
        payload["tags"] = ["test"]
        dialog.editor.delete("1.0", "end")
        dialog.editor.insert("1.0", json.dumps(payload))
        with (
            patch("rh_wow_forever_sync.ui.queue_dialog.messagebox.askyesno", return_value=True),
            patch("rh_wow_forever_sync.ui.queue_dialog.messagebox.showinfo") as info,
        ):
            dialog.save()
        info.assert_called_once()
        self.assertEqual(self.entry("SagaLog").payload["tags"], ["test"])

    def test_tk_dialog_preserves_unsaved_edits_on_declined_close(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        window = tk.Toplevel(root)
        window.withdraw()
        dialog = QueueDialog(window, self.root, self.binding)
        index = next(i for i, entry in enumerate(dialog.entries) if entry.addon == "SagaLog")
        dialog.tree.selection_set(str(index))
        dialog.select()
        dialog.editor.insert("end", " ")
        with patch("rh_wow_forever_sync.ui.queue_dialog.messagebox.askyesno", return_value=False):
            self.assertFalse(dialog.can_close())
        self.assertTrue(dialog.editor.get("1.0", "end-1c").endswith(" "))


if __name__ == "__main__":
    unittest.main()
