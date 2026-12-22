# -*- coding: utf-8 -*-
"""Multi-addon synchronization orchestrator."""

import logging
from typing import Dict, List, Any, Optional
from pathlib import Path

from ... import addons
from .xpgoldtracker_engine import XPGoldTrackerOutbox, XPGoldTrackerSyncEngine
from ..api.catalog import AddonCatalog
from ...utils.i18n import t

LOGGER = logging.getLogger("RHWoWSync")


class MultiAddonSyncOrchestrator:
    """Orchestrates synchronization for multiple addons."""

    def __init__(self, api_client, db_path: Path):
        """
        Initialize multi-addon sync orchestrator.
        
        Args:
            api_client: API client for backend communication
            db_path: Path to local database directory
        """
        self.api_client = api_client
        self.db_path = db_path.resolve()
        
        # Initialize addon-specific components
        self.catalog = AddonCatalog(api_client, addons)
        self.xp_outbox = XPGoldTrackerOutbox(db_path / "xp_outbox.db")
        self.xp_engine = XPGoldTrackerSyncEngine(api_client, self.xp_outbox)
        
        # Initialize supported addons dict (will be populated on first sync)
        self._supported_addons = {}
        
        self._addon_engines = {
            "xpgoldtracker": self.xp_engine,
        }

    def initialize(self) -> Dict[str, Any]:
        """
        Initialize sync orchestrator (fetch catalog, validate addons).
        
        Returns:
            dict: Initialization status
        """
        result = {
            "success": True,
            "message": "",
            "supported_addons": {},
            "errors": [],
        }

        try:
            LOGGER.info("Fetching addon catalog...")
            self.catalog.fetch_catalog()
            
            LOGGER.info("Validating supported addons...")
            self._supported_addons = self.catalog.validate_supported_addons()
            
            if not self._supported_addons:
                result["errors"].append(t("err_no_supported_addons"))
                result["success"] = False
            else:
                for addon_id, addon_info in self._supported_addons.items():
                    result["supported_addons"][addon_id] = addon_info
                    LOGGER.info(t("msg_addon_supported", addon_info["name"], addon_info["version"]))

        except Exception as e:
            result["success"] = False
            result["errors"].append(t("err_catalog_fetch_failed", str(e)))
            LOGGER.error("[XP] stage=catalog exception_type=%s", type(e).__name__)
            LOGGER.error(f"Catalog initialization failed: {e}")

        return result

    def sync(self, connection_id: str, forever_folder: Path, account_id: str = None, language: str = "en",
             wow_account: str | None = None) -> Dict[str, Any]:
        """
        Synchronize all supported addons.
        
        Flow:
        1. For each enabled addon:
           a. Extract characters from addon SavedVariables
           b. Call addon-specific sync engine
        2. Aggregate results
        
        Args:
            connection_id: Connection ID for this device
            forever_folder: Path to _forever_ folder
            account_id: Account ID to filter characters (optional)
            language: Language/locale for addon data
        
        Returns:
            dict: Aggregated sync result
        """
        result = {
            "total": 0,
            "uploaded": 0,
            "failed": 0,
            "not_synced": 0,
            "errors": [],
            "addons": {},
            "account_id": account_id,
            "language": language,
        }

        LOGGER.info(f"[SYNC] Starting multi-addon sync: connection_id={connection_id}, account_id={account_id}, language={language}")

        # Initialize catalog on first sync if not already done
        if not self._supported_addons:
            try:
                init_result = self.initialize()
                if not init_result.get("success", False):
                    LOGGER.error("[XP] stage=catalog outcome=failed; XPGoldTracker sync did not start; see catalog error above")
                    result["errors"].extend(init_result.get("errors", []))
                    return result
            except Exception as e:
                LOGGER.error("[XP] stage=catalog outcome=failed exception_type=%s; XPGoldTracker sync did not start",
                             type(e).__name__)
                result["errors"].append(f"Failed to initialize catalog: {str(e)}")
                LOGGER.error(f"[SYNC] Catalog initialization failed: {e}")
                return result

        # Get all enabled supported addons
        supported = self.catalog.get_all_supported()
        if not supported:
            result["errors"].append(t("err_no_supported_addons"))
            return result

        # Sync each addon
        for addon_id, addon_info in supported.items():
            if not addon_info.get("enabled", False):
                LOGGER.debug(f"[SYNC] Addon disabled: {addon_id}")
                continue

            try:
                addon_result = self._sync_addon(
                    addon_id, 
                    connection_id, 
                    forever_folder,
                    account_id,
                    language,
                    wow_account
                )
                
                result["addons"][addon_id] = addon_result
                result["total"] += addon_result.get("uploaded", 0) + addon_result.get("failed", 0)
                result["uploaded"] += addon_result.get("uploaded", 0)
                result["failed"] += addon_result.get("failed", 0)
                result["not_synced"] += len(addon_result.get("not_synced", []))
                result["errors"].extend(addon_result.get("errors", []))

            except Exception as e:
                if addon_id == "xpgoldtracker":
                    LOGGER.error("[XP] stage=addon_sync outcome=failed exception_type=%s", type(e).__name__)
                error_msg = t("err_addon_sync_failed", addon_id, str(e))
                result["errors"].append(error_msg)
                result["addons"][addon_id] = {
                    "addon": addon_id,
                    "success": False,
                    "error": str(e),
                }
                LOGGER.error(f"[SYNC] Addon sync failed: {addon_id}: {e}")

        LOGGER.info(f"[SYNC] Multi-addon sync completed: {result['uploaded']} uploaded, {result['failed']} failed")
        return result

    def _sync_addon(self, addon_id: str, connection_id: str, forever_folder: Path, account_id: str = None,
                    language: str = "en", wow_account: str | None = None) -> Dict[str, Any]:
        """
        Synchronize a single addon.
        
        Args:
            addon_id: Addon identifier
            connection_id: Connection ID for this device
            forever_folder: Path to _forever_ folder
            account_id: Account ID to filter characters (optional)
            language: Language/locale for addon data
        
        Returns:
            dict: Addon-specific sync result
        """
        LOGGER.info(f"[SYNC] Syncing addon: {addon_id}, account_id={account_id}")
        
        # Get addon adapter
        adapter = addons.registry.get(addon_id)
        if not adapter:
            raise ValueError(f"No adapter for addon: {addon_id}")

        # Get addon info from catalog (includes correct name from database)
        addon_info = self.catalog.get_supported_addon(addon_id)
        addon_name = addon_info.get("name") if addon_info else None

        if addon_id == "sagalog":
            LOGGER.info("[SYNC] SagaLog sync handled by legacy engine")
            return {"addon": addon_id, "uploaded": 0, "failed": 0, "not_synced": []}
        if addon_id != "xpgoldtracker":
            raise ValueError(f"No sync engine for addon: {addon_id}")

        # Extract characters for this addon
        # Phase 2: Pass language for locale mapping in snapshot extraction
        LOGGER.info("[XP] stage=saved_variables outcome=started account_selected=%s", wow_account is not None)
        try:
            characters = adapter.extract_characters(forever_folder, addon_name, language, wow_account=wow_account)
        except (OSError, ValueError, TypeError) as error:
            LOGGER.error("[XP] stage=saved_variables outcome=failed exception_type=%s", type(error).__name__)
            raise
        LOGGER.info("[XP] stage=saved_variables outcome=completed snapshots=%d", len(characters))
        if not characters:
            LOGGER.warning(f"[SYNC] No characters found for addon: {addon_id}")
            return {
                "addon": addon_id,
                "uploaded": 0,
                "failed": 0,
                "not_synced": [],
            }

        # Call addon-specific sync engine
        return self.xp_engine.sync(connection_id, characters, account_id, language,
                                   source_account_verified=wow_account is not None)

    def get_addon_status(self, addon_id: str) -> Dict[str, Any]:
        """
        Get current status of an addon.
        
        Args:
            addon_id: Addon identifier
        
        Returns:
            dict: Addon status
        """
        addon = self.catalog.get_supported_addon(addon_id)
        if not addon:
            return {"error": "Addon not found"}

        result = {
            "addon_id": addon_id,
            "name": addon.get("name"),
            "version": addon.get("version"),
            "enabled": addon.get("enabled", False),
        }

        # Addon-specific status
        if addon_id == "xpgoldtracker":
            # Get pending uploads
            pending = self.xp_outbox.get_pending_snapshots(limit=1)
            result["pending_snapshots"] = len(pending)
            result["last_snapshot"] = pending[0]["created_at"] if pending else None

        return result

    def enable_addon(self, addon_id: str) -> bool:
        """Enable addon for sync."""
        return self.catalog.enable_addon(addon_id)

    def disable_addon(self, addon_id: str) -> bool:
        """Disable addon for sync."""
        return self.catalog.disable_addon(addon_id)


__all__ = ["MultiAddonSyncOrchestrator"]
