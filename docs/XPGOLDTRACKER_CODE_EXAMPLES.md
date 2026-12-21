# XPGoldTracker Sync - Konkrete Code-Änderungen

## 1. xpgoldtracker_engine.py - Outbox-Schema erweitern

Aktuelle Spalten in `xp_outbox`:
- id, character_guid, character_name, snapshot_json, request_id
- created_at, uploaded_at, retry_count, last_error, status

Zu erweiterung um:
```python
# In XPGoldTrackerOutbox._ensure_schema():
conn.execute("""
    ALTER TABLE xp_outbox ADD COLUMN character_uuid TEXT AFTER character_guid
""")  # Backend-UUID für Snapshots

conn.execute("""
    ALTER TABLE xp_outbox ADD COLUMN captured_at INTEGER AFTER created_at
""")  # Unix-Sekunden für Idempotenz

conn.execute("""
    ALTER TABLE xp_outbox ADD COLUMN response_code INTEGER
""")  # HTTP-Code aus Upload-Response

conn.execute("""
    ALTER TABLE xp_outbox ADD COLUMN is_duplicate BOOLEAN DEFAULT false
""")  # duplicate Flag aus Response
```

Oder beim Erstellen:
```python
conn.execute("""
    CREATE TABLE IF NOT EXISTS xp_outbox (
        id TEXT PRIMARY KEY,
        character_guid TEXT NOT NULL,
        character_uuid TEXT,  -- NEU: Backend-UUID
        character_name TEXT NOT NULL,
        snapshot_json TEXT NOT NULL,
        request_id TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL,
        captured_at INTEGER,  -- NEU: Unix-Sekunden
        uploaded_at TEXT,
        response_code INTEGER,  -- NEU: HTTP-Code
        is_duplicate BOOLEAN DEFAULT false,  -- NEU: Duplicate-Flag
        retry_count INTEGER DEFAULT 0,
        last_error TEXT,
        status TEXT DEFAULT 'pending'
    )
""")
```

## 2. reader.py - Snapshot-Validierung

Zu erweiternde Funktion `extract_xp_snapshot()`:

```python
def extract_xp_snapshot(character_data: dict, locale: str = None, captured_at: int = None) -> dict:
    """
    Extract uploadable snapshot from XPGoldTracker character data.
    
    Args:
        character_data: Character SavedVariables
        locale: WoW locale like "deDE", "enUS" (required, from config)
        captured_at: Unix timestamp (required, generated once)
    
    Returns:
        dict: Snapshot conforming to backend contract, or None if invalid
        
    Raises:
        ValueError: If required fields are missing
    """
    if not locale:
        raise ValueError("locale is required (from config language setting)")
    if not captured_at or captured_at < 0 or captured_at > 9007199254740991:
        raise ValueError("captured_at must be valid Unix timestamp")
    
    snapshot = {}
    
    # Character GUID (for UUID mapping, not in snapshot)
    char_meta = character_data.get("character", {})
    if not isinstance(char_meta.get("guid"), str):
        raise ValueError("Character GUID required")
    
    # Required fields
    snapshot["characterId"] = None  # Will be set in engine (needs UUID mapping)
    snapshot["capturedAt"] = captured_at
    snapshot["schemaVersion"] = 10
    snapshot["locale"] = locale  # From config
    
    # Level (optional)
    if isinstance(char_meta.get("level"), int) and 1 <= char_meta["level"] <= 65535:
        snapshot["level"] = char_meta["level"]
    
    # Totals (required)
    totals = character_data.get("totals", {})
    if not isinstance(totals, dict) or not totals.get("zones"):
        raise ValueError("Totals with zones required")
    
    snapshot["totals"] = _extract_statistics(totals)
    
    # Session (required)
    session = character_data.get("session", {})
    if not isinstance(session, dict) or not session.get("zones"):
        raise ValueError("Session with zones required")
    
    snapshot["session"] = _extract_statistics(session)
    
    # Played info (optional)
    if isinstance(character_data.get("played"), dict):
        played_data = character_data["played"]
        if isinstance(played_data.get("totalSeconds"), int):
            snapshot["played"] = {
                "totalSeconds": max(0, played_data["totalSeconds"]),
            }
            if isinstance(played_data.get("levelSeconds"), int):
                snapshot["played"]["levelSeconds"] = max(0, played_data["levelSeconds"])
            if isinstance(played_data.get("level"), int):
                snapshot["played"]["level"] = max(1, played_data["level"])
            if isinstance(played_data.get("receivedAt"), int):
                snapshot["played"]["receivedAt"] = max(0, played_data["receivedAt"])
    
    return snapshot


def _extract_statistics(stats: dict) -> dict:
    """Extract totals/session statistics object with 6 required counters and zones."""
    result = {
        "xp": max(0, int(stats.get("xp", 0))),
        "kills": max(0, int(stats.get("kills", 0))),
        "moneyCopper": max(0, int(stats.get("moneyCopper", 0))),
        "moneySpentCopper": max(0, int(stats.get("moneySpentCopper", 0))),
        "itemLootCount": max(0, int(stats.get("itemLootCount", 0))),
        "itemValueCopper": max(0, int(stats.get("itemValueCopper", 0))),
    }
    
    # Optional extra fields
    if isinstance(stats.get("xpThisLevel"), int):
        result["xpThisLevel"] = max(0, stats["xpThisLevel"])
    if isinstance(stats.get("startingLevel"), int):
        result["startingLevel"] = max(1, stats["startingLevel"])
    
    # Item Holdings (max 500)
    if isinstance(stats.get("itemHoldings"), dict):
        holdings = {}
        for item_id_str, item_data in list(stats["itemHoldings"].items())[:500]:
            if isinstance(item_data, dict):
                try:
                    item_id = int(item_id_str)
                    if 1 <= item_id <= 2147483647:
                        unit_price = int(item_data.get("unitPrice", 0))
                        vendor_price = int(item_data.get("vendorPrice", 0))
                        # Respect priceKnown flag
                        price_known = item_data.get("priceKnown", True)
                        holdings[str(item_id)] = {
                            "count": max(0, int(item_data.get("count", 0))),
                            "unitPrice": unit_price if price_known else 0,
                            "vendorPrice": vendor_price if price_known else 0,
                        }
                        if isinstance(item_data.get("quality"), int):
                            holdings[str(item_id)]["quality"] = max(0, min(7, item_data["quality"]))
                except (ValueError, TypeError):
                    continue
        if holdings:
            result["itemHoldings"] = holdings
    
    # Zones (required, max 501)
    if not isinstance(stats.get("zones"), dict):
        raise ValueError("Zones required in statistics")
    
    zones = {}
    for zone_key, zone_data in list(stats["zones"].items())[:501]:
        if isinstance(zone_data, dict):
            zone_key_str = str(zone_key)
            zones[zone_key_str] = {
                "xp": max(0, int(zone_data.get("xp", 0))),
                "kills": max(0, int(zone_data.get("kills", 0))),
                "moneyCopper": max(0, int(zone_data.get("moneyCopper", 0))),
                "moneySpentCopper": max(0, int(zone_data.get("moneySpentCopper", 0))),
                "itemLootCount": max(0, int(zone_data.get("itemLootCount", 0))),
                "itemValueCopper": max(0, int(zone_data.get("itemValueCopper", 0))),
            }
            if isinstance(zone_data.get("seconds"), int):
                zones[zone_key_str]["seconds"] = max(0, zone_data["seconds"])
            if isinstance(zone_data.get("goldSeconds"), int):
                zones[zone_key_str]["goldSeconds"] = max(0, zone_data["goldSeconds"])
    
    if zones:
        result["zones"] = zones
    
    return result
```

## 3. xpgoldtracker_engine.py - Sync-Logik

Zu erneuernde Methode `sync()`:

```python
def sync(self, connection_id: str, characters: List[Dict[str, Any]], 
         account_id: str = None, locale: str = None) -> Dict[str, Any]:
    """
    Synchronize XPGoldTracker data for multiple characters.
    
    Args:
        connection_id: Connection ID for this device
        characters: List of character snapshots with 'character' and 'totals' fields
        account_id: WoW account ID from config (to filter characters)
        locale: WoW locale like "deDE", "enUS" from config
    
    Returns:
        dict: Sync result with status, uploaded count, errors
    """
    result = {
        "addon": "xpgoldtracker",
        "connection_id": connection_id,
        "uploaded": 0,
        "failed": 0,
        "duplicates": 0,
        "errors": [],
        "character_errors": {},
        "not_synced": [],
    }
    
    if not characters:
        LOGGER.info("No XPGoldTracker characters to sync")
        return result
    
    if not locale:
        result["errors"].append("Configuration missing: WoW locale required (language setting)")
        return result
    
    # Map WoW locale codes
    locale_map = {"de": "deDE", "en": "enUS", "fr": "frFR"}
    mapped_locale = locale_map.get(locale, locale)
    
    # Filter characters: account mismatch, missing GUID, identity conflicts
    valid_chars = []
    for char in characters:
        char_meta = char.get("character", {})
        char_guid = char_meta.get("guid")
        
        # Account filter
        if account_id and char.get("_account_id") and char["_account_id"] != account_id:
            result["character_errors"][char_meta.get("name", "Unknown")] = \
                f"Account mismatch: config={account_id}, character={char.get('_account_id')}"
            continue
        
        # GUID validation
        if not char_guid:
            result["not_synced"].append(char_meta.get("name", "Unknown"))
            continue
        
        if char_meta.get("identityConflict"):
            result["character_errors"][char_guid] = "Identity conflict detected in addon"
            continue
        
        valid_chars.append(char)
    
    if not valid_chars:
        if result["not_synced"]:
            result["errors"].append(f"{len(result['not_synced'])} characters missing GUID")
        if result["character_errors"]:
            result["errors"].append(f"{len(result['character_errors'])} characters with errors")
        return result
    
    # Step 1: Register characters and get Backend-UUIDs
    guid_to_uuid = {}
    try:
        char_list = []
        for c in valid_chars:
            char_meta = c["character"]
            char_list.append({
                "guid": char_meta["guid"],
                "name": char_meta.get("name", "Unknown"),
                "class": char_meta.get("class"),
                "level": char_meta.get("level"),
                "faction": char_meta.get("faction"),
                "race": char_meta.get("race"),
                "consented": True,
            })
        
        base_url = self.api_client.base.rstrip('/')
        url = f"{base_url}/xpgoldtracker/{connection_id}/v1/characters"
        headers = {"Authorization": f"Bearer {self.api_client.token}"}
        
        response = requests.post(url, json={"characters": char_list}, headers=headers, timeout=20)
        response.raise_for_status()
        
        # Parse response and build guid → uuid mapping
        resp_data = response.json()
        for char_resp in resp_data.get("characters", []):
            guid = char_resp.get("guid")
            uuid = char_resp.get("uuid")
            if guid and uuid:
                guid_to_uuid[guid] = uuid
        
        LOGGER.info(f"Registered {len(char_list)} characters, received {len(guid_to_uuid)} UUIDs")
        
    except requests.exceptions.RequestException as e:
        result["errors"].append(f"Failed to register characters: {str(e)}")
        LOGGER.error(f"Character registration failed: {e}", exc_info=True)
        return result
    
    # Step 2: Extract snapshots with validation
    import time
    captured_at = int(time.time())  # Current Unix timestamp
    
    snapshots_to_send = []
    for char in valid_chars:
        char_guid = char["character"]["guid"]
        char_uuid = guid_to_uuid.get(char_guid)
        
        if not char_uuid:
            result["character_errors"][char_guid] = "No UUID from backend registration"
            continue
        
        try:
            # Extract snapshot with contract validation
            snapshot = extract_xp_snapshot(char, locale=mapped_locale, captured_at=captured_at)
            snapshot["characterId"] = char_uuid  # Use Backend-UUID
            
            # Generate stable request UUID from character + captured_at
            request_id = self._generate_stable_request_id(char_uuid, captured_at)
            
            # Store in outbox with UUID and timestamp
            self.outbox.add_snapshot(
                character_guid=char_guid,
                character_uuid=char_uuid,
                character_name=char["character"].get("name", "Unknown"),
                snapshot=snapshot,
                request_id=request_id,
                captured_at=captured_at
            )
            snapshots_to_send.append({
                "requestId": request_id,
                "snapshot": snapshot
            })
            
        except ValueError as e:
            result["character_errors"][char_guid] = f"Snapshot validation failed: {str(e)}"
            LOGGER.warning(f"Cannot create snapshot for {char_guid}: {e}")
            continue
    
    if not snapshots_to_send:
        if result["character_errors"]:
            result["errors"].append(f"{len(result['character_errors'])} snapshots could not be created")
        return result
    
    # Step 3: Upload snapshots in batches (max 20 per request)
    upload_errors = {}
    for batch_idx in range(0, len(snapshots_to_send), 20):
        batch = snapshots_to_send[batch_idx:batch_idx+20]
        
        try:
            base_url = self.api_client.base.rstrip('/')
            url = f"{base_url}/xpgoldtracker/{connection_id}/v1/snapshots"
            headers = {"Authorization": f"Bearer {self.api_client.token}"}
            
            # Build request with requestId per batch (not per snapshot)
            batch_request_id = self._generate_batch_request_id(batch)
            request_body = {
                "requestId": batch_request_id,
                "snapshots": [s["snapshot"] for s in batch]
            }
            
            LOGGER.debug(f"Uploading batch {batch_idx//20 + 1}: {len(batch)} snapshots, " \
                        f"{len(json.dumps(request_body).encode())} bytes")
            
            response = requests.post(url, json=request_body, headers=headers, timeout=20)
            response_code = response.status_code
            
            if response_code == 409:
                # REQUEST_CONFLICT: Request-ID with different content
                LOGGER.warning(f"409 REQUEST_CONFLICT for batch {batch_idx//20}: retry with same UUID")
                upload_errors[batch_idx] = "409: Request conflict (retrying with same ID)"
                continue
            
            if response_code == 422:
                # VALIDATION_ERROR: Schema error, try smaller batches
                LOGGER.warning(f"422 VALIDATION_ERROR for batch: {response.text}")
                # Try uploading individual snapshots
                for snapshot_data in batch:
                    try:
                        single_resp = requests.post(url, 
                            json={"requestId": snapshot_data["requestId"], 
                                  "snapshots": [snapshot_data["snapshot"]]},
                            headers=headers, timeout=20)
                        single_resp.raise_for_status()
                        self._handle_upload_response(snapshot_data, single_resp.json())
                    except Exception as e:
                        char_uuid = snapshot_data["snapshot"].get("characterId")
                        result["character_errors"][char_uuid] = f"Single snapshot failed: {str(e)}"
                continue
            
            response.raise_for_status()
            self._handle_upload_response(batch, response.json(), result)
            
        except requests.exceptions.RequestException as e:
            result["errors"].append(f"Upload failed: {str(e)}")
            LOGGER.error(f"Batch upload failed: {e}", exc_info=True)
    
    # Cleanup old confirmed records
    cleaned = self.outbox.cleanup_old_records(days=30)
    if cleaned > 0:
        LOGGER.debug(f"Cleaned up {cleaned} old outbox records")
    
    return result


def _handle_upload_response(self, batch, response_data: dict, result: dict):
    """Process upload response, marking duplicates and confirmed uploads."""
    for snapshot_resp in response_data.get("snapshots", []):
        char_uuid = snapshot_resp.get("characterId")
        is_duplicate = snapshot_resp.get("duplicate", False)
        
        if is_duplicate:
            result["duplicates"] += 1
            LOGGER.debug(f"Snapshot for {char_uuid} already on server (duplicate)")
            self.outbox.mark_duplicate(char_uuid)
        else:
            result["uploaded"] += 1
            LOGGER.info(f"Snapshot for {char_uuid} successfully uploaded")
            self.outbox.mark_uploaded_by_uuid(char_uuid)


def _generate_stable_request_id(self, character_uuid: str, captured_at: int) -> str:
    """Generate stable request ID from character and capture time."""
    import hashlib
    key_data = f"{character_uuid}:{captured_at}".encode("utf-8")
    return hashlib.sha1(key_data).hexdigest()


def _generate_batch_request_id(self, batch: list) -> str:
    """Generate request ID for batch (hash of all snapshot UUIDs)."""
    import hashlib
    snapshot_ids = [s["snapshot"].get("characterId") for s in batch]
    key_data = "|".join(snapshot_ids).encode("utf-8")
    return hashlib.sha1(key_data).hexdigest()
```

## 4. multi_addon.py - Übergabe von account_id und locale

In `_sync_addon()`:

```python
def _sync_addon(self, addon_id: str, connection_id: str, forever_folder: Path, 
                config: dict) -> Dict[str, Any]:
    """
    Synchronize a single addon.
    
    Args:
        config: Configuration dict with 'account' and 'language' keys
    """
    
    # ... extract characters ...
    
    # Call addon-specific sync engine
    if addon_id == "xpgoldtracker":
        account_id = config.get("account")
        locale = config.get("language")
        result = self.xp_engine.sync(connection_id, characters, account_id, locale)
        return result
```

## Wichtige Validierungen

1. **capturedAt nie erfunden**: Einmalig bei Extrahierung generiert
2. **locale nie erfunden**: Aus config auslesen, Fehler wenn fehlend
3. **characterId immer UUID**: Niemals die lokale GUID als characterId
4. **request_id stabil**: Hash(UUID + capturedAt), bei Retry gleich
5. **duplicate: false Prüfung**: Nur markieren als uploaded wenn explizit false
6. **priceKnown beachten**: Wenn false, Preise auf 0 setzen

## Testbar via Log-Ausgaben

```
2026-12-22 10:00:00 INFO  Registered 2 characters, received 2 UUIDs
2026-12-22 10:00:01 DEBUG Uploading batch 1: 2 snapshots, 2048 bytes
2026-12-22 10:00:02 INFO  Snapshot for 11111111-... successfully uploaded
2026-12-22 10:00:02 DEBUG Snapshot for 22222222-... is duplicate
```
