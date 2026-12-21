# -*- coding: utf-8 -*-
"""SagaLog addon sync adapter."""

from pathlib import Path

from ..base import AddonAdapter
from .manifest import ADDON_NAME, ADDON_ID, DISPLAY_NAME, DESCRIPTION
from .reader import read_saved


class SagaLogAdapter(AddonAdapter):
    """Adapter for SagaLog addon synchronization."""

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
        Validate the _forever_ folder structure for SagaLog.
        
        Expected structure:
            _forever_/
            ├── Interface/addons/SagaLog/
            │   ├── SagaLog.toc
            │   └── Core/SyncInbox.lua
            └── WTF/Account/<Account>/SavedVariables/SagaLog.lua
        
        Returns:
            dict: Contains 'toc', 'saved', 'inbox' paths
        """
        forever_folder = forever_folder.resolve(strict=True)
        
        if not forever_folder.is_dir() or forever_folder.name != "_forever_":
            raise ValueError("Select the '_forever_' folder")
        
        # Find .toc file in _forever_\Interface\addons\<AddonName>\
        addons_path = forever_folder / "Interface" / "addons"
        if not addons_path.exists():
            raise FileNotFoundError("Interface\\addons folder not found in _forever_")
        
        toc_files = list(addons_path.glob("*/*.toc"))
        if not toc_files:
            raise FileNotFoundError(f"No .toc file found in {addons_path}")
        if len(toc_files) > 1:
            raise ValueError(f"Multiple addons found; ensure only one addon folder exists")
        
        toc = toc_files[0]
        addon_name = toc.stem
        addon_folder = toc.parent
        
        # Validate addon name matches
        if addon_name != ADDON_NAME:
            raise ValueError(f"Expected {ADDON_NAME}.toc, found {addon_name}.toc")
        
        # Validate .toc contains sync files
        lines = toc.read_text(encoding="utf-8-sig").splitlines()
        if "Core\\SyncInbox.lua" not in lines or "Core\\Sync.lua" not in lines:
            raise ValueError("Install the sync-enabled addon version, fully restart WoW, then /reload")
        
        # Find SavedVariables in _forever_\WTF\Account\<ACCOUNT>\SavedVariables\
        wtf_path = forever_folder / "WTF" / "Account"
        if not wtf_path.exists():
            raise FileNotFoundError("WTF\\Account folder not found in _forever_")
        
        saved = None
        for account_path in wtf_path.glob("*"):
            if account_path.is_dir():
                saved_vars_path = account_path / "SavedVariables"
                if saved_vars_path.exists():
                    lua_file = saved_vars_path / f"{addon_name}.lua"
                    if lua_file.exists():
                        if saved and saved != lua_file:
                            raise ValueError("Multiple WoW accounts found")
                        saved = lua_file
        
        if not saved:
            raise FileNotFoundError(f"SavedVariables '{addon_name}.lua' not found")
        
        # Validate inbox exists
        inbox = addon_folder / "Core" / "SyncInbox.lua"
        if not inbox.exists():
            raise FileNotFoundError("Inbox not found in Core directory")
        
        return {
            "toc": toc,
            "saved": saved,
            "inbox": inbox,
            "addon_folder": addon_folder,
        }

    def read_saved_variables(self, lua_file: Path) -> dict:
        """Read addon-specific SavedVariables from Lua file."""
        return read_saved(lua_file)

    def sync(self, **kwargs) -> None:
        """Perform addon-specific synchronization."""
        # Implemented by the Engine
        pass
