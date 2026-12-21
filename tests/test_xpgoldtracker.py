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
        self.assertTrue(all(c["_lua_file"] == str(self.file) for c in characters))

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
