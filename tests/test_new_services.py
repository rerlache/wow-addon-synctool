import hashlib
import sys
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
    app = SimpleNamespace(settings={"updates": {"beta_access": True}}, root=root)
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
