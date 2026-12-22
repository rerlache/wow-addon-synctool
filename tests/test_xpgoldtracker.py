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
        with (patch("rh_wow_forever_sync.core.api.catalog.requests.get",
                    side_effect=requests.exceptions.SSLError("certificate verification failed")),
              self.assertLogs("RHWoWSync", level="INFO") as logs):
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
        self.assertIn("accepted=0 missing_account_id=1 mismatched_account_id=1", output)
        self.assertNotIn("PrivateName", output)
