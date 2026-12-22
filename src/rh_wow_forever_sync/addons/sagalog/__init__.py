# -*- coding: utf-8 -*-
"""RH - WoW Forever Tools - SagaLog addon integration."""

from .adapter import SagaLogAdapter
from .manifest import ADDON_ID, ADDON_NAME, DESCRIPTION, DISPLAY_NAME

# Auto-register the adapter
_adapter = SagaLogAdapter()

__all__ = [
    "ADDON_NAME",
    "ADDON_ID",
    "DISPLAY_NAME",
    "DESCRIPTION",
    "SagaLogAdapter",
    "_adapter",
]
