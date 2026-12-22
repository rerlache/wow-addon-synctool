import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rh_wow_forever_sync.addons.rhtoolscore.adapter import RHToolsCoreAdapter
from rh_wow_forever_sync.addons.sagalog.reader import LuaDataError, read_saved
from rh_wow_forever_sync.core.synchronization.engine import SyncError, require_wow_stopped, write_addon_inbox


class AddonSafetyTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "_forever_"
        self.saved = self.root / "WTF" / "Account" / "test" / "SavedVariables"
        self.saved.mkdir(parents=True)

    def test_sagalog_and_optional_core_are_read_independently(self):
        saga = self.saved / "SagaLog.lua"
        saga.write_text("SagaLogDB = { schemaVersion = 3, chars = {} }", encoding="utf-8")
        self.assertEqual(read_saved(saga)["schemaVersion"], 3)
        adapter = RHToolsCoreAdapter()
        with self.assertRaises(FileNotFoundError):
            adapter.validate_forever_folder(self.root)
        core = self.saved / "RHToolsCore.lua"
        core.write_text(
            """RHToolsDB = { schemaVersion = 1, registeredAddons = {},
            syncMetadata = { SagaLog = { version = 1 } }, settings = {} }""",
            encoding="utf-8",
        )
        self.assertEqual(
            adapter.read_saved_variables(adapter.validate_forever_folder(self.root)["saved"])["syncMetadata"][
                "SagaLog"
            ]["version"],
            1,
        )
        self.assertEqual(read_saved(saga)["schemaVersion"], 3)

    def test_core_rejects_unknown_version(self):
        core = self.saved / "RHToolsCore.lua"
        core.write_text("RHToolsDB = { schemaVersion = 2 }", encoding="utf-8")
        with self.assertRaises(LuaDataError):
            RHToolsCoreAdapter().read_saved_variables(core)

    def test_inbox_backup_and_atomic_replacement(self):
        inbox = self.root / "SyncInbox.lua"
        inbox.write_bytes(b"old")
        with patch("rh_wow_forever_sync.core.synchronization.engine.require_wow_stopped"):
            write_addon_inbox(inbox, "new")
        self.assertEqual(inbox.read_bytes(), b"new")
        backups = list(self.root.glob("SyncInbox.lua.*.bak"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), b"old")

    def test_running_client_is_detected(self):
        response = Mock(stdout='"WowClassic.exe","123","Console","1","1 K"\n')
        with patch("rh_wow_forever_sync.core.synchronization.engine.subprocess.run", return_value=response):
            with self.assertRaisesRegex(SyncError, "Close World of Warcraft"):
                require_wow_stopped()

    def test_running_client_and_interrupted_write_preserve_original(self):
        inbox = self.root / "SyncInbox.lua"
        inbox.write_bytes(b"old")
        with patch(
            "rh_wow_forever_sync.core.synchronization.engine.require_wow_stopped", side_effect=SyncError("WoW running")
        ):
            with self.assertRaises(SyncError):
                write_addon_inbox(inbox, "new")
        self.assertEqual(inbox.read_bytes(), b"old")
        with (
            patch("rh_wow_forever_sync.core.synchronization.engine.require_wow_stopped"),
            patch("rh_wow_forever_sync.core.synchronization.engine.atomic_write", side_effect=OSError("interrupted")),
        ):
            with self.assertRaises(OSError):
                write_addon_inbox(inbox, "new")
        self.assertEqual(inbox.read_bytes(), b"old")
        self.assertEqual(next(self.root.glob("SyncInbox.lua.*.bak")).read_bytes(), b"old")
