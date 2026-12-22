import queue
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rh_wow_forever_sync.ui import tray


class QueueDialogLifecycleTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = tray.Application.__new__(tray.Application)
        self.app.root = MagicMock()
        self.app.directory = Path(self.temp.name)
        self.app.config = {"api": "https://example.test", "device": "device"}
        self.app.needs_pairing = False
        self.app.stop = threading.Event()
        self.app.worker = MagicMock()
        self.app.worker.is_alive.return_value = True
        self.app.queue_window = None
        self.app.maintenance = False
        self.app.start = MagicMock()

    def test_editor_waits_for_worker_to_stop_before_accessing_queue(self):
        window = MagicMock()
        window.winfo_exists.return_value = True
        with (patch.object(tray.tk, "Toplevel", return_value=window),
              patch.object(tray.tk, "Label"),
              patch("rh_wow_forever_sync.ui.queue_dialog.QueueDialog") as dialog):
            self.app.show_queue()
            self.assertTrue(self.app.maintenance)
            self.assertTrue(self.app.stop.is_set())
            callback = window.after.call_args.args[1]
            callback()
            dialog.assert_not_called()
            self.app.worker.is_alive.return_value = False
            callback()
            dialog.assert_called_once()
            self.assertTrue(self.app.stop.is_set())
            close = window.protocol.call_args.args[1]
            close()
        self.assertFalse(self.app.maintenance)
        self.assertFalse(self.app.stop.is_set())
        self.app.start.assert_called_once()

    def test_closing_while_worker_is_busy_waits_before_restart(self):
        window = MagicMock()
        window.winfo_exists.return_value = True
        with (patch.object(tray.tk, "Toplevel", return_value=window),
              patch.object(tray.tk, "Label"),
              patch("rh_wow_forever_sync.ui.queue_dialog.QueueDialog") as dialog):
            self.app.show_queue()
            close = window.protocol.call_args.args[1]
            callback = window.after.call_args.args[1]
            close()
            self.app.start.assert_not_called()
            self.app.worker.is_alive.return_value = False
            callback()
        dialog.assert_not_called()
        self.app.start.assert_called_once()
        self.assertFalse(self.app.stop.is_set())

    def test_quit_during_maintenance_does_not_restart_worker(self):
        self.app.queue_window = MagicMock()
        self.app.queue_window.winfo_exists.return_value = True
        self.app.maintenance = True
        self.app.events = queue.Queue()
        self.app.events.put(("quit", None))
        self.app.worker = None
        self.app.status, self.app.icon = MagicMock(), MagicMock()
        self.app.pump()
        self.assertTrue(self.app.stop.is_set())
        self.assertFalse(self.app.maintenance)
        self.app.start.assert_not_called()
        self.app.root.destroy.assert_called_once()


if __name__ == "__main__":
    unittest.main()
