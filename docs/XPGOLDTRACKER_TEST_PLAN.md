# XPGoldTracker Sync - Manueller Test-Plan für Testinstallation

## Vorbereitung

### Hardware/Server Setup
```
1. Separater Webserver (z.B. localhost:8443 oder test-server.de)
2. Separate MySQL-Testdatenbank (nicht Production!)
3. Aktuelle Backend-PHP-Dateien deployed:
   - php/index.php
   - php/xpgoldtracker.php
   - php/connections.php
   - Alle SQL-Migrationen 001-011 angewandt
4. `.htaccess` aktiv (mod_rewrite enabled)
5. HTTPS konfiguriert (self-signed OK für Test)
```

### Addon/Sync-Tool Setup
```
1. XPGoldTracker-Addon im Test-WoW installiert
   - Mindestens 2 verschiedene Charaktere mit Daten
   - Schemaversion 10 (aktuell)
   - Verschiedene Locales testen: de_DE, en_US
2. SyncTool kompiliert mit neuer Implementierung
3. Config mit Test-Account und Connection erstellt
4. Mindestens 1 bestätigte Device-Registrierung
```

## Test 1: Character Registration & UUID Mapping

### Scenario
```
- Addon hat 2 Charaktere:
  Char A: GUID=Player-1-00000001, Name=Testchar1, Level=50
  Char B: GUID=Player-1-00000002, Name=Testchar2, Level=30
- Tool wird gestartet
```

### Prüfschritte

```
[ 1.1 ] Logs prüfen für POST /v1/characters
        Suchen: "POST /xpgoldtracker/[ID]/v1/characters"
        Body sollte enthalten:
        {
          "characters": [
            {"guid": "Player-1-00000001", "name": "Testchar1", 
             "level": 50, "consented": true, ...},
            {"guid": "Player-1-00000002", "name": "Testchar2",
             "level": 30, "consented": true, ...}
          ]
        }

[ 1.2 ] Response-Code prüfen: Sollte 200 sein
        
[ 1.3 ] Response-Body in Logs: sollte UUIDs enthalten
        {
          "characters": [
            {"guid": "Player-1-00000001", "uuid": "11111111-...", "name": "Testchar1"},
            {"guid": "Player-1-00000002", "uuid": "22222222-...", "name": "Testchar2"}
          ]
        }
        
[ 1.4 ] Logs: "Registered 2 characters, received 2 UUIDs"
        
[ 1.5 ] Outbox-Datenbank prüfen (xp_outbox Tabelle):
        SELECT character_guid, character_uuid, status FROM xp_outbox;
        Sollte zeigen:
        | Player-1-00000001 | 11111111-... | pending |
        | Player-1-00000002 | 22222222-... | pending |
        
[ 1.6 ] Nachricht in Tool-UI: Status sollte "uploading..." zeigen
```

### Fehlerfälle

```
[ 1.E1 ] Fehlende UUIDs in Response:
         Logs: "No UUID from backend registration"
         Character wird übersprungen, Fehler angezeigt
         
[ 1.E2 ] 403 ADDON_DISABLED:
         Logs: "403 ADDON_DISABLED"
         Fehler: "XP Tracker addon disabled for this connection"
         
[ 1.E3 ] 401 Unauthorized:
         Logs: "401"
         Fehler: "Device token revoked or invalid"
         
[ 1.E4 ] 422 VALIDATION_ERROR:
         Logs: "422 VALIDATION_ERROR"
         Fehler mit Details aus Backend-Response
```

## Test 2: Snapshot-Format & Schema-Validierung

### Scenario
```
- Nach erfolgreichem Character-Registration
- Snapshots werden extrahiert und hochgeladen
```

### Prüfschritte

```
[ 2.1 ] Logs prüfen für Snapshot-Upload POST /v1/snapshots
        Logs sollten zeigen:
        "Uploading batch 1: 2 snapshots, XXXX bytes"
        
[ 2.2 ] Snapshot-Schema in Logs prüfen:
        - "schemaVersion": 10 (exakt!)
        - "capturedAt": 1740... (Unix-Zeit, 10 Ziffern)
        - "locale": "deDE" oder "enUS" (nicht erfunden!)
        - "characterId": "11111111-..." (UUID, nicht GUID!)
        
[ 2.3 ] Erforderliche Felder vorhanden:
        "totals": { "xp": ..., "kills": ..., "moneyCopper": ..., 
                    "moneySpentCopper": ..., "itemLootCount": ...,
                    "itemValueCopper": ..., "zones": {...} }
        "session": { [gleich wie totals] }
        
[ 2.4 ] Zones-Format prüfen:
        "zones": {
          "unknown": {
            "xp": 120, "kills": 1, "moneyCopper": 300,
            "moneySpentCopper": 0, "itemLootCount": 0,
            "itemValueCopper": 0, "seconds": 300
          },
          "12": {  // Zone-ID
            [gleich wie oben]
          }
        }
        Max. 501 Zones (nicht mehr!)
        
[ 2.5 ] itemHoldings-Format (wenn vorhanden):
        "itemHoldings": {
          "19": {
            "count": 5,
            "unitPrice": 1000,
            "vendorPrice": 500,
            "quality": 2  // Optional
          }
        }
        Max. 500 Items
        
[ 2.6 ] priceKnown beachtet:
        Wenn Item mit priceKnown: false:
        "unitPrice": 0, "vendorPrice": 0
        
[ 2.7 ] Snapshot-Größe prüfen:
        "XXXX bytes" in Logs
        Sollte < 1 MiB sein (Limit ist 1 MiB)
        
[ 2.8 ] Keine verbotenen Felder:
        Snapshot darf nicht enthalten:
        - "character" (Metadaten)
        - "settings"
        - "framePositions"
        - "xpThisLevel" in falschem Format
        Nur in correct nested format
```

### Fehlerfälle

```
[ 2.E1 ] Fehlende Locale in Config:
         Logs: "locale is required"
         Fehler: "Configuration missing: WoW locale required"
         Kein Upload!
         
[ 2.E2 ] Invalid Locale (z.B. "deutsch" statt "deDE"):
         Logs: "mapped_locale = 'deutsch'"
         Tool versucht trotzdem Upload (Validierung ist auf Enum?)
         Backend antwortet 422 für unbekannte Locale
         
[ 2.E3 ] Zu viele Items (>500):
         Logs: "itemHoldings truncated to 500"
         Nur erste 500 im Snapshot
         
[ 2.E4 ] Zu viele Zones (>501):
         Logs: "zones truncated to 501"
         Nur erste 501 im Snapshot
         
[ 2.E5 ] capturedAt in Zukunft (z.B. Systemuhr falsch):
         Backend antwortet 422: "capturedAt in future"
         Tool zeigt Fehler: "Cannot create snapshot"
```

## Test 3: Duplicate Detection & Idempotenz

### Scenario
```
- Erste vollständiger Upload erfolgreich
- Tool wird neugestartet
- Gleiche Snapshots sollten nicht erneut hochgeladen werden
```

### Prüfschritte

```
[ 3.1 ] Nach erstem Upload:
        Logs: "Snapshot for 11111111-... successfully uploaded"
        
[ 3.2 ] Outbox-Status prüfen:
        SELECT status, is_duplicate FROM xp_outbox;
        Sollte zeigen:
        | uploaded | false |
        
[ 3.3 ] Tool neu starten (exit + erneutes Starten)
        
[ 3.4 ] Logs beobachten:
        Logs sollten NICHT zeigen: "Registered 0 characters" oder Upload attempt
        ODER wenn Upload versucht wird, sollte Backend "duplicate: true" retournieren
        
[ 3.5 ] Logs prüfen für Duplicate-Handling:
        "Snapshot for 22222222-... is duplicate"
        Oder: Kein Upload versuch überhaupt
        
[ 3.6 ] Outbox-Status nach 2. Run:
        SELECT status, is_duplicate FROM xp_outbox;
        Sollte NOCH "uploaded" sein (nicht gelöscht!)
        
[ 3.7 ] Fehlgeschlagene Snapshots im Outbox:
        Manuell einen Upload-Fehler simulieren (z.B. API offline)
        SELECT status FROM xp_outbox WHERE status = 'failed';
        Nach Fehler sollte Status noch 'pending' oder 'failed' sein
        Tool versucht beim nächsten Lauf erneut
```

### Idempotenz-Details

```
[ 3.I1 ] Request-UUID bleibt gleich:
         1. Run: request_id = sha1(uuid + capturedAt)
         2. Run: gleiche request_id (wenn gleicher snapshot)
         Logs sollten zeigen: request_id konsistent
         
[ 3.I2 ] capturedAt wird nicht pro Run neu generiert:
         1. Run: capturedAt = 1740000000
         2. Run: capturedAt = 1740000000 (gleich!)
         Logs sollten zeigen: "capturedAt bleibt stabil"
         
[ 3.I3 ] Duplicate-Flag respektiert:
         Backend antwortet:
         {"snapshots": [{
           "characterId": "11111111-...",
           "duplicate": true,
           "capturedAt": 1740000000
         }]}
         Tool zeigt: "is duplicate" in Logs
         Outbox wird NICHT aktualisiert (bleibt uploaded)
```

## Test 4: Account-Zuordnung (Multi-Account-Filter)

### Scenario (fortgeschrittene Tests)
```
- Wenn Multi-Account-Setup möglich:
  Account A hat Char1, Char2
  Account B hat Char3, Char4
- Config mit Account A konfiguriert
```

### Prüfschritte

```
[ 4.1 ] Tool startet mit Account A Config
        
[ 4.2 ] Logs prüfen:
        Nur Charaktere von Account A sollten registriert werden
        "Registered 2 characters..." (Char1, Char2)
        
[ 4.3 ] Character von Account B:
        Logs: "Account mismatch: config=A, character=B"
        Oder: "not_synced": ["Char3", "Char4"]
        
[ 4.4 ] Fehler dem Benutzer sichtbar:
        UI zeigt: "Account mismatch"
        Oder: "2 characters with errors"
```

## Test 5: Fehlerbehandlung (409, 422)

### 409 REQUEST_CONFLICT

```
[ 5.409.1 ] Simuliere 409 (z.B. via Backend-Testcode):
            POST /snapshots mit request_id X und content A
            Response: 409 REQUEST_CONFLICT
            
[ 5.409.2 ] Tool sollte:
            Logs: "409 REQUEST_CONFLICT"
            Retry mit GLEICHER request_id
            
[ 5.409.3 ] Outbox-Status:
            Sollte NICHT zu 'failed' wechseln
            Sollte 'pending' bleiben (für Retry)
            
[ 5.409.4 ] 2. Upload-Versuch:
            Falls 409 bleibt: "retry with same ID"
            Logs sollten zeigen, dass retry versucht wird
```

### 422 VALIDATION_ERROR

```
[ 5.422.1 ] Backend lehnt Batch ab (z.B. zu groß):
            POST /snapshots mit 2 Snapshots, >1 MiB
            Response: 422 VALIDATION_ERROR
            
[ 5.422.2 ] Tool sollte:
            Logs: "422 VALIDATION_ERROR"
            Einzelne Snapshots einzeln versuchen
            
[ 5.422.3 ] Single-Snapshot-Upload:
            Jeder Snapshot einzeln hochladen
            Einige erfolgreich (200), einige 422
            
[ 5.422.4 ] Outbox-Status:
            Erfolgreiche: "uploaded"
            Fehler: "failed" mit last_error
            
[ 5.422.5 ] Benutzer-Feedback:
            UI zeigt: "1 snapshot uploaded, 1 failed: [error details]"
```

## Test 6: Logging & Debuggabilität

### sync.log Prüfung

```
[ 6.1 ] Log-Pfad (z.B. ~/.rhaddonSync/sync.log)
        
[ 6.2 ] Character-Registration-Log:
        ```
        2026-12-22 10:00:00 INFO  Registering 2 XPGoldTracker characters
        2026-12-22 10:00:00 DEBUG POST /xpgoldtracker/.../v1/characters
        2026-12-22 10:00:01 DEBUG Response 200: 2048 bytes
        2026-12-22 10:00:01 INFO  Registered 2 characters, received 2 UUIDs
        ```
        
[ 6.3 ] Snapshot-Upload-Log:
        ```
        2026-12-22 10:00:02 INFO  Extracting snapshots with locale=deDE, capturedAt=1740...
        2026-12-22 10:00:02 DEBUG Snapshot: characterId=11111111-..., capturedAt=1740..., 
                                           schemaVersion=10, locale=deDE
        2026-12-22 10:00:02 DEBUG Uploading batch 1: 2 snapshots, 2048 bytes
        2026-12-22 10:00:03 DEBUG Response 200: {snapshots: [{duplicate: false}, {duplicate: true}]}
        2026-12-22 10:00:03 INFO  Snapshot for 11111111-... successfully uploaded
        2026-12-22 10:00:03 DEBUG Snapshot for 22222222-... is duplicate
        ```
        
[ 6.4 ] Error-Log:
        ```
        2026-12-22 10:00:04 ERROR Snapshot validation failed: locale is required
        2026-12-22 10:00:04 ERROR Character 11111111: Cannot create snapshot: ...
        ```
        
[ 6.5 ] Logs sollte enthalten:
        - Request/Response-Größen
        - HTTP-Codes
        - Duplicate-Status
        - UUID-Zuordnungen
        - Fehler mit Stacktraces
        
[ 6.6 ] Sensible Daten NICHT in Logs:
        - Kein kompletter Snapshot-JSON
        - Kein Token/Bearer
        - Kein Addon-Datenbank-Dump
```

## Test 7: UI/Benutzer-Feedback

### Haupt-Fenster

```
[ 7.1 ] Nach erfolgreicher Sync:
        "XPGoldTracker: 2 snapshots synced" (grün)
        
[ 7.2 ] Mit Duplikaten:
        "XPGoldTracker: 1 uploaded, 1 duplicate" (grün)
        
[ 7.3 ] Mit Fehlern:
        "XPGoldTracker: 1 uploaded, 1 failed: Character error" (rot)
        
[ 7.4 ] Beim Fehler:
        "XPGoldTracker: Character registration failed: 403 ADDON_DISABLED" (rot)
        
[ 7.5 ] Konfiguration fehlend:
        "XPGoldTracker: Configuration missing: WoW locale required" (rot)
```

## Regessions-Tests (Bestehende Funktionalität)

```
[ R.1 ] SagaLog-Sync funktioniert noch:
        "SagaLog: X updates synced"
        
[ R.2 ] Pause/Resume funktioniert noch:
        Tool pausiert XP-Sync korrekt
        
[ R.3 ] Alte queue.sqlite3 bleibt unbeschädigt:
        SagaLog-Daten sind noch vorhanden
        
[ R.4 ] Multi-Addon-Setup funktioniert:
        Wenn SagaLog + XPGoldTracker enabled:
        Beide synchen parallel
```

## Browser-Tests (Optional)

```
[ B.1 ] Web-Interface zeigt XP-Daten:
        Backend-UUIDs sind sichtbar
        Snapshots sind aufgelistet
        
[ B.2 ] Statistiken stimmen überein:
        Totals in Web = letzte hochgeladenen Snapshots
        
[ B.3 ] Delete/Revoke funktioniert:
        Daten können vom Web aus gelöscht werden
        Tool lädt sie nicht erneut hoch
```

## Cleanup nach Tests

```
1. Test-Database mit `DROP DATABASE` löschen
2. Test-Accounts auf Web-Interface löschen
3. Tokens widerrufen
4. Testdaten aus sync.log archivieren (zur Dokumentation)
5. Backup der testdatenbank_backup.sql löschen
```

## Verbleibende Einschränkungen nach Impl.

1. **Keine automatische Wiederherstellung von Kapazitäts-Limits**
   - Wenn 50000 Snapshots pro Character überschritten: 422 mit "capacity_exceeded"
   - Tool kann nicht automatisch alte Snapshots löschen
   - Benutzer muss über Web-Interface archivieren/löschen

2. **Locale-Mapping ist statisch**
   - "de" → "deDE", "en" → "enUS" (fixcodiert)
   - Andere Sprachen (fr, es, etc.) werden unverändert weitergegeben
   - Backend lehnt unbekannte Locales mit 422 ab

3. **Played-Daten optional**
   - Tool lädt sie hoch wenn vorhanden, aber erfordert nicht
   - WoW-Client muss `/played` Kommando ausgeben und speichern

4. **Keine Daten-Sicherung vom Backend**
   - Tool lädt nur hoch, speichert nicht lokal
   - Snapshots sind nur auf dem Server persistent

5. **Account-Wechsel**
   - Config ist auf ein WoW-Account beschränkt
   - Für anderen Account: neue Config erforderlich (neue Device-Registration)

6. **Nachträgliche Snapshot-Änderung**
   - Nach Upload können Snapshots nicht geändert werden
   - Nur neue Snapshots werden akzeptiert
   - Für "Korrektur": Snapshot mit neuer capturedAt senden

7. **WoW-Version-Updates**
   - Bei neuen WoW-Patches: neue Felder in SavedVariables möglich
   - Tool ignoriert unbekannte Felder (wie per Vertrag)
   - Outbox-Schema ist stabil (keine Migrationen bei Addon-Updates)
