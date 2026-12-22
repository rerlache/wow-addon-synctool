"""Discover and select WoW account directories without guessing between them."""

from pathlib import Path


def list_wow_accounts(forever_folder: Path) -> list[str]:
    root = forever_folder / "WTF" / "Account"
    if not root.is_dir():
        raise FileNotFoundError("WTF\\Account folder not found in _forever_")
    return sorted((entry.name for entry in root.iterdir() if entry.is_dir()), key=str.casefold)


def select_wow_account(forever_folder: Path, name: str | None = None) -> Path:
    accounts = list_wow_accounts(forever_folder)
    if name is None and len(accounts) == 1:
        name = accounts[0]
    if name not in accounts:
        raise ValueError("Select an available WoW account folder")
    return forever_folder / "WTF" / "Account" / name
