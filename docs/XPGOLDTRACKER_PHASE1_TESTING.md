# XPGoldTracker Phase 1: Testing & Validation Guide

## Overview

**Phase 1 Implementation Status**: ✅ COMPLETE (Account & UUID Handling with Debug Logging)

This document provides concrete manual testing procedures for validating Phase 1 of the XPGoldTracker synchronization implementation.

## What's Been Implemented in Phase 1

### Code Changes

1. **xpgoldtracker_engine.py**
   - ✅ Fixed logger naming bug (`logger.` → `LOGGER.`)
   - ✅ Added `character_uuid` parameter to `add_snapshot()`
   - ✅ Extended outbox schema with `character_uuid` column and index
   - ✅ Completely refactored `sync()` method with 9 detailed phases:
     - **Phase 1a**: Filter characters without GUID
     - **Phase 1b**: Filter by account_id if provided
     - **Phase 1c**: Register characters with backend via `/v1/characters`
     - **Phase 1d**: Extract UUID mapping from backend response
     - **Phase 1e**: Queue snapshots with UUID mapping
     - **Phase 1f**: Get pending snapshots
     - **Phase 1g**: Batch upload with character_uuid (not GUID)
     - **Phase 1h**: Mark snapshots as uploaded
     - **Phase 1i**: Cleanup old records
   - ✅ **Comprehensive debug logging** with `[XP]` prefix on every significant operation

2. **multi_addon.py**
   - ✅ Updated `sync()` signature to accept `account_id` and `language` parameters
   - ✅ Updated `_sync_addon()` to pass these parameters to engines
   - ✅ XPGoldTracker engine now called with account_id and language
   - ✅ Debug logging with `[SYNC]` prefix

3. **tray.py**
   - ✅ Extracts `account_id` from config
   - ✅ Extracts `language` from config (defaults to 'en')
   - ✅ Passes both to orchestrator.sync()

### Logging Output Format

All XPGoldTracker logs use **`[XP]` prefix** for easy filtering:

```
[XP] Starting XPGoldTracker sync: connection_id=084694fc-98d2-4e0a-bd7f-8f307d94ace0, account_id=3d61fa77-ab9e-4431-83c9-850009b40d3f, language=en
[XP] Valid characters to sync: 1
[XP] After account filter: 1 characters
[XP] Registering character: TestChar (GUID=Server-1234-567-890123)
[XP] POST https://robin.fam-handle.at/WoWAddons/api/v1/xpgoldtracker/084694fc-98d2-4e0a-bd7f-8f307d94ace0/v1/characters, sending 1 characters
[XP] Character registration response: {'characters': [{'guid': 'Server-1234-567-890123', 'characterId': 'uuid-1234-5678-9abc'}]}
[XP] UUID mapping: Server-1234-567-890123 -> uuid-1234-5678-9abc
[XP] Registered 1 characters, got 1 UUIDs from backend
[XP] Queued snapshot: TestChar (GUID=Server-1234-567-890123, UUID=uuid-1234-5678-9abc), record_id=..., request_id=...
[XP] Found 1 pending snapshots to upload
[XP] POST https://robin.fam-handle.at/WoWAddons/api/v1/xpgoldtracker/084694fc-98d2-4e0a-bd7f-8f307d94ace0/v1/snapshots, uploading 1 snapshots
[XP] Upload response: {'snapshots': [{'characterId': 'uuid-1234-5678-9abc', 'capturedAt': 1703264940, 'duplicate': false}]}
[XP] Marked 1 snapshots as uploaded
[XP] Sync completed: 1 uploaded, 0 failed
```

## Manual Testing Procedures

### Prerequisites

Before testing, ensure:

1. **Configuration is correct** in `%LOCALAPPDATA%\RHWoWSync\config.json`:
   ```json
   {
     "api": "https://robin.fam-handle.at/WoWAddons/api/v1",
     "connection": "084694fc-98d2-4e0a-bd7f-8f307d94ace0",
     "account": "3d61fa77-ab9e-4431-83c9-850009b40d3f",
     "device": "...",
     "token": "...",
     "language": "en",
     "selected_addons": ["xpgoldtracker"],
     "addons": {
       "xpgoldtracker": {
         "saved": "D:\\World of Warcraft\\_forever_\\WTF\\Account\\PAPST\\SavedVariables\\XPGoldTracker.lua",
         "toc": "D:\\World of Warcraft\\_forever_\\Interface\\AddOns\\XPGoldTracker\\XPGoldTracker.toc",
         "inbox": "D:\\World of Warcraft\\_forever_\\Interface\\AddOns\\XPGoldTracker\\Core\\SyncInbox.lua"
       }
     }
   }
   ```

2. **Fresh sync.log**: Delete `%LOCALAPPDATA%\RHWoWSync\sync.log` and `sync.log.1`, `sync.log.2`

3. **XPGoldTracker addon** installed and has SavedVariables data with:
   - At least one character with valid GUID
   - schemaVersion >= 10
   - Valid character identity (name, class, level, etc.)

### Test Scenario 1: Successful Sync with Single Character

**Objective**: Verify complete sync flow with debug logging

**Steps**:

1. Ensure only ONE character in XPGoldTracker SavedVariables
2. Start RHWoWSync application
3. Wait for automatic sync OR click "Sync Now" button
4. Monitor `%LOCALAPPDATA%\RHWoWSync\sync.log` for output

**Expected Log Output**:

```
INFO [XP] Starting XPGoldTracker sync: connection_id=..., account_id=..., language=en
INFO [XP] Valid characters to sync: 1
INFO [XP] After account filter: 1 characters
INFO [XP] Registering character: <CharName> (GUID=...)
INFO [XP] POST https://robin.fam-handle.at/WoWAddons/api/v1/xpgoldtracker/.../v1/characters, sending 1 characters
INFO [XP] Character registration response: {'characters': [{'guid': '...', 'characterId': 'uuid-...'}]}
INFO [XP] UUID mapping: ... -> uuid-...
INFO [XP] Registered 1 characters, got 1 UUIDs from backend
INFO [XP] Queued snapshot: <CharName> (GUID=..., UUID=uuid-...), record_id=..., request_id=...
INFO [XP] Found 1 pending snapshots to upload
INFO [XP] POST https://robin.fam-handle.at/WoWAddons/api/v1/xpgoldtracker/.../v1/snapshots, uploading 1 snapshots
INFO [XP] Upload response: {'snapshots': [{'characterId': 'uuid-...', 'capturedAt': ..., 'duplicate': false}]}
INFO [XP] Marked 1 snapshots as uploaded
INFO [XP] Sync completed: 1 uploaded, 0 failed
```

**Validation Checklist**:
- [ ] Sync log contains `[XP]` prefixed messages
- [ ] Account filter shows correct account_id
- [ ] Character registration returns UUID mapping
- [ ] UUID is used in snapshot upload (not GUID)
- [ ] Snapshot marked as uploaded
- [ ] No errors in log

### Test Scenario 2: Character Missing GUID (Filtered)

**Objective**: Verify graceful handling of characters without GUID

**Steps**:

1. Manually add a character entry to XPGoldTracker.lua **without** a GUID
2. Start sync
3. Check sync.log

**Expected Log Output**:

```
INFO [XP] Valid characters to sync: 1
DEBUG [XP] Skipping character (no GUID): <CharName>
INFO [XP] Filtered out 1 characters (no GUID)
WARNING [XP] No valid characters (filtered 1 without GUID)
ERROR ... XPGoldTracker: No valid characters (filtered 1 without GUID)
```

**Validation Checklist**:
- [ ] Character without GUID is logged with DEBUG level
- [ ] Sync completes gracefully (no crash)
- [ ] not_synced array contains character name
- [ ] Error message is visible

### Test Scenario 3: Account Filter (Multiple Accounts)

**Objective**: Verify account_id filtering works correctly

**Setup**:

1. Modify config.json to have WRONG account_id:
   ```json
   "account": "00000000-0000-0000-0000-000000000000"
   ```

**Steps**:

1. Start sync
2. Check sync.log

**Expected Log Output**:

```
INFO [XP] Starting XPGoldTracker sync: account_id=00000000-0000-0000-0000-000000000000
INFO [XP] Valid characters to sync: 1
DEBUG [XP] Skipping character (account mismatch): <CharName> (expected=00000000-0000-0000-0000-000000000000, got=3d61fa77-ab9e-4431-83c9-850009b40d3f)
WARNING [XP] No characters for account 00000000-0000-0000-0000-000000000000
```

**Fix**: Restore correct account_id in config.json

**Validation Checklist**:
- [ ] Account mismatch is logged with DEBUG level
- [ ] Character is added to not_synced
- [ ] Sync stops gracefully with error message
- [ ] Log shows both expected and actual account_id

### Test Scenario 4: Backend Returns No UUIDs (409 Conflict)

**Objective**: Verify error handling when backend returns 409

**Setup** (requires backend simulation or actual 409):

1. If backend has actual duplicate registration, it may return 409

**Expected Log Output**:

```
ERROR [XP] Character registration conflict (409): <response text>
```

**Expected Behavior**:
- Sync stops
- Error message shown to user
- Sync.log contains full error
- Not_synced array updated

**Validation Checklist**:
- [ ] 409 error is logged with ERROR level
- [ ] Response text is included (up to 500 chars)
- [ ] Sync returns without crashing
- [ ] Error is aggregated in result

### Test Scenario 5: Snapshot Upload with 422 Validation Error

**Objective**: Verify handling of snapshot validation errors

**Expected Log Output** (if 422 occurs):

```
ERROR [XP] Snapshot validation failed (422): <response text>
INFO [XP] Marked snapshots as failed (retry later)
INFO [XP] Sync completed: 0 uploaded, 1 failed
```

**Validation Checklist**:
- [ ] 422 error is logged
- [ ] Snapshots marked as failed (not uploaded)
- [ ] Retry count incremented
- [ ] Sync continues to completion

### Test Scenario 6: Logging Verbosity & Debugging

**Objective**: Verify comprehensive logging for debugging

**Steps**:

1. Run sync and examine sync.log
2. Search for `[XP]` to filter only XPGoldTracker messages
3. Count number of logged operations

**Expected Coverage**:

| Operation | Log Level | Prefix | Example |
|-----------|-----------|--------|---------|
| Sync start | INFO | `[XP]` | "Starting XPGoldTracker sync:..." |
| Character count | INFO | `[XP]` | "Valid characters to sync: N" |
| Account filter result | INFO | `[XP]` | "After account filter: N characters" |
| Character registration | DEBUG | `[XP]` | "Registering character: Name (GUID=...)" |
| HTTP request | INFO | `[XP]` | "POST https://..." |
| UUID mapping | INFO | `[XP]` | "UUID mapping: GUID -> UUID" |
| Snapshot queue | INFO | `[XP]` | "Queued snapshot: ... record_id=..." |
| Upload result | INFO | `[XP]` | "Upload response: {...}" |
| Completion | INFO | `[XP]` | "Sync completed: N uploaded, M failed" |

**Validation Checklist**:
- [ ] All 9+ log entries present
- [ ] All use `[XP]` prefix
- [ ] Log levels appropriate (INFO > DEBUG > WARNING)
- [ ] No duplicate messages
- [ ] Request/response bodies logged (at least summarized)

---

## Debugging with sync.log

### How to Extract XPGoldTracker Logs Only

```powershell
# PowerShell: Show only XPGoldTracker logs
Get-Content "$env:LOCALAPPDATA\RHWoWSync\sync.log" | Select-String "\[XP\]"
```

### Common Issues & Log Signatures

| Issue | Log Signature | Solution |
|-------|---------------|----------|
| No UUID returned | `Unexpected response format` | Backend not returning `characters` array |
| Account mismatch | `account mismatch` | Config has wrong account_id |
| GUID missing | `no GUID` | Character not synced by addon yet |
| Upload fails | `Upload response:` missing or error | Check request format, response code |
| Logger not initialized | No `[XP]` messages | Bug in code (should be fixed now) |

---

## Outbox Database Inspection

### View Pending Snapshots

```powershell
$dbPath = "$env:LOCALAPPDATA\RHWoWSync\Data\xp_outbox.db"
sqlite3 $dbPath "SELECT character_name, character_uuid, status, created_at FROM xp_outbox ORDER BY created_at DESC LIMIT 10;"
```

**Expected Output**:

```
character_name|character_uuid|status|created_at
TestChar|uuid-1234-5678-9abc|uploaded|2026-12-21T23:48:50.123456
```

### View Failed Snapshots (Retry Queue)

```powershell
sqlite3 $dbPath "SELECT character_name, status, last_error, retry_count FROM xp_outbox WHERE status = 'failed' ORDER BY created_at DESC;"
```

---

## Phase 1 Completion Checklist

Before considering Phase 1 complete, verify:

- [ ] Code changes compile without errors
- [ ] Syntax check passes on all 3 modified files
- [ ] Test Scenario 1 passes (Successful Sync)
- [ ] Test Scenario 2 passes (Character Filtering)
- [ ] Test Scenario 3 passes (Account Filter)
- [ ] Test Scenario 4 passes (409 Handling)
- [ ] Test Scenario 5 passes (422 Handling)
- [ ] Test Scenario 6 passes (Logging Coverage)
- [ ] No "undefined logger" errors in output
- [ ] All `[XP]` log messages appear in sync.log
- [ ] UUID mapping stored and used correctly
- [ ] Outbox database has character_uuid column

---

## Next Steps (Phase 2+)

After Phase 1 validation, proceed to:

1. **Phase 2: Snapshot Format & Validati on**
   - Implement proper Snapshot schema (schemaVersion: 10)
   - Validate locale parameter
   - Add priceKnown flag handling

2. **Phase 3: Duplicate & Error Handling**
   - Parse duplicate flag from response
   - Implement retry logic for 409/422

3. **Phase 4: Vertrags-Details**
   - Request-UUID stability
   - Locale mapping (de → deDE)
   - Full error visibility

---

## Support & Questions

If testing reveals issues:

1. **Check the log first**: `%LOCALAPPDATA%\RHWoWSync\sync.log`
2. **Filter for `[XP]`**: To see only XPGoldTracker messages
3. **Include full error context**: Copy the entire sync error block from log
4. **Database state**: Run the inspection queries above and include output

---

**Testing Document Version**: 1.0
**Phase 1 Completion Date**: 2024-12-21
**Last Updated**: 2026-12-21

