# -*- coding: utf-8 -*-
"""Package: xpgoldtracker"""

from .adapter import XPGoldTrackerAdapter
from .manifest import ADDON_ID as ADDON_ID

# Auto-register the adapter
_adapter = XPGoldTrackerAdapter()

__all__ = ["ADDON_ID", "XPGoldTrackerAdapter", "_adapter"]
