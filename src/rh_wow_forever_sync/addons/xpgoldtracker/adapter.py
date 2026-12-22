# -*- coding: utf-8 -*-
"""XPGoldTracker addon sync adapter - device-to-server only."""

import logging
from pathlib import Path

from ...core.wow.accounts import select_wow_account
from ..base import AddonAdapter
from .manifest import ADDON_ID, ADDON_NAME, DISPLAY_NAME
from .reader import LuaDataError, extract_xp_snapshot, read_character_saved, read_xp_saved

LOGGER = logging.getLogger("RHWoWSync")


class XPGoldTrackerAdapter(AddonAdapter):
    """Adapter for XPGoldTracker addon synchronization (device → server)."""

    @property
    def addon_id(self) -> str:
        """Return the unique addon identifier."""
        return ADDON_ID

    @property
    def addon_name(self) -> str:
        """Return the human-readable addon name."""
        return DISPLAY_NAME

    def validate_forever_folder(
        self, forever_folder: Path, addon_name: str = None, wow_account: str | None = None
    ) -> dict:
        """
        Validate the _forever_ folder structure for XPGoldTracker.

        Expected structure:
            _forever_/
            └── WTF/Account/<Account>/SavedVariables/XPGoldTracker.lua

        Note: XPGoldTracker stores account-wide data (not per-character).

        Args:
            forever_folder: Path to the _forever_ folder
            addon_name: Exact addon name from catalog (e.g., 'XPGoldTracker')

        Returns:
            dict: Contains list of characters with their saved file paths
        """
        forever_folder = forever_folder.resolve(strict=True)

        if not forever_folder.is_dir() or forever_folder.name != "_forever_":
            raise ValueError("Select the '_forever_' folder")

        # Find SavedVariables folder
        wtf_path = forever_folder / "WTF" / "Account"
        if not wtf_path.exists():
            raise FileNotFoundError("WTF\\Account folder not found in _forever_")

        # Use addon_name from catalog if provided, fallback to ADDON_NAME
        expected_filename = addon_name or ADDON_NAME
        expected_filename_lower = expected_filename.lower()

        # Find XPGoldTracker.lua in WTF/Account/<Account>/SavedVariables (like SagaLog)
        xp_lua_files = []
        character_files = []
        accounts = set()
        account_paths = (
            [select_wow_account(forever_folder, wow_account)] if wow_account is not None else wtf_path.glob("*")
        )
        for account_path in account_paths:
            if account_path.is_dir():
                saved_vars_path = account_path / "SavedVariables"
                if saved_vars_path.exists():
                    # Try exact match first
                    exact_file = saved_vars_path / f"{expected_filename}.lua"
                    if exact_file.exists():
                        xp_lua_files.append(exact_file)
                        accounts.add(account_path)
                    else:
                        # Fallback: case-insensitive search
                        for lua_file in saved_vars_path.iterdir():
                            if lua_file.is_file() and lua_file.name.lower() == f"{expected_filename_lower}.lua":
                                xp_lua_files.append(lua_file)
                                accounts.add(account_path)
                                break
                for lua_file in account_path.glob("*/*/SavedVariables/XPGoldTracker.lua"):
                    if lua_file.is_file():
                        character_files.append(lua_file)
                        accounts.add(account_path)

        if not xp_lua_files and not character_files:
            raise FileNotFoundError(f"{expected_filename}.lua not found in account or character SavedVariables")
        if len(accounts) != 1 or len(xp_lua_files) > 1:
            raise LuaDataError("Multiple XPGoldTracker accounts found; refusing ambiguous synchronization")

        return {
            "xp_lua_files": xp_lua_files,
            "character_files": character_files,
            "character_count": len(character_files),
        }

    def read_saved_variables(self, lua_file: Path) -> dict:
        """
        Read XPGoldTracker SavedVariables from Lua file.

        Args:
            lua_file: Path to XPGoldTracker.lua file

        Returns:
            dict: Parsed account-wide SavedVariables data
        """
        return read_xp_saved(lua_file)

    def extract_characters(
        self, forever_folder: Path, addon_name: str = None, language: str = "en", wow_account: str | None = None
    ) -> list:
        """
        Extract all characters with XPGoldTracker data from the _forever_ folder.

        Args:
            forever_folder: Path to the _forever_ folder
            addon_name: Name of the addon from catalog (e.g., 'XPGoldTracker')
            language: Language/locale from config (e.g., 'en', 'de')

        Returns:
            list: Snapshots of characters with source identity and file path
        """
        characters = []
        seen_guids = set()
        validation = self.validate_forever_folder(forever_folder, addon_name, wow_account)
        xp_lua_files = validation["xp_lua_files"]
        LOGGER.info(
            "[XP] SavedVariables sources: account_files=%d character_files=%d",
            len(xp_lua_files),
            len(validation["character_files"]),
        )

        sources = []
        for lua_file in xp_lua_files:
            data = self.read_saved_variables(lua_file)
            sources.extend((lua_file, guid, character) for guid, character in data["chars"].items())
        for lua_file in validation["character_files"]:
            character = read_character_saved(lua_file)
            if character is None:
                LOGGER.info("[XP] Skipping uninitialized per-character file %s: XPGoldDB is nil", lua_file)
                continue
            sources.append((lua_file, character["character"].get("guid"), character))

        for lua_file, guid, character in sources:
            if not isinstance(guid, str) or not guid or not isinstance(character, dict):
                raise LuaDataError("Invalid XPGoldTracker character entry")
            if guid in seen_guids:
                raise LuaDataError("Duplicate XPGoldTracker character GUID")
            seen_guids.add(guid)
            version = character.get("schemaVersion")
            if type(version) is not int or not 1 <= version <= 10:
                raise LuaDataError("Unsupported XPGoldTracker character schema")
            identity = character.get("character")
            if not isinstance(identity, dict):
                raise LuaDataError("XPGoldTracker character has no identity")
            if (
                ("guid" in character and character["guid"] != guid)
                or identity.get("identityConflict")
                or identity.get("guid") != guid
            ):
                raise LuaDataError("Conflicting XPGoldTracker character GUID")

            snapshot = extract_xp_snapshot(character, language=language)
            if not snapshot:
                raise LuaDataError(f"Invalid XPGoldTracker snapshot for {guid}")
            snapshot["character"] = identity.copy()
            snapshot["_lua_file"] = str(lua_file)
            characters.append(snapshot)

        return characters

    def sync(self, **kwargs) -> None:
        """
        XPGoldTracker sync implementation.

        Note: XPGoldTracker uses device-to-server sync only (no inbox/bidirectional).
        Actual upload is handled by the engine using the extracted snapshots.
        """
        pass


__all__ = ["XPGoldTrackerAdapter"]
