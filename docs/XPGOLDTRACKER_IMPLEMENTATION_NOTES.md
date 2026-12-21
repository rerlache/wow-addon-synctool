# XPGoldTracker Sync Implementation - Implementation Notes

## Status quo Analyse

Die aktuelle Implementierung in `xpgoldtracker_engine.py` hat folgende Einschränkungen:

### Implementiert ✓
1. ✓ Charakterregistrierung mit `consented: true`
2. ✓ Request-URLs korrigiert (`/v1/characters`, `/v1/snapshots`)
3. ✓ Basis-Fehlerbehandlung

### Nicht/Unvollständig implementiert ✗

#### 1. Account-Zuordnung
**Problem**: Keine Validierung, dass nur Charaktere des konfigurierten WoW-Kontos übertragen werden.

**Auswirkung**: Falsche Charaktere könnten hochgeladen werden.

**Lösung erforderlich**:
- Account-ID aus Config auslesen (`config["account"]`)
- Beim Character-Extrahieren Account-ID vergleichen
- Nicht übereinstimmende Charaktere verwerfen mit klarem Fehler

**Location**: `xpgoldtracker_engine.py:sync()` - Parameter um `account_id: str` erweitern

#### 2. Backend-Character-UUIDs nicht verwendet
**Problem**: Die POST `/v1/characters` Antwort enthält Backend-UUIDs, aber sie werden nicht gespeichert. 
Snapshots senden immer noch die lokale GUID statt `characterId`.

**Konsequenz**: Der Server lehnt Snapshots ab (409 REQUEST_CONFLICT), da characterId nicht registriert ist.

**Lösung erforderlich**:
- Response der `/v1/characters` POST parsen: `characters: [{guid, uuid, name, ...}]`
- UUID → GUID Mapping speichern (z.B. in Outbox-DB oder Speicher)
- In Snapshots: `characterId: uuid` verwenden (nicht GUID)

**Location**: `xpgoldtracker_engine.py:XPGoldTrackerSyncEngine.sync()` Schritt 1-2

#### 3. Snapshot-Format mangelhaft
**Problem**: Der extrahierte Snapshot wird fast unverändert hochgeladen. Laut Vertrag:

Erforderliche Felder:
- `characterId`: UUID vom Backend
- `capturedAt`: Unix-Zeit (stabil, nicht pro Request neu)
- `schemaVersion: 10` (exakt)
- `locale`: z.B. "deDE", "enUS" (nicht erfunden!)
- `level`: Optional aber bei Verfügbarkeit
- `totals`: mit 6 Zählern + zones
- `session`: mit 6 Zählern + zones

Verboten:
- `character` Metadaten (nicht im Snapshot)
- `settings`, `framePositions` etc.
- Unbekannte Felder

**Problem Details**:
- `extract_xp_snapshot()` kopiert Daten direkt, validiert aber nicht auf Vertrag
- Locale wird nicht extrahiert
- capturedAt wird nicht generiert (sollte beim Extrahieren sein)
- schemaVersion wird nicht normalisiert

**Lösung erforderlich**:
- `reader.py:extract_xp_snapshot()` erweitern
- Locale aus SavedVariables auslesen (oder Config)
- capturedAt = jetzt (Unix-Sekunden)
- Nur Vertrags-Felder in Snapshot
- Validierung: Alle erforderlichen Felder vorhanden?

**Location**: `reader.py:extract_xp_snapshot()`

#### 4. Fehlende/widersprüchliche GUIDs nicht sichtbar
**Problem**: Wenn `identityConflict` oder Fehler bei der GUID-Validierung auftreten, 
werden sie nur in Logs geschrieben, nicht dem Benutzer sichtbar.

**Lösung erforderlich**:
- Fehler in `result["errors"]` sammeln
- UI zeigt diese Fehler an
- Charaktere mit Problemen komplett ausschließen

**Location**: `adapter.py:extract_characters()` und `xpgoldtracker_engine.py`

#### 5. Locale-Handling
**Problem**: Der Vertrag verlangt `locale` z.B. "deDE", aber SavedVariables enthält das nicht direkt.

**Lösung**:
- Aus der Config auslesen: `config["language"]`
- Mapping: "de" → "deDE", "en" → "enUS"
- Wenn nicht verfügbar: Fehler melden, Snapshot nicht senden

**Location**: `xpgoldtracker_engine.py` oder `reader.py`

#### 6. priceKnown nicht beachtet
**Problem**: Der Vertrag sagt: "unbekannte Händlerpreise als 0 übertragen; priceKnown beachten".
Aktuell werden Preise blind kopiert.

**Lösung**:
- In `reader.py`: Wenn `priceKnown` false ist → Preise auf 0 setzen
- Oder: `priceKnown` Flag im Snapshot mitgeben

**Location**: `reader.py:extract_xp_snapshot()`

#### 7. Request-UUID nicht stabil
**Problem**: Der Vertrag verlangt stabile Request-UUIDs für Idempotenz:
"Natural identity is the character and capture time"

Aktuell wird `_generate_request_id()` basierend auf capturedAt generiert, aber:
- capturedAt wird nicht stabil gespeichert
- Request-UUID ändert sich bei jedem Retry

**Lösung**:
- Request-UUID = hash(characterId + capturedAt)
- Mit capturedAt UND UUID speichern
- Beim Retry: gleiche UUID verwenden

**Location**: `xpgoldtracker_engine.py:XPGoldTrackerSyncEngine._sync_addon()` 
und Outbox-Schema anpassen

#### 8. Duplicate-Handling
**Problem**: Der Server antwortet mit `{snapshots: [{characterId, capturedAt, duplicate: true|false}]}`.
Nur Snapshots mit `duplicate: false` sollten als "hochgeladen" markiert werden.

**Lösung**:
- Response parsen und pro Snapshot prüfen
- Nur `duplicate: false` → `mark_uploaded()`
- `duplicate: true` → Logging, aber nicht als Fehler behandeln

**Location**: `xpgoldtracker_engine.py:XPGoldTrackerSyncEngine.sync()` Schritt 5

#### 9. API-Fehler nicht nach Vertrag behandelt
**Problem**: 409 REQUEST_CONFLICT und 422 VALIDATION_ERROR werden nicht unterschieden.

**Lösung**:
- 409: Request-UUID wiederverwenden (Retry mit gleicher UUID)
- 422: Snapshot-Schema überprüfen, ggf. kleinere Batches
- Beide: Aussagekräftige Fehlermeldung

**Location**: `xpgoldtracker_engine.py`

#### 10. Alte Warteschlange nicht geschützt
**Problem**: Der Vertrag sagt: "Vorhandene Warteschlangendaten nicht löschen oder 
stillschweigend umdeuten".

**Lösung**:
- `cleanup_old_records()` nur auf bestätigte Snapshots (dupicate: false) anwenden
- Alte Schema-Versionen nicht ändern

**Location**: `xpgoldtracker_engine.py:XPGoldTrackerOutbox`

## Implementation Roadmap

### Phase 1: Account & UUID Handling (kritisch)
1. `sync()` mit `account_id` Parameter
2. Character-Extrahieren filtern nach Account
3. Backend-UUID speichern und verwenden
4. Response-Parsing für UUIDs

### Phase 2: Snapshot-Format (kritisch)
1. `extract_xp_snapshot()` Validierung erweitern
2. Locale-Handling
3. capturedAt stabil generieren
4. schemaVersion: 10 erzwingen

### Phase 3: Fehlerbehandlung (kritisch)
1. Duplicate-Handling in Responses
2. 409/422 Unterscheidung
3. Fehler dem Benutzer sichtbar

### Phase 4: Vertrags-Compliance (wichtig)
1. priceKnown beachten
2. Request-UUID stabil
3. GUID-Konflikt-Handling
4. Alte Warteschlange schützen

## Code-Struktur der Lösung

### Outbox-Schema erweiterungen
```sql
-- Zusätzliche Spalten:
-- character_uuid TEXT  -- Backend-UUID
-- captured_at INTEGER  -- Unix-Sekunden (stabil)
-- request_uuid TEXT    -- stabil für Idempotenz
-- duplicate_seen BOOLEAN DEFAULT false
-- last_response_code INTEGER
```

### Response-Objekt erweitern
```python
result = {
    "addon": "xpgoldtracker",
    "connection_id": connection_id,
    "account_id": account_id,
    "uploaded": 0,
    "failed": 0,
    "duplicates": 0,  # Neu: Duplikate zählen
    "errors": [],
    "character_errors": {},  # Neu: Fehler pro Character
    "not_synced": [],
}
```

### Character-Registration Response Parsing
```python
# POST /v1/characters response:
{
    "characters": [
        {
            "guid": "Player-1-00000001",
            "uuid": "11111111-1111-4111-8111-111111111111",
            "name": "Testchar",
            ...
        }
    ]
}
# Speichern: guid → uuid mapping in Outbox/Memory
```

## Manuelle Prüfschritte für Testinstallation

### Setup
```
1. Separater Web-Server mit Test-Datenbank
2. Aktuelle Backend-PHP-Dateien deployed
3. Test-Account mit WoW Forever connection
4. Test-Addon installiert mit mehreren Charakteren
5. Verschiedene Sprach-Einstellungen testen (de, en)
```

### Test 1: Character Registration
```
[ ] Tool starten mit Test-Addon
[ ] Log prüfen: "Reported N characters to backend"
[ ] Backend-Response ist korrekt (uuid zurück)
[ ] Verschiedene Locale-Einstellungen testen
[ ] Fehlende GUIDs werden abgelehnt
[ ] identityConflict wird erkannt und gemeldet
```

### Test 2: Snapshot-Format
```
[ ] sync.log: Snapshot hat schemaVersion: 10
[ ] capturedAt ist Unix-Zeit (z.B. 1740000300)
[ ] locale ist "deDE" oder "enUS" (nicht erfunden)
[ ] Alle 6 Zähler in totals.zones vorhanden
[ ] character-Metadaten sind NICHT im Snapshot
[ ] itemHoldings max 500 Einträge
[ ] zones max 501 Einträge
```

### Test 3: Duplicate & Idempotenz
```
[ ] Nach erfolgreichem Upload: Restart
[ ] Gleicher Snapshot wird NICHT erneut hochgeladen
[ ] dupicate: true in Response wird erkannt
[ ] request_id bleibt gleich bei Retry
[ ] Logs zeigen "duplicate" Status
```

### Test 4: Error Handling
```
[ ] Fehlende Locale: sichtbarer Fehler, kein Upload
[ ] 409 REQUEST_CONFLICT: Retry, nicht Fehler-Loop
[ ] 422 VALIDATION_ERROR: aussagekräftige Fehlermeldung
[ ] 403 ADDON_DISABLED: "XP Tracker deaktiviert" Meldung
[ ] Fehlgeschlagene Snapshots bleiben in Outbox
[ ] UI zeigt Character-spezifische Fehler
```

### Test 5: Account-Zuordnung
```
[ ] Config mit Account A
[ ] Charaktere von Account A: hochgeladen
[ ] Charaktere von Account B (falls möglich): nicht hochgeladen
[ ] Error: "Account mismatch" für Account B
```

### Test 6: Request Limits
```
[ ] > 20 Snapshots pro Batch: aufteilen
[ ] Request > 1 MiB: zu klein machen
[ ] 120 Requests/min Limit: Verhalten bei Überschreitung
```

### Test 7: Logging
```
[ ] sync.log enthält:
    - Character UUIDs (nicht nur GUID)
    - Request/Response Größe
    - duplicate: true/false Status
    - Fehler mit Details
    - Retry-Versuche
```

## Verbleibende Einschränkungen (nach vollständiger Impl.)

1. **Lokale Zeitzonen**: Der Vertrag verwendet UTC Unix-Zeit. Lokale Zeitangaben im Addon (z.B. pausedAt) sollten korrekt konvertiert sein.

2. **WoW-Spielzeit**: Das `/played` Kommando muss manuell im Addon eingegeben werden. Das Tool lädt diese Daten hoch, wenn vorhanden.

3. **Preis-Quellen**: Das Addon kann verschiedene Preisquellen nutzen. Das Tool überträgt sie als-ist. Unbekannte Preise (priceKnown: false) werden auf 0 gesetzt.

4. **Nachträgliche Änderungen**: Nach Upload können Snapshots nicht mehr geändert werden. Nur neue Snapshots werden akzeptiert.

5. **Datenlöschung**: Der Browser (web-interface) kann Daten löschen. Das Sync-Tool kann nur hochladen, nicht löschen.

6. **WoW-Updates**: Neue WoW-Patches könnten neue Felder in den SavedVariables einführen. Das Tool ignoriert unbekannte Felder (wie per Vertrag).

7. **Konto-Wechsel**: Der Vertrag ermöglicht einen Connection mit mehreren WoW-Konten, aber das Sync-Tool uploadet immer nur die Kontos aus der aktuellen Config.

## Abhängigkeiten

- Backend muss XPGoldTracker-Routes unterstützen (Zeile 251 PHP)
- Database Schema muss `011_xpgoldtracker.sql` applied haben
- WoW Forever Server müssen Locales unterstützen (deDE, enUS, etc.)
- Addon muss schemaVersion 10 SavedVariables schreiben

## Nächste Schritte

1. Implementieren Sie die Phasen 1-3 in dieser Reihenfolge
2. Jede Phase mit manuellen Tests überprüfen
3. Keine automatisierten Tests (wie angefordert)
4. Commits dokumentieren welche Vertrag-Anforderungen erfüllt sind
