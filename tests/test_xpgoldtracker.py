import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rh_wow_forever_sync.addons.sagalog.reader import LuaDataError
from rh_wow_forever_sync.addons.xpgoldtracker.adapter import XPGoldTrackerAdapter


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
