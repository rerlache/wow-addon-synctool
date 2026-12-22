# -*- coding: utf-8 -*-
"""Package: addons"""

from . import registry
from .rhtoolscore import _adapter as rhtoolscore_adapter

# Import and register adapters
from .sagalog import _adapter as sagalog_adapter
from .sagalog.manifest import ADDON_ID as SAGALOG_ID
from .xpgoldtracker import _adapter as xpgoldtracker_adapter
from .xpgoldtracker.manifest import ADDON_ID as XPGOLDTRACKER_ID

# Register all available adapters
registry.register(SAGALOG_ID, sagalog_adapter)
registry.register(XPGOLDTRACKER_ID, xpgoldtracker_adapter)
registry.register("rhtoolscore", rhtoolscore_adapter)

__all__ = ["registry"]
