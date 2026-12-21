import importlib
import json
import sys
import tempfile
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
