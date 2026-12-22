"""XPGoldTracker SavedVariables reader."""

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ..sagalog.reader import LuaDataError, read_assignment

LOGGER = logging.getLogger("RHWoWSync")

MAX_BYTES = 16 * 1024 * 1024

# Backend schema version requirement
REQUIRED_SCHEMA_VERSION = 10

# Supported locales (can be extended)
SUPPORTED_LOCALES = {
    "deDE",  # German
    "enUS",  # English (US)
    "enGB",  # English (UK)
    "esES",  # Spanish
    "frFR",  # French
    "itIT",  # Italian
    "ptBR",  # Portuguese (Brazilian)
    "ptPT",  # Portuguese (European)
    "ruRU",  # Russian
    "koKR",  # Korean
    "zhCN",  # Chinese (Simplified)
    "zhTW",  # Chinese (Traditional)
    "jaJP",  # Japanese
}

# Required fields in snapshot at extraction time (characterId set by engine at upload)
REQUIRED_EXTRACTION_FIELDS = ["capturedAt", "schemaVersion", "locale", "totals", "session"]

# Required fields in snapshot after engine processing (before upload)
REQUIRED_UPLOAD_FIELDS = ["characterId", "capturedAt", "schemaVersion", "locale", "totals", "session"]

# Required counters in totals/session per contract
REQUIRED_COUNTERS = ["xp", "kills", "moneyCopper", "moneySpentCopper", "itemLootCount", "itemValueCopper"]


def read_xp_saved(path: Path) -> dict:
    """
    Read account-wide XPGoldTracker SavedVariables.
    
    Returns:
        dict: The complete XPGoldTrackerDB table with all saved data
    """
    data = read_assignment(path, b"XPGoldTrackerDB")
    
    # Validate account-level schema
    if type(data.get("schemaVersion")) is not int or data["schemaVersion"] != 1:
        raise LuaDataError("Unsupported XPGoldTracker account schema")
    
    if not isinstance(data.get("chars"), dict):
        raise LuaDataError("Invalid XPGoldTracker character table")
    
    return data


def read_character_saved(path: Path) -> dict:
    """Read the current per-character XPGoldDB without executing Lua."""
    data = read_assignment(path, b"XPGoldDB")
    version = data.get("schemaVersion")
    if type(version) is not int or not 1 <= version <= REQUIRED_SCHEMA_VERSION:
        raise LuaDataError("Unsupported XPGoldTracker character schema")
    if not isinstance(data.get("character"), dict):
        raise LuaDataError("Invalid XPGoldTracker character identity")
    return data


def extract_xp_snapshot(character_data: dict, language: str = "en", captured_at: Optional[int] = None) -> Optional[dict]:
    """
    Extract uploadable fields from XPGoldTracker character data.
    
    Per the data contract (schemaVersion: 10):
    - `characterId`: UUID from backend (set by engine, not here)
    - `capturedAt`: Unix timestamp (seconds since epoch)
    - `schemaVersion`: Always 10 for backend
    - `locale`: Language code (e.g., "deDE", "enUS")
    - `totals`: Cumulative stats with 6 required counters
    - `session`: Current session stats with 6 required counters
    - `level`: Optional character level
    - `played`: Optional playtime info
    
    Args:
        character_data: One character's SavedVariablesPerCharacter data
        language: Language code from config (e.g., "en", "de")
        captured_at: Unix timestamp for snapshot (defaults to now)
    
    Returns:
        dict: Snapshot with validated fields for upload, or None if incomplete
        
    Raises:
        ValueError: If required fields are missing or invalid (logs the error)
    """
    char_guid = character_data.get("character", {}).get("guid", "?")
    char_name = character_data.get("character", {}).get("name", "Unknown")
    
    try:
        # Phase 2a: Validate character schema version
        char_schema_version = character_data.get("schemaVersion")
        if type(char_schema_version) is not int or not 1 <= char_schema_version <= 10:
            msg = f"[XP] Character {char_name} ({char_guid}): Invalid schemaVersion={char_schema_version} (need 1-10)"
            LOGGER.warning(msg)
            raise ValueError(msg)
        
        # Phase 2b: Validate character metadata
        if not isinstance(character_data.get("character"), dict):
            LOGGER.debug(f"[XP] Character {char_guid}: No identity; skipping")
            return None
        
        char_meta = character_data["character"]
        if not isinstance(char_meta.get("guid"), str) or not char_meta.get("guid"):
            LOGGER.debug(f"[XP] Character missing GUID; skipping")
            return None
        
        # Phase 2c: Locale mapping (language param → locale code)
        locale_map = {
            "de": "deDE",
            "en": "enUS",
            "es": "esES",
            "fr": "frFR",
            "it": "itIT",
            "pt": "ptBR",
            "ru": "ruRU",
            "ko": "koKR",
            "zh": "zhCN",
            "ja": "jaJP",
        }
        locale = locale_map.get(language, None)
        
        if not locale:
            msg = f"[XP] Character {char_name}: Unsupported language '{language}' (supported: {list(locale_map.keys())})"
            LOGGER.error(msg)
            raise ValueError(msg)
        
        LOGGER.debug(f"[XP] Locale mapping: language={language} → locale={locale}")
        
        # Phase 2d: capturedAt timestamp
        if captured_at is None:
            captured_at = int(datetime.now(timezone.utc).timestamp())
        
        if not isinstance(captured_at, int) or captured_at < 0 or captured_at > 9007199254740991:
            msg = f"[XP] Character {char_name}: Invalid captured_at={captured_at}"
            LOGGER.error(msg)
            raise ValueError(msg)
        
        LOGGER.debug(f"[XP] Captured timestamp: {captured_at} (Unix seconds)")
        
        # Phase 2e: Validate totals (required)
        if not isinstance(character_data.get("totals"), dict):
            msg = f"[XP] Character {char_name}: Missing totals"
            LOGGER.warning(msg)
            raise ValueError(msg)
        
        totals_data = character_data["totals"]
        
        # Phase 2f: Validate session (required)
        if not isinstance(character_data.get("session"), dict):
            msg = f"[XP] Character {char_name}: Missing session"
            LOGGER.warning(msg)
            raise ValueError(msg)
        
        session_data = character_data["session"]
        
        # Build snapshot with extraction-required fields (characterId set by engine at upload)
        snapshot = {}
        snapshot["capturedAt"] = captured_at
        snapshot["schemaVersion"] = 10  # Always 10 for backend
        snapshot["locale"] = locale
        
        # Optional: level
        if isinstance(char_meta.get("level"), int) and 1 <= char_meta["level"] <= 65535:
            snapshot["level"] = char_meta["level"]
        
        # Phase 2g: Extract totals with validation
        snapshot["totals"] = _extract_stats_object(totals_data, "totals", char_name)
        
        # Phase 2h: Extract session with validation
        snapshot["session"] = _extract_stats_object(session_data, "session", char_name)
        
        # Optional: played info
        if isinstance(character_data.get("played"), dict):
            played_data = character_data["played"]
            if all(k in played_data for k in ["totalSeconds", "levelSeconds", "level", "receivedAt"]):
                snapshot["played"] = {
                    "totalSeconds": int(played_data.get("totalSeconds", 0)),
                    "levelSeconds": int(played_data.get("levelSeconds", 0)),
                    "level": int(played_data.get("level", 1)),
                    "receivedAt": int(played_data.get("receivedAt", 0)),
                }
        
        # Validate snapshot completeness (at extraction, characterId not yet set)
        missing = [f for f in REQUIRED_EXTRACTION_FIELDS if f not in snapshot or snapshot[f] is None]
        if missing:
            msg = f"[XP] Character {char_name}: Missing required fields: {missing}"
            LOGGER.error(msg)
            raise ValueError(msg)
        
        LOGGER.info(f"[XP] Extracted snapshot: {char_name} (GUID={char_guid}, schema=10, locale={locale}, capturedAt={captured_at})")
        return snapshot
        
    except ValueError as e:
        LOGGER.error(f"[XP] Snapshot extraction failed for {char_name}: {e}")
        return None


def _extract_stats_object(stats_data: dict, stats_type: str, char_name: str) -> dict:
    """
    Extract and validate stats object (totals or session).
    
    Ensures all required counters are present and limits are respected.
    
    Args:
        stats_data: The totals or session dict from character_data
        stats_type: "totals" or "session" (for logging)
        char_name: Character name (for logging)
    
    Returns:
        dict: Validated stats object with required fields
        
    Raises:
        ValueError: If required counters are missing
    """
    if not isinstance(stats_data, dict):
        msg = f"[XP] {stats_type}: Invalid data type"
        LOGGER.error(msg)
        raise ValueError(msg)
    
    stats = {}
    
    # Phase 2: Validate 6 required counters
    for counter in REQUIRED_COUNTERS:
        value = stats_data.get(counter, 0)
        try:
            stats[counter] = int(value) if value else 0
        except (ValueError, TypeError):
            msg = f"[XP] {stats_type}: Invalid {counter}={value}"
            LOGGER.error(msg)
            raise ValueError(msg)
    
    # Optional fields with defaults
    stats["xpThisLevel"] = int(stats_data.get("xpThisLevel", 0))
    stats["startingLevel"] = int(stats_data.get("startingLevel", 1))
    if stats_type == "session":
        stats["xpPausedSeconds"] = int(stats_data.get("xpPausedSeconds", 0))
        stats["goldPausedSeconds"] = int(stats_data.get("goldPausedSeconds", 0))
        stats["xpIncomplete"] = bool(stats_data.get("xpIncomplete", False))
        stats["goldSessionStopped"] = bool(stats_data.get("goldSessionStopped", False))
        stats["startedAt"] = int(stats_data.get("startedAt", 0))
        stats["goldStartedAt"] = int(stats_data.get("goldStartedAt", 0))
        for field in ("endedAt", "xpPausedAt", "goldPausedAt"):
            if field in stats_data:
                stats[field] = int(stats_data[field])

    for field in ("itemQualityValues", "itemHeldQualityCounts", "itemQualityCounts"):
        if field in stats_data:
            if not isinstance(stats_data[field], dict):
                raise ValueError(f"[XP] {stats_type}: Invalid {field}")
            stats[field] = {str(key): value for key, value in stats_data[field].items()}
    
    # Item holdings (max 500, with priceKnown support)
    if isinstance(stats_data.get("itemHoldings"), dict):
        holdings = {}
        for item_id_str, item_data in list(stats_data["itemHoldings"].items())[:500]:
            if isinstance(item_data, dict):
                try:
                    item_id = int(item_id_str) if isinstance(item_id_str, (int, str)) else None
                    if item_id:
                        price_known = item_data.get("priceKnown", True)
                        holdings[str(item_id)] = {
                            "count": int(item_data.get("count", 0)),
                            "unitPrice": int(item_data.get("unitPrice", 0)) if price_known else 0,
                            "vendorPrice": int(item_data.get("vendorPrice", 0)) if price_known else 0,
                            "quality": int(item_data.get("quality", 0)),
                            "priceKnown": price_known,  # Phase 2: Include flag
                        }
                except (ValueError, TypeError):
                    continue
        
        if holdings:
            stats["itemHoldings"] = holdings
            LOGGER.debug(f"[XP] {stats_type}: {len(holdings)} item holdings (max 500)")
    
    # Zones (max 501)
    zones = {}
    if "zones" in stats_data and not isinstance(stats_data["zones"], dict):
        raise ValueError(f"[XP] {stats_type}: Invalid zones")
    if isinstance(stats_data.get("zones"), dict):
        for zone_key, zone_data in list(stats_data["zones"].items())[:501]:
            if isinstance(zone_data, dict):
                zones[str(zone_key)] = {
                    "name": zone_data.get("name", f"Zone {zone_key}"),
                    "xp": int(zone_data.get("xp", 0)),
                    "kills": int(zone_data.get("kills", 0)),
                    "moneyCopper": int(zone_data.get("moneyCopper", 0)),
                    "moneySpentCopper": int(zone_data.get("moneySpentCopper", 0)),
                    "itemLootCount": int(zone_data.get("itemLootCount", 0)),
                    "itemValueCopper": int(zone_data.get("itemValueCopper", 0)),
                    "seconds": int(zone_data.get("seconds", 0)),
                }
                if "goldSeconds" in zone_data:
                    zones[str(zone_key)]["goldSeconds"] = int(zone_data["goldSeconds"])
        
        if zones:
            LOGGER.debug(f"[XP] {stats_type}: {len(zones)} zones (max 501)")
    stats["zones"] = zones
    
    return stats


__all__ = ["read_xp_saved", "extract_xp_snapshot", "LuaDataError", "REQUIRED_SCHEMA_VERSION", "REQUIRED_EXTRACTION_FIELDS", "REQUIRED_UPLOAD_FIELDS", "SUPPORTED_LOCALES"]
