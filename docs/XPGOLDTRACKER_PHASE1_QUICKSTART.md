# XPGoldTracker Phase 1: Quick Start Guide

## What Changed?

✅ **Logging Bug Fixed**: XPGoldTracker logs now appear in `sync.log` (was: silently failing)  
✅ **UUID Handling**: Backend UUIDs now properly extracted, stored, and used for uploads  
✅ **Account Filtering**: Characters filtered by account_id from config  
✅ **Debug Visibility**: Comprehensive logging with `[XP]` prefix for every operation

---

## How to Test (5 minutes)

### Step 1: Restart the Application
```
1. Close RHWoWSync application (if running)
2. Delete: %LOCALAPPDATA%\RHWoWSync\sync.log
3. Start RHWoWSync application
```

### Step 2: Trigger Sync
```
Click "Sync Now" button in the application
(Or wait for automatic sync in 30 seconds)
```

### Step 3: Check Logs
```powershell
# PowerShell: Show only XPGoldTracker logs
Get-Content "$env:LOCALAPPDATA\RHWoWSync\sync.log" | Select-String "\[XP\]"
```

**Expected Output** (5-10 lines starting with `[XP]`):
```
INFO [XP] Starting XPGoldTracker sync: connection_id=084694fc..., account_id=3d61fa77..., language=en
INFO [XP] Valid characters to sync: 1
INFO [XP] After account filter: 1 characters
INFO [XP] Registering character: YourCharName (GUID=Server-1234-567-890123)
INFO [XP] Character registration response: {'characters': [{'guid': '...', 'characterId': 'uuid-...'}]}
INFO [XP] UUID mapping: Server-1234-567-890123 -> uuid-1234-5678-9abc
INFO [XP] Registered 1 characters, got 1 UUIDs from backend
INFO [XP] Queued snapshot: YourCharName (GUID=..., UUID=uuid-...), record_id=...
INFO [XP] Found 1 pending snapshots to upload
INFO [XP] POST https://robin.fam-handle.at/WoWAddons/api/v1/xpgoldtracker/.../v1/snapshots, uploading 1 snapshots
INFO [XP] Upload response: {'snapshots': [{'characterId': 'uuid-...', 'capturedAt': ..., 'duplicate': false}]}
INFO [XP] Marked 1 snapshots as uploaded
INFO [XP] Sync completed: 1 uploaded, 0 failed
```

### Step 4: Verify UUID is Used
Look for this line:
```
INFO [XP] UUID mapping: <GUID> -> <UUID>
```

This confirms backend returned a UUID and it's being stored.

---

## Troubleshooting

| Issue | Check |
|-------|-------|
| No `[XP]` logs at all | 1. Restart app 2. Delete sync.log 3. Try sync again |
| "account mismatch" error | Config account_id doesn't match character account - run setup again |
| "no GUID" error | Character not registered in addon - play game, reload addon |
| 409/422 error | Character already registered or validation failed - check backend logs |

---

## Key Files

- **Main Implementation**: `src/rh_wow_forever_sync/core/synchronization/xpgoldtracker_engine.py`
- **Orchestrator**: `src/rh_wow_forever_sync/core/synchronization/multi_addon.py`
- **UI Integration**: `src/rh_wow_forever_sync/ui/tray.py`
- **Full Testing Guide**: `XPGOLDTRACKER_PHASE1_TESTING.md`
- **Change Summary**: `XPGOLDTRACKER_PHASE1_CHANGES.md`

---

## Next Steps After Phase 1 Validation

**Phase 2**: Snapshot format validation (schemaVersion, locale, priceKnown)  
**Phase 3**: Duplicate handling, retry logic  
**Phase 4**: Request UUID stability, full contract compliance

---

**Status**: Ready for testing  
**Last Updated**: 2026-12-21
