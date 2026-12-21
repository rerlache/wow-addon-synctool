# -*- coding: utf-8 -*-
"""XPGoldTracker addon sync adapter - device-to-server only."""

from pathlib import Path

from ..base import AddonAdapter
from .manifest import ADDON_NAME, ADDON_ID, DISPLAY_NAME, DESCRIPTION
from .reader import read_xp_saved, extract_xp_snapshot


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

    def validate_forever_folder(self, forever_folder: Path) -> dict:
        """
        Validate the _forever_ folder structure for XPGoldTracker.
        
        Expected structure:
            _forever_/
            └── WTF/Account/<Account>/<Realm>/<Character>/SavedVariables/XPGoldTracker.lua
        
        Note: XPGoldTracker uses SavedVariablesPerCharacter, so each character has its own file.
        This method finds characters with XPGoldTracker data.
        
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
        
        # Find all XPGoldTracker.lua files (per-character)
        xp_lua_files = list(wtf_path.glob("*/*/SavedVariables/XPGoldTracker.lua"))
        if not xp_lua_files:
            raise FileNotFoundError("XPGoldTracker.lua not found in any SavedVariables folder")
        
        return {
            "xp_lua_files": xp_lua_files,
            "character_count": len(xp_lua_files),
        }

    def read_saved_variables(self, lua_file: Path) -> dict:
        """
        Read XPGoldTracker SavedVariables from Lua file.
        
        Args:
            lua_file: Path to XPGoldTracker.lua file
        
        Returns:
            dict: Parsed SavedVariablesPerCharacter data
        """
        return read_xp_saved(lua_file)

    def extract_characters(self, forever_folder: Path) -> list:
        """
        Extract all characters with XPGoldTracker data from the _forever_ folder.
        
        Args:
            forever_folder: Path to the _forever_ folder
        
        Returns:
            list: Snapshots of characters ready for upload (without GUID = skipped)
        """
        characters = []
        try:
            validation = self.validate_forever_folder(forever_folder)
            xp_lua_files = validation.get("xp_lua_files", [])
        except (ValueError, FileNotFoundError):
            return characters
        
        for lua_file in xp_lua_files:
            try:
                data = self.read_saved_variables(lua_file)
                # XPGoldDB is SavedVariablesPerCharacter, so the data is for one character
                # Try to extract both totals and session
                if isinstance(data, dict):
                    snapshot = extract_xp_snapshot(data)
                    if snapshot:
                        # Add file path for reference
                        snapshot["_lua_file"] = str(lua_file)
                        characters.append(snapshot)
            except Exception:
                # Skip characters with read errors
                continue
        
        return characters

    def sync(self, **kwargs) -> None:
        """
        XPGoldTracker sync implementation.
        
        Note: XPGoldTracker uses device-to-server sync only (no inbox/bidirectional).
        Actual upload is handled by the engine using the extracted snapshots.
        """
        pass


__all__ = ["XPGoldTrackerAdapter"]
