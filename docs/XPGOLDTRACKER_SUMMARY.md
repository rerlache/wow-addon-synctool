# XPGoldTracker Sync Implementation - Zusammenfassung & Roadmap

## Übersicht

Die XPGoldTracker-Sync-Integration im SyncTool ist **teilweise implementiert**. Diese Dokumentation beschreibt:

1. ✓ **Was bereits funktioniert** (Grund-Implementation)
2. ✗ **Was noch fehlt** (auf Vertrag nicht erfüllt)
3. 📋 **Konkrete Code-Änderungen** (bereit zum Implementieren)
4. 🧪 **Manuelle Test-Schritte** (ohne Automatisierung)

**Keine automatisierten Tests oder Builds** wurden ausgeführt (wie angefordert).

---

## Status quo - Bereits Implementiert

### ✓ Grund-Struktur
- Character-Extrahierung aus XPGoldTracker SavedVariables
- POST `/v1/characters` - Charakterregistrierung
- POST `/v1/snapshots` - Snapshot-Upload
- Basis-Fehlerbehandlung

### ✓ Konsented-Flag
- `consented: true` wird bei Character-Registrierung gesetzt
- Addon-GUID-Validierung vorhanden

### ✓ Anfangs-Implementierung der Engines
- `XPGoldTrackerSyncEngine` existiert
- `XPGoldTrackerOutbox` Datenbank existiert
- MultiAddonSyncOrchestrator integriert

---

## Status quo - Lücken (Vertrag nicht erfüllt)

### ✗ 1. Backend-Character-UUIDs nicht verwendet
**Problem**: Character-Registrierung erfolgt, aber UUIDs werden nicht gespeichert/verwendet.
**Folge**: Snapshots senden GUID statt `characterId: UUID` → 409 Conflict
**Lösung**: Response parsen, UUID speichern, in Snapshots verwenden

### ✗ 2. Snapshot-Format mangelhaft  
**Problem**: Snapshot wird fast unverändert aus SavedVariables hochgeladen.
**Vertrag verlangt**:
- Exakt `schemaVersion: 10`
- Locale z.B. "deDE" (nicht erfunden!)
- characterId (UUID, nicht GUID)
- capturedAt (Unix-Zeit, stabil)
- Nur 6 Zähler pro Statistikobjekt
- Max. 500 itemHoldings, Max. 501 zones
- priceKnown beachten

**Lösung**: `extract_xp_snapshot()` erweitern, Validierung hinzufügen

### ✗ 3. Account-Zuordnung fehlt
**Problem**: Keine Validierung, dass nur Charaktere des konfigurierten WoW-Accounts übertragen werden.
**Lösung**: Account-ID aus Config auslesen, Characters filtern

### ✗ 4. Duplicate-Handling fehlt
**Problem**: Backend antwortet mit `duplicate: true|false`, wird ignoriert.
**Lösung**: Response parsen, nur `duplicate: false` als "uploaded" markieren

### ✗ 5. Request-UUID nicht stabil
**Problem**: Jeder Request generiert neue UUID, Idempotenz nicht gewährleistet.
**Lösung**: Request-UUID = hash(characterId + capturedAt), persistent speichern

### ✗ 6. Fehler-Handling unvollständig
**Problem**: 409 REQUEST_CONFLICT und 422 VALIDATION_ERROR nicht unterschieden.
**Lösung**: Unterschiedliche Behandlung, aussagekräftige Fehlermeldungen

### ✗ 7. GUID-Konflikt-Handling
**Problem**: `identityConflict` Addon-Flag wird nicht sichtbar gemacht.
**Lösung**: Fehler dem Benutzer anzeigen, Charaktere ausschließen

### ✗ 8. Locale-Handling
**Problem**: Locale wird nicht aus SavedVariables/Config gelesen.
**Lösung**: Aus Config (`language` → "de"/"en" → "deDE"/"enUS")

### ✗ 9. priceKnown nicht beachtet
**Problem**: Addon-Flag `priceKnown` wird ignoriert.
**Lösung**: Wenn `false` → Preise auf 0 setzen

### ✗ 10. Alte Warteschlange nicht geschützt
**Problem**: `cleanup_old_records()` könnte Daten stillschweigend ändern.
**Lösung**: Nur bestätigte (duplicate: false) Snapshots löschen

---

## Implementierungs-Roadmap

### Phase 1: Account & UUID Handling (KRITISCH)

**Dateien**: `xpgoldtracker_engine.py`, `multi_addon.py`

**Anforderungen**:
1. `sync()` akzeptiert `account_id` und `locale` Parameter
2. Character-Registrierung filtert nach Account
3. Response von `/v1/characters` parsen
4. GUID → UUID Mapping speichern/verwenden
5. Snapshots mit `characterId: uuid` (nicht GUID!)

**Expected Time**: 2-3 Stunden

**Test**: 
- Manuell: Character-Registrierung prüfen → UUIDs in Logs/Outbox
- Logs zeigen `characterId: 11111111-...` in Snapshots

---

### Phase 2: Snapshot-Format & Validierung (KRITISCH)

**Dateien**: `reader.py`, `xpgoldtracker_engine.py`

**Anforderungen**:
1. `extract_xp_snapshot()` Validierung erweitern
2. Locale-Parameter übergeben und validieren
3. capturedAt stabil generieren (Unix-Sekunden)
4. schemaVersion: 10 erzwingen
5. 6 Zähler pro Statistikobjekt prüfen
6. Max. 500 itemHoldings, 501 zones
7. priceKnown beachten (Preise auf 0 wenn false)
8. Keine verbotenen Felder

**Expected Time**: 3-4 Stunden

**Test**:
- Manuell: sync.log prüfen → schemaVersion: 10, locale: deDE, capturedAt Unix-Zeit
- Request-Größe < 1 MiB

---

### Phase 3: Duplicate-Handling & Error-Response (KRITISCH)

**Dateien**: `xpgoldtracker_engine.py`

**Anforderungen**:
1. Upload-Response parsen
2. Duplicate-Flag respektieren
3. 409 REQUEST_CONFLICT: Retry mit gleicher UUID
4. 422 VALIDATION_ERROR: Einzelne Snapshots versuchen
5. Fehlermeldungen dem Benutzer sichtbar

**Expected Time**: 2-3 Stunden

**Test**:
- Manuell: Restart nach Upload → kein Reupload
- Backend-Simulation 409 → Tool retry, nicht Fehler-Loop
- UI zeigt Fehlermeldungen

---

### Phase 4: Vertrags-Compliance Details (WICHTIG)

**Dateien**: `adapter.py`, `xpgoldtracker_engine.py`

**Anforderungen**:
1. GUID-Konflikt-Handling (identityConflict)
2. Request-UUID stabil (hash + persistent)
3. Alte Warteschlange schützen
4. Locale-Mapping (de → deDE)
5. Character-spezifische Fehler anzeigen

**Expected Time**: 2-3 Stunden

**Test**:
- Manuell: Test-Plan Phase 4-6 durchlaufen

---

## Dateien zum Modifizieren

| Datei | Änderungen | Priorität |
|-------|-----------|-----------|
| `xpgoldtracker_engine.py` | UUID-Handling, Duplicate-Handling, 409/422, Request-UUID stabil, Outbox-Schema | HOCH |
| `reader.py` | Snapshot-Validierung, locale-Parameter, priceKnown, Fehlerausgabe | HOCH |
| `multi_addon.py` | Parameter (account_id, locale) weitergeben | MITTEL |
| `adapter.py` | GUID-Konflikt-Handling, Fehler sichtbar | MITTEL |

---

## Häufigste Fehler (zu vermeiden)

1. ❌ **characterId = GUID** statt UUID
   - ✓ Immer Backend-UUID verwenden
   
2. ❌ **capturedAt pro Request neu generiert**
   - ✓ Einmalig bei Extrahierung, stabil speichern
   
3. ❌ **Locale erfunden** (z.B. "Deutsch")
   - ✓ Aus Config, Mapping, Fehler wenn fehlend
   
4. ❌ **duplicate: true als Fehler behandelt**
   - ✓ Normal, Logging, nicht als "Fehler" anzeigen
   
5. ❌ **Alte Outbox-Daten gelöscht**
   - ✓ Nur bestätigte (duplicate: false) cleanen
   
6. ❌ **409 ignoriert**
   - ✓ Retry mit gleicher UUID, nicht neu generieren
   
7. ❌ **Prüfung "accountId == configAccountId" fehlt**
   - ✓ Immer filtern nach Account

---

## Deployment-Strategie

### Keine Produktions-Änderungen
- ✓ Alle Tests auf separatem Testserver durchführen
- ✓ Keine Production-Datenbank anfassen
- ✓ Keine Build-Automation (manuell testen)

### Rollout-Plan
1. Implementiert Phase 1-3 (kritisch)
2. Manuell testen auf Test-Server
3. Phase 4 (komplett) implementieren
4. Finale Integrations-Tests durchführen
5. Commits mit Test-Checkliste
6. Release-Notes mit Vertrag-Erfüllung

---

## Verbleibende Bekannte Einschränkungen

Nach **vollständiger Implementierung**:

1. **Kapazitäts-Limits** (50000 Snapshots/Character)
   - Backend lehnt mit 422 ab
   - Tool kann nicht automatisch archivieren
   - Benutzer muss manuell über Web löschen

2. **Locale-Mapping statisch**
   - Nur de/en unterstützt
   - Andere Sprachen werden unverändert weitergegeben

3. **Played-Daten optional**
   - WoW `/played` muss manuell eingegeben sein
   - Tool lädt hoch wenn vorhanden

4. **Keine lokale Backup**
   - Nur Server-Speicherung
   - Tool lädt nur hoch, speichert nicht lokal

5. **Account-Wechsel** = neue Config/Device
   - Vertrag erlaubt Multi-Account, Tool nicht

6. **Daten-Korrektur** = neuer Snapshot
   - Alte Snapshots nicht änderbar, nur hinzufügen

7. **WoW-Updates**
   - Neue SavedVariables-Felder werden ignoriert (korrekt)

---

## Dokumentation für Entwickler

Folgende Dateien wurden erstellt und sollten gelesen werden:

1. **`XPGOLDTRACKER_IMPLEMENTATION_PLAN.md`** (5 KB)
   - Vertrag-Anforderungen im Detail
   - Implementierungs-Phasen
   - Code-Struktur-Übersicht

2. **`XPGOLDTRACKER_IMPLEMENTATION_NOTES.md`** (11 KB)
   - Status quo Analyse
   - 10 Lücken im Detail
   - Roadmap mit Expected Time
   - Dependencies

3. **`XPGOLDTRACKER_CODE_EXAMPLES.md`** (20 KB)
   - Konkrete Code-Snippets
   - SQL-Schema-Erweiterungen
   - Pseudo-Code der Funktionen
   - Validation-Logik

4. **`XPGOLDTRACKER_TEST_PLAN.md`** (15 KB)
   - Manueller Test-Plan
   - 7 Test-Szenarien
   - Prüfschritte mit Logs-Beispielen
   - Fehler-Fälle
   - Regessions-Tests
   - Browser-Tests

5. **Diese Datei**: Zusammenfassung & Roadmap

---

## Nächste Schritte für Entwickler

1. **Lese** `XPGOLDTRACKER_IMPLEMENTATION_NOTES.md` vollständig
2. **Verstehe** die 10 Lücken und deren Auswirkungen
3. **Implementiere** Phase 1 (UUID-Handling)
4. **Teste** manuell mit Test-Plan Phase 1-3
5. **Implementiere** Phase 2-3 (Snapshot-Format, Errors)
6. **Teste** mit vollständigem Test-Plan
7. **Implementiere** Phase 4 (Details)
8. **Finale Tests**: Alle Szenarien mit Logs-Verifikation

---

## Support-Kontakt

Fragen zur Implementierung sollten geklärt werden, bevor Code geschrieben wird:

- Locale-Mapping: Hardcoded oder extensible?
- Outbox-Datenbankversion: Bestehende Daten migrieren?
- Request-Größe-Limit: Wie wird "zu groß" erkannt?
- Retry-Logik: Exponential backoff oder einfach fixed?
- Logging-Level: DEBUG für jeden Request oder nur Fehler?

---

## Checkliste vor Deployment

- [ ] Phase 1-3 vollständig implementiert
- [ ] sync.log zeigt UUIDs, nicht GUIDs
- [ ] Duplicate-Handling funktioniert
- [ ] 409/422 Unterscheidung funktioniert
- [ ] Locale wird aus Config gelesen
- [ ] priceKnown wird beachtet
- [ ] Account-Filter funktioniert
- [ ] GUID-Konflikt wird angezeigt
- [ ] Alte Outbox bleibt intact
- [ ] Multi-Addon-Setup funktioniert noch (SagaLog)
- [ ] Logs sind nachvollziehbar und detailliert
- [ ] Keine sensiblen Daten in Logs
- [ ] 7 Test-Szenarien alle grün
- [ ] Regessions-Tests bestanden
- [ ] Browser-Tests (optional) bestanden

---

## Lizenz & Credits

Diese Dokumentation beschreibt die Implementierung des XPGoldTracker v1-Geräte-Vertrags.

Backend-Vertrag definiert in: `web-interface/backend/README.md` Zeile ~180-280

Code-Struktur basiert auf:
- Bestehende `xpgoldtracker_engine.py` (Grund-Implementation)
- SagaLog-Adapter als Referenz
- MultiAddonSyncOrchestrator als Orchestration-Framework

Keine Produktion-Daten wurden verwendet. Alle Tests auf separater Testinstallation.
