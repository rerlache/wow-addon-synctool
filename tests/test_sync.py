import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from lua_data import LuaDataError, Reader, array, literal, read_saved
from sync import Api, ApiError, Engine, Store, SyncError, addon_task, atomic_write, validate_remote

ACCOUNT = "10000000-0000-4000-8000-000000000001"
CONNECTION = "20000000-0000-4000-8000-000000000001"
CHARACTER = "30000000-0000-4000-8000-000000000001"
TASK = "40000000-0000-4000-8000-000000000001"
WEB_TASK = "40000000-0000-4000-8000-000000000002"
CONFLICT = "50000000-0000-4000-8000-000000000001"
CHAR_KEY = "Player-1-00000001"


def task(task_id=TASK, revision=1, **overrides):
    result = dict(id=task_id, characterId=CHARACTER, type="quest", text="A quest",
                  details="", tags=["Test"], payload={"id": 123}, location="active",
                  done=False, completedAt=None, revision=revision, deleted=False)
    result.update(overrides)
    return result


class FakeApi:
    connection = CONNECTION

    def __init__(self):
        self.tasks, self.requests, self.changes = {}, {}, []
        self.acked, self.writes = 0, []
        self.fail_after_write = False
        self.resolution = None

    def change(self, value):
        self.tasks[value["id"]] = deepcopy(value)
        self.changes.append({"sequence": len(self.changes) + 1, "task": deepcopy(value)})

    def call(self, method, route, body=None):
        if route == "characters":
            return {"characters": [dict(id=CHARACTER, guid=CHAR_KEY, legacyKey=None, name="Test")],
                    "nextCursor": None}
        if route == "tasks":
            self.writes.append(deepcopy(body))
            request_id = body["requestId"]
            if request_id in self.requests:
                cached = self.requests[request_id]
                if isinstance(cached, ApiError):
                    raise cached
                return {"task": deepcopy(cached)}
            previous = self.tasks.get(body["taskId"])
            if previous and previous["revision"] != body["baseRevision"]:
                error = ApiError(409, "SYNC_CONFLICT", {"conflictId": CONFLICT})
                self.requests[request_id] = error
                raise error
            result = deepcopy(previous) if body["deleted"] else deepcopy(body["task"])
            result.update(id=body["taskId"], revision=body["baseRevision"] + 1, deleted=body["deleted"])
            self.change(result)
            self.requests[request_id] = deepcopy(result)
            if self.fail_after_write:
                self.fail_after_write = False
                raise SyncError("Connection lost after server commit")
            return {"task": result}
        if route == "changes":
            changes = deepcopy(self.changes[self.acked:self.acked + 100])
            return {"changes": changes, "through": changes[-1]["sequence"] if changes else self.acked,
                    "acknowledgedThrough": self.acked}
        if route == "ack":
            self.acked = max(self.acked, body["through"])
            return {"acknowledgedThrough": self.acked}
        if route == "conflicts/" + CONFLICT:
            if self.resolution:
                return {"resolved": True, "task": self.resolution, "sequence": len(self.changes)}
            return {"resolved": False}
        raise AssertionError((method, route, body))


class LuaReaderTests(unittest.TestCase):
    def test_roundtrip_unicode_and_injection_strings(self):
        value = {"text": '\u00c4rger \u4e16\u754c \U0001f409 "\n}; os.execute("bad") --', "id": 123,
                 "nested": {1: "first", 2: False}, "empty": {}, "done": False}
        encoded = ("SagaLogDB = " + literal(value)).encode("ascii")
        self.assertEqual(Reader(encoded).assignment(b"SagaLogDB"), value)
        self.assertEqual(array(Reader(b"SagaLogDB={1,2,3}").assignment(b"SagaLogDB")), [1, 2, 3])

    def test_accepts_wow_comments_decimal_bytes_and_exponents(self):
        result = Reader(b'-- wow\r\nSagaLogDB = {["text"]="\\195\\164", ["n"]=1.5e+02, flag=false,} -- end\n')
        self.assertEqual(result.assignment(b"SagaLogDB"), {"text": "\u00e4", "n": 150, "flag": False})

    def test_rejects_executable_truncated_sparse_and_excessive_data(self):
        for source in (b"SagaLogDB = os.execute('bad')", b"SagaLogDB={}; evil()",
                       b"SagaLogDB={1,", b'SagaLogDB={["x"]="\\999"}',
                       b"SagaLogDB={[" + b"{}" + b"]=1}", b"SagaLogDB={x=1,x=2}",
                       b"SagaLogDB={n=" + b"9" * 400 + b"}",
                       b"SagaLogDB=" + b"{" * 40 + b"}" * 40):
            with self.subTest(source=source[:60]), self.assertRaises((LuaDataError, UnicodeError)):
                Reader(source).assignment(b"SagaLogDB")
        with self.assertRaises(LuaDataError):
            array({1: "a", 3: "b"})

    def test_atomic_write_keeps_previous_file_on_replace_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "SyncInbox.lua"
            target.write_text("old", encoding="ascii")
            with patch("sync.os.replace", side_effect=PermissionError("locked")):
                with self.assertRaises(PermissionError):
                    atomic_write(target, "new")
            self.assertEqual(target.read_text(), "old")
            self.assertEqual(list(Path(folder).iterdir()), [target])

    def test_api_rejects_non_https_and_credential_urls(self):
        for base in ("http://example.test/api", "https://user:pass@example.test/api",
                     "https://example.test/api?token=bad"):
            with self.assertRaises(SyncError):
                Api(base, CONNECTION, "")

    def test_remote_type_payloads_are_checked_before_reaching_addon(self):
        for value in (task(payload={}), task(payload={"id": True}),
                      task(type="boss", payload={"npcID": []}),
                      task(location="history", done=False),
                      task(completedAt=123)):
            with self.subTest(value=value), self.assertRaises(SyncError):
                validate_remote(value)
        validate_remote(task(type="boss", payload={"npcID": [123, 456], "compatibleField": {"keep": True}}))


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.saved, self.inbox = self.folder / "SagaLog.lua", self.folder / "SyncInbox.lua"
        self.binding = {"connection": CONNECTION, "account": ACCOUNT}
        self.store = Store(self.folder / "queue.sqlite3", self.binding)
        self.api = FakeApi()
        self.engine = Engine(self.api, self.store, self.saved, self.inbox, ACCOUNT)
        self.db = dict(schemaVersion=2, syncAccountId=ACCOUNT, syncConnectionId=CONNECTION,
                       chars={CHAR_KEY: dict(guid=CHAR_KEY, name="Test", active=[], history=[])})
        self.save()

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def save(self):
        self.saved.write_text("SagaLogDB=" + literal(self.db), encoding="ascii")

    def restart(self):
        self.store.close()
        self.store = Store(self.folder / "queue.sqlite3", self.binding)
        self.engine = Engine(self.api, self.store, self.saved, self.inbox, ACCOUNT)

    def persist_inbox(self):
        pending = self.store.state["pending"]
        inbox = pending["inbox"]
        for entry in inbox["entries"]:
            character = self.db["chars"][entry["charKey"]]
            for location in ("active", "history"):
                character[location] = [raw for raw in character[location] if raw["syncId"] != entry["id"]]
            if not entry["deleted"]:
                character[entry["location"]].append(entry["task"])
        self.db["syncReceipt"] = dict(batchId=inbox["batchId"], accepted=True, through=inbox["through"])
        self.save()

    def test_upload_preserves_game_id_and_does_not_reupload_unchanged_file(self):
        self.db["chars"][CHAR_KEY]["active"] = [addon_task(task())]
        self.save()
        self.engine.cycle()
        self.assertEqual(self.api.tasks[TASK]["payload"]["id"], 123)
        self.assertEqual(self.api.tasks[TASK]["id"], TASK)
        self.assertEqual(self.api.acked, 1)
        self.engine.cycle()
        self.assertEqual(len(self.api.writes), 1)

    def test_lost_response_retries_same_request_after_restart_then_sends_newer_edit(self):
        self.db["chars"][CHAR_KEY]["active"] = [addon_task(task())]
        self.save()
        self.api.fail_after_write = True
        with self.assertRaisesRegex(SyncError, "Connection lost"):
            self.engine.cycle()
        original = deepcopy(self.store.state["outbox"])
        self.db["chars"][CHAR_KEY]["active"][0]["text"] = "Newer local edit"
        self.save()
        self.restart()
        self.engine.cycle()
        self.assertEqual(self.api.writes[1], original)
        self.assertEqual(self.api.tasks[TASK]["text"], "Newer local edit")
        self.assertEqual(self.api.tasks[TASK]["revision"], 2)

    def test_download_is_not_confirmed_until_receipt_is_saved_and_survives_addon_update(self):
        self.api.change(task(WEB_TASK))
        original_bytes = self.saved.read_bytes()
        self.engine.cycle()
        self.assertEqual(self.api.acked, 0)
        self.assertEqual(self.saved.read_bytes(), original_bytes)
        inbox_bytes = self.inbox.read_bytes()
        self.inbox.write_text("local _, ns = ...\nns.SyncInbox = {}", encoding="ascii")
        self.restart()
        self.engine.cycle()
        self.assertEqual(self.inbox.read_bytes(), inbox_bytes)
        self.persist_inbox()
        self.engine.cycle()
        self.assertEqual(self.api.acked, 1)
        self.assertIsNone(self.store.state["pending"])
        self.assertEqual(len(self.api.writes), 0)

    def test_rejected_compare_and_swap_import_does_not_ack_or_overwrite(self):
        self.api.change(task(WEB_TASK))
        self.engine.cycle()
        batch_id = self.store.state["pending"]["inbox"]["batchId"]
        self.db["syncReceipt"] = dict(batchId=batch_id, accepted=False)
        self.save()
        with self.assertRaisesRegex(SyncError, "abgebrochen"):
            self.engine.cycle()
        self.assertEqual(self.api.acked, 0)
        self.assertIsNone(self.store.state["pending"])

    def test_explicit_deletion_propagates_but_history_pruning_does_not(self):
        raw = addon_task(task())
        self.db["chars"][CHAR_KEY]["active"] = [raw]
        self.save()
        self.engine.cycle()
        self.db["chars"][CHAR_KEY]["active"] = []
        self.save()
        self.engine.cycle()
        self.assertFalse(self.api.tasks[TASK]["deleted"])
        self.db["syncDeleted"] = {TASK: True}
        self.save()
        self.engine.cycle()
        self.assertTrue(self.api.tasks[TASK]["deleted"])

    def test_completion_and_archive_keep_the_same_identity(self):
        self.db["chars"][CHAR_KEY]["active"] = [addon_task(task())]
        self.save()
        self.engine.cycle()
        raw = self.db["chars"][CHAR_KEY]["active"].pop()
        raw["done"], raw["completedAt"] = True, "2026-12-18 15:00"
        self.db["chars"][CHAR_KEY]["history"] = [raw]
        self.save()
        self.engine.cycle()
        self.assertEqual(list(self.api.tasks), [TASK])
        self.assertEqual(self.api.tasks[TASK]["location"], "history")
        self.assertEqual(self.api.tasks[TASK]["completedAt"], "2026-12-18 15:00")

    def test_remote_deletion_waits_for_persisted_receipt(self):
        self.db["chars"][CHAR_KEY]["active"] = [addon_task(task())]
        self.save()
        self.engine.cycle()
        self.api.change(task(revision=2, deleted=True))
        self.engine.cycle()
        self.assertEqual(self.api.acked, 1)
        self.assertTrue(self.store.state["pending"]["inbox"]["entries"][0]["deleted"])
        self.persist_inbox()
        self.engine.cycle()
        self.assertEqual(self.api.acked, 2)
        self.assertEqual(self.db["chars"][CHAR_KEY]["active"], [])

    def test_lost_echo_ack_recovers_without_waiting_for_a_nonexistent_import(self):
        self.db["chars"][CHAR_KEY]["active"] = [addon_task(task())]
        self.save()
        call = self.api.call
        failed = False

        def lose_ack(method, route, body=None):
            nonlocal failed
            if route == "ack" and not failed:
                failed = True
                raise SyncError("Ack response lost")
            return call(method, route, body)

        with patch.object(self.api, "call", side_effect=lose_ack):
            with self.assertRaisesRegex(SyncError, "Ack response lost"):
                self.engine.cycle()
        self.assertEqual(self.store.state["pending"]["inbox"]["entries"], [])
        self.restart()
        self.engine.cycle()
        self.assertEqual(self.api.acked, 1)
        self.assertIsNone(self.store.state["pending"])

    def test_manual_conflict_resolution_is_imported_before_resuming_uploads(self):
        self.db["chars"][CHAR_KEY]["active"] = [addon_task(task())]
        self.save()
        self.engine.cycle()
        self.api.change(task(revision=2, text="Website edit"))
        self.db["chars"][CHAR_KEY]["active"][0]["text"] = "Addon edit"
        self.save()
        with self.assertRaisesRegex(SyncError, "conflict"):
            self.engine.cycle()
        self.restart()
        with self.assertRaisesRegex(SyncError, "pending"):
            self.engine.cycle()
        self.assertEqual(self.api.acked, 1)
        self.api.resolution = task(revision=3, text="Reviewed resolution")
        self.api.change(self.api.resolution)
        self.engine.cycle()
        self.assertEqual(self.api.acked, 1)
        self.persist_inbox()
        self.engine.cycle()
        self.assertEqual(self.api.acked, 3)
        self.assertEqual(self.db["chars"][CHAR_KEY]["active"][0]["text"], "Reviewed resolution")
        self.assertIsNone(self.store.state["conflict"])

    def test_conflict_resolution_beyond_first_page_does_not_deadlock_or_regress(self):
        self.db["chars"][CHAR_KEY]["active"] = [addon_task(task())]
        self.save()
        self.engine.cycle()
        self.api.change(task(revision=2, text="Web"))
        self.db["chars"][CHAR_KEY]["active"][0]["text"] = "Local"
        self.save()
        with self.assertRaises(SyncError):
            self.engine.cycle()
        for revision in range(3, 104):
            self.api.change(task(revision=revision, text=f"Intermediate {revision}"))
        self.api.resolution = task(revision=104, text="Final resolution")
        self.api.change(self.api.resolution)
        self.engine.cycle()
        self.persist_inbox()
        self.engine.cycle()
        self.engine.cycle()
        self.assertEqual(self.api.acked, 104)
        self.assertEqual(self.db["chars"][CHAR_KEY]["active"][0]["text"], "Final resolution")
        self.assertIsNone(self.store.state["conflict"])

    def test_missing_ids_wrong_account_and_truncated_snapshots_send_nothing(self):
        self.db["chars"][CHAR_KEY]["active"] = [dict(type="text", text="Missing syncId")]
        self.save()
        with self.assertRaisesRegex(SyncError, "syncId"):
            self.engine.cycle()
        self.db["syncAccountId"] = CONNECTION
        self.save()
        with self.assertRaisesRegex(SyncError, "account"):
            self.engine.cycle()
        self.saved.write_text("SagaLogDB={", encoding="ascii")
        with self.assertRaises(LuaDataError):
            self.engine.cycle()
        self.assertFalse(self.api.writes)

    def test_queue_cannot_be_reused_for_another_account(self):
        self.store.save()
        with self.assertRaisesRegex(SyncError, "another account"):
            other = Store(self.folder / "queue.sqlite3", {"account": CONNECTION})
            other.close()

    def test_auto_reminders_are_excluded_from_web_sync(self):
        self.db["chars"][CHAR_KEY]["active"] = [dict(type="auto_buff", text="Local only")]
        self.save()
        self.engine.cycle()
        self.assertFalse(self.api.writes)


if __name__ == "__main__":
    unittest.main()
