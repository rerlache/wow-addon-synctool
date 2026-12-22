import json
import ssl
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rh_wow_forever_sync.addons.sagalog.reader import LuaDataError
from rh_wow_forever_sync.addons.xpgoldtracker.adapter import XPGoldTrackerAdapter
from rh_wow_forever_sync.core.api.http import system_trust_session
from rh_wow_forever_sync.core.synchronization.multi_addon import MultiAddonSyncOrchestrator
from rh_wow_forever_sync.core.synchronization.xpgoldtracker_engine import (
    XPGoldTrackerOutbox,
    XPGoldTrackerSyncEngine,
)

CHARACTER_ID = "98e8c3b2-3b64-4f40-840f-1b1e0b27c7b1"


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

    def write_character(self, name, data):
        saved = self.forever / "WTF" / "Account" / "test" / "Realm" / name / "SavedVariables"
        saved.mkdir(parents=True, exist_ok=True)
        path = saved / "XPGoldTracker.lua"
        path.write_text(data, encoding="utf-8")
        return path

    def test_extracts_each_guid_keyed_character(self):
        self.write("""XPGoldTrackerDB = {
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
        }""")
        characters = self.adapter.extract_characters(self.forever)
        self.assertEqual({c["character"]["guid"] for c in characters}, {"Player-1-1", "Player-1-2"})
        self.assertEqual({c["totals"]["xp"] for c in characters}, {100, 200})
        self.assertTrue(all(Path(c["_lua_file"]).resolve() == self.file.resolve() for c in characters))

    def test_rejects_mismatched_character_identity(self):
        self.write("""XPGoldTrackerDB = { schemaVersion = 1, chars = {
            ["Player-1-1"] = { schemaVersion = 10, guid = "Player-1-1",
                character = { guid = "Player-1-2", name = "Wrong" } }
        } }""")
        with self.assertRaises(LuaDataError):
            self.adapter.extract_characters(self.forever)

    def test_rejects_unknown_account_schema(self):
        self.write("XPGoldTrackerDB = { schemaVersion = 2, chars = {} }")
        with self.assertRaises(LuaDataError):
            self.adapter.extract_characters(self.forever)

    def test_rejects_unknown_character_schema(self):
        self.write("""XPGoldTrackerDB = { schemaVersion = 1, chars = {
            ["Player-1-1"] = { schemaVersion = 11, guid = "Player-1-1",
                character = { guid = "Player-1-1", name = "Test" } }
        } }""")
        with self.assertRaises(LuaDataError):
            self.adapter.extract_characters(self.forever)

    def test_reads_per_character_database_without_core(self):
        saved = self.forever / "WTF" / "Account" / "test" / "Realm" / "Hero" / "SavedVariables"
        saved.mkdir(parents=True)
        path = saved / "XPGoldTracker.lua"
        path.write_text(
            """XPGoldDB = {
            schemaVersion = 10, character = { guid = "Player-1-3", name = "Hero" },
            totals = { xp = 100 }, session = { xp = 20 }
        }""",
            encoding="utf-8",
        )
        snapshots = self.adapter.extract_characters(self.forever)
        self.assertEqual(len(snapshots), 1)
        self.assertEqual(snapshots[0]["character"]["guid"], "Player-1-3")
        self.assertEqual(snapshots[0]["totals"]["xp"], 100)
        self.assertEqual(Path(snapshots[0]["_lua_file"]).resolve(), path.resolve())

    def test_uninitialized_character_source_is_skipped(self):
        path = self.write_character("Uninitialized", "\ufeff --[=[ uninitialized\n source ]=]\nXPGoldDB = nil;\n")
        with self.assertLogs("RHWoWSync", level="INFO") as logs:
            snapshots = self.adapter.extract_characters(self.forever)
        self.assertEqual(snapshots, [])
        self.assertIn(str(path.resolve()), "\n".join(logs.output))
        self.assertIn("XPGoldDB is nil", "\n".join(logs.output))

    def test_sync_includes_valid_sources_when_another_character_is_uninitialized(self):
        self.write("""XPGoldTrackerDB = { schemaVersion = 1, chars = {
            ["Player-1"] = { schemaVersion = 10,
                character = { guid = "Player-1", name = "Account" },
                totals = { xp = 100 }, session = {} }
        } }""")
        self.write_character("Uninitialized", "XPGoldDB = nil")
        self.write_character("Valid", """XPGoldDB = {
            schemaVersion = 10, character = { guid = "Player-2", name = "Valid" },
            totals = { xp = 200 }, session = {}
        }""")
        orchestrator = MultiAddonSyncOrchestrator.__new__(MultiAddonSyncOrchestrator)
        orchestrator.catalog = MagicMock()
        orchestrator.catalog.get_supported_addon.return_value = {"name": "XPGoldTracker"}
        orchestrator.xp_engine = MagicMock()

        orchestrator._sync_addon("xpgoldtracker", "connection", self.forever, "expected", wow_account="test")

        characters = orchestrator.xp_engine.sync.call_args.args[1]
        self.assertEqual({item["character"]["guid"] for item in characters}, {"Player-1", "Player-2"})
        self.assertEqual({item["totals"]["xp"] for item in characters}, {100, 200})
        self.assertEqual(len(characters), 2)

    def test_invalid_character_sources_are_not_skipped(self):
        self.write("""XPGoldTrackerDB = { schemaVersion = 1, chars = {
            ["Player-1"] = { schemaVersion = 10,
                character = { guid = "Player-1", name = "Account" },
                totals = {}, session = {} }
        } }""")
        orchestrator = MultiAddonSyncOrchestrator.__new__(MultiAddonSyncOrchestrator)
        orchestrator.catalog = MagicMock()
        orchestrator.catalog.get_supported_addon.return_value = {"name": "XPGoldTracker"}
        orchestrator.xp_engine = MagicMock()
        invalid_sources = (
            "XPGoldDB = nil\nOther = {}",
            "Other = nil",
            "XPGoldDB = nil garbage",
            "XPGoldDB = nil --[[ unterminated",
            "--[=[ unterminated\nXPGoldDB = nil",
            "XPGoldDB = {",
            "XPGoldDB = false",
            "XPGoldDB = {}",
        )
        for source in invalid_sources:
            with self.subTest(source=source):
                self.write_character("Invalid", source)
                with self.assertRaises(LuaDataError):
                    orchestrator._sync_addon("xpgoldtracker", "connection", self.forever, wow_account="test")
                orchestrator.xp_engine.sync.assert_not_called()

    def test_uninitialized_account_database_remains_invalid(self):
        self.write("XPGoldTrackerDB = nil")
        with self.assertRaises(LuaDataError):
            self.adapter.extract_characters(self.forever)

    def test_extracts_portal_statistics_without_losing_session_markers(self):
        self.write("""XPGoldTrackerDB = { schemaVersion = 1, chars = {
            ["Player-1"] = { schemaVersion = 10,
                character = { guid = "Player-1", name = "Hero" },
                totals = { xp = 100, zones = { unknown = { xp = 100 } } },
                session = { xp = 10, startedAt = 100, goldStartedAt = 100,
                    endedAt = 200, goldPausedAt = 150, goldSessionStopped = true,
                    itemQualityCounts = { unknown = 2 },
                    zones = { unknown = { xp = 10, goldSeconds = 12 } } }
            }
        } }""")
        snapshot = self.adapter.extract_characters(self.forever)[0]
        self.assertNotIn("startedAt", snapshot["totals"])
        self.assertNotIn("goldPausedSeconds", snapshot["totals"])
        self.assertEqual(snapshot["session"]["endedAt"], 200)
        self.assertEqual(snapshot["session"]["goldPausedAt"], 150)
        self.assertEqual(snapshot["session"]["itemQualityCounts"], {"unknown": 2})
        self.assertEqual(snapshot["session"]["zones"]["unknown"]["goldSeconds"], 12)

    def test_snapshot_dedup_tracks_content_not_capture_time(self):
        snapshot = {"capturedAt": 100, "_lua_file": "first", "totals": {"xp": 1}, "session": {"startedAt": 50}}
        identifier = XPGoldTrackerOutbox._generate_request_id("Player-1", snapshot)
        same = dict(snapshot, capturedAt=200, _lua_file="second")
        changed = dict(snapshot, totals={"xp": 2})
        self.assertEqual(identifier, XPGoldTrackerOutbox._generate_request_id("Player-1", same))
        self.assertNotEqual(identifier, XPGoldTrackerOutbox._generate_request_id("Player-1", changed))

    def test_rejects_duplicate_guids_across_sources(self):
        self.write("""XPGoldTrackerDB = { schemaVersion = 1, chars = {
            ["Player-1-1"] = { schemaVersion = 10, guid = "Player-1-1",
                character = { guid = "Player-1-1", name = "Hero" },
                totals = {}, session = {} }
        } }""")
        saved = self.forever / "WTF" / "Account" / "test" / "Realm" / "Hero" / "SavedVariables"
        saved.mkdir(parents=True)
        (saved / "XPGoldTracker.lua").write_text(
            """XPGoldDB = {
            schemaVersion = 10, character = { guid = "Player-1-1", name = "Hero" },
            totals = {}, session = {}
        }""",
            encoding="utf-8",
        )
        self.write_character("Uninitialized", "XPGoldDB = nil")
        orchestrator = MultiAddonSyncOrchestrator.__new__(MultiAddonSyncOrchestrator)
        orchestrator.catalog = MagicMock()
        orchestrator.catalog.get_supported_addon.return_value = {"name": "XPGoldTracker"}
        orchestrator.xp_engine = MagicMock()
        with self.assertRaisesRegex(LuaDataError, "Duplicate"):
            orchestrator._sync_addon("xpgoldtracker", "connection", self.forever, wow_account="test")
        orchestrator.xp_engine.sync.assert_not_called()

    def test_missing_saved_variables(self):
        with self.assertRaises(FileNotFoundError):
            self.adapter.extract_characters(self.forever)

    def test_extracts_only_selected_account(self):
        self.write("""XPGoldTrackerDB = { schemaVersion = 1, chars = {
            ["Player-1-1"] = { schemaVersion = 10, guid = "Player-1-1",
                character = { guid = "Player-1-1", name = "Hero" },
                totals = {}, session = {} }
        } }""")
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
        with (
            patch("rh_wow_forever_sync.core.api.catalog.system_trust_session") as session,
            self.assertLogs("RHWoWSync", level="INFO") as logs,
        ):
            session.return_value.__enter__.return_value.get.side_effect = requests.exceptions.SSLError(
                "certificate verification failed"
            )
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
        with self.assertLogs("RHWoWSync", level="INFO") as logs, self.assertRaises(LuaDataError):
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
        registration.json.return_value = {"characters": [{"guid": "Player-1", "characterId": CHARACTER_ID}]}
        with patch("rh_wow_forever_sync.core.synchronization.xpgoldtracker_engine.system_trust_session") as factory:
            session = factory.return_value.__enter__.return_value
            session.post.return_value = registration
            result = engine.sync("connection", characters, account_id="expected", source_account_verified=True)
        sent = session.post.call_args.kwargs["json"]["characters"]
        self.assertEqual([character["guid"] for character in sent], ["Player-1"])
        self.assertEqual(len(result["not_synced"]), 2)
        self.assertFalse(result["errors"])

    def test_only_selected_account_sources_can_omit_account_id(self):
        self.write("""XPGoldTrackerDB = { schemaVersion = 1, chars = {
            ["Player-1"] = { schemaVersion = 10,
                character = { guid = "Player-1", name = "Selected" }, totals = {}, session = {} }
        } }""")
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
            proxy = adapter.get_connection_with_tls_context(request, True, proxies={"https": "http://proxy.test:8080"})
            for connection in (direct, proxy):
                context = connection.conn_kw["ssl_context"]
                self.assertIs(context, adapter.ssl_context)
                self.assertTrue(context.check_hostname)
                self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)

    def test_registration_accepts_supported_character_id_fields(self):
        for fields in (
            {"id": CHARACTER_ID},
            {"characterId": CHARACTER_ID},
            {"id": CHARACTER_ID.upper(), "characterId": CHARACTER_ID},
        ):
            with self.subTest(fields=fields):
                outbox = MagicMock()
                outbox.get_pending_snapshots.return_value = []
                engine = XPGoldTrackerSyncEngine(MagicMock(base="https://example.test", token="token"), outbox)
                response = MagicMock()
                response.json.return_value = {"characters": [dict(guid="Player-1", **fields)]}
                with patch(
                    "rh_wow_forever_sync.core.synchronization.xpgoldtracker_engine.system_trust_session"
                ) as factory:
                    factory.return_value.__enter__.return_value.post.return_value = response
                    result = engine.sync("connection", [{"character": {"guid": "Player-1", "name": "Hero"}}])
                self.assertEqual(result["uuid_mapping"], {"Player-1": CHARACTER_ID})
                outbox.add_snapshot.assert_called_once()
                self.assertEqual(outbox.add_snapshot.call_args.args[3], CHARACTER_ID)
                self.assertFalse(result["errors"])

    def test_registration_rejects_invalid_or_ambiguous_responses(self):
        other_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
        cases = [
            [{"guid": "Player-1", "id": CHARACTER_ID, "characterId": other_id}],
            [{"guid": "Player-1", "id": "not-a-uuid"}],
            [{"guid": "Player-1", "id": CHARACTER_ID, "characterId": None}],
            [{"guid": "Player-1"}],
            [{"guid": "Player-2", "id": CHARACTER_ID}],
            [{"guid": "Player-1", "id": CHARACTER_ID}, {"guid": "Player-1", "id": CHARACTER_ID}],
            [{"guid": "Player-1", "id": CHARACTER_ID}, {"guid": "Player-2", "id": CHARACTER_ID}],
        ]
        characters = [
            {"character": {"guid": "Player-1", "name": "Hero"}},
            {"character": {"guid": "Player-2", "name": "Other"}},
        ]
        for entries in cases:
            with self.subTest(entries=entries):
                outbox = MagicMock()
                engine = XPGoldTrackerSyncEngine(MagicMock(base="https://example.test", token="token"), outbox)
                response = MagicMock()
                response.json.return_value = {"characters": entries}
                with patch(
                    "rh_wow_forever_sync.core.synchronization.xpgoldtracker_engine.system_trust_session"
                ) as factory:
                    factory.return_value.__enter__.return_value.post.return_value = response
                    requested = characters[:1] if len(entries) == 1 else characters
                    result = engine.sync("connection", requested)
                self.assertTrue(result["errors"])
                self.assertFalse(result["uuid_mapping"])
                outbox.add_snapshot.assert_not_called()
                outbox.get_pending_snapshots.assert_not_called()

    def test_character_registration_and_upload_use_system_trust_session(self):
        api = MagicMock(base="https://example.test", token="token")
        outbox = MagicMock()
        outbox.cleanup_old_records.return_value = 0
        snapshot = {"schemaVersion": 10, "capturedAt": 1, "locale": "enUS", "totals": {}, "session": {}}
        outbox.get_pending_snapshots.return_value = [
            {
                "id": "record",
                "request_id": "request",
                "character_guid": "Player-1",
                "character_name": "Hero",
                "character_uuid": CHARACTER_ID,
                "snapshot_json": json.dumps(snapshot),
            }
        ]
        registration, upload = MagicMock(), MagicMock()
        registration.json.return_value = {"characters": [{"guid": "Player-1", "characterId": CHARACTER_ID}]}
        upload.json.return_value = {"snapshots": [{"characterId": CHARACTER_ID, "capturedAt": 1}]}
        engine = XPGoldTrackerSyncEngine(api, outbox)
        with patch("rh_wow_forever_sync.core.synchronization.xpgoldtracker_engine.system_trust_session") as factory:
            session = factory.return_value.__enter__.return_value
            session.post.side_effect = [registration, upload]
            result = engine.sync("connection", [{"character": {"guid": "Player-1", "name": "Hero"}}])
        self.assertEqual(result["uploaded"], 1)
        self.assertEqual(factory.call_count, 2)
        self.assertEqual(
            [call.args[0] for call in session.post.call_args_list],
            [
                "https://example.test/xpgoldtracker/connection/v1/characters",
                "https://example.test/xpgoldtracker/connection/v1/snapshots",
            ],
        )
        self.assertTrue(
            all(call.kwargs["headers"] == {"Authorization": "Bearer token"} for call in session.post.call_args_list)
        )
        payload = session.post.call_args_list[1].kwargs["json"]
        self.assertEqual(set(payload), {"requestId", "snapshots"})
        self.assertEqual(str(uuid.UUID(payload["requestId"])), payload["requestId"])
        self.assertEqual(payload["snapshots"], [dict(snapshot, characterId=CHARACTER_ID)])

    def test_upload_keeps_invalid_and_unconfirmed_records(self):
        snapshot = {"schemaVersion": 10, "capturedAt": 1, "locale": "enUS", "totals": {}, "session": {}}
        record = {
            "id": "valid",
            "request_id": "request",
            "character_guid": "Player-1",
            "character_name": "Hero",
            "character_uuid": CHARACTER_ID,
            "snapshot_json": json.dumps(snapshot),
        }
        invalid = dict(record, id="invalid", request_id="other", snapshot_json=json.dumps(dict(snapshot, capturedAt=0)))
        for response, confirmed in (
            ({"snapshots": [{"characterId": CHARACTER_ID, "capturedAt": 1}]}, True),
            ({"snapshots": []}, False),
            ({"snapshots": [{"characterId": "other", "capturedAt": 1}]}, False),
        ):
            with self.subTest(response=response):
                outbox = MagicMock()
                outbox.cleanup_old_records.return_value = 0
                outbox.get_pending_snapshots.return_value = [record, invalid]
                engine = XPGoldTrackerSyncEngine(MagicMock(base="https://example.test", token="token"), outbox)
                registration, upload = MagicMock(), MagicMock()
                registration.json.return_value = {"characters": [{"guid": "Player-1", "characterId": CHARACTER_ID}]}
                upload.json.return_value = response
                with patch(
                    "rh_wow_forever_sync.core.synchronization.xpgoldtracker_engine.system_trust_session"
                ) as factory:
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
        outbox.get_pending_snapshots.return_value = [
            {
                "id": "record",
                "request_id": "request",
                "character_guid": "Player-1",
                "character_name": "Hero",
                "character_uuid": CHARACTER_ID,
                "snapshot_json": json.dumps(snapshot),
            }
        ]
        engine = XPGoldTrackerSyncEngine(MagicMock(base="https://example.test", token="token"), outbox)
        registration = MagicMock()
        registration.json.return_value = {"characters": [{"guid": "Player-1", "characterId": CHARACTER_ID}]}
        with patch("rh_wow_forever_sync.core.synchronization.xpgoldtracker_engine.system_trust_session") as factory:
            factory.return_value.__enter__.return_value.post.side_effect = [
                registration,
                requests.exceptions.ConnectionError("interrupted"),
            ]
            result = engine.sync("connection", [{"character": {"guid": "Player-1", "name": "Hero"}}])
        self.assertEqual(result["uploaded"], 0)
        self.assertTrue(result["errors"])
        outbox.mark_uploaded.assert_not_called()
        outbox.mark_failed.assert_not_called()

    def test_interrupted_upload_reuses_batch_request_id_and_payload(self):
        snapshot = {"schemaVersion": 10, "capturedAt": 1, "locale": "enUS", "totals": {}, "session": {}}
        outbox = MagicMock()
        outbox.cleanup_old_records.return_value = 0
        outbox.get_pending_snapshots.return_value = [
            {
                "id": "record",
                "request_id": "old-request",
                "character_guid": "Player-1",
                "character_name": "Hero",
                "character_uuid": CHARACTER_ID,
                "snapshot_json": json.dumps(snapshot),
            }
        ]
        engine = XPGoldTrackerSyncEngine(MagicMock(base="https://example.test", token="token"), outbox)
        registration, upload = MagicMock(), MagicMock()
        registration.json.return_value = {"characters": [{"guid": "Player-1", "id": CHARACTER_ID}]}
        upload.json.return_value = {"snapshots": [{"characterId": CHARACTER_ID, "capturedAt": 1}]}
        characters = [{"character": {"guid": "Player-1", "name": "Hero"}}]
        with patch("rh_wow_forever_sync.core.synchronization.xpgoldtracker_engine.system_trust_session") as factory:
            session = factory.return_value.__enter__.return_value
            session.post.side_effect = [
                registration,
                requests.exceptions.ConnectionError("interrupted"),
                registration,
                upload,
            ]
            first = engine.sync("connection", characters)
            second = engine.sync("connection", characters)
        self.assertTrue(first["errors"])
        self.assertEqual(second["uploaded"], 1)
        self.assertEqual(session.post.call_args_list[1].kwargs["json"], session.post.call_args_list[3].kwargs["json"])
        outbox.mark_uploaded.assert_called_once_with("record")
