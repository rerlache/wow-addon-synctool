# XPGoldTracker Phase 2: Snapshot Schema Validation - Testing Guide

**Phase 2 Objective:** Implement snapshot format validation per backend contract (schemaVersion: 10) with comprehensive logging.

## Testing Overview

Phase 2 validation occurs at two stages:
1. **Extraction Phase** (reader.py): Convert addon SavedVariables to API-compliant snapshots
2. **Upload Phase** (xpgoldtracker_engine.py): Validate snapshots before POSTing to backend

### Schema Contract Requirements

The backend expects snapshots with **exactly** this structure:

```json
{
  "characterId": "uuid-from-backend",
  "capturedAt": 1703203200,
  "schemaVersion": 10,
  "locale": "deDE",
  "level": 70,
  "totals": {
    "xp": 1000000,
    "kills": 500,
    "moneyCopper": 50000000,
    "moneySpentCopper": 10000000,
    "itemLootCount": 1000,
    "itemValueCopper": 100000000,
    "xpThisLevel": 500000,
    "startingLevel": 1,
    "xpPausedSeconds": 0,
    "goldPausedSeconds": 0,
    "xpIncomplete": false,
    "goldSessionStopped": false,
    "startedAt": 1700000000,
    "goldStartedAt": 1700000000,
    "itemHoldings": {
      "12345": {
        "count": 5,
        "unitPrice": 1000,
        "vendorPrice": 500,
        "quality": 3,
        "priceKnown": true
      }
    },
    "zones": {
      "1": {
        "name": "Zone Name",
        "xp": 50000,
        "kills": 25,
        "moneyCopper": 2500000,
        "moneySpentCopper": 500000,
        "itemLootCount": 50,
        "itemValueCopper": 5000000,
        "seconds": 3600
      }
    }
  },
  "session": {
    "xp": 100000,
    "kills": 50,
    "moneyCopper": 5000000,
    "moneySpentCopper": 1000000,
    "itemLootCount": 100,
    "itemValueCopper": 10000000,
    "xpThisLevel": 50000,
    "startingLevel": 70,
    "xpPausedSeconds": 0,
    "goldPausedSeconds": 0,
    "xpIncomplete": false,
    "goldSessionStopped": false,
    "startedAt": 1703000000,
    "goldStartedAt": 1703000000,
    "itemHoldings": {},
    "zones": {}
  },
  "played": {
    "totalSeconds": 86400,
    "levelSeconds": 3600,
    "level": 70,
    "receivedAt": 1703203200
  }
}
```

**Critical Rules:**
- `schemaVersion` MUST be exactly `10` (never 1, never 11)
- `characterId` set by engine from backend UUID (not addon GUID)
- `capturedAt` must be Unix seconds (not milliseconds, not regenerated per request)
- `locale` required: must be one of 12 supported codes (deDE, enUS, etc.) — NOT invented
- 6 counters REQUIRED in both `totals` and `session`: xp, kills, moneyCopper, moneySpentCopper, itemLootCount, itemValueCopper
- `priceKnown` flag: if `false`, `unitPrice` and `vendorPrice` must be `0`
- Max 500 items in `itemHoldings`, max 501 zones per stats
- Missing required data → reject snapshot, log error, don't send to backend

---

## Manual Test Procedures

### Setup: Standalone Test Installation

**Prerequisites:**
- Separate WoW installation (not production)
- XPGoldTracker addon installed with test data
- Sync Tool pointed to test installation
- Backend running in test mode
- Valid device token and account credentials

**Test Data Creation:**
```
1. Start WoW in test installation
2. Create test character(s) or use existing
3. Play for 10-15 minutes to generate XP/gold/item data
4. Confirm XPGoldTracker tracks data:
   /xpgoldtracker info
   - Should show session XP, kills, money earned
5. Check SavedVariables for realistic data:
   WTF/Account/*/SavedVariables/XPGoldTracker.lua
   - Look for: chars.{GUID}.totals, chars.{GUID}.session
   - Verify item holdings and zone breakdowns exist
```

---

## Test Scenario 1: Valid Snapshot Extraction

**Objective:** Verify Phase 2a-2h extraction with valid addon data

**Setup:**
- Create character with 2+ hours play time
- Verify addon data includes: totals, session, itemHoldings, zones
- Language configured as "en" (English)

**Test Steps:**

1. **Enable Debug Logging**
   ```powershell
   # Modify config to include language
   $config = Get-Content config.json | ConvertFrom-Json
   $config.language = "en"
   $config | ConvertTo-Json | Set-Content config.json
   ```

2. **Run Sync**
   ```powershell
   # Start sync tool
   python -m rh_wow_forever_sync
   
   # Trigger manual sync for XPGoldTracker
   # UI: Sync Now button or CLI equivalent
   ```

3. **Verify Logs**
   - Look for lines with `[XP]` prefix in sync.log
   - Expected output:
     ```
     [XP] Phase 2a: Validating schemaVersion...
     [XP] Phase 2b: Validating character metadata...
     [XP] Phase 2c: Locale mapping: language=en → locale=enUS
     [XP] Phase 2d: Captured timestamp: 1703203200 (Unix seconds)
     [XP] Phase 2e: Validating totals...
     [XP] Phase 2f: Validating session...
     [XP] Phase 2g: Extract totals with validation...
     [XP] Phase 2h: Extract session with validation...
     [XP] Extracted snapshot: CharName (GUID=xyz, schema=10, locale=enUS, capturedAt=1703203200)
     [XP] Snapshot: CharName (UUID=abc-123, GUID=xyz, schema=10, locale=enUS, capturedAt=1703203200)
     ```

4. **Verify Upload Response**
   - Expected: HTTP 201 or 200 success
   - Logs should show: `[XP] Upload response: {...}`
   - Database should mark snapshot as "uploaded" (status=UPLOADED)

5. **Verify Snapshot in DB**
   ```sql
   SELECT snapshot_json FROM xpgoldtracker_outbox 
   WHERE status = 'UPLOADED' 
   ORDER BY created_at DESC LIMIT 1;
   ```
   - Parse JSON and verify:
     - `schemaVersion` = 10 ✓
     - `locale` = "enUS" ✓
     - `capturedAt` = Unix seconds (13 digits, e.g., 1703203200) ✓
     - `totals.xp` > 0 ✓
     - `session.kills` > 0 ✓
     - All 6 counters present ✓

---

## Test Scenario 2: Locale Mapping (Language Config)

**Objective:** Verify language → locale mapping works for all supported locales

**Setup:**
- Same character as Scenario 1
- Multiple test runs with different language configs

**Supported Locale Mappings:**
```
de → deDE   (German)
en → enUS   (English US)
es → esES   (Spanish)
fr → frFR   (French)
it → itIT   (Italian)
pt → ptBR   (Portuguese Brazilian)
ru → ruRU   (Russian)
ko → koKR   (Korean)
zh → zhCN   (Chinese Simplified)
ja → jaJP   (Japanese)
```

**Test Steps:**

1. **For each locale:**
   ```powershell
   # Update config
   $config.language = "de"
   $config | ConvertTo-Json | Set-Content config.json
   
   # Run sync
   python -m rh_wow_forever_sync
   # Trigger manual sync
   
   # Check logs
   Get-Content sync.log | Select-String "\[XP\] Locale mapping"
   # Expected: "language=de → locale=deDE"
   
   # Verify in uploaded snapshot
   $snapshot = (Get-Content sync.log | Select-String "Snapshot extracted" | Select-Object -Last 1)
   # Expected: Contains "locale=deDE"
   ```

2. **Verify All 10 Locales**
   - Each should map correctly without errors
   - Each snapshot uploaded should have correct locale
   - No "Unsupported language" errors in logs

3. **Test Invalid Language**
   ```powershell
   $config.language = "xx"  # Invalid
   $config | ConvertTo-Json | Set-Content config.json
   
   # Run sync - should fail with error
   # Expected log: "[XP] Character ...: Unsupported language 'xx'"
   # Expected: Snapshot NOT uploaded
   ```

---

## Test Scenario 3: capturedAt Timestamp Validation

**Objective:** Verify timestamps are Unix seconds and stable per sync run

**Setup:**
- Multiple characters (2+) in same sync run
- Clear outbox/database before testing

**Test Steps:**

1. **Record Timestamp Before Sync**
   ```powershell
   $before = [int](Get-Date -UFormat %s)
   ```

2. **Run Sync**
   ```powershell
   # Start sync
   python -m rh_wow_forever_sync
   # Trigger manual sync
   ```

3. **Record Timestamp After Sync**
   ```powershell
   $after = [int](Get-Date -UFormat %s)
   ```

4. **Verify All Snapshots Have Same capturedAt**
   ```sql
   SELECT character_name, snapshot_json FROM xpgoldtracker_outbox 
   WHERE status = 'UPLOADED' 
   AND created_at > datetime('now', '-5 minutes')
   ORDER BY created_at DESC;
   ```
   
   - Extract `capturedAt` from each JSON
   - All should be IDENTICAL (same Unix timestamp)
   - Timestamp should be between $before and $after (± 1 second tolerance)
   - Should be 10-digit number (Unix seconds, not milliseconds)
   - Example valid: 1703203200 (Dec 22, 2023)

5. **Verify Timestamp Format**
   - Not milliseconds (would be 13 digits)
   - Not microseconds (would be 16 digits)
   - Convert and verify: `1703203200 = 2023-12-22 10:00:00 UTC`

---

## Test Scenario 4: priceKnown Flag Support

**Objective:** Verify unknown prices are set to 0

**Setup:**
- Addon data with mixed priceKnown values
- Some items with `priceKnown = true`
- Some items with `priceKnown = false` (or missing, defaults to true)

**Manual Setup (if needed):**
```lua
-- In WoW console, modify SavedVariables directly (careful!)
-- Find item with priceKnown = false
-- Verify unitPrice and vendorPrice → should be 0 in snapshot
```

**Test Steps:**

1. **Inspect Addon SavedVariables**
   ```powershell
   Get-Content "WTF/Account/*/SavedVariables/XPGoldTracker.lua" -Raw | Select-String "priceKnown"
   ```

2. **Run Sync and Extract Snapshot**
   ```powershell
   # Trigger sync
   python -m rh_wow_forever_sync
   ```

3. **Verify priceKnown Handling**
   ```sql
   SELECT snapshot_json FROM xpgoldtracker_outbox 
   WHERE status = 'UPLOADED' 
   ORDER BY created_at DESC LIMIT 1;
   ```
   
   - Parse JSON → `totals.itemHoldings` or `session.itemHoldings`
   - For each item with `priceKnown = false`:
     - Verify `unitPrice = 0` ✓
     - Verify `vendorPrice = 0` ✓
   - For items with `priceKnown = true`:
     - `unitPrice` and `vendorPrice` should be original values (> 0 if known)

4. **Check Logs**
   - Look for items with priceKnown=false
   - Expected: `[XP] ... item holdings (max 500)`

---

## Test Scenario 5: Required Fields Validation

**Objective:** Verify all 6 required counters are present

**Setup:**
- Normal character data (from Scenario 1)
- **Do not modify SavedVariables manually** (we just verify extraction)

**Test Steps:**

1. **Run Sync**
   ```powershell
   python -m rh_wow_forever_sync
   ```

2. **Extract and Parse Uploaded Snapshot**
   ```powershell
   # Get latest snapshot from database
   $latest = Get-Content sync.log | Select-String "Snapshot:" | Select-Object -Last 1
   # Should show: "Snapshot: CharName (UUID=xyz, schema=10, locale=...)"
   ```

3. **Verify All 6 Counters in totals**
   ```json
   {
     "xp": 1000000,          // ✓ Present
     "kills": 500,           // ✓ Present
     "moneyCopper": 50000000,     // ✓ Present
     "moneySpentCopper": 10000000,// ✓ Present
     "itemLootCount": 1000,  // ✓ Present
     "itemValueCopper": 100000000 // ✓ Present
   }
   ```

4. **Verify All 6 Counters in session**
   - Same 6 required counters must exist
   - Should have smaller values than totals (cumulative vs session)

5. **Check Error Handling**
   - If any counter missing, snapshot should NOT be uploaded
   - Logs should show: `[XP] Character ...: Missing required fields: [...]`
   - Database status should be "ERROR" or "PENDING" (not UPLOADED)

---

## Test Scenario 6: Max Limits (Items and Zones)

**Objective:** Verify max 500 items, max 501 zones enforcement

**Setup:**
- Addon with many item holdings and zones (or manually check limits in logs)

**Test Steps:**

1. **Run Sync and Check Logs**
   ```powershell
   # Look for item/zone counts
   Get-Content sync.log | Select-String "item holdings" | Select-Object -Last 1
   Get-Content sync.log | Select-String "zones" | Select-Object -Last 1
   ```

2. **Verify Counts**
   - Expected: `[XP] totals: N item holdings (max 500)` where N ≤ 500
   - Expected: `[XP] totals: M zones (max 501)` where M ≤ 501
   - Expected: `[XP] session: ...` with same limits

3. **If Addon Has > 500 Items or > 501 Zones**
   - Snapshot should still be valid (older items/zones truncated)
   - Logs should show truncation: `... [:500]` or `... [:501]`

4. **Verify Snapshot Validity**
   - Snapshot should still upload successfully
   - Database should mark as UPLOADED
   - No errors about limits

---

## Test Scenario 7: Error Handling - Invalid Language

**Objective:** Verify error handling for unsupported language

**Setup:**
- Config with invalid language (e.g., "xx", "invalid")

**Test Steps:**

1. **Set Invalid Language**
   ```powershell
   $config.language = "xx"
   $config | ConvertTo-Json | Set-Content config.json
   ```

2. **Run Sync**
   ```powershell
   python -m rh_wow_forever_sync
   ```

3. **Verify Error Handling**
   - Logs should show: `[XP] Character ...: Unsupported language 'xx' (supported: [...])`
   - Snapshot should NOT be uploaded
   - Outbox should mark entry as ERROR or PENDING
   - Sync should NOT crash (graceful error handling)

4. **Verify Supported Languages Listed**
   - Error message should list all 10 supported language codes
   - User can fix by using one of the listed codes

---

## Test Scenario 8: Error Handling - Missing Required Data

**Objective:** Verify rejection of incomplete snapshots

**Setup:**
- Examine logs for missing data scenarios (or manually test if possible)

**Test Steps:**

1. **Missing totals**
   - Expected: `[XP] Character ...: Missing totals`
   - Snapshot NOT uploaded

2. **Missing session**
   - Expected: `[XP] Character ...: Missing session`
   - Snapshot NOT uploaded

3. **Missing required counter (e.g., xp)**
   - Expected: `[XP] totals: Invalid xp=...`
   - Snapshot NOT uploaded

4. **Invalid capturedAt**
   - Expected: `[XP] Character ...: Invalid capturedAt=...`
   - Snapshot NOT uploaded

5. **Verify Logs Contain Actionable Messages**
   - Each error should indicate: what failed, why, what character
   - Examples:
     - `[XP] Character Foggy: Missing totals`
     - `[XP] totals: Invalid xp=None`
     - `[XP] Character ...: Unsupported language 'xx'`

---

## Test Scenario 9: Upload Phase Validation (Before POST)

**Objective:** Verify engine-level snapshot validation before POST

**Setup:**
- Run sync that uploads multiple characters
- Monitor sync.log for upload phase

**Test Steps:**

1. **Start Sync**
   ```powershell
   python -m rh_wow_forever_sync
   # Trigger manual sync
   ```

2. **Monitor Upload Logs**
   ```powershell
   Get-Content -Wait sync.log | Select-String "\[XP\]"
   ```

3. **Verify Pre-Upload Validation**
   - Each character snapshot should log:
     ```
     [XP] Snapshot: CharName (UUID=xyz, GUID=abc, schema=10, locale=enUS, capturedAt=1703203200)
     ```

4. **Verify POST Request**
   - Look for: `[XP] POST {url}, uploading N snapshots`
   - Expected URL format: `.../xpgoldtracker/{connId}/v1/snapshots`
   - N = number of valid snapshots

5. **Verify Response**
   - Look for: `[XP] Upload response: {...}`
   - Should contain success confirmation or error details
   - If 409: Account/device conflict (expected in some test scenarios)
   - If 422: Snapshot schema validation failed (indicates Phase 2 bug)

---

## Test Scenario 10: Multiple Characters

**Objective:** Verify all characters synced with correct UUIDs

**Setup:**
- 2-3 characters on same account
- Each with different play time and stats
- All configured in selected_addons

**Test Steps:**

1. **Verify All Characters in Config**
   ```powershell
   # Config should allow multiple characters
   # Phase 1 already handled GUID → UUID mapping
   ```

2. **Run Sync**
   ```powershell
   python -m rh_wow_forever_sync
   ```

3. **Verify Each Character**
   ```powershell
   # Check logs for each character
   Get-Content sync.log | Select-String "Extracted snapshot"
   # Should show 2-3 lines (one per character)
   
   # Each should have different UUID, same schema, same locale
   ```

4. **Verify Outbox**
   ```sql
   SELECT character_name, character_uuid, snapshot_json 
   FROM xpgoldtracker_outbox 
   WHERE status = 'UPLOADED' 
   ORDER BY created_at DESC LIMIT 3;
   ```
   - Should have 3 rows
   - Each with different UUID
   - Each with valid snapshot JSON
   - Each with schemaVersion=10

---

## Logging Checklist

When running tests, capture these log patterns in `sync.log`:

- [ ] `[XP] Phase 2a: Validating schemaVersion...` — Schema version check started
- [ ] `[XP] Phase 2b: Validating character metadata...` — Metadata validation started
- [ ] `[XP] Phase 2c: Locale mapping: language=de → locale=deDE` — Locale mapped
- [ ] `[XP] Phase 2d: Captured timestamp: 1703203200 (Unix seconds)` — Timestamp validated
- [ ] `[XP] Phase 2e: Validating totals...` — Totals validation started
- [ ] `[XP] Phase 2f: Validating session...` — Session validation started
- [ ] `[XP] Phase 2g: Extract totals with validation...` — Totals extraction
- [ ] `[XP] Phase 2h: Extract session with validation...` — Session extraction
- [ ] `[XP] Extracted snapshot: CharName (...)` — Extraction successful
- [ ] `[XP] Snapshot: CharName (UUID=xyz, schema=10, ...)` — Upload validation passed
- [ ] `[XP] POST {url}, uploading N snapshots` — Upload attempt
- [ ] `[XP] Upload response: {...}` — Upload result

---

## Expected Outcomes

### Success Indicators
1. All snapshots have `schemaVersion: 10` ✓
2. All snapshots have correct `locale` (not invented) ✓
3. `capturedAt` is Unix seconds (10 digits), stable per sync run ✓
4. All 6 counters present in both totals and session ✓
5. `priceKnown` flag handled correctly (prices → 0 if false) ✓
6. Max 500 items, 501 zones enforced ✓
7. Snapshots upload successfully (HTTP 200/201 or 409 from account mismatch) ✓
8. `[XP]` logging shows all 8 phases ✓

### Failure Indicators (Should NOT Occur)
1. ❌ schemaVersion ≠ 10 in uploaded snapshot
2. ❌ locale invented or missing
3. ❌ capturedAt not Unix seconds or regenerated per request
4. ❌ Required counters missing
5. ❌ priceKnown flag ignored (prices > 0 when priceKnown=false)
6. ❌ Items > 500 or zones > 501
7. ❌ HTTP 422 error from backend (schema mismatch)
8. ❌ Sync crashes on invalid data (should log error and skip)

---

## Remaining Limitations (Not in Phase 2 Scope)

1. **capturedAt Synchronization Across Characters**
   - Current: Each character can have different capturedAt if extracted at different times
   - Ideal: All characters in one sync run have same capturedAt
   - Fix: Needs xpgoldtracker_engine.py changes to pass captured_at once per sync

2. **Language Change Mid-Sync**
   - Current: If user changes language config mid-sync, behavior undefined
   - Fix: Needs session-level language caching

3. **Locale Validation Against Addon**
   - Current: Locale mapped from config, not verified against addon locale
   - Fix: Would need addon to store/expose its locale setting

4. **Invalid Snapshot Recovery**
   - Current: If snapshot fails validation, it's skipped and logged
   - Ideal: Provide user-facing error message in UI with specific fix instructions
   - Fix: Needs UI integration for Phase 2 error reporting

---

## Running Tests in CI/CD (Future)

```bash
# Phase 2 snapshot validation tests
pytest tests/xpgoldtracker/test_snapshot_extraction.py -v
pytest tests/xpgoldtracker/test_snapshot_validation.py -v
pytest tests/xpgoldtracker/test_locale_mapping.py -v

# Integration tests (requires test backend)
pytest tests/xpgoldtracker/test_sync_integration.py -v --backend-url http://localhost:5000
```

---

## Support Notes for Users

**If Snapshots Don't Upload:**
1. Check sync.log for `[XP]` errors
2. Verify language config is supported: de, en, es, fr, it, pt, ru, ko, zh, ja
3. Verify addon has valid data: `/xpgoldtracker info` shows stats
4. Ensure account/device mapping is correct (Phase 1 prerequisite)
5. Report error message from logs with character name

**If Locale is Wrong:**
- Verify config language matches WoW client language setting
- Current mapping: de→deDE, en→enUS, etc.
- If your language not in list, contact support

---

## Sign-Off

Phase 2 is complete when:
- [ ] All 10 test scenarios pass
- [ ] No `[XP]` ERROR logs in sync.log
- [ ] Snapshots upload with HTTP 200/201 or expected 409
- [ ] Database shows schemaVersion=10 in all uploaded snapshots
- [ ] capturedAt timestamps verified as Unix seconds
- [ ] priceKnown flag handling verified
- [ ] Multiple characters upload with correct UUIDs
