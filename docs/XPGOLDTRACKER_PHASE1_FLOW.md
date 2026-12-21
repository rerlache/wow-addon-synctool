# XPGoldTracker Phase 1: Code Flow & Architecture

## Synchronization Flow

```
┌─────────────────────────────────────────────────────────────┐
│ tray.py: Automatic Sync Timer (every 30 seconds)           │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   ├─ Read config (account_id, language, connection_id)
                   │
                   v
┌─────────────────────────────────────────────────────────────┐
│ multi_addon.py: MultiAddonSyncOrchestrator.sync()           │
│ [SYNC] Logging Prefix                                       │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   ├─ For each addon (xpgoldtracker):
                   │  └─ adapter.extract_characters()
                   │     └─ Read SavedVariables from Lua file
                   │     └─ Parse GUID, name, class, level, etc.
                   │
                   v
┌─────────────────────────────────────────────────────────────┐
│ xpgoldtracker_engine.py: XPGoldTrackerSyncEngine.sync()     │
│ [XP] Logging Prefix                                         │
└──────────────────┬──────────────────────────────────────────┘
                   │
         ┌─────────┴─────────┐
         │                   │
      PHASE 1a             PHASE 1b
    Filter by GUID       Filter by account_id
         │                   │
         v                   v
    [GUID present]       [account_id matches]
         │                   │
         └─────────┬─────────┘
                   │
                   v
        ┌──────────────────────┐
        │  PHASE 1c            │
        │ Character Register   │
        │ POST /v1/characters  │
        └──────────┬───────────┘
                   │
                   ├─ Builds character list with:
                   │  - guid, name, class, level, faction, race
                   │  - consented: true
                   │
                   ├─ Logs: "POST https://...api/v1/xpgoldtracker/.../v1/characters"
                   │
                   v
        ┌──────────────────────┐
        │  PHASE 1d            │
        │  Extract UUID Map    │
        │  Response: {         │
        │    characters: [{    │
        │      guid: "...",    │
        │      characterId: "uuid-..."  ← BACKEND UUID
        │    }]                │
        │  }                   │
        └──────────┬───────────┘
                   │
                   ├─ Logs: "UUID mapping: GUID -> UUID"
                   │
                   v
        ┌──────────────────────────────────┐
        │  PHASE 1e                        │
        │  Queue Snapshots in Outbox       │
        │  with UUID mapping               │
        └──────────┬───────────────────────┘
                   │
                   ├─ For each character:
                   │  └─ outbox.add_snapshot(
                   │       character_guid,
                   │       character_name,
                   │       snapshot_data,
                   │       character_uuid  ← NEW: UUID from backend
                   │     )
                   │
                   ├─ Logs: "Queued snapshot: Name (GUID=..., UUID=...)"
                   │
                   v
        ┌──────────────────────────────────┐
        │  PHASE 1f                        │
        │  Get Pending Snapshots (limit 50)│
        └──────────┬───────────────────────┘
                   │
                   ├─ Retrieves from xp_outbox table WHERE status='pending'
                   │
                   v
        ┌──────────────────────────────────┐
        │  PHASE 1g                        │
        │  Batch Upload Snapshots          │
        │  POST /v1/snapshots              │
        └──────────┬───────────────────────┘
                   │
                   ├─ Builds request body:
                   │  {
                   │    "snapshots": [{
                   │      "request_id": "hash(guid:startedAt)",
                   │      "character_uuid": "uuid-...",  ← USES UUID!
                   │      "character_guid": "GUID-...",  ← For logging only
                   │      "snapshot": { ... }
                   │    }]
                   │  }
                   │
                   ├─ Logs: "POST .../v1/snapshots, uploading N snapshots"
                   │
                   v
        ┌──────────────────────────────────┐
        │  Response Handling               │
        │  {                               │
        │    "snapshots": [{               │
        │      "characterId": "uuid-...",  │
        │      "capturedAt": 1234567890,   │
        │      "duplicate": false          │
        │    }]                            │
        │  }                               │
        └──────────┬───────────────────────┘
                   │
                   v
        ┌──────────────────────────────────┐
        │  PHASE 1h                        │
        │  Mark Snapshots as Uploaded      │
        │  UPDATE xp_outbox SET            │
        │    status = 'uploaded'           │
        └──────────┬───────────────────────┘
                   │
                   ├─ Logs: "Marked N snapshots as uploaded"
                   │
                   v
        ┌──────────────────────────────────┐
        │  PHASE 1i                        │
        │  Cleanup Old Records (>30 days)  │
        │  DELETE FROM xp_outbox WHERE     │
        │    status IN ('uploaded',        │
        │               'failed')          │
        │    AND created_at < cutoff       │
        └──────────┬───────────────────────┘
                   │
                   ├─ Logs: "Cleaned up N old outbox records"
                   │
                   v
        ┌──────────────────────────────────┐
        │  RETURN Result                   │
        │  {                               │
        │    "uploaded": N,                │
        │    "failed": M,                  │
        │    "errors": [...],              │
        │    "uuid_mapping": {...}         │
        │  }                               │
        └──────────┬───────────────────────┘
                   │
                   v
        UI Updates Status Message
```

---

## Database Schema (Phase 1)

### xp_outbox Table

```sql
CREATE TABLE xp_outbox (
    id TEXT PRIMARY KEY,                    -- UUID of this outbox record
    character_guid TEXT NOT NULL,           -- GUID from addon (for idempotency)
    character_name TEXT NOT NULL,           -- Character name (for display)
    character_uuid TEXT,                    -- ← NEW: Backend-assigned UUID
    snapshot_json TEXT NOT NULL,            -- Serialized snapshot data
    request_id TEXT NOT NULL UNIQUE,        -- sha1(guid:startedAt) for idempotency
    created_at TEXT NOT NULL,               -- When queued
    uploaded_at TEXT,                       -- When confirmed uploaded
    retry_count INTEGER DEFAULT 0,          -- Retry attempts
    last_error TEXT,                        -- Last error message
    status TEXT DEFAULT 'pending'           -- pending|uploaded|failed
);

CREATE INDEX idx_outbox_status ON xp_outbox(status);
CREATE INDEX idx_outbox_character ON xp_outbox(character_guid);
CREATE INDEX idx_outbox_uuid ON xp_outbox(character_uuid);  -- ← NEW
```

### Outbox Record Lifecycle

```
1. add_snapshot()
   └─ INSERT status='pending'
   └─ Log: "Queued snapshot: Name (UUID=...)"

2. get_pending_snapshots()
   └─ SELECT WHERE status='pending' LIMIT 50

3. Upload Success
   └─ mark_uploaded()
   └─ UPDATE status='uploaded', uploaded_at=NOW

4. Upload Failure
   └─ mark_failed()
   └─ UPDATE status='failed', last_error=message, retry_count++

5. After 30 days (cleanup)
   └─ Deleted if status IN ('uploaded', 'failed')
```

---

## Logging Output Hierarchy

### Logs with [XP] Prefix (XPGoldTracker Only)

```
✅ sync() START
   │
   ├─ INFO: Starting XPGoldTracker sync: connection_id=..., account_id=..., language=...
   │
   ├─ Character Validation
   │  ├─ INFO: Valid characters to sync: N
   │  ├─ DEBUG: Skipping character (no GUID): Name  [if any]
   │  └─ INFO: After account filter: N characters  [if account_id provided]
   │
   ├─ Character Registration
   │  ├─ DEBUG: Registering character: Name (GUID=...)  [for each char]
   │  ├─ INFO: POST https://...api/v1/xpgoldtracker/.../v1/characters, sending N characters
   │  ├─ INFO: Character registration response: {...}
   │  ├─ INFO: UUID mapping: GUID -> UUID  [for each uuid]
   │  └─ INFO: Registered N characters, got N UUIDs from backend
   │
   ├─ Snapshot Queueing
   │  ├─ INFO: Queued snapshot: Name (GUID=..., UUID=...), record_id=..., request_id=...  [for each]
   │  └─ INFO: Found N pending snapshots to upload
   │
   ├─ Snapshot Upload
   │  ├─ INFO: POST https://...api/v1/xpgoldtracker/.../v1/snapshots, uploading N snapshots
   │  ├─ INFO: Upload response: {...}
   │  ├─ INFO: Marked N snapshots as uploaded
   │  └─ DEBUG: Cleaned up N old outbox records  [if any]
   │
   └─ sync() END
      └─ INFO: Sync completed: N uploaded, M failed
```

### Logs with [SYNC] Prefix (Multi-Addon Orchestration)

```
✅ orchestrator.sync() START
   │
   ├─ INFO: [SYNC] Starting multi-addon sync: connection_id=..., account_id=..., language=...
   │
   ├─ For each addon:
   │  ├─ INFO: [SYNC] Syncing addon: xpgoldtracker, account_id=...
   │  └─ [XP] logs from xpgoldtracker_engine.sync() follow here
   │
   └─ sync() END
      └─ INFO: [SYNC] Multi-addon sync completed: N uploaded, M failed
```

---

## Configuration Flow

```
%LOCALAPPDATA%\RHWoWSync\config.json
│
├─ "connection": "084694fc-98d2-4e0a-bd7f-8f307d94ace0"
│  └─ Passed to orchestrator.sync(connection_id, ...)
│
├─ "account": "3d61fa77-ab9e-4431-83c9-850009b40d3f"
│  └─ Passed to orchestrator.sync(..., account_id=...)
│
├─ "language": "en"
│  └─ Passed to orchestrator.sync(..., language=...)
│
└─ "addons": {
     "xpgoldtracker": {
       "saved": "Path to XPGoldTracker.lua"
       └─ Used by adapter.extract_characters()
     }
   }
```

---

## Error Handling (Phase 1)

### Character Registration Errors

| HTTP Status | Error Message | Logged As |
|-------------|---------------|-----------|
| 409 | Character registration conflict | ERROR |
| 422 | Character validation failed | ERROR |
| 403 | Character registration forbidden | ERROR |
| Other | {status}: {response} | ERROR |

### Snapshot Upload Errors

| HTTP Status | Error Message | Logged As |
|-------------|---------------|-----------|
| 409 | Snapshot conflict | ERROR |
| 422 | Snapshot validation failed | ERROR |
| 403 | Snapshot forbidden | ERROR |
| Other | {status}: {response} | ERROR |

**All errors**:
- Logged to sync.log with ERROR level
- Included in result["errors"] returned to UI
- Snapshots marked as failed (retry later)
- Response text truncated to 500 chars (to avoid log bloat)

---

## UUID Tracking (Key Innovation)

### Before Phase 1
```
Addon (GUID) → Sync Tool → ❌ Backend (Needs UUID)
                             → 409 Error: "unknown GUID"
```

### After Phase 1
```
Addon (GUID) → 1. Register with Backend
               └─ POST /v1/characters
                  → Response: characterId (UUID)
               
               2. Store UUID in Outbox
                  └─ UPDATE xp_outbox
                     SET character_uuid = UUID
               
               3. Upload Snapshot with UUID
                  └─ POST /v1/snapshots
                     WITH character_uuid (not GUID)
                     ✅ 200 OK: Snapshot accepted
```

---

## Testing Checkpoint

After Phase 1, verify these in sync.log:

✅ Logs contain `[XP]` prefix  
✅ Character count logged at start  
✅ Account filter applied (if account_id configured)  
✅ UUID mapping shows in logs  
✅ Snapshots uploaded with UUID (not GUID)  
✅ No "undefined logger" errors  
✅ Outbox.db has character_uuid column populated  

See **XPGOLDTRACKER_PHASE1_TESTING.md** for detailed test procedures.

---

**Document Version**: 1.0  
**Last Updated**: 2026-12-21
