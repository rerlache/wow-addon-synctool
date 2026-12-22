import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rh_wow_forever_sync.addons.sagalog.reader import array, literal, read_saved
from rh_wow_forever_sync.core.synchronization.engine import (
    Engine,
    SyncError,
    WowRunningError,
    import_saved_inbox,
    saved_import_lock,
)

ACCOUNT = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
CONNECTION = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
BATCH = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
OLD = "11111111-1111-4111-8111-111111111111"
NEW = "22222222-2222-4222-8222-222222222222"
CHAR = "Player-TEST-0001"


class SagaLogOfflineImportTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.saved, self.inbox_file = root / "SagaLog.lua", root / "SyncInbox.lua"
        self.task = {"syncId": OLD, "type": "text", "text": "old", "done": False, "tags": ["test"]}
        self.db = {
            "schemaVersion": 3,
            "syncAccountId": ACCOUNT,
            "syncConnectionId": CONNECTION,
            "otherSetting": {"keep": "ä"},
            "syncDeleted": {NEW: True},
            "chars": {CHAR: {"active": [self.task], "history": []}},
        }
        self.saved.write_text("SagaLogDB = " + literal(self.db), encoding="ascii")
        self.original = self.saved.read_bytes()
        self.inbox_file.write_text("local _, ns = ...\nns.SyncInbox = {}\n", encoding="ascii")
        self.batch = {
            "version": 2,
            "accountId": ACCOUNT,
            "connectionId": CONNECTION,
            "batchId": BATCH,
            "through": 4,
            "entries": [
                {
                    "id": NEW,
                    "charKey": CHAR,
                    "deleted": False,
                    "location": "active",
                    "task": {"syncId": NEW, "type": "text", "text": "new", "done": False},
                    "expected": None,
                    "expectedLocation": None,
                }
            ],
        }
        self.check = patch("rh_wow_forever_sync.core.synchronization.engine.require_wow_stopped")
        self.check.start()
        self.addCleanup(self.check.stop)

    def import_batch(self):
        import_saved_inbox(self.saved, self.batch, ACCOUNT, CONNECTION)

    def test_import_add_and_update_with_backup(self):
        updated = deepcopy(self.task)
        updated["text"] = "updated"
        self.batch["entries"].insert(
            0,
            {
                "id": OLD,
                "charKey": CHAR,
                "deleted": False,
                "location": "history",
                "expected": self.task,
                "expectedLocation": "active",
                "task": {**updated, "done": True},
            },
        )
        self.import_batch()
        db = read_saved(self.saved)
        self.assertEqual(array(db["chars"][CHAR]["active"])[0]["syncId"], NEW)
        self.assertEqual(array(db["chars"][CHAR]["history"])[0]["text"], "updated")
        self.assertEqual(db["otherSetting"]["keep"], "ä")
        self.assertNotIn(NEW, db["syncDeleted"])
        self.assertEqual(db["syncReceipt"], {"batchId": BATCH, "accepted": True, "through": 4})
        self.assertEqual(next(self.saved.parent.glob("SagaLog.lua.*.bak")).read_bytes(), self.original)

    def test_import_deletion(self):
        self.batch["entries"] = [
            {
                "id": OLD,
                "charKey": CHAR,
                "deleted": True,
                "expected": self.task,
                "expectedLocation": "active",
            }
        ]
        self.import_batch()
        self.assertEqual(array(read_saved(self.saved)["chars"][CHAR]["active"]), [])

    def test_conflict_or_duplicate_leaves_original_unchanged(self):
        for entries in (
            [{"id": OLD, "charKey": CHAR, "deleted": True, "expected": None}],
            [self.batch["entries"][0], self.batch["entries"][0]],
        ):
            with self.subTest(entries=entries):
                self.batch["entries"] = entries
                with self.assertRaises(SyncError):
                    self.import_batch()
                self.assertEqual(self.saved.read_bytes(), self.original)

    def test_interrupted_write_keeps_original_and_backup(self):
        with patch("rh_wow_forever_sync.core.synchronization.engine.atomic_write", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                self.import_batch()
        self.assertEqual(self.saved.read_bytes(), self.original)
        self.assertEqual(next(self.saved.parent.glob("SagaLog.lua.*.bak")).read_bytes(), self.original)

    def test_running_wow_never_changes_savedvariables(self):
        self.check.stop()
        with patch(
            "rh_wow_forever_sync.core.synchronization.engine.require_wow_stopped",
            side_effect=WowRunningError("WoW running"),
        ):
            with self.assertRaises(WowRunningError):
                self.import_batch()
        self.assertEqual(self.saved.read_bytes(), self.original)

    def test_wow_started_during_backup_preserves_original(self):
        self.check.stop()
        with patch(
            "rh_wow_forever_sync.core.synchronization.engine.require_wow_stopped",
            side_effect=[None, WowRunningError("WoW running")],
        ):
            with self.assertRaises(WowRunningError):
                self.import_batch()
        self.assertEqual(self.saved.read_bytes(), self.original)
        self.assertEqual(next(self.saved.parent.glob("SagaLog.lua.*.bak")).read_bytes(), self.original)

    def test_concurrent_import_is_rejected(self):
        with saved_import_lock(self.saved):
            with self.assertRaisesRegex(SyncError, "Another process"):
                self.import_batch()
        self.assertEqual(self.saved.read_bytes(), self.original)

    def test_wrong_account_is_rejected(self):
        self.batch["accountId"] = CONNECTION
        with self.assertRaisesRegex(SyncError, "account and connection"):
            self.import_batch()
        self.assertEqual(self.saved.read_bytes(), self.original)

    def test_new_web_batch_imports_without_waiting_for_next_cycle(self):
        task = {
            "id": NEW,
            "revision": 1,
            "deleted": False,
            "characterId": CONNECTION,
            "type": "text",
            "text": "new",
            "details": "",
            "tags": [],
            "payload": {},
            "location": "active",
            "done": False,
            "completedAt": None,
        }
        api = Mock(connection=CONNECTION)
        api.call.return_value = {
            "through": 4,
            "acknowledgedThrough": 3,
            "changes": [{"sequence": 4, "task": task}],
        }
        store = Mock()
        store.state = {
            "pending": None,
            "base": {},
            "ackThrough": 3,
            "outbox": None,
            "conflict": None,
        }
        engine = Engine(api, store, self.saved, self.inbox_file, ACCOUNT)
        with (
            patch.object(engine, "characters", return_value={CHAR: CONNECTION}),
            patch("rh_wow_forever_sync.core.synchronization.engine.local_snapshot", return_value=({}, {})),
        ):
            message = engine.cycle()
        self.assertIn("lokal importiert", message)
        self.assertEqual(len(array(read_saved(self.saved)["chars"][CHAR]["active"])), 2)
        self.assertIsNotNone(store.state["pending"])
        self.assertEqual(api.call.call_args.args, ("GET", "changes"))

    def test_interrupted_ack_retries_persisted_receipt_without_duplicate_import(self):
        api = Mock(connection=CONNECTION)
        api.call.side_effect = [SyncError("offline"), {}]
        store = Mock()
        store.state = {
            "pending": {"inbox": self.batch, "tasks": []},
            "base": {},
            "ackThrough": 0,
            "outbox": None,
            "conflict": None,
        }
        engine = Engine(api, store, self.saved, self.inbox_file, ACCOUNT)
        with self.assertRaisesRegex(SyncError, "offline"):
            engine.cycle()
        self.assertIsNotNone(store.state["pending"])
        with patch.object(engine, "characters", side_effect=SyncError("stop after ack")):
            with self.assertRaisesRegex(SyncError, "stop after ack"):
                engine.cycle()
        self.assertEqual(len(array(read_saved(self.saved)["chars"][CHAR]["active"])), 2)
        self.assertIsNone(store.state["pending"])
        self.assertEqual(store.state["ackThrough"], 4)
        self.assertEqual(api.call.call_count, 2)

    def test_pending_batch_waits_while_wow_runs(self):
        store = Mock()
        store.state = {"pending": {"inbox": self.batch, "tasks": []}}
        api = Mock(connection=CONNECTION)
        engine = Engine(api, store, self.saved, self.inbox_file, ACCOUNT)
        self.check.stop()
        with patch(
            "rh_wow_forever_sync.core.synchronization.engine.require_wow_stopped",
            side_effect=WowRunningError("WoW running"),
        ):
            message = engine.cycle()
        self.assertIn("WoW laeuft", message)
        self.assertEqual(self.saved.read_bytes(), self.original)
        api.call.assert_not_called()
        self.assertIsNotNone(store.state["pending"])

    def test_confirmed_addon_import_is_acknowledged_while_wow_runs(self):
        self.db["syncReceipt"] = {"batchId": BATCH, "accepted": True, "through": 4}
        self.saved.write_text("SagaLogDB = " + literal(self.db), encoding="ascii")
        original_inbox = self.inbox_file.read_bytes()
        store = Mock()
        store.state = {
            "pending": {"inbox": self.batch, "tasks": []},
            "base": {},
            "ackThrough": 0,
        }
        api = Mock(connection=CONNECTION)
        engine = Engine(api, store, self.saved, self.inbox_file, ACCOUNT)
        self.check.stop()
        with patch(
            "rh_wow_forever_sync.core.synchronization.engine.require_wow_stopped",
            side_effect=WowRunningError("WoW running"),
        ):
            message = engine.cycle()
        self.assertIn("Import bestaetigt", message)
        api.call.assert_called_once_with("POST", "ack", {"through": 4, "persisted": True})
        self.assertIsNone(store.state["pending"])
        self.assertEqual(self.inbox_file.read_bytes(), original_inbox)


if __name__ == "__main__":
    unittest.main()
