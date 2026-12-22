# -*- coding: utf-8 -*-
"""Addon catalog management - fetch and validate available addons from backend."""

import logging
from typing import Dict, List, Optional
from pathlib import Path

from .http import system_trust_session

LOGGER = logging.getLogger("RHWoWSync")


class AddonCatalog:
    """Manages addon catalog from backend (GET /addons)."""

    def __init__(self, api_client, addon_registry):
        """
        Initialize addon catalog.
        
        Args:
            api_client: API client for backend communication (used to get base URL and auth)
            addon_registry: Addon registry instance
        """
        self.api_client = api_client
        self.addon_registry = addon_registry
        self._catalog = None
        self._supported_addons = {}

    def fetch_catalog(self) -> Dict[str, any]:
        """
        Fetch addon catalog from backend using direct HTTP call.
        
        Returns:
            dict: Catalog data with addon entries
        
        Raises:
            Exception: If catalog fetch fails
        """
        try:
            # Build URL from API base and /addons endpoint
            base_url = self.api_client.base.rstrip('/')
            url = f"{base_url}/addons"
            
            with system_trust_session() as session:
                response = session.get(url, timeout=20)
                response.raise_for_status()
                self._catalog = response.json() or {}
            LOGGER.info(f"Fetched addon catalog with {len(self._catalog.get('addons', []))} entries")
            return self._catalog
        except Exception as e:
            LOGGER.error(f"Failed to fetch addon catalog: {e}")
            raise

    def validate_supported_addons(self) -> Dict[str, str]:
        """
        Validate which addons are supported locally (have matching adapters).
        
        Returns:
            dict: addon_id -> addon info for supported addons
        
        Flow:
        1. Fetch catalog from backend
        2. For each addon in catalog:
           - Check if adapter exists locally (using slug as addon_id)
           - Verify sync is supported
           - Add to supported list or log debug info
        """
        if not self._catalog:
            self.fetch_catalog()

        self._supported_addons = {}
        addons = self._catalog.get("addons", [])

        for addon in addons:
            # Use slug as the addon identifier (matches local addon IDs like "sagalog", "xpgoldtracker")
            addon_id = addon.get("slug")
            addon_name = addon.get("name", addon_id)
            
            # Extract version from new API structure
            sync_info = addon.get("sync", {})
            is_supported = sync_info.get("supported", False)
            version = sync_info.get("protocolVersion")
            
            # Fallback to old structure if new structure not found
            if version is None and "sync_protocol_version" in addon:
                version = addon.get("sync_protocol_version")
            
            if not addon_id or version is None:
                LOGGER.debug(f"Addon in catalog missing slug or version: {addon}")
                continue

            # Check if we have a local adapter
            try:
                self.addon_registry.registry.get(addon_id)
            except (ValueError, AttributeError):
                LOGGER.debug(f"Addon not supported locally: {addon_id} (no adapter)")
                continue

            # Addon is supported - add to supported list
            self._supported_addons[addon_id] = {
                "name": addon_name,
                "version": version,
                "enabled": True,  # Default: enabled
            }
            LOGGER.info(f"Addon supported: {addon_name} ({addon_id}) v{version}")

        return self._supported_addons

    def get_supported_addon(self, addon_id: str) -> Optional[Dict[str, any]]:
        """
        Get supported addon info by ID.
        
        Args:
            addon_id: Addon identifier
        
        Returns:
            dict: Addon info or None if not supported
        """
        if not self._supported_addons:
            self.validate_supported_addons()
        
        return self._supported_addons.get(addon_id)

    def get_all_supported(self) -> Dict[str, Dict[str, any]]:
        """
        Get all supported addons.
        
        Returns:
            dict: addon_id -> addon info mapping
        """
        if not self._supported_addons:
            self.validate_supported_addons()
        
        return self._supported_addons

    def is_addon_enabled(self, addon_id: str) -> bool:
        """
        Check if addon is enabled for sync.
        
        Args:
            addon_id: Addon identifier
        
        Returns:
            bool: True if addon is supported and enabled
        """
        addon = self.get_supported_addon(addon_id)
        return addon and addon.get("enabled", False)

    def enable_addon(self, addon_id: str) -> bool:
        """
        Enable addon for sync.
        
        Args:
            addon_id: Addon identifier
        
        Returns:
            bool: True if enabled successfully
        """
        if addon_id not in self._supported_addons:
            LOGGER.warning(f"Cannot enable unsupported addon: {addon_id}")
            return False
        
        self._supported_addons[addon_id]["enabled"] = True
        LOGGER.info(f"Enabled addon: {addon_id}")
        return True

    def disable_addon(self, addon_id: str) -> bool:
        """
        Disable addon for sync.
        
        Args:
            addon_id: Addon identifier
        
        Returns:
            bool: True if disabled successfully
        """
        if addon_id not in self._supported_addons:
            LOGGER.warning(f"Cannot disable unsupported addon: {addon_id}")
            return False
        
        self._supported_addons[addon_id]["enabled"] = False
        LOGGER.info(f"Disabled addon: {addon_id}")
        return True


__all__ = ["AddonCatalog"]
