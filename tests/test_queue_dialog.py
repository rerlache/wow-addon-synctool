import queue
import sys
import tempfile
import threading
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rh_wow_forever_sync.ui import tray
from rh_wow_forever_sync.ui.queue_dialog import QUEUE_MIN_SIZE, QueueDialog
from rh_wow_forever_sync.utils.i18n import get_language, set_language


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
        self.app.update_busy = False
        self.app.pending_update = None
        self.app.start = MagicMock()

    def test_editor_waits_for_worker_to_stop_before_accessing_queue(self):
        window = MagicMock()
        window.winfo_exists.return_value = True
        with (
            patch.object(tray.tk, "Toplevel", return_value=window),
            patch.object(tray.tk, "Label"),
            patch("rh_wow_forever_sync.ui.queue_dialog.QueueDialog") as dialog,
        ):
            self.app.show_queue()
            self.assertTrue(self.app.maintenance)
            self.assertTrue(self.app.stop.is_set())
            window.minsize.assert_called_once_with(*QUEUE_MIN_SIZE)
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
        with (
            patch.object(tray.tk, "Toplevel", return_value=window),
            patch.object(tray.tk, "Label"),
            patch("rh_wow_forever_sync.ui.queue_dialog.QueueDialog") as dialog,
        ):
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


class QueueDialogLayoutTest(unittest.TestCase):
    def test_buttons_remain_visible_when_resized(self):
        language = get_language()
        self.addCleanup(set_language, language)
        with tempfile.TemporaryDirectory() as directory:
            for lang in ("de", "en"):
                for scaling in (1.0, 1.5, 2.0, 3.0, 4.0):
                    with self.subTest(language=lang, scaling=scaling):
                        set_language(lang)
                        root = tk.Tk()
                        try:
                            root.withdraw()
                            root.tk.call("tk", "scaling", scaling)
                            window = tk.Toplevel(root)
                            window.attributes("-alpha", 0.0)
                            window.minsize(*QUEUE_MIN_SIZE)
                            dialog = QueueDialog(window, Path(directory), {})
                            for width, height in ((200, 200), QUEUE_MIN_SIZE, (1100, 800)):
                                window.geometry(f"{width}x{height}+0+0")
                                window.update()
                                self.assertGreaterEqual(window.winfo_width(), QUEUE_MIN_SIZE[0])
                                self.assertGreaterEqual(window.winfo_height(), QUEUE_MIN_SIZE[1])
                                self.assertTrue(dialog.editor.winfo_ismapped())
                                self.assertGreaterEqual(dialog.editor.winfo_height(), 40)
                                for button in (dialog.refresh_button, dialog.save_button):
                                    self.assertTrue(button.winfo_ismapped())
                                    x = button.winfo_rootx() - window.winfo_rootx()
                                    y = button.winfo_rooty() - window.winfo_rooty()
                                    self.assertGreaterEqual(x, 0)
                                    self.assertGreaterEqual(y, 0)
                                    self.assertLessEqual(x + button.winfo_width(), window.winfo_width())
                                    self.assertLessEqual(y + button.winfo_height(), window.winfo_height())
                                self.assertLessEqual(
                                    dialog.refresh_button.winfo_rootx() + dialog.refresh_button.winfo_width(),
                                    dialog.save_button.winfo_rootx(),
                                )
                        finally:
                            root.destroy()


if __name__ == "__main__":
    unittest.main()
