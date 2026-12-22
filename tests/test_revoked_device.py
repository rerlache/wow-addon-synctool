import json
import queue
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rh_wow_forever_sync.core.synchronization.engine import ApiError, SyncError
from rh_wow_forever_sync.ui import tray

DEVICE = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"


class RevokedDeviceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.app = tray.Application.__new__(tray.Application)
        self.app.directory = self.directory
        self.app.config_path = self.directory / "config.json"
        self.app.config = {
            "api": "https://example.test",
            "connection": "connection",
            "account": "account",
            "device": DEVICE,
            "token": "dG9rZW4=",
            "saved": "missing.lua",
        }
        self.app.config_path.write_text(json.dumps(self.app.config), encoding="utf-8")
        self.app.needs_pairing = False
        self.app.stop, self.app.wake, self.app.paused = threading.Event(), threading.Event(), threading.Event()
        self.app.events = queue.Queue()

    def test_revocation_is_detected_before_local_file_validation(self):
        revoked = ApiError(401, "DEVICE_REVOKED", {})
        with (
            patch.object(tray, "protect", return_value=b"token"),
            patch.object(tray, "Api") as api,
            patch.object(tray, "Store") as store,
        ):
            api.return_value.call.side_effect = revoked
            self.app.run()
        self.assertEqual(self.app.events.get()[0], "device-revoked")
        self.assertEqual(self.app.events.get()[0], "worker-stopped")
        self.assertEqual(json.loads(self.app.config_path.read_text(encoding="utf-8")), self.app.config)
        store.assert_not_called()

    def test_other_errors_never_trigger_repairing(self):
        for error in (
            ApiError(401, "DEVICE_UNAUTHORIZED", {}),
            ApiError(403, "ADDON_DISABLED", {}),
            SyncError("offline"),
        ):
            with self.subTest(error=error):
                api = MagicMock()
                api.call.side_effect = error
                tray.probe_device(api)
                self.assertFalse(self.app.needs_pairing)

    def test_revocation_during_sync_stops_worker_and_closes_store(self):
        root = self.directory / "_forever_"
        saved = root / "WTF" / "Account" / "one" / "SavedVariables" / "SagaLog.lua"
        saved.parent.mkdir(parents=True)
        saved.write_text("SagaLogDB = {}", encoding="utf-8")
        inbox = root / "Interface" / "AddOns" / "SagaLog" / "Core" / "SyncInbox.lua"
        self.app.config["saved"] = str(saved)
        self.app.config["toc"] = str(inbox.parent.parent / "SagaLog.toc")
        self.app.config["inbox"] = str(inbox)
        with (
            patch.object(tray, "protect", return_value=b"token"),
            patch.object(tray, "Api"),
            patch.object(tray, "Store") as store,
            patch.object(tray, "Engine") as engine,
            patch.object(
                tray, "validate_addon_folder", return_value={"sagalog": (saved, Path(self.app.config["toc"]), inbox)}
            ),
        ):
            engine.return_value.cycle.side_effect = ApiError(401, "DEVICE_REVOKED", {})
            self.app.run()
        store.return_value.close.assert_called_once()
        events = []
        while not self.app.events.empty():
            events.append(self.app.events.get()[0])
        self.assertIn("device-revoked", events)
        self.assertFalse(self.app.stop.is_set())

    def test_revocation_opens_setup_without_deleting_config(self):
        self.app.root, self.app.window = MagicMock(), MagicMock()
        self.app.status, self.app.icon = MagicMock(), MagicMock()
        self.app.worker = None
        self.app.events.put(("device-revoked", None))
        with patch.object(self.app, "show") as show:
            self.app.pump()
        self.assertTrue(self.app.needs_pairing)
        self.assertIsNotNone(self.app.config)
        self.assertTrue(self.app.config_path.exists())
        show.assert_called_once()

    def test_revoked_config_opens_setup_instead_of_status_view(self):
        self.app.root, self.app.window, self.app.status = MagicMock(), None, MagicMock()
        self.app.needs_pairing = True
        with (
            patch.object(tray, "tk") as tk,
            patch.object(tray, "ttk") as ttk,
            patch.object(tray, "_get_window_icon_path"),
            patch.object(tray.Image, "open", side_effect=OSError("test")),
            patch.object(tray, "fetch_available_addons", return_value=[]),
        ):
            self.app.show()
        ttk.Combobox.assert_called_once()
        tk.Text.assert_not_called()

    def test_repairing_preserves_config_and_separates_device_queues(self):
        old_config = self.app.config_path.read_bytes()
        old_queue = self.directory / "queue.sqlite3"
        old_queue.write_bytes(b"old pending queue")
        self.app.needs_pairing = True
        replacement = {"device": DEVICE, "storage_device": DEVICE}
        self.app.save_pairing(replacement)
        backups = list(self.directory.glob("config.revoked-*.json"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), old_config)
        saved = json.loads(self.app.config_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["device"], replacement["device"])
        self.assertEqual(saved["storage_device"], replacement["storage_device"])
        self.assertIn("settings", saved)
        self.assertEqual(old_queue.read_bytes(), b"old pending queue")
        self.assertNotEqual(tray.storage_directory(self.directory, replacement), self.directory)
        self.assertFalse(self.app.needs_pairing)

    def test_legacy_and_invalid_storage_bindings(self):
        self.assertEqual(tray.storage_directory(self.directory, {}), self.directory)
        with self.assertRaises(SyncError):
            tray.storage_directory(self.directory, {"device": DEVICE, "storage_device": "../other"})
