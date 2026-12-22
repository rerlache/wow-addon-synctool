import base64
import hashlib
import os
import queue
import shutil
import subprocess
import sys
import threading
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rh_wow_forever_sync.core import game_launcher, settings, updater


def release(tag, data=b"executable"):
    base = f"https://github.com/{updater.REPOSITORY}/releases/download/{tag}"
    checksum = f"{hashlib.sha256(data).hexdigest()}  RHWoWSync.exe\n".encode()
    return {
        "tag_name": tag,
        "draft": False,
        "prerelease": "-" in tag,
        "body": "Notes",
        "assets": [
            {"name": "RHWoWSync.exe", "size": len(data), "browser_download_url": f"{base}/RHWoWSync.exe"},
            {"name": "SHA256SUMS.txt", "size": len(checksum), "browser_download_url": f"{base}/SHA256SUMS.txt"},
        ],
    }, checksum


def test_settings_preserve_existing_config_and_unknown_settings():
    original = {"token": "original", "settings": {"other": {"value": 2}, "updates": {"extra": 7}}}
    loaded = settings.load_settings(original)
    loaded["updates"]["beta_access"] = True
    result = settings.merge_settings(original, loaded)
    assert result["token"] == "original"
    assert result["settings"]["other"] == {"value": 2}
    assert result["settings"]["updates"]["extra"] == 7
    assert result["settings"]["updates"]["beta_access"]
    assert "beta_access" not in original["settings"]["updates"]


@pytest.mark.parametrize("invalid", [{"logging": {"max_size_mb": 7}}, {"updates": {"auto_check": "yes"}}])
def test_invalid_settings_are_rejected(invalid):
    with pytest.raises(settings.SettingsError):
        settings.load_settings({"settings": invalid})


def test_semver_selection_and_downgrade_prevention():
    releases = [release(tag)[0] for tag in ("v1.2.0-alpha.1", "v1.2.0-beta.1", "v1.2.0-rc.1", "v1.1.0")]
    assert updater.select_release(releases, "1.0.0", True).tag == "v1.2.0-rc.1"
    assert updater.select_release(releases, "1.0.0", False).tag == "v1.1.0"
    assert updater.select_release(releases, "1.2.0", True) is None


def test_semver_prereleases_sort_before_final():
    versions = ["v1.2.0-alpha.9", "v1.2.0-beta.1", "v1.2.0-rc.1", "v1.2.0"]
    assert sorted(reversed(versions), key=updater.version_key) == versions


def test_invalid_release_asset_is_rejected():
    entry, _ = release("v1.2.0")
    entry["assets"][0]["browser_download_url"] = "https://example.test/RHWoWSync.exe"
    with pytest.raises(updater.UpdateError, match="Invalid release asset"):
        updater.select_release([entry], "1.0.0", False)


@pytest.mark.parametrize("beta_access", [False, True])
def test_legacy_stable_release_is_visible_but_download_is_blocked(tmp_path, beta_access):
    stable, _ = release("v1.0.1")
    stable["assets"] = [asset for asset in stable["assets"] if asset["name"] != "SHA256SUMS.txt"]
    candidate, _ = release("v1.0.1-rc.2")

    selected = updater.select_release([candidate, stable], "1.0.1-rc.2", beta_access)

    assert selected.tag == "v1.0.1"
    assert selected.checksums is None
    with patch.object(updater, "_download") as download, pytest.raises(updater.UpdateError, match="SHA256SUMS"):
        updater.download_update(selected, tmp_path)
    download.assert_not_called()
    assert not list(tmp_path.iterdir())


def test_duplicate_checksums_are_rejected():
    entry, _ = release("v1.2.0")
    entry["assets"].append(entry["assets"][1])
    with pytest.raises(updater.UpdateError, match="exactly one SHA256SUMS.txt"):
        updater.select_release([entry], "1.0.0", False)


def test_update_status_explains_missing_checksum():
    from rh_wow_forever_sync.ui import tray

    entry, _ = release("v1.0.1")
    entry["assets"].pop()
    root = Mock()
    root.after.side_effect = lambda delay, callback: callback()
    app = SimpleNamespace(settings={"updates": {"beta_access": True}}, root=root, update_busy=False)
    app._refresh_update_controls = Mock()
    label = Mock()
    with (
        patch.object(tray, "VERSION", "1.0.1-rc.2"),
        patch.object(updater, "fetch_releases", return_value=[entry]),
        patch.object(tray.threading, "Thread") as thread,
    ):
        thread.side_effect = lambda **kwargs: SimpleNamespace(start=kwargs["target"])
        tray.Application.check_for_updates(app, label)
    assert "v1.0.1" in app.update_status
    assert "SHA256SUMS.txt missing" in app.update_status
    assert "automatic download unavailable" in app.update_status
    label.set.assert_called_once_with(app.update_status)


def test_github_rate_limit_is_reported():
    session = Mock()
    session.get.return_value.status_code = 403
    with pytest.raises(updater.UpdateError, match="rate limit"):
        updater.fetch_releases(session)


def test_fetch_releases_with_system_tls_parser():
    response = BytesIO(b'[{"tag_name":"v1.0.0"}]')
    response.status = 200
    with patch.object(updater, "urlopen", return_value=response):
        releases = updater.fetch_releases()
    assert releases == [{"tag_name": "v1.0.0"}]


def test_incomplete_download_is_rejected():
    response = Mock(status_code=200)
    response.iter_content.return_value = [b"short"]
    session = Mock()
    session.get.return_value = response
    asset = updater.Asset("RHWoWSync.exe", "https://github.com/example", 10)
    with pytest.raises(updater.UpdateError, match="Incomplete"):
        updater._download(asset, 100, session)
    response.close.assert_called_once()


def test_update_download_rejects_bad_checksum(tmp_path):
    entry, checksum = release("v1.2.0")
    selected = updater.select_release([entry], "1.0.0", False)
    with patch.object(updater, "_download", side_effect=[checksum, b"wrong"]):
        with pytest.raises(updater.UpdateError, match="checksum"):
            updater.download_update(selected, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_update_download_writes_only_validated_executable(tmp_path):
    entry, checksum = release("v1.2.0")
    selected = updater.select_release([entry], "1.0.0", False)
    with patch.object(updater, "_download", side_effect=[checksum, b"executable"]):
        result = updater.download_update(selected, tmp_path)
    assert result.read_bytes() == b"executable"


def test_install_button_is_disabled_without_checksum():
    from rh_wow_forever_sync.ui import tray

    entry, _ = release("v1.2.0")
    entry["assets"].pop()
    app = tray.Application.__new__(tray.Application)
    app.latest_release = updater.select_release([entry], "1.0.0", False)
    app.update_busy = False
    app.update_status = "Missing checksum"
    label, button = Mock(), Mock()
    button.winfo_exists.return_value = True
    app._update_controls = [(label, button)]
    app._refresh_update_controls()
    button.configure.assert_called_once_with(state="disabled")
    label.set.assert_called_once_with("Missing checksum")


def test_settings_install_buttons_follow_update_availability():
    script = """
import sys
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path.cwd() / "src"))
from rh_wow_forever_sync.core import settings, updater
from rh_wow_forever_sync.ui import tray
root = tray.tk.Tk()
root.withdraw()
app = tray.Application.__new__(tray.Application)
app.root, app.config = root, None
app.settings = settings.load_settings(None)
app.update_status, app.update_busy, app.latest_release = "Not checked", False, None
app.install_update = Mock()
toplevel = tray.tk.Toplevel
def hidden_window(parent):
    window = toplevel(parent)
    window.withdraw()
    return window
try:
    with patch.object(tray.tk, "Toplevel", side_effect=hidden_window):
        app.show_settings()
    assert len(app._update_controls) == 2
    assert all(str(button["state"]) == "disabled" for _, button in app._update_controls)
    asset = updater.Asset("test", "https://github.com/test", 1)
    app.latest_release = updater.Release("v1.2.0", "", False, asset, asset)
    app._refresh_update_controls()
    assert all(str(button["state"]) == "normal" for _, button in app._update_controls)
    app._update_controls[0][1].invoke()
    app.install_update.assert_called_once()
finally:
    root.destroy()
"""
    subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
        timeout=30,
        capture_output=True,
    )


@pytest.mark.skipif(os.name != "nt", reason="Windows updater")
def test_install_button_downloads_only_after_confirmation(tmp_path):
    from rh_wow_forever_sync.ui import tray

    entry, _ = release("v1.2.0")
    app = tray.Application.__new__(tray.Application)
    app.latest_release = updater.select_release([entry], "1.0.0", False)
    app.update_busy = False
    app._update_controls = []
    app.events = queue.Queue()
    staged = tmp_path / "update.exe"
    with (
        patch.object(tray.sys, "frozen", True, create=True),
        patch.object(tray.messagebox, "askyesno", side_effect=[False, True]),
        patch.object(updater, "download_update", return_value=staged) as download,
        patch.object(updater, "verify_executable") as verify,
        patch.object(tray.threading, "Thread") as thread,
    ):
        thread.side_effect = lambda **kwargs: SimpleNamespace(start=kwargs["target"])
        app.install_update()
        download.assert_not_called()
        app.install_update()
    download.assert_called_once()
    verify.assert_called_once_with(staged)
    assert app.events.get_nowait() == ("update-ready", staged)
    assert app.update_busy


@pytest.mark.skipif(os.name != "nt", reason="Windows updater")
def test_failed_runtime_check_discards_download_and_does_not_install(tmp_path):
    from rh_wow_forever_sync.ui import tray

    entry, _ = release("v1.2.0")
    app = tray.Application.__new__(tray.Application)
    app.latest_release = updater.select_release([entry], "1.0.0", False)
    app.update_busy = False
    app._update_controls = []
    app.events = queue.Queue()
    staged = tmp_path / "update.exe"
    staged.write_bytes(b"invalid")
    with (
        patch.object(tray.sys, "frozen", True, create=True),
        patch.object(tray.messagebox, "askyesno", return_value=True),
        patch.object(updater, "download_update", return_value=staged),
        patch.object(updater, "verify_executable", side_effect=updater.UpdateError("invalid executable")),
        patch.object(updater, "start_install_helper") as helper,
        patch.object(tray.threading, "Thread") as thread,
    ):
        thread.side_effect = lambda **kwargs: SimpleNamespace(start=kwargs["target"])
        app.install_update()
    assert app.events.get_nowait() == ("update-error", "invalid executable")
    assert not staged.exists()
    helper.assert_not_called()


def test_update_waits_for_sync_worker_before_starting_helper(tmp_path):
    from rh_wow_forever_sync.ui import tray

    app = tray.Application.__new__(tray.Application)
    staged = tmp_path / "update.exe"
    app.events = queue.Queue()
    app.events.put(("update-ready", staged))
    app.stop = threading.Event()
    app.worker = Mock()
    app.worker.is_alive.side_effect = [True, False]
    app.queue_close_check = None
    app.queue_window = None
    app.pending_update = None
    app.latest_release = None
    app.update_busy = True
    app._update_controls = []
    app.status = Mock()
    app.root = Mock()
    app.icon = Mock()
    with patch.object(updater, "start_install_helper") as helper:
        app.pump()
        helper.assert_not_called()
        assert app.stop.is_set()
        app.pump()
    helper.assert_called_once_with(Path(sys.executable), staged)
    app.root.destroy.assert_called_once()


@pytest.mark.skipif(os.name != "nt", reason="Windows updater")
def test_update_helper_replaces_only_isolated_test_files(tmp_path):
    system = Path(os.environ["SystemRoot"]) / "System32"
    original = tmp_path / "RHWoWSync.exe"
    staged = tmp_path / "download.exe"
    shutil.copyfile(system / "where.exe", original)
    shutil.copyfile(system / "whoami.exe", staged)
    original_data, staged_data = original.read_bytes(), staged.read_bytes()
    parent = subprocess.Popen([sys.executable, "-c", "pass"])
    parent.wait(timeout=30)
    script = Path(updater.__file__).with_name("apply_update.ps1").read_text(encoding="utf-8")
    environment = os.environ.copy()
    environment.update(RH_UPDATE_PID=str(parent.pid), RH_UPDATE_EXECUTABLE=str(original), RH_UPDATE_STAGED=str(staged))
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        env=environment,
        creationflags=subprocess.CREATE_NO_WINDOW,
        capture_output=True,
        timeout=30,
        check=True,
    )
    assert original.read_bytes() == staged_data
    assert Path(str(staged) + ".backup").read_bytes() == original_data
    assert not staged.exists()


@pytest.mark.skipif(os.name != "nt", reason="Windows updater")
@pytest.mark.parametrize("stage_exists", [False, True])
def test_update_helper_restores_original_when_replacement_fails(tmp_path, stage_exists):
    original = tmp_path / "RHWoWSync.exe"
    original.write_bytes(b"original")
    staged = tmp_path / "missing.exe"
    if stage_exists:
        staged.write_bytes(b"not an executable")
    parent = subprocess.Popen([sys.executable, "-c", "pass"])
    parent.wait(timeout=30)
    script = Path(updater.__file__).with_name("apply_update.ps1").read_text(encoding="utf-8")
    assert script.count("    Show-UpdateError $failure $backup") == 1
    script = script.replace("    Show-UpdateError $failure $backup", "    throw $failure")
    environment = os.environ.copy()
    environment.update(RH_UPDATE_PID=str(parent.pid), RH_UPDATE_EXECUTABLE=str(original), RH_UPDATE_STAGED=str(staged))
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        env=environment,
        creationflags=subprocess.CREATE_NO_WINDOW,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode != 0
    assert original.read_bytes() == b"original"
    assert staged.exists() == stage_exists
    assert not Path(str(staged) + ".backup").exists()


def test_game_detection_and_direct_launch(tmp_path):
    folder = tmp_path / "_forever_"
    saved = folder / "WTF" / "Account" / "Name" / "SavedVariables" / "SagaLog.lua"
    saved.parent.mkdir(parents=True)
    saved.write_text("", encoding="utf-8")
    exe = folder / "Wow.exe"
    exe.write_bytes(b"test")
    config = {"saved": str(saved)}
    options = settings.load_settings(config)["game_launcher"]
    with (
        patch.object(game_launcher, "game_running", return_value=False),
        patch.object(game_launcher.subprocess, "Popen") as popen,
    ):
        game_launcher.launch(config, options)
    popen.assert_called_once_with([str(exe.resolve())], cwd=str(folder.resolve()), shell=False)


def test_game_launch_fails_closed_when_detection_fails(tmp_path):
    exe = tmp_path / "Wow.exe"
    exe.write_bytes(b"test")
    options = settings.load_settings({})["game_launcher"]
    options["manual_executable_path"] = str(exe)
    with (
        patch.object(game_launcher, "game_running", side_effect=game_launcher.LaunchError("unknown")),
        patch.object(game_launcher.subprocess, "Popen") as popen,
        pytest.raises(game_launcher.LaunchError),
    ):
        game_launcher.launch({}, options)
    popen.assert_not_called()


def test_tray_exposes_settings_context_action():
    from rh_wow_forever_sync.ui import tray

    assert hasattr(tray.Application, "show_settings")
    assert hasattr(tray.Application, "check_for_updates")
    assert hasattr(tray.Application, "launch_game")
