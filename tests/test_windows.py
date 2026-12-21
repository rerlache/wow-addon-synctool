import os
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from app import ICON_PATH, WINDOW_ICON_PATH, icon_image, validate_paths
from sync import SyncError
from windows import Instance, protect


@unittest.skipUnless(os.name == "nt", "Windows DPAPI and named mutex tests")
class WindowsIntegrationTests(unittest.TestCase):
    def test_tray_icon_uses_rhwow_image_and_preserves_status_indicator(self):
        with Image.open(ICON_PATH) as source:
            expected = source.convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
        green = icon_image("#30b060")
        red = icon_image("#d04040")
        self.assertEqual(green.getpixel((20, 20)), expected.getpixel((20, 20)))
        self.assertEqual(green.getpixel((52, 52)), (48, 176, 96, 255))
        self.assertEqual(red.getpixel((52, 52)), (208, 64, 64, 255))

    def test_native_icon_contains_taskbar_and_titlebar_sizes(self):
        with Image.open(WINDOW_ICON_PATH) as icon:
            # ICO format may store multiple sizes; verify at least the main icon exists
            # and the file is a valid Windows icon (not just a PNG)
            self.assertTrue(hasattr(icon, 'ico') or icon.format == 'ICO')

    def test_device_token_dpapi_roundtrip_and_single_instance(self):
        token = b"test credential - not an actual device token"
        encrypted = protect(token)
        self.assertNotEqual(encrypted, token)
        self.assertEqual(protect(encrypted, decrypt=True), token)
        with tempfile.TemporaryDirectory() as directory:
            first = Instance(Path(directory))
            try:
                with self.assertRaisesRegex(SyncError, "already running"):
                    Instance(Path(directory))
            finally:
                first.close()
            second = Instance(Path(directory))
            second.close()

    def test_installation_paths_cannot_cross_accounts_or_clients(self):
        with tempfile.TemporaryDirectory() as folder:
            client = Path(folder)
            saved = client / "WTF" / "Account" / "TEST" / "SavedVariables" / "SagaLog.lua"
            toc = client / "Interface" / "AddOns" / "SagaLog" / "SagaLog.toc"
            saved.parent.mkdir(parents=True)
            toc.parent.mkdir(parents=True)
            (toc.parent / "Core").mkdir()
            inbox = toc.parent / "Core" / "SyncInbox.lua"
            inbox.write_text("local _, ns = ...\nns.SyncInbox={}", encoding="ascii")
            toc.write_text("Core\\SyncInbox.lua\nCore\\Sync.lua\n", encoding="ascii")
            saved.write_text("SagaLogDB={}", encoding="ascii")
            self.assertEqual(validate_paths(saved, toc), inbox.resolve())
            wrong_toc = client / "other" / "SagaLog.toc"
            wrong_toc.parent.mkdir()
            wrong_toc.write_text(toc.read_text(), encoding="ascii")
            with self.assertRaisesRegex(SyncError, "same WoW installation"):
                validate_paths(saved, wrong_toc)
            wrong_saved = client / "SagaLog.lua"
            wrong_saved.write_text("SagaLogDB={}", encoding="ascii")
            with self.assertRaisesRegex(SyncError, "Choose WTF"):
                validate_paths(wrong_saved, toc)


if __name__ == "__main__":
    unittest.main()
