import json
import ssl
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rh_wow_forever_sync.addons.sagalog.reader import LuaDataError
from rh_wow_forever_sync.addons.xpgoldtracker.adapter import XPGoldTrackerAdapter
from rh_wow_forever_sync.core.synchronization.multi_addon import MultiAddonSyncOrchestrator
from rh_wow_forever_sync.core.synchronization.xpgoldtracker_engine import XPGoldTrackerSyncEngine
from rh_wow_forever_sync.core.api.http import system_trust_session


class XPGoldTrackerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.forever = Path(self.temp.name) / "_forever_"
        self.saved = self.forever / "WTF" / "Account" / "test" / "SavedVariables"
        self.saved.mkdir(parents=True)
        self.file = self.saved / "XPGoldTracker.lua"
        self.adapter = XPGoldTrackerAdapter()

    def write(self, data):
        self.file.write_text(data, encoding="utf-8")

    def test_extracts_each_guid_keyed_character(self):
        self.write('''XPGoldTrackerDB = {
            schemaVersion = 1,
            chars = {
                ["Player-1-1"] = {
                    schemaVersion = 10, guid = "Player-1-1", name = "Same",
                    character = { guid = "Player-1-1", name = "Same" },
                    totals = { xp = 100 }, session = { xp = 10 }
                },
                ["Player-1-2"] = {
                    schemaVersion = 10, guid = "Player-1-2", name = "Same",
                    character = { guid = "Player-1-2", name = "Same" },
                    totals = { xp = 200 }, session = { xp = 20 }
                }
            }
        }''')
        characters = self.adapter.extract_characters(self.forever)
        self.assertEqual({c["character"]["guid"] for c in characters}, {"Player-1-1", "Player-1-2"})
        self.assertEqual({c["totals"]["xp"] for c in characters}, {100, 200})
        self.assertTrue(all(Path(c["_lua_file"]).resolve() == self.file.resolve() for c in characters))

    def test_rejects_mismatched_character_identity(self):
        self.write('''XPGoldTrackerDB = { schemaVersion = 1, chars = {
            ["Player-1-1"] = { schemaVersion = 10, guid = "Player-1-1",
                character = { guid = "Player-1-2", name = "Wrong" } }
        } }''')
        with self.assertRaises(LuaDataError):
            self.adapter.extract_characters(self.forever)

    def test_rejects_unknown_account_schema(self):
        self.write('XPGoldTrackerDB = { schemaVersion = 2, chars = {} }')
        with self.assertRaises(LuaDataError):
            self.adapter.extract_characters(self.forever)

    def test_rejects_unknown_character_schema(self):
        self.write('''XPGoldTrackerDB = { schemaVersion = 1, chars = {
            ["Player-1-1"] = { schemaVersion = 11, guid = "Player-1-1",
                character = { guid = "Player-1-1", name = "Test" } }
        } }''')
        with self.assertRaises(LuaDataError):
            self.adapter.extract_characters(self.forever)

    def test_reads_per_character_database_without_core(self):
        saved = self.forever / "WTF" / "Account" / "test" / "Realm" / "Hero" / "SavedVariables"
        saved.mkdir(parents=True)
        path = saved / "XPGoldTracker.lua"
        path.write_text('''XPGoldDB = {
            schemaVersion = 10, character = { guid = "Player-1-3", name = "Hero" },
            totals = { xp = 100 }, session = { xp = 20 }
        }''', encoding="utf-8")
        snapshots = self.adapter.extract_characters(self.forever)
        self.assertEqual(len(snapshots), 1)
        self.assertEqual(snapshots[0]["character"]["guid"], "Player-1-3")
        self.assertEqual(snapshots[0]["totals"]["xp"], 100)
        self.assertEqual(Path(snapshots[0]["_lua_file"]).resolve(), path.resolve())

    def test_rejects_duplicate_guids_across_sources(self):
        self.write('''XPGoldTrackerDB = { schemaVersion = 1, chars = {
            ["Player-1-1"] = { schemaVersion = 10, guid = "Player-1-1",
                character = { guid = "Player-1-1", name = "Hero" },
                totals = {}, session = {} }
        } }''')
        saved = self.forever / "WTF" / "Account" / "test" / "Realm" / "Hero" / "SavedVariables"
        saved.mkdir(parents=True)
        (saved / "XPGoldTracker.lua").write_text('''XPGoldDB = {
            schemaVersion = 10, character = { guid = "Player-1-1", name = "Hero" },
            totals = {}, session = {}
        }''', encoding="utf-8")
        with self.assertRaisesRegex(LuaDataError, "Duplicate"):
            self.adapter.extract_characters(self.forever)

    def test_missing_saved_variables(self):
        with self.assertRaises(FileNotFoundError):
            self.adapter.extract_characters(self.forever)

    def test_extracts_only_selected_account(self):
        self.write('''XPGoldTrackerDB = { schemaVersion = 1, chars = {
            ["Player-1-1"] = { schemaVersion = 10, guid = "Player-1-1",
                character = { guid = "Player-1-1", name = "Hero" },
                totals = {}, session = {} }
        } }''')
        other = self.forever / "WTF" / "Account" / "other" / "SavedVariables"
        other.mkdir(parents=True)
        (other / "XPGoldTracker.lua").write_text("invalid", encoding="utf-8")
        snapshots = self.adapter.extract_characters(self.forever, wow_account="test")
        self.assertEqual([item["character"]["guid"] for item in snapshots], ["Player-1-1"])
        with self.assertRaises(LuaDataError):
            self.adapter.extract_characters(self.forever)

    def test_catalog_failure_logs_xp_did_not_start(self):
        api = MagicMock(base="https://example.test", token="secret-token")
        with patch("rh_wow_forever_sync.core.synchronization.multi_addon.XPGoldTrackerOutbox"):
            orchestrator = MultiAddonSyncOrchestrator(api, Path(self.temp.name))
        with (patch("rh_wow_forever_sync.core.api.catalog.system_trust_session") as session,
              self.assertLogs("RHWoWSync", level="INFO") as logs):
            session.return_value.__enter__.return_value.get.side_effect = requests.exceptions.SSLError(
                "certificate verification failed")
            result = orchestrator.sync("connection", self.forever)
        output = "\n".join(logs.output)
        self.assertTrue(result["errors"])
        self.assertIn("stage=catalog exception_type=SSLError", output)
        self.assertIn("XPGoldTracker sync did not start", output)
        self.assertNotIn("secret-token", output)

    def test_saved_variables_failure_logs_stage_and_source_counts(self):
        self.write("XPGoldTrackerDB = { schemaVersion = 2, chars = {} }")
        orchestrator = MultiAddonSyncOrchestrator.__new__(MultiAddonSyncOrchestrator)
        orchestrator.catalog = MagicMock()
        orchestrator.catalog.get_supported_addon.return_value = {"name": "XPGoldTracker"}
        with (self.assertLogs("RHWoWSync", level="INFO") as logs,
              self.assertRaises(LuaDataError)):
            orchestrator._sync_addon("xpgoldtracker", "connection", self.forever, wow_account="test")
        output = "\n".join(logs.output)
        self.assertIn("account_files=1 character_files=0", output)
        self.assertIn("stage=saved_variables outcome=failed exception_type=LuaDataError", output)

    def test_account_filter_logs_counts_without_character_data(self):
        engine = XPGoldTrackerSyncEngine(MagicMock(), MagicMock())
        characters = [
            {"character": {"guid": "Player-1", "name": "PrivateName"}},
            {"character": {"guid": "Player-2", "account_id": "other"}},
        ]
        with self.assertLogs("RHWoWSync", level="INFO") as logs:
            result = engine.sync("connection", characters, account_id="expected")
        output = "\n".join(logs.output)
        self.assertTrue(result["errors"])
        self.assertIn("accepted=0 selected_account=0 missing_account_id=1 mismatched_account_id=1", output)
        self.assertNotIn("PrivateName", output)

    def test_selected_account_allows_missing_id_but_rejects_conflicting_id(self):
        api = MagicMock(base="https://example.test", token="token")
        outbox = MagicMock()
        outbox.get_pending_snapshots.return_value = []
        engine = XPGoldTrackerSyncEngine(api, outbox)
        characters = [
            {"character": {"guid": "Player-1", "name": "Selected"}},
            {"character": {"guid": "Player-2", "name": "Other", "account_id": "other"}},
            {"character": {"guid": "Player-3", "name": "Invalid", "account_id": None}},
        ]
        registration = MagicMock()
        registration.json.return_value = {"characters": [{"guid": "Player-1", "characterId": "char-id"}]}
        with patch("rh_wow_forever_sync.core.synchronization.xpgoldtracker_engine.system_trust_session") as factory:
            session = factory.return_value.__enter__.return_value
            session.post.return_value = registration
            result = engine.sync("connection", characters, account_id="expected", source_account_verified=True)
        sent = session.post.call_args.kwargs["json"]["characters"]
        self.assertEqual([character["guid"] for character in sent], ["Player-1"])
        self.assertEqual(len(result["not_synced"]), 2)
        self.assertFalse(result["errors"])

    def test_only_selected_account_sources_can_omit_account_id(self):
        self.write('''XPGoldTrackerDB = { schemaVersion = 1, chars = {
            ["Player-1"] = { schemaVersion = 10,
                character = { guid = "Player-1", name = "Selected" }, totals = {}, session = {} }
        } }''')
        other = self.forever / "WTF" / "Account" / "other" / "SavedVariables"
        other.mkdir(parents=True)
        (other / "XPGoldTracker.lua").write_text("invalid", encoding="utf-8")
        orchestrator = MultiAddonSyncOrchestrator.__new__(MultiAddonSyncOrchestrator)
        orchestrator.catalog = MagicMock()
        orchestrator.catalog.get_supported_addon.return_value = {"name": "XPGoldTracker"}
        orchestrator.xp_engine = MagicMock()
        orchestrator._sync_addon("xpgoldtracker", "connection", self.forever, "expected", wow_account="test")
        args, kwargs = orchestrator.xp_engine.sync.call_args
        self.assertEqual([char["character"]["guid"] for char in args[1]], ["Player-1"])
        self.assertTrue(kwargs["source_account_verified"])
        with self.assertRaises(ValueError):
            orchestrator._sync_addon("xpgoldtracker", "connection", self.forever, "expected", wow_account="missing")

    def test_https_session_uses_verified_system_context_for_direct_and_proxy(self):
        with system_trust_session() as session:
            adapter = session.get_adapter("https://example.test")
            request = requests.Request("GET", "https://example.test").prepare()
            direct = adapter.get_connection_with_tls_context(request, True)
            proxy = adapter.get_connection_with_tls_context(
                request, True, proxies={"https": "http://proxy.test:8080"})
            for connection in (direct, proxy):
                context = connection.conn_kw["ssl_context"]
                self.assertIs(context, adapter.ssl_context)
                self.assertTrue(context.check_hostname)
                self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)

    def test_character_registration_and_upload_use_system_trust_session(self):
        api = MagicMock(base="https://example.test", token="token")
        outbox = MagicMock()
        outbox.cleanup_old_records.return_value = 0
        snapshot = {"schemaVersion": 10, "capturedAt": 1, "locale": "enUS", "totals": {}, "session": {}}
        outbox.get_pending_snapshots.return_value = [{
            "id": "record", "request_id": "request", "character_guid": "Player-1",
            "character_name": "Hero", "character_uuid": "char-id", "snapshot_json": json.dumps(snapshot),
        }]
        registration, upload = MagicMock(), MagicMock()
        registration.json.return_value = {"characters": [{"guid": "Player-1", "characterId": "char-id"}]}
        upload.json.return_value = {"snapshots": [{"characterId": "char-id", "capturedAt": 1}]}
        engine = XPGoldTrackerSyncEngine(api, outbox)
        with patch("rh_wow_forever_sync.core.synchronization.xpgoldtracker_engine.system_trust_session") as factory:
            session = factory.return_value.__enter__.return_value
            session.post.side_effect = [registration, upload]
            result = engine.sync("connection", [{"character": {"guid": "Player-1", "name": "Hero"}}])
        self.assertEqual(result["uploaded"], 1)
        self.assertEqual(factory.call_count, 2)
        self.assertEqual(
            [call.args[0] for call in session.post.call_args_list],
            ["https://example.test/xpgoldtracker/connection/v1/characters",
             "https://example.test/xpgoldtracker/connection/v1/snapshots"])
        self.assertTrue(all(call.kwargs["headers"] == {"Authorization": "Bearer token"}
                            for call in session.post.call_args_list))

    def test_upload_keeps_invalid_and_unconfirmed_records(self):
        snapshot = {"schemaVersion": 10, "capturedAt": 1, "locale": "enUS", "totals": {}, "session": {}}
        record = {"id": "valid", "request_id": "request", "character_guid": "Player-1",
                  "character_name": "Hero", "character_uuid": "char-id", "snapshot_json": json.dumps(snapshot)}
        invalid = dict(record, id="invalid", request_id="other",
                       snapshot_json=json.dumps(dict(snapshot, capturedAt=0)))
        for response, confirmed in (
            ({"snapshots": [{"characterId": "char-id", "capturedAt": 1}]}, True),
            ({"snapshots": []}, False),
            ({"snapshots": [{"characterId": "other", "capturedAt": 1}]}, False),
        ):
            with self.subTest(response=response):
                outbox = MagicMock()
                outbox.cleanup_old_records.return_value = 0
                outbox.get_pending_snapshots.return_value = [record, invalid]
                engine = XPGoldTrackerSyncEngine(MagicMock(base="https://example.test", token="token"), outbox)
                registration, upload = MagicMock(), MagicMock()
                registration.json.return_value = {"characters": [{"guid": "Player-1", "characterId": "char-id"}]}
                upload.json.return_value = response
                with patch("rh_wow_forever_sync.core.synchronization.xpgoldtracker_engine.system_trust_session") as factory:
                    factory.return_value.__enter__.return_value.post.side_effect = [registration, upload]
                    result = engine.sync("connection", [{"character": {"guid": "Player-1", "name": "Hero"}}])
                self.assertEqual(result["uploaded"], int(confirmed))
                if confirmed:
                    outbox.mark_uploaded.assert_called_once_with("valid")
                else:
                    outbox.mark_uploaded.assert_not_called()
                outbox.mark_failed.assert_not_called()

    def test_upload_interruption_keeps_pending_records(self):
        snapshot = {"schemaVersion": 10, "capturedAt": 1, "locale": "enUS", "totals": {}, "session": {}}
        outbox = MagicMock()
        outbox.get_pending_snapshots.return_value = [{
            "id": "record", "request_id": "request", "character_guid": "Player-1",
            "character_name": "Hero", "character_uuid": "char-id", "snapshot_json": json.dumps(snapshot),
        }]
        engine = XPGoldTrackerSyncEngine(MagicMock(base="https://example.test", token="token"), outbox)
        registration = MagicMock()
        registration.json.return_value = {"characters": [{"guid": "Player-1", "characterId": "char-id"}]}
        with patch("rh_wow_forever_sync.core.synchronization.xpgoldtracker_engine.system_trust_session") as factory:
            factory.return_value.__enter__.return_value.post.side_effect = [
                registration, requests.exceptions.ConnectionError("interrupted")]
            result = engine.sync("connection", [{"character": {"guid": "Player-1", "name": "Hero"}}])
        self.assertEqual(result["uploaded"], 0)
        self.assertTrue(result["errors"])
        outbox.mark_uploaded.assert_not_called()
        outbox.mark_failed.assert_not_called()
