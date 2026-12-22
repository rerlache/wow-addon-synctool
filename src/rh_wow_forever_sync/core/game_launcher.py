"""Detect and launch the configured game without invoking a shell."""

import json
import os
import subprocess
from pathlib import Path


class LaunchError(ValueError):
    pass


def forever_folder(config: dict) -> Path:
    addons = config.get("addons")
    saved = (
        next((item.get("saved") for item in addons.values() if isinstance(item, dict) and item.get("saved")), None)
        if isinstance(addons, dict)
        else config.get("saved")
    )
    if not isinstance(saved, str) or not saved:
        raise LaunchError("No configured WoW installation was found")
    path = Path(saved).resolve()
    folder = next((parent for parent in path.parents if parent.name.lower() == "_forever_"), None)
    if folder is None or not folder.is_dir():
        raise LaunchError("The configured Forever installation folder is unavailable")
    return folder


def game_executable(config: dict, manual: str | None = None) -> Path:
    path = Path(manual) if manual else forever_folder(config) / "Wow.exe"
    if path.name.lower() != "wow.exe" or not path.is_absolute() or not path.is_file():
        raise LaunchError("Select an existing Wow.exe file")
    return path.resolve(strict=True)


def game_running(executable: Path) -> bool:
    if os.name != "nt":
        raise LaunchError("Windows process enumeration is required")
    command = (
        "$ErrorActionPreference='Stop'; "
        "$p=@(Get-CimInstance Win32_Process -Filter \"Name='Wow.exe'\" | "
        "Select-Object -ExpandProperty ExecutablePath); ConvertTo-Json -InputObject $p -Compress"
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        paths = json.loads(result.stdout)
        if not isinstance(paths, list) or any(not isinstance(path, str) or not path for path in paths):
            raise ValueError("Incomplete process paths")
        return any(os.path.normcase(os.path.realpath(path)) == os.path.normcase(str(executable)) for path in paths)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise LaunchError("Could not reliably determine whether WoW is running") from error


def find_battlenet(manual: str | None = None) -> Path:
    candidates = [Path(manual)] if manual else []
    if not manual and os.name == "nt":
        import winreg

        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
                try:
                    with winreg.OpenKey(
                        hive,
                        r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Battle.net.exe",
                        0,
                        winreg.KEY_READ | view,
                    ) as key:
                        value, _ = winreg.QueryValueEx(key, None)
                        candidates.append(Path(value.strip('"')))
                except FileNotFoundError:
                    continue
                except OSError as error:
                    raise LaunchError("Could not inspect Battle.net installation information") from error
    for path in candidates:
        if path.is_absolute() and path.name.lower() == "battle.net.exe" and path.is_file():
            return path.resolve(strict=True)
    raise LaunchError("Battle.net.exe was not found; select it manually")


def launch(config: dict, settings: dict) -> None:
    executable = game_executable(config, settings.get("manual_executable_path"))
    if settings["prevent_duplicates"] and game_running(executable):
        raise LaunchError("WoW: Forever is already running")
    if settings["launch_method"] == "battlenet":
        program = find_battlenet(settings.get("battlenet_path"))
        args = [str(program), "--exec=launch WoWF"]
    elif settings["launch_method"] == "direct":
        program = executable
        args = [str(program)]
    else:
        raise LaunchError("Unsupported game launch method")
    try:
        subprocess.Popen(args, cwd=str(program.parent), shell=False)
    except OSError as error:
        raise LaunchError(f"Could not launch {program.name}: {error}") from error
