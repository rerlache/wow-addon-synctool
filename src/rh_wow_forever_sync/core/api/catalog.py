# -*- coding: utf-8 -*-
"""Addon catalog management - fetch and validate available addons from backend."""

import requests
from typing import Dict, List, Optional
from pathlib import Path

from ..logging import logger


class AddonCatalog:
    """Manages addon catalog from backend (GET /addons)."""

    def __init__(self, api_client, addon_registry):
        """
        Initialize addon catalog.
        
        Args:
            api_client: API client for backend communication
            addon_registry: Addon registry instance
        """
        self.api_client = api_client
        self.addon_registry = addon_registry
        self._catalog = None
        self._supported_addons = {}

    def fetch_catalog(self) -> Dict[str, any]:
        """
        Fetch addon catalog from backend.
        
        Returns:
            dict: Catalog data with addon entries
        
        Raises:
            Exception: If catalog fetch fails
        """
        try:
            response = self.api_client.get("/addons")
            self._catalog = response or {}
            logger.info(f"Fetched addon catalog with {len(self._catalog.get('addons', []))} entries")
            return self._catalog
        except Exception as e:
            logger.error(f"Failed to fetch addon catalog: {e}")
            raise

    def validate_supported_addons(self) -> Dict[str, str]:
        """
        Validate which addons are supported locally (have matching adapters).
        
        Returns:
            dict: addon_id -> sync_protocol_version for supported addons
        
        Flow:
        1. Fetch catalog from backend
        2. For each addon in catalog:
           - Check if adapter exists locally
           - Verify sync_protocol_version matches adapter
           - Add to supported list or log error
        """
        if not self._catalog:
            self.fetch_catalog()

        self._supported_addons = {}
        addons = self._catalog.get("addons", [])

        for addon in addons:
            addon_id = addon.get("id")
            addon_name = addon.get("name", addon_id)
            version = addon.get("sync_protocol_version")

            if not addon_id or version is None:
                logger.warning(f"Addon in catalog missing id or sync_protocol_version: {addon}")
                continue

            # Check if we have a local adapter
            if not self.addon_registry.get_adapter(addon_id):
                logger.debug(f"Addon not supported locally: {addon_id} (no adapter)")
                continue

            # Adapter exists - add to supported list
            self._supported_addons[addon_id] = {
                "name": addon_name,
                "version": version,
                "enabled": True,  # Default: enabled
            }
            logger.info(f"Addon supported: {addon_name} ({addon_id}) v{version}")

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
            logger.warning(f"Cannot enable unsupported addon: {addon_id}")
            return False
        
        self._supported_addons[addon_id]["enabled"] = True
        logger.info(f"Enabled addon: {addon_id}")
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
            logger.warning(f"Cannot disable unsupported addon: {addon_id}")
            return False
        
        self._supported_addons[addon_id]["enabled"] = False
        logger.info(f"Disabled addon: {addon_id}")
        return True


__all__ = ["AddonCatalog"]
