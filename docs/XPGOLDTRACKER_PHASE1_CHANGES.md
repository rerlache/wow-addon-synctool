# XPGoldTracker Phase 1: Implementation Summary

**Status**: ✅ COMPLETE & READY FOR TESTING  
**Date**: 2026-12-21  
**Focus**: Account & UUID Handling + Debug Logging

---

## Changes Made

### 1. xpgoldtracker_engine.py

#### Bug Fixes
- **Fixed logger naming**: Changed `logger.info()` → `LOGGER.info()` (was causing all XP logs to silently fail)
- **Added missing imports**: None required (logging already imported)

#### Schema Enhancement
```python
# Before: No character_uuid tracking
CREATE TABLE xp_outbox (
    id TEXT,
    character_guid TEXT,
    ...
)

# After: Added UUID support
CREATE TABLE xp_outbox (
    id TEXT,
    character_guid TEXT,
    character_uuid TEXT,  # NEW: Backend-assigned UUID
    ...
)
CREATE INDEX idx_outbox_uuid ON xp_outbox(character_uuid)  # NEW
```

#### Method Changes

**`add_snapshot()` signature**:
```python
# Before
add_snapshot(character_guid, character_name, snapshot)

# After
add_snapshot(character_guid, character_name, snapshot, character_uuid=None)
```
- Now accepts and stores backend-assigned UUID
- Logs UUID mapping on queue
- Fixed logger bug in this method

**`sync()` signature**:
```python
# Before
sync(connection_id, characters)

# After
sync(connection_id, characters, account_id=None, language="en")
```
- Accepts account_id for per-account filtering
- Accepts language for localization support
- Complete implementation with 9 phases and comprehensive logging

#### sync() Implementation (New)

The new `sync()` method implements the complete Phase 1 flow:

**Phase 1a: Filter Invalid Characters**
- Removes characters without GUID
- Logs filtered-out characters with DEBUG level
- Populates not_synced list

**Phase 1b: Account Filter**
- If account_id provided, filters characters by account_id
- Logs account mismatch with DEBUG level
- Returns error if no characters match

**Phase 1c: Character Registration**
- POST `/v1/characters` to backend with character list
- Includes `consented: true` for each character
- Returns character UUIDs from backend
- Logs request URL and response

**Phase 1d: UUID Mapping**
- Extracts GUID → UUID mapping from response
- Logs each mapping as it's created
- Validates that all GUIDs got UUIDs

**Phase 1e: Queue Snapshots**
- Uses UUID (not GUID) for each queued snapshot
- Passes UUID to outbox.add_snapshot()
- Logs snapshot queuing with UUID

**Phase 1f: Get Pending Snapshots**
- Retrieves up to 50 pending snapshots from outbox
- Validates all have UUID before upload

**Phase 1g: Batch Upload**
- POST `/v1/snapshots` with snapshots array
- Uses `character_uuid` (not `character_guid`) in submission
- Logs request and response

**Phase 1h: Mark Uploaded**
- Marks snapshots as uploaded after successful response
- Increments uploaded counter

**Phase 1i: Cleanup**
- Removes old uploaded/failed records (>30 days)
- Logs cleanup count

#### Logging Format
All logs use `[XP]` prefix for easy filtering:
```
INFO [XP] Starting XPGoldTracker sync: connection_id=..., account_id=..., language=...
DEBUG [XP] Skipping character (account mismatch): CharName (expected=..., got=...)
INFO [XP] UUID mapping: GUID-123 -> uuid-456
ERROR [XP] Snapshot validation failed (422): ...
```

#### Error Handling
- **409 REQUEST_CONFLICT**: "Character registration conflict"
- **422 VALIDATION_ERROR**: "Character validation failed" or "Snapshot validation failed"
- **403 FORBIDDEN**: "Character registration forbidden"
- **Other HTTP errors**: Logged with status code and response text (500 char limit)

---

### 2. multi_addon.py

#### sync() Signature Change
```python
# Before
def sync(self, connection_id: str, forever_folder: Path)

# After
def sync(self, connection_id: str, forever_folder: Path, account_id: str = None, language: str = "en")
```

#### sync() Method
- Passes account_id and language to orchestrator
- Logs sync start with these parameters using `[SYNC]` prefix
- Aggregates addon results

#### _sync_addon() Signature Change
```python
# Before
def _sync_addon(self, addon_id: str, connection_id: str, forever_folder: Path)

# After
def _sync_addon(self, addon_id: str, connection_id: str, forever_folder: Path, account_id: str = None, language: str = "en")
```

#### _sync_addon() Method
- Passes account_id and language to XPGoldTracker engine
- Logs with `[SYNC]` prefix

**XPGoldTracker call**:
```python
# Before
result = self.xp_engine.sync(connection_id, characters)

# After
result = self.xp_engine.sync(connection_id, characters, account_id, language)
```

---

### 3. tray.py

#### Sync Call Enhancement
```python
# Before
result = orchestrator.sync(config["connection"], forever_folder)

# After
account_id = config.get("account")
language = config.get("language", "en")
result = orchestrator.sync(config["connection"], forever_folder, account_id, language)
```

- Extracts account_id from config (from pairing flow)
- Extracts language from config (defaults to "en")
- Passes both to orchestrator

---

## Files Modified

| File | Changes | Lines Modified |
|------|---------|-----------------|
| xpgoldtracker_engine.py | Schema, signatures, logger fix, 9-phase implementation | ~200 lines |
| multi_addon.py | Signatures, parameter passing, logging | ~20 lines |
| tray.py | Config extraction, parameter passing | ~3 lines |

## Files Created

| File | Purpose |
|------|---------|
| XPGOLDTRACKER_PHASE1_TESTING.md | Manual testing procedures and validation |
| XPGOLDTRACKER_PHASE1_CHANGES.md | This file |

---

## Backward Compatibility

✅ **Fully backward compatible**:
- account_id parameter is optional (defaults to None)
- language parameter is optional (defaults to "en")
- If not provided, behavior is unchanged from before
- Outbox schema migration is automatic (new column is nullable)

---

## Testing Focus

Phase 1 implementation emphasizes **debug visibility**:

1. **[XP] Prefix Logging**: All XPGoldTracker operations logged with this prefix for easy filtering
2. **Request/Response Logging**: Full HTTP URLs and response bodies logged
3. **Parameter Transparency**: Account ID, UUID, language logged at start and throughout flow
4. **Error Context**: HTTP status codes, response text included in error messages
5. **Database State**: Snapshot queuing and UUID mapping logged

**To View Only XPGoldTracker Logs**:
```powershell
Get-Content "$env:LOCALAPPDATA\RHWoWSync\sync.log" | Select-String "\[XP\]"
```

---

## Known Limitations (Not Addressed in Phase 1)

- ⏭️ **Phase 2**: Snapshot format validation (schemaVersion, locale, priceKnown)
- ⏭️ **Phase 2**: Duplicate flag handling from response
- ⏭️ **Phase 3**: Request-UUID stability and retry logic
- ⏭️ **Phase 3**: Locale mapping (de → deDE)
- ⏭️ **Phase 4**: GUID conflict detection (identityConflict)

These are intentionally deferred to separate phases for focused testing and incremental improvement.

---

## Validation Checklist

Before declaring Phase 1 complete:

- [ ] All files compile without errors
- [ ] No `logger` undefined errors in runtime
- [ ] Test Scenario 1 (Successful Sync) passes
- [ ] Test Scenario 2 (Character Filtering) passes
- [ ] Test Scenario 3 (Account Filter) passes
- [ ] Test Scenario 4 (409 Handling) passes
- [ ] UUID mapping shows in logs
- [ ] Outbox has character_uuid column populated
- [ ] Snapshots submitted to backend with UUID (not GUID)

See **XPGOLDTRACKER_PHASE1_TESTING.md** for detailed test procedures.

---

## Next: Phase 2 (Snapshot Format & Validation)

After Phase 1 passes validation:

1. Implement proper Snapshot schema (schemaVersion: 10)
2. Validate required fields per contract
3. Handle priceKnown flag
4. Parse and log duplicate flag from response
5. Add captured_at timestamp generation

---

**Implementation Date**: 2026-12-21  
**Status**: Ready for manual testing  
**Testing Instructions**: See XPGOLDTRACKER_PHASE1_TESTING.md
