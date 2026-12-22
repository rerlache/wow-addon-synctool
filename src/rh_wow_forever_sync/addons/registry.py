# -*- coding: utf-8 -*-
"""Addon registry for available addons."""

from typing import Dict

from .base import AddonAdapter

# Registry of available addons
_REGISTRY: Dict[str, AddonAdapter] = {}


def register(addon_id: str, adapter: AddonAdapter) -> None:
    """Register an addon adapter."""
    _REGISTRY[addon_id] = adapter


def get(addon_id: str) -> AddonAdapter:
    """Get an addon adapter by ID."""
    if addon_id not in _REGISTRY:
        raise ValueError(f"Addon '{addon_id}' not registered")
    return _REGISTRY[addon_id]


def list_addons() -> Dict[str, AddonAdapter]:
    """List all registered addons."""
    return _REGISTRY.copy()


def is_registered(addon_id: str) -> bool:
    """Check if an addon is registered."""
    return addon_id in _REGISTRY
