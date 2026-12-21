# XPGoldTracker Sync Implementation Plan

## Vertrag-Anforderungen (Backend README)

### Charakterregistrierung
- **POST** `/xpgoldtracker/{connectionId}/v1/characters`
- Erforderliche Felder: `guid` (eindeutig), `name`, `consented: true`
- Optionale Felder: `firstname`, `lastname`, `class`, `level`, `faction`, `race`
- Rückgabe: `{characters:[{guid,uuid,name,...}]}` mit Backend-UUIDs
- **Wichtig**: Fehlende/widersprüchliche GUIDs müssen sichtbar abgelehnt werden
- `identityConflict` im Addon deutet auf Probleme hin → Fehler melden

### Snapshot-Upload
- **POST** `/xpgoldtracker/{connectionId}/v1/snapshots`
- Format: `{requestId:"UUID",snapshots:[{characterId,capturedAt,schemaVersion,locale,level,totals,session,played?}]}`
- Request-UUID muss stabil sein (nicht pro Anfrage neu generiert)
- 1-20 Snapshots pro Request
- Rückgabe: `{snapshots:[{characterId,capturedAt,duplicate}]}`
- Max 1 MiB pro Request, 120 Requests/Device/Minute
- Timestamps sind Unix-Sekunden (nicht ms), nicht in der Zukunft
- `locale` erforderlich (z.B. "deDE", "enUS"), nicht erfunden
- **Wichtig**: Nur bestätigte (duplicate: false) Snapshots als hochgeladen markieren

### Snapshot-Datenschema
- Erforderlich: `characterId`, `capturedAt`, `schemaVersion: 10`, `locale`, `totals`, `session`
- Optional: `level`, `played`, `xpThisLevel`, `startingLevel`, itemHoldings, ...
- **Felder**: 6 Zähler pro Statistikobjekt: `xp`, `kills`, `moneyCopper`, `moneySpentCopper`, `itemLootCount`, `itemValueCopper`
- **Zones**: Nach Zonen-ID, keine Verschachtelung von itemHoldings
- **Preise**: `priceKnown` beachten, unbekannte Preise als `0` übertragen
- **Keine erfundenen Daten**: Wenn Locale/Zeit fehlt → Fehler melden, Snapshot nicht senden

### Error Handling
- 409: `REQUEST_CONFLICT` - Request-UUID mit unterschiedlichem Inhalt
- 422: `VALIDATION_ERROR` - Schema-Fehler, Limits überschritten
- 403: `ADDON_DISABLED` - Addon deaktiviert
- 401: Revoked credentials

### Idempotenz
- Request-UUID muss stabil sein (Character GUID + capturedAt)
- Wiederholbare Uploads mit persistenten Snapshot-Daten
- Alte Warteschlange nicht löschen/umdeuten

## Implementation Requirements

### 1. Charakter-Account-Zuordnung
- Nur Charaktere des ausgewählten WoW-Kontos übertragen
- Account aus Config auslesen
- GUIDs validieren

### 2. Backend-Character-UUIDs verwenden
- Nach POST `/characters` die `uuid` Felder speichern
- Für Snapshots `characterId: uuid` verwenden (nicht GUID)

### 3. Snapshot-Format-Validierung
- Locale erforderlich, nicht erfunden
- capturedAt erforderlich und stabil
- Alle 6 Zähler in totals/session/zones
- Max 500 itemHoldings, Max 501 zones
- priceKnown beachten

### 4. Persistent Outbox
- Request-UUID stabil: `hash(characterId + capturedAt)`
- Snapshot-JSON dauerhaft speichern
- Nur bestätigte (duplicate: false) als hochgeladen markieren

### 5. Fehlerbehandlung
- 409 REQUEST_CONFLICT: Retry mit gleicher UUID
- 422 VALIDATION_ERROR: Unterschiedliche Behandlung (ggf. zu klein für Request)
- Fehler dem Benutzer sichtbar anzeigen
- Logs mit Request/Response Details

### 6. Wiederholbarkeit
- Alte Warteschlange nicht ändern
- Nur bestätigte Snapshots löschen (dupicate: false)
- Failed/Pending bewahren

## Files to Modify

1. **xpgoldtracker_engine.py**
   - Charakter-Registrierung mit Account-Validierung
   - UUID-Speicherung nach Registration
   - Snapshot-Format-Validierung
   - Lokalisierung prüfen
   - Fehlerbehandlung nach Vertrag
   - Request-UUID stabil machen
   - Duplicate-Handling

2. **reader.py**
   - Locale aus SavedVariables extrahieren
   - Prüfung auf erforderliche Daten
   - Bessere Fehlerausgabe

3. **adapter.py**
   - Ggf. Account-Kontext weitergeben

## Manual Testing Checklist

1. **Configuration & Account**
   - Config mit Account-ID laden
   - Nur Charaktere des Config-Accounts übertragen

2. **Character Registration**
   - Normale Registrierung
   - Konflikt-Handling (identityConflict)
   - UUID-Speicherung prüfen

3. **Snapshot Upload**
   - Locale wird aus SavedVariables gelesen
   - capturedAt bleibt stabil (nicht pro Request neu)
   - Duplicate-Markierung richtig gespeichert
   - 409 REQUEST_CONFLICT wird korrekt behandelt

4. **Error Cases**
   - Fehlende Locale → sichtbarer Fehler, kein Upload
   - Ungültige capturedAt → Fehler
   - 409 Conflict → Retry, nicht Fehler-Loop
   - 422 Validation → aussagekräftige Fehlermeldung

5. **Idempotenz**
   - Restart nach erfolgreichem Upload → kein Reupload
   - Failed Snapshots bleiben in Outbox
   - Duplikate werden erkannt

6. **Logging**
   - Request/Response in sync.log
   - Fehler mit Details
   - Duplicate-Info
