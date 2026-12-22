import importlib
import json
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rh_wow_forever_sync.ui import tray
from rh_wow_forever_sync.utils import i18n


class LanguageTest(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("en")

    def test_default_language_is_english(self):
        importlib.reload(i18n)
        self.assertEqual(i18n.I18n().language, "en")
        self.assertEqual(i18n.get_language(), "en")
        self.assertEqual(i18n.t("config_language"), "Language")

    def test_existing_config_language_is_preserved(self):
        for config, expected in (({"language": "de"}, "de"), ({"api": "example"}, "en")):
            with self.subTest(config=config), tempfile.TemporaryDirectory() as directory:
                i18n.set_language("en")
                Path(directory, "config.json").write_text(json.dumps(config), encoding="utf-8")
                with (
                    patch.object(tray, "_get_window_icon_path"),
                    patch.object(tray, "icon_image"),
                    patch.object(tray.tk, "StringVar"),
                    patch.object(tray.pystray, "Icon"),
                    patch.object(tray.Application, "start"),
                ):
                    tray.Application(MagicMock(), Path(directory))
                self.assertEqual(i18n.get_language(), expected)

    def test_existing_config_without_language_selects_english(self):
        i18n.set_language("en")
        app = tray.Application.__new__(tray.Application)
        app.root = MagicMock()
        app.window = None
        app.config = {"saved": "addon.lua", "connection": "123", "api": "example"}
        app.directory = Path(".")
        app.status = MagicMock()
        app.wake = MagicMock()
        with (
            patch.object(tray, "tk") as tk,
            patch.object(tray, "_get_window_icon_path"),
            patch.object(tray.Image, "open", side_effect=OSError("test")),
        ):
            app.show()
        tk.StringVar.assert_called_once_with(value="en")

    def test_paired_connection_fields_and_copy_buttons(self):
        for language in ("en", "de"):
            for connection in ("connection-one", "connection-two"):
                with self.subTest(language=language, connection=connection):
                    i18n.set_language(language)
                    app = tray.Application.__new__(tray.Application)
                    app.root, app.window = MagicMock(), None
                    app.config = {
                        "saved": "addon.lua",
                        "connection": connection,
                        "account": "private-account-id",
                        "token": "private-api-token",
                        "api": "https://example.test",
                    }
                    app.directory, app.status, app.wake = Path("."), MagicMock(), MagicMock()
                    entries, buttons = [], []

                    def make_entry(*args, **kwargs):
                        entry = MagicMock()
                        entries.append((entry, kwargs))
                        return entry

                    def make_button(*args, **kwargs):
                        buttons.append(kwargs)
                        return MagicMock()

                    with (
                        patch.object(tray, "tk") as tk,
                        patch.object(tray, "_get_window_icon_path"),
                        patch.object(tray.Image, "open", side_effect=OSError("test")),
                    ):
                        tk.Entry.side_effect = make_entry
                        tk.Button.side_effect = make_button
                        app.show()

                    values = [connection, f"/sagalogsync {connection}", f"/xgtsync {connection}"]
                    self.assertEqual(len(entries), 3)
                    for (entry, options), value in zip(entries, values):
                        entry.insert.assert_called_once_with(0, value)
                        entry.configure.assert_called_once_with(state="readonly")
                        self.assertFalse(options["exportselection"])
                    copy_buttons = [button for button in buttons if button.get("text") == i18n.t("btn_copy")]
                    self.assertEqual(len(copy_buttons), 3)
                    for button, value in zip(copy_buttons, values):
                        button["command"]()
                        app.window.clipboard_append.assert_called_with(value)
                    self.assertEqual(app.window.clipboard_clear.call_count, 3)
                    labels = [call.kwargs.get("text", "") for call in tk.Label.call_args_list]
                    self.assertIn(i18n.t("connection_help"), labels)
                    self.assertIn(i18n.t("connection_steps"), labels)
                    rendered = repr(labels) + repr(tk.Text.return_value.insert.call_args_list)
                    self.assertNotIn("private-account-id", rendered)
                    self.assertNotIn("private-api-token", rendered)
                    self.assertNotIn("/rhaddonSync", rendered)

    def test_connection_fields_fit_and_allow_selection(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        for language in ("en", "de"):
            for scaling in (1.0, 1.5, 2.0):
                with self.subTest(language=language, scaling=scaling):
                    i18n.set_language(language)
                    root.tk.call("tk", "scaling", scaling)
                    app = tray.Application.__new__(tray.Application)
                    app.root, app.window = root, None
                    app.config = {"saved": "addon.lua", "connection": "test-connection", "api": "https://example.test"}
                    app.directory, app.status, app.wake = Path("."), tk.StringVar(root), MagicMock()
                    toplevel = tk.Toplevel

                    def hidden_toplevel(parent):
                        window = toplevel(parent)
                        window.attributes("-alpha", 0.0)
                        self.addCleanup(lambda: window.winfo_exists() and window.destroy())
                        return window

                    with patch.object(tray.tk, "Toplevel", side_effect=hidden_toplevel):
                        app.show()
                    window = app.window
                    window.update()

                    def descendants(widget):
                        for child in widget.winfo_children():
                            yield child
                            yield from descendants(child)

                    widgets = list(descendants(window))
                    entries = [widget for widget in widgets if isinstance(widget, tk.Entry)]
                    buttons = [widget for widget in widgets if isinstance(widget, tk.Button)]
                    self.assertEqual(len(entries), 3)
                    for entry in entries:
                        self.assertTrue(entry.winfo_ismapped())
                        self.assertGreater(entry.winfo_width(), 100)
                        self.assertLessEqual(
                            entry.winfo_rooty() - window.winfo_rooty() + entry.winfo_height(), window.winfo_height()
                        )
                        original = entry.get()
                        entry.selection_range(0, "end")
                        self.assertTrue(entry.selection_present())
                        entry.insert("end", "changed")
                        self.assertEqual(entry.get(), original)
                    for button in buttons:
                        self.assertTrue(button.winfo_ismapped())
                        self.assertLessEqual(
                            button.winfo_rootx() - window.winfo_rootx() + button.winfo_width(), window.winfo_width()
                        )
                        self.assertLessEqual(
                            button.winfo_rooty() - window.winfo_rooty() + button.winfo_height(), window.winfo_height()
                        )
                    window.destroy()
