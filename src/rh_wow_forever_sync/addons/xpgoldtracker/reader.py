"""XPGoldTracker SavedVariables reader."""

from pathlib import Path
from typing import Any

from ..sagalog.reader import Reader, LuaDataError, json_data

MAX_BYTES = 16 * 1024 * 1024


def read_xp_saved(path: Path) -> dict:
    """
    Read account-wide XPGoldTracker SavedVariables.
    
    Returns:
        dict: The complete XPGoldTrackerDB table with all saved data
    """
    before = path.stat()
    if before.st_size > MAX_BYTES:
        raise LuaDataError("SavedVariables exceeds 16 MiB")
    with path.open("rb") as stream:
        source = stream.read(MAX_BYTES + 1)
    after = path.stat()
    if (before.st_ino, before.st_mtime_ns, before.st_size) != (after.st_ino, after.st_mtime_ns, after.st_size):
        raise LuaDataError("WoW is writing SavedVariables; retrying later")
    data = Reader(source).assignment(b"XPGoldTrackerDB")
    if type(data.get("schemaVersion")) is not int or data["schemaVersion"] != 1:
        raise LuaDataError("Unsupported XPGoldTracker account schema")
    if not isinstance(data.get("chars"), dict):
        raise LuaDataError("Invalid XPGoldTracker character table")
    return data


def extract_xp_snapshot(character_data: dict) -> dict:
    """
    Extract uploadable fields from XPGoldTracker character data.
    
    Per the data contract:
    - `totals`: cumulative stats (xp, kills, money, items)
    - `session`: current session stats
    - `played`: playtime info (totalSeconds, levelSeconds, level, receivedAt)
    - `zones`: per-zone breakdown (zoneKey -> {name, xp, kills, moneyCopper, ...})
    - `character`: metadata (guid, name, class, level, faction, race)
    
    Args:
        character_data: One character's SavedVariablesPerCharacter data
    
    Returns:
        dict: Snapshot with validated fields for upload
    """
    snapshot = {}
    
    # Character metadata (required: guid, name, class, level, faction, race)
    if "character" in character_data and isinstance(character_data["character"], dict):
        char_meta = character_data["character"]
        if not isinstance(char_meta.get("guid"), str):
            # No GUID = not synced
            return None
        snapshot["character"] = {
            "guid": char_meta.get("guid"),
            "name": char_meta.get("name", "Unknown"),
            "class": char_meta.get("class", "Unknown"),
            "level": char_meta.get("level", 1),
            "faction": char_meta.get("faction", "Unknown"),
            "race": char_meta.get("race", "Unknown"),
        }
    else:
        # No character metadata = not synced (pre-update addon)
        return None
    
    # Totals (cumulative stats)
    if isinstance(character_data.get("totals"), dict):
        totals = character_data["totals"]
        snapshot["totals"] = {
            "xp": int(totals.get("xp", 0)),
            "kills": int(totals.get("kills", 0)),
            "moneyCopper": int(totals.get("moneyCopper", 0)),
            "moneySpentCopper": int(totals.get("moneySpentCopper", 0)),
            "xpThisLevel": int(totals.get("xpThisLevel", 0)),
            "startingLevel": int(totals.get("startingLevel", 1)),
            "itemLootCount": int(totals.get("itemLootCount", 0)),
            "itemValueCopper": int(totals.get("itemValueCopper", 0)),
            "startedAt": int(totals.get("startedAt", 0)),
            "goldStartedAt": int(totals.get("goldStartedAt", 0)),
            "xpPausedSeconds": int(totals.get("xpPausedSeconds", 0)),
            "goldPausedSeconds": int(totals.get("goldPausedSeconds", 0)),
            "xpIncomplete": bool(totals.get("xpIncomplete", False)),
            "goldSessionStopped": bool(totals.get("goldSessionStopped", False)),
        }
        
        # Item holdings (max 500 types)
        if isinstance(totals.get("itemHoldings"), dict):
            holdings = {}
            for item_id_str, item_data in list(totals["itemHoldings"].items())[:500]:
                if isinstance(item_data, dict):
                    try:
                        item_id = int(item_id_str) if isinstance(item_id_str, (int, str)) else None
                        if item_id:
                            holdings[str(item_id)] = {
                                "count": int(item_data.get("count", 0)),
                                "unitPrice": int(item_data.get("unitPrice", 0)),
                                "vendorPrice": int(item_data.get("vendorPrice", 0)),
                                "quality": int(item_data.get("quality", 0)),
                            }
                    except (ValueError, TypeError):
                        continue
            if holdings:
                snapshot["totals"]["itemHoldings"] = holdings
        
        # Zones (zoneKey -> zone data)
        if isinstance(totals.get("zones"), dict):
            zones = {}
            for zone_key, zone_data in totals["zones"].items():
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
            if zones:
                snapshot["totals"]["zones"] = zones
    
    # Session (current session stats, same structure as totals)
    if isinstance(character_data.get("session"), dict):
        session = character_data["session"]
        snapshot["session"] = {
            "xp": int(session.get("xp", 0)),
            "kills": int(session.get("kills", 0)),
            "moneyCopper": int(session.get("moneyCopper", 0)),
            "moneySpentCopper": int(session.get("moneySpentCopper", 0)),
            "xpThisLevel": int(session.get("xpThisLevel", 0)),
            "startingLevel": int(session.get("startingLevel", 1)),
            "itemLootCount": int(session.get("itemLootCount", 0)),
            "itemValueCopper": int(session.get("itemValueCopper", 0)),
            "startedAt": int(session.get("startedAt", 0)),
            "goldStartedAt": int(session.get("goldStartedAt", 0)),
            "xpPausedSeconds": int(session.get("xpPausedSeconds", 0)),
            "goldPausedSeconds": int(session.get("goldPausedSeconds", 0)),
            "xpIncomplete": bool(session.get("xpIncomplete", False)),
            "goldSessionStopped": bool(session.get("goldSessionStopped", False)),
        }
        
        # Item holdings in session (optional)
        if isinstance(session.get("itemHoldings"), dict):
            holdings = {}
            for item_id_str, item_data in list(session["itemHoldings"].items())[:500]:
                if isinstance(item_data, dict):
                    try:
                        item_id = int(item_id_str) if isinstance(item_id_str, (int, str)) else None
                        if item_id:
                            holdings[str(item_id)] = {
                                "count": int(item_data.get("count", 0)),
                                "unitPrice": int(item_data.get("unitPrice", 0)),
                                "vendorPrice": int(item_data.get("vendorPrice", 0)),
                                "quality": int(item_data.get("quality", 0)),
                            }
                    except (ValueError, TypeError):
                        continue
            if holdings:
                snapshot["session"]["itemHoldings"] = holdings
        
        # Zones in session (optional)
        if isinstance(session.get("zones"), dict):
            zones = {}
            for zone_key, zone_data in session["zones"].items():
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
            if zones:
                snapshot["session"]["zones"] = zones
    
    # Playtime (optional, only if present in SavedVariables)
    if isinstance(character_data.get("played"), dict):
        played = character_data["played"]
        snapshot["played"] = {
            "totalSeconds": int(played.get("totalSeconds", 0)),
            "levelSeconds": int(played.get("levelSeconds", 0)),
            "level": int(played.get("level", 1)),
            "receivedAt": int(played.get("receivedAt", 0)),
        }
    
    return snapshot if snapshot else None


__all__ = ["read_xp_saved", "extract_xp_snapshot", "LuaDataError"]
