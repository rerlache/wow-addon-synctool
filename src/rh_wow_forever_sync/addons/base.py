# -*- coding: utf-8 -*-
"""Base addon adapter interface."""

from abc import ABC, abstractmethod
from pathlib import Path


class AddonAdapter(ABC):
    """Base class for addon sync adapters."""

    @property
    @abstractmethod
    def addon_id(self) -> str:
        """Return the unique addon identifier."""
        pass

    @property
    @abstractmethod
    def addon_name(self) -> str:
        """Return the human-readable addon name."""
        pass

    @abstractmethod
    def validate_forever_folder(self, forever_folder: Path) -> dict:
        """
        Validate the _forever_ folder structure for this addon.
        
        Returns:
            dict: Contains 'toc', 'saved', 'inbox' paths
        """
        pass

    @abstractmethod
    def read_saved_variables(self, lua_file: Path) -> dict:
        """Read addon-specific SavedVariables from Lua file."""
        pass

    @abstractmethod
    def sync(self, **kwargs) -> None:
        """Perform addon-specific synchronization."""
        pass
