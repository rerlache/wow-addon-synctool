import queue
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rh_wow_forever_sync.core.synchronization.multi_addon import MultiAddonSyncOrchestrator
from rh_wow_forever_sync.core.wow.accounts import list_wow_accounts, select_wow_account
from rh_wow_forever_sync.ui import tray
from rh_wow_forever_sync.ui.tray import find_addon_files, validate_addon_folder


class FakeVariable:
    def __init__(self, value=""):
        self.value = value
        self.callback = None

    def get(self):
        return self.value

    def set(self, value):
        self.value = value
        if self.callback:
            self.callback()

    def trace_add(self, _mode, callback):
        self.callback = callback


class AccountSelectionTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "_forever_"
        addon = self.root / "Interface" / "AddOns" / "SagaLog"
        (addon / "Core").mkdir(parents=True)
        (addon / "SagaLog.toc").write_text("Core\\Sync.lua\nCore\\SyncInbox.lua\n", encoding="utf-8")
        (addon / "Core" / "SyncInbox.lua").write_text("", encoding="utf-8")
        for account in ("first", "second"):
            saved = self.root / "WTF" / "Account" / account / "SavedVariables"
            saved.mkdir(parents=True)
            (saved / "SagaLog.lua").write_text("SagaLogDB = {}", encoding="utf-8")

    def test_multiple_accounts_require_explicit_selection(self):
        self.assertEqual(list_wow_accounts(self.root), ["first", "second"])
        with self.assertRaises(ValueError):
            select_wow_account(self.root)
        for name in ("first", "second"):
            expected = self.root / "WTF" / "Account" / name / "SavedVariables" / "SagaLog.lua"
            self.assertEqual(find_addon_files(self.root, "sagalog", name)[0].resolve(), expected.resolve())
            self.assertEqual(
                validate_addon_folder(self.root, ["sagalog"], name)["sagalog"][0].resolve(), expected.resolve()
            )

    def test_rejects_unknown_and_traversal_account_names(self):
        for name in ("missing", "..", "..\\first"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                select_wow_account(self.root, name)

    def test_setup_shows_accounts_without_choosing_one_arbitrarily(self):
        app = tray.Application.__new__(tray.Application)
        app.root, app.window, app.config, app.status = MagicMock(), None, None, MagicMock()
        variables = []

        def make_variable(value=""):
            result = FakeVariable(value)
            variables.append(result)
            return result

        with (
            patch.object(tray, "tk") as tk,
            patch.object(tray, "ttk") as ttk,
            patch.object(tray, "_get_window_icon_path"),
            patch.object(tray.Image, "open", side_effect=OSError("test")),
            patch.object(tray, "fetch_available_addons", return_value=[]),
        ):
            tk.StringVar.side_effect = make_variable
            app.show()
            folder, account = variables[1:3]
            folder.set(str(self.root))
            ttk.Combobox.return_value.__setitem__.assert_any_call("values", ["first", "second"])
            self.assertEqual(account.get(), "")
            account.set("second")
            self.assertEqual(account.get(), "second")

    def test_existing_config_uses_its_saved_account_with_multiple_accounts(self):
        account = self.root / "WTF" / "Account" / "second" / "SavedVariables" / "SagaLog.lua"
        addon = self.root / "Interface" / "AddOns" / "SagaLog"
        app = tray.Application.__new__(tray.Application)
        app.config = {
            "saved": str(account),
            "toc": str(addon / "SagaLog.toc"),
            "inbox": str(addon / "Core" / "SyncInbox.lua"),
            "api": "https://example.test",
            "connection": "test",
            "account": "test",
            "token": "dG9rZW4=",
        }
        app.directory = self.root
        app.stop, app.wake, app.paused = threading.Event(), threading.Event(), threading.Event()
        app.stop.set()
        app.events = queue.Queue()
        with (
            patch.object(tray, "protect", return_value=b"token"),
            patch.object(tray, "Api"),
            patch.object(tray, "Store"),
            patch.object(tray, "Engine") as engine,
        ):
            app.run()
        self.assertEqual(engine.call_args.args[2].resolve(), account.resolve())

    def test_selected_account_reaches_xp_adapter(self):
        orchestrator = MultiAddonSyncOrchestrator.__new__(MultiAddonSyncOrchestrator)
        orchestrator.catalog = MagicMock()
        orchestrator.catalog.get_supported_addon.return_value = {"name": "XPGoldTracker"}
        orchestrator.xp_engine = MagicMock()
        adapter = MagicMock()
        adapter.extract_characters.return_value = [{"character": {"guid": "Player-1"}}]
        with patch.object(tray, "LOGGER"), patch("rh_wow_forever_sync.addons.registry.get", return_value=adapter):
            orchestrator._sync_addon("xpgoldtracker", "connection", self.root, "account-id", "de", "second")
        adapter.extract_characters.assert_called_once_with(self.root, "XPGoldTracker", "de", wow_account="second")
