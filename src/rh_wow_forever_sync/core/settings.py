"""Backward-compatible application preferences stored in the existing configuration."""

from copy import deepcopy

DEFAULTS = {
    "general": {
        "start_minimized": True,
        "minimize_to_tray": True,
        "start_with_windows": False,
        "show_notifications": True,
    },
    "updates": {
        "auto_check": True,
        "beta_access": False,
        "auto_download": False,
        "skipped_version": None,
    },
    "logging": {
        "enabled": True,
        "level": "INFO",
        "max_size_mb": 10,
        "backup_count": 5,
        "detailed_sync_logging": False,
        "rotation_enabled": True,
    },
    "game_launcher": {
        "auto_launch": False,
        "prevent_duplicates": True,
        "minimize_after_launch": False,
        "launch_delay_seconds": 0,
        "launch_method": "direct",
        "manual_executable_path": None,
        "battlenet_path": None,
    },
}


class SettingsError(ValueError):
    pass


def load_settings(config: dict | None) -> dict:
    settings = deepcopy(DEFAULTS)
    if config is None:
        return settings
    raw = config.get("settings", {})
    if not isinstance(raw, dict):
        raise SettingsError("Application settings must be an object")
    for section, defaults in DEFAULTS.items():
        values = raw.get(section, {})
        if not isinstance(values, dict):
            raise SettingsError(f"Settings section {section} must be an object")
        for key, default in defaults.items():
            if key not in values:
                continue
            value = values[key]
            if default is None:
                if value is not None and not isinstance(value, str):
                    raise SettingsError(f"Invalid setting {section}.{key}")
            elif type(value) is not type(default):
                raise SettingsError(f"Invalid setting {section}.{key}")
            settings[section][key] = value
    checks = [
        ("logging", "level", {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}),
        ("logging", "max_size_mb", {1, 5, 10, 25, 50}),
        ("logging", "backup_count", set(range(1, 21))),
        ("game_launcher", "launch_delay_seconds", {0, 2, 5, 10}),
        ("game_launcher", "launch_method", {"direct", "battlenet"}),
    ]
    for section, key, allowed in checks:
        if settings[section][key] not in allowed:
            raise SettingsError(f"Invalid setting {section}.{key}")
    return settings


def merge_settings(config: dict, settings: dict) -> dict:
    validated = load_settings({"settings": settings})
    result = deepcopy(config)
    existing = result.setdefault("settings", {})
    if not isinstance(existing, dict):
        raise SettingsError("Application settings must be an object")
    for section, values in validated.items():
        target = existing.setdefault(section, {})
        if not isinstance(target, dict):
            raise SettingsError(f"Settings section {section} must be an object")
        target.update(values)
    return result
