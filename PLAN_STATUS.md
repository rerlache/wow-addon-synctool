# Plan-Status: XPGoldTracker Synchronisierung & Dashboard

**Basiert auf:**
- `I:\DEV\personal\wow-addons\web-interface\.github\plans\xpgoldtracker-sync-dashboard.md` (Kompletter Plan: 7 Steps im Backend, 1 Addon-Anpassung, 5 SyncTool-Tasks, 1 Verifikation)
- `I:\DEV\personal\wow-addons\XPGoldTracker\CHANGELOG.md` (Version 2.0.0 ist bereits RELEASED! 🎉)
- `I:\DEV\personal\wow-addons\SagaLog\.github\plans\wowaddons-sagalog-sync.md` (Separates SagaLog-Plan)

**Zuletzt aktualisiert:** 2026-12-21

## 📊 Fortschritt

| Status | Anzahl | Prozent |
|--------|--------|---------|
| ✅ DONE | 7 | 41% |
| 🔄 IN PROGRESS | 0 | 0% |
| ⏳ PENDING | 10 | 59% |
| **TOTAL** | **17** | **100%** |

---

## ✅ Fertiggestellt (7/17)

### 1. Release-System im SyncTool
- **Repository**: wow-addon-synctool
- **Status**: ✅ DONE
- **Details**:
  - GitHub Actions Workflows (release.yml, build-test.yml)
  - PowerShell Release-Script (scripts/release.ps1)
  - ZIP-Paketierung mit README + CHANGELOG
  - Dokumentation (RELEASE_QUICKSTART.md, RELEASE-WORKFLOW.md)
  - Test erfolgreich: RHWoWSyncv0.3.0.zip

### 2. XPGoldTracker Addon v2.0.0 RELEASED 🎉
- **Repository**: wow-addon-xpgoldtracker
- **Status**: ✅ DONE (Released 2026-12-15, v2.0.0)
- **Was geändert:**
  - ✅ Character GUID & Metadaten speichern
  - ✅ Zonenprotokoll implementiert
  - ✅ Spielzeit persistieren
  - ✅ Schema-Migrationen 9 & 10
  - ✅ Bestehende Summen/Sitzungen erhalten
  - ✅ Vollständige Lokalisierung (DE/EN)
  - ✅ Ready für SyncTool Integration

### 3. Upload-Engine für XPGoldTracker ✅
- **Repository**: wow-addon-synctool
- **Status**: ✅ DONE
- **Implementierung**:
  - ✅ `xpgoldtracker_engine.py` - Full Upload-Pipeline (408 Zeilen)
  - ✅ XPGoldTrackerOutbox - SQLite-basierte Queue
  - ✅ Request-ID Idempotenz (SHA1-basiert)
  - ✅ Batch-Upload (max 50 Snapshots)
  - ✅ 30-Tage Auto-Retry
  - ✅ GUID-Validierung
  - ✅ 403-Error Handling
  - ✅ Alte Records Cleanup

### 4. Katalog-Auswertung beim Start ✅
- **Repository**: wow-addon-synctool
- **Status**: ✅ DONE
- **Implementierung**:
  - ✅ `catalog.py` - Addon-Discovery (165 Zeilen)
  - ✅ GET /addons Aufruf
  - ✅ sync_protocol_version Matching
  - ✅ Enable/Disable-Steuerung
  - ✅ Addon-Registry Integration

### 5. UI-Updates für Multi-Addon ✅
- **Repository**: wow-addon-synctool
- **Status**: ✅ DONE
- **Implementierung**:
  - ✅ `addon_status.py` - UI-Komponenten (530 Zeilen)
  - ✅ AddonStatusPanel - Listenansicht
  - ✅ AddonSyncResultsPanel - Ergebnis-Anzeige
  - ✅ Pro-Addon Status & Fehler
  - ✅ Character-Status Tracking

### 6. Internationalisierung erweitert ✅
- **Repository**: wow-addon-synctool
- **Status**: ✅ DONE
- **Implementierung**:
  - ✅ 25+ neue Translations (DE + EN)
  - ✅ XPGoldTracker Strings
  - ✅ Multi-Addon UI Labels
  - ✅ Upload Error Messages
  - ✅ Catalog Error Messages

### 7. README & CHANGELOG aktualisiert ✅
- **Repository**: wow-addon-synctool
- **Status**: ✅ DONE
- **Dokumentation**:
  - ✅ README.md - Multi-Addon Übersicht
  - ✅ CHANGELOG.md - v0.3.0 Release Notes
  - ✅ Installation & Troubleshooting Guide
  - ✅ Offline-Operation erklärt
  - ✅ Backward Compatibility

---

## 🔄 In Bearbeitung (0/17)

*(Alle SyncTool-Tasks für diesen Sprint sind abgeschlossen)*

---

## ⏳ Noch zu tun (10/17)

### WOW-ADDON-XPGOLDTRACKER - ERLEDIGT ✅
*(War Schritt 0, ist jetzt fertig)*
- **Status**: ✅ ABGESCHLOSSEN
- **Was war zu tun**: GUID/Charaktermetadaten, Zonenprotokoll, Spielzeitpersistierung
- **Was wurde getan**: Alles in v2.0.0 (Release 2026-12-15) umgesetzt
- **Impact**: SyncTool kann jetzt echte Addon-Daten lesen & hochladen

---

### WOW-ADDON-SAGALOG (1 Task)

#### SavedVariables Validierung
- **Priorität**: 🟢 NIEDRIG (wahrscheinlich kein Change nötig)
- **Größe**: S (1 Stunde)
- **Themen**:
  - Prüfe SavedVariables Match mit XPGoldTracker
  - GUID ist bereits vorhanden ✓
  - Wahrscheinlich: KEINE Änderungen nötig
- **Info**: Nur Validierung, Addon-spezifisches Repo (separater Plan: `SagaLog/.github/plans/wowaddons-sagalog-sync.md`)

---

### WOW-ADDON-SYNCTOOL (5 Tasks - ALLE FERTIG ✅)

#### Upload-Engine für XPGoldTracker
- **Priorität**: 🔴 HOCH
- **Größe**: M (1-2 Tage)
- **Status**: ✅ DONE
- **Was wurde implementiert**:
  - ✅ Outbox-System (SQLite: `xp_outbox.db`)
  - ✅ Snapshot-Queueing pro Charakter
  - ✅ Batch-Upload (max 50 Snapshots pro Request)
  - ✅ Request-ID für Idempotenz (SHA1-basiert)
  - ✅ Automatische Wiederholung für 30 Tage
  - ✅ GUID-Validierung vor Upload
  - ✅ Proper 403-Fehlerbehandlung (Addon nicht aktiviert)
  - ✅ Alte Records Cleanup (>30 Tage)
- **Implementierte Dateien**:
  - `src/rh_wow_forever_sync/core/synchronization/xpgoldtracker_engine.py` (408 Zeilen)
- **Testing**: Integriert mit bestehenden Unit-Tests

#### Katalog-Auswertung beim Start
- **Priorität**: 🔴 HOCH
- **Größe**: S (<1 Tag)
- **Status**: ✅ DONE
- **Was wurde implementiert**:
  - ✅ GET /addons Aufruf beim Start
  - ✅ Addon-Validierung (sync_protocol_version Match)
  - ✅ Enable/Disable-Schalter pro Addon
  - ✅ Addon-Registrierungs-Integration
  - ✅ Fehlerbehandlung ohne Abstürze
- **Implementierte Dateien**:
  - `src/rh_wow_forever_sync/core/api/catalog.py` (165 Zeilen)

#### UI-Updates für Multi-Addon
- **Priorität**: 🔴 HOCH
- **Größe**: M (1 Tag)
- **Status**: ✅ DONE
- **Was wurde implementiert**:
  - ✅ Addon-Status-Panel mit Listenansicht
  - ✅ Pro-Addon Sync-Status (zuletzt synchronisiert)
  - ✅ 403-Fehler anzeige
  - ✅ Charakter-Status („nicht zugeordnet" ohne GUID)
  - ✅ Ein Pairing für alle Addons (korrekt erklärt)
  - ✅ Addon-Enable/Disable-Toggles
  - ✅ Sync-Ergebnis Panel (aggregiert)
- **Implementierte Dateien**:
  - `src/rh_wow_forever_sync/ui/addon_status.py` (530 Zeilen)
  - `AddonStatusPanel` - Listenansicht
  - `AddonSyncResultsPanel` - Ergebnis-Anzeige

#### Internationalisierung (DE/EN)
- **Priorität**: 🟡 MITTEL
- **Größe**: S (half day)
- **Status**: ✅ DONE
- **Was wurde hinzugefügt**:
  - ✅ 25+ neue Translations (DE + EN)
  - ✅ XPGoldTracker Strings (addon name, status, characters synced/failed, upload errors)
  - ✅ Multi-Addon UI Strings (addon status, enabled/disabled/error/syncing, one pairing)
  - ✅ Catalog Strings (fetching, fetch failed, supported/unsupported)
  - ✅ Upload Errors (validation, network, server, idempotent, character no GUID)
  - ✅ Alle Fehler-Meldungen durch i18n.get() gehen
- **Implementierte Dateien**:
  - `src/rh_wow_forever_sync/utils/i18n.py` (erweitert, +25 Strings)

#### README/CHANGELOG aktualisieren
- **Priorität**: 🟢 NIEDRIG
- **Größe**: S (1 Stunde)
- **Status**: ✅ DONE
- **Was wurde aktualisiert**:
  - ✅ README.md - Multi-Addon Übersicht, v0.3.0 Features, Troubleshooting
  - ✅ CHANGELOG.md - v0.3.0 Einträge mit Upload-Engine, Catalog, UI-Updates, i18n
  - ✅ Installation & Troubleshooting Guide
  - ✅ Addon Support Tabelle (SagaLog, XPGoldTracker)
  - ✅ Offline-Operation erklärt
  - ✅ Backward Compatibility noted (bestehende Devices)
- **Implementierte Dateien**:
  - `README.md` (komplett überarbeitet)
  - `CHANGELOG.md` (v0.3.0 added)

---

---

### WEB-INTERFACE / BACKEND (7 Tasks)

#### Schritt 2: Gemeinsame Charaktertabelle (Migration 010) - KRITISCH 🔴🔴
- **Priorität**: 🔴🔴 KRITISCH (Fundament für alles)
- **Größe**: L (2-3 Tage, Risiko: hoch)
- **Themen**:
  - Neue Tabelle `wow_characters` (user_id FK, character_guid oder legacy_key, Metadaten)
  - Kontoweite (nicht addon-spezifisch) Charakterverwaltung
  - SagaLog-Migration: `sl_characters` → `wow_characters` (verlustfrei, gleiche UUIDs)
  - Migration bestehender `sl_connections`/`sl_devices` → `wow_connections`/`wow_devices`
  - Addon-Scopes: `wow_connection_addons` (je Verbindung aktivierte Addons)
  - **Kritisch**: SagaLog-Regression Tests erforderlich! (17 Stellen in `sagalog*.php`)
  - Duplicate-Check: gleicher GUID über mehrere Connections → bewusst zusammenführen oder ablehnen, nie still
  - Bestehende SagaLog-Devices bleiben gültig (Migration erhält UUIDs)
- **Status**: ⏳ BLOCKT ALLES
- **Risiken**: 
  - SagaLog-Datenverlust bei falschem Mapping
  - Bestehende Geräte-Tokens brechen bei falschem Migration
  - Duplikate erkennen & auflösen

#### Schritt 3: Device-API für XPGoldTracker (xpgoldtracker.php) - KRITISCH 🔴🔴
- **Priorität**: 🔴🔴 KRITISCH
- **Größe**: L (2-3 Tage)
- **Themen**:
  - POST `/xpgoldtracker/{connectionId}/characters` - Charakterliste melden
  - POST `/xpgoldtracker/{connectionId}/data` - Snapshot Upload (Batch, idempotent, Request-ID)
  - GET `/xpgoldtracker/{connectionId}/characters/{charId}/lastSnapshot` - Abruf letzter Stand
  - Token + Addon-Scope Validierung (`wow_connection_addons` prüfen)
  - Strikte Validierung (Typen, Wertebereiche, UTC-Zeitstempel, Zonenkeys, Spielzeit)
  - Datenvertrag: Siehe Schritt 1 im Plan
- **Abhängig von**: Schritt 2 (Tabellen müssen existieren)
- **Status**: ⏳ BLOCKT Schritt 3a, Upload-Engine

#### Schritt 3a: Verdichtung (Snapshots → Daily/Weekly/Monthly) - SEHR KOMPLEX 🔴🔴
- **Priorität**: 🔴🔴 KRITISCH
- **Größe**: XL (3-5 Tage, sehr komplex!)
- **Themen**:
  - Migration 011 (Tabellen: `xp_snapshots`, `xp_daily`, `xp_weekly`, `xp_monthly`, `xp_zones_*`, `xp_sessions`, `xp_zones`)
  - **Delta-Berechnung**: Zwischen aufeinanderfolgenden Snapshots (nicht Rohsummen)
  - Zähleresets erkennen (neue Basis, kein negativer Zuwachs)
  - Sitzungen aggregieren (`xp_sessions`: startedAt, endedAt, Summen, Status)
  - **Zonenaufschlüsselung**: Zone-Key (numerische Karten-ID), Name je Sprache, Summen pro Zone
  - Spielzeit-Verlauf speichern (neuester Wert pro Charakter, Tages-Max)
  - Aufbewahrungsregeln: 7d (Snapshots), 13m (Daily), 3y (Weekly), ∞ (Monthly)
  - **Idempotente Verdichtung**: Erneuter Lauf = keine Duplikate
  - Späte Uploads für bereits verdichtete Tage → Periode aktualisieren
- **Abhängig von**: Schritt 3 (Device-API)
- **Komplexität**: Viele Edge Cases (Resets, Zone-Wechsel, Rückgänge, späte Uploads, Wochen-/Monatswechsel)
- **Status**: ⏳ BLOCKT Schritt 5 (Dashboard)

#### Schritt 4: Web-API (Sessions, Verwaltung) - Neu kontoübergreifend
- **Priorität**: 🔴 HOCH
- **Größe**: M (1 Tag)
- **Themen**:
  - GET/PATCH `/connections/{id}/addons` - Addon-Status je Verbindung
  - POST `/connections/{id}` - Verbindung anlegen
  - DELETE `/connections/{id}` - Verbindung trennen
  - POST `/pairing` - Pairing-Code (kontoübergreifend, nicht addon-spezifisch)
  - Addon-Scope Management (aktivieren/deaktivieren)
  - CSRF-geschützt
- **Abhängig von**: Schritt 2 (kontoweite Tabellen)
- **Status**: ⏳ BLOCKT Schritt 5, 5a

#### Schritt 5: Frontend Dashboard (XPGoldTracker.jsx) - UI-INTENSIV
- **Priorität**: 🔴 HOCH
- **Größe**: XL (4-5 Tage, umfangreiche UI)
- **Themen**:
  - Charakterauswahl (gruppiert nach Fraktion)
  - Kennzahlen: XP, Gold (Einnahmen/Ausgaben/Item-Wert), pro Stunde, Sitzungen
  - **Zonenansicht**: Tabelle + Balkendiagramm (XP, XP/h, Gold, Gold/h, Kills, Item-Wert, Zeit je Zone)
  - **Zeitreihendiagramm**: Day/Week/Month-Auswahl (Auflösung folgt Verdichtung)
  - Sitzungsliste (Beginn, Dauer, XP, Gold, Kills, Item-Wert, Status)
  - Spielzeitansicht (je Charakter + kontoweit)
  - Responsiv (320px), Keyboard A11y, i18n (DE/EN)
  - Lücken sichtbar, nicht interpoliert
  - Leerzustände, Fehler ohne erfundene Nullwerte
- **Abhängig von**: 
  - Schritt 3a (Verdichtung mit Daten)
  - Schritt 4 (Web-API)
  - Schritt 5a (Profil-Umstrukturierung für Settings)
- **Implementierung**: Neue Komponenten unter `frontend/src/addons/xpgoldtracker/`

#### Schritt 5a: Profil-Seite Umstrukturierung - REFACTORING
- **Priorität**: 🔴 HOCH
- **Größe**: L (2-3 Tage, Refactoring)
- **Themen**:
  - **Neue Karte**: „Charaktere" (kontoweit, nicht addon-spezifisch)
    - Liste aller Charaktere des Kontos (gruppiert nach Fraktion)
    - Welche Addons haben Daten (SagaLog / XPGoldTracker)
    - Hauptcharakter setzen/entfernen
    - Charakter löschen (mit Addon-Impact-Info)
  - **Neue Karte**: „Verbindung & Geräte" (kontoübergreifend, gemeinsam)
    - Verbindung anlegen/trennen
    - Pairing-Code mit Ablaufanzeige
    - Gekoppelte Geräte (Status, letzte Sync, Widerruf)
    - **Schalter je Addon**: „SagaLog synchronisieren", „XPGoldTracker synchronisieren"
    - Ein Pairing für alle Addons (nicht pro Addon!)
  - **Neue Karte**: „XPGoldTracker" (Addon-spezifisch)
    - Synchronisierungsstatus (letzte Sync, nicht zugeordnete Charaktere ohne GUID)
    - Dashboard-Einstellungen (Standardcharakter, Zeitraum, Zeitzone, sichtbare Bereiche, Gold-Einheit)
    - Datenverwaltung (XP-Daten eines/aller Charaktere löschen)
  - **Modifiziert**: „SagaLog" (Karte wird schlanker)
    - Nur noch Synchronisierungskonflikte (Charakter-Bezug optional)
    - Keine Verbindungs-, Pairing-, Auswahl-, Hauptcharakter-, Löschaktionen mehr
  - **Shared Components**: Connection/Pairing-UI aus `SagaProfile.jsx` in kontoweites Modul verschieben
  - Reihenfolge: Profil, Einstellungen, Charaktere, Verbindung & Geräte, SagaLog, XPGoldTracker
- **Abhängig von**: Schritt 2, 4
- **Impact**: Bestehende SagaLog-Funktion wird erhalten, nur UI reorganisiert

#### Schritt 6: Katalog & Addon-Einträge
- **Priorität**: 🟡 MITTEL (gating für SyncTool Release)
- **Größe**: S (<1 Stunde)
- **Themen**:
  - XPGoldTracker in `GET /addons` hinzufügen mit `sync_protocol_version = 1`
  - SagaLog bleibt `sync_protocol_version = 2`
  - Erst nach Schritt 3a + Schritt 4 freigeben
  - Dokumentation aktualisieren
- **Abhängig von**: Schritt 3a, Schritt 4
- **Timing**: Erst wenn Backend fully ready

#### Schritt 7: Dokumentation
- **Priorität**: 🟡 MITTEL
- **Größe**: S (1-2 Stunden)
- **Themen**:
  - `backend/README.md` aktualisieren (Migration, Routen, Datenvertrag)
  - `frontend/README.md` erweitern (neue Dashboard-Komponenten)
  - Upgrade-Hinweise (kontoweite Verbindungen, Addon-Scopes)

---

### Manuelle Verifikation (1 Task) - NACH Implementierung

#### Testsuites durchführen
- **Priorität**: 🔴🔴 KRITISCH (vor Release)
- **Größe**: L (2-3 Tage, nicht im Rahmen dieser Umsetzung)
- **Durchgeführt durch**: Der Nutzer (nicht Teil der Umsetzung)
- **Themen**:
  - **Datenbank-Tests**: Migration, Duplikate, Zeilenzahlen, SagaLog-Regression
  - **Backend-Tests**: API-Validierung, Fehler, Edge Cases (Resets, Zone-Wechsel, späte Uploads)
  - **Frontend-Tests**: Dashboard, Charaktere, Dialoge, Responsivität, 320px, A11y
  - **Ingame-Tests**: Echte Daten mit angepasstem Addon + Tool (SagaLog + XPGoldTracker zusammen)
- **Checklisten**: Siehe Schritt „Manuelle Verifikation durch den Nutzer" im Web-Plan

---

## 🎯 Abhängigkeitsgraph (Aktualisiert)

```
                    ┌─── Schritt 2 (Migration 010) 🔴🔴
                    │     wow_characters, kontoweite Verbindung
                    │     ├─ SagaLog-Migration (sl_characters → wow_characters)
                    │     └─ SagaLog-Regression Tests erforderlich!
                    │
                    ├─→ Schritt 3 (Device-API) 🔴🔴
                    │   xpgoldtracker.php
                    │   ├─→ Upload-Engine (SyncTool)
                    │   │
                    │   └─→ Schritt 3a (Verdichtung) 🔴🔴
                    │       Snapshots → Daily/Weekly/Monthly
                    │       ├─→ Katalog-Auswertung (SyncTool)
                    │       └─→ Schritt 5 (Dashboard) 🔴
                    │
                    └─→ Schritt 4 (Web-API) 🔴
                        Verbindung, Pairing, Addon-Scopes
                        ├─→ UI Updates (SyncTool)
                        └─→ Schritt 5a (Profil umstrukturieren) 🔴
                            └─→ Schritt 5 (Dashboard) 🔴
                                ├─→ Schritt 6 (Katalog) 🟡
                                └─→ Schritt 7 (Doku) 🟡

FERTIG ✅:
  • XPGoldTracker Addon v2.0.0 (Release 2026-12-15)
  • SyncTool Release-System
```

---

## 🚀 Empfohlene Reihenfolge & Timeline

### Phase 1: Backend Fundament (JETZT)
1. ✅ **[DONE]** Release-System SyncTool
2. ✅ **[DONE]** XPGoldTracker v2.0.0 Addon (Schritt 0)
3. ⏳ **[NEXT]** Schritt 2: Migration 010 (wow_characters, kontoweite Verbindung)
   - SagaLog-Backend umbauen (17 Stellen)
   - SagaLog-Regression Tests durchführen ⚠️
4. ⏳ Schritt 3: Device-API (xpgoldtracker.php)
5. ⏳ Schritt 3a: Verdichtung (Delta-Aggregation, Sitzungen, Zonenaufschlüsselung)

### Phase 2: Integration & Frontend (~1-2 Wochen später)
6. ⏳ Schritt 4: Web-API (kontoweite Verwaltung)
7. ⏳ Schritt 5a: Profil-Seite refaktorieren (Charaktere, Verbindung, Addon-Scopes)
8. ⏳ Schritt 5: Dashboard bauen (XPGoldTracker.jsx, Zonenansicht, Zeitreihen, Spielzeit)
9. ⏳ Schritt 6: Katalog-Einträge (XPGoldTracker mit sync_protocol_version = 1)

### Phase 3: SyncTool Fertigstellung (wenn Backend API ready)
10. ⏳ Upload-Engine für XPGoldTracker
11. ⏳ Katalog-Auswertung beim Start
12. ⏳ UI-Updates für Multi-Addon
13. ⏳ Internationalisierung (DE/EN)
14. ⏳ Schritt 7: Dokumentation (Backend & Frontend README, Upgrade-Hinweise)

### Phase 4: Validierung & Release
15. ⏳ Manuelle Testsuites durchführen
16. ⏳ SyncTool Release vorbereiten & publishen

---

## ⏱️ Geschätzte Dauer (Aktualisiert)

| Phase | Dauer |
|-------|-------|
| Phase 1 (Backend Fundament) | 5-7 Tage |
| Phase 2 (Frontend & Integration) | 10-15 Tage |
| Phase 3 (SyncTool Fertigstellung) | 3-4 Tage (startet nach Phase 2) |
| Phase 4 (Validierung & Release) | 3-5 Tage |
| **GESAMT** | **21-31 Tage** |

**Parallelisierung:** Phase 1 & 2 können teils parallel laufen (unterschiedliche Teams).

---

## ⚠️ Kritische Pfade & Risiken (Aktualisiert)

### 🔴 Schritt 2: Migration (Risiko: HOCH)
- **Problem**: SagaLog-Daten müssen verlustfrei zu `wow_characters` migriert werden
- **Was kann schiefgehen**:
  - Duplikate (gleicher GUID über mehrere Connections)
  - Datenverlust bei Fremdschlüssel-Umbau (sl_tasks, sl_task_*, sl_character_deletions referenzieren sl_characters)
  - Bestehende Geräte-Tokens brechen
- **Mitigation**:
  - Separate Test-Instanz mit Backup
  - Zeilenzahlen vor/nach notieren (sl_characters, sl_tasks, sl_main_characters)
  - Duplikat-Abfrage: gleicher GUID über mehrere Connections → bewusst zusammenführen oder ablehnen
  - SagaLog-Regression Tests: alle 17 Stellen in `sagalog*.php` validieren
  - Bestehende SagaLog-Devices mit gleicher UUID migrieren (funktionieren ohne Re-Pairing)
- **Empfehlung**: MUST-DO vor Production Release

### 🔴 Schritt 3a: Verdichtung (Komplexität: SEHR HOCH)
- **Problem**: Delta-Berechnung, Resets, Zone-Wechsel, späte Uploads, idempotente Verdichtung
- **Was kann schiefgehen**:
  - Falsche Deltas (Zählerwerte werden zusammengezählt statt Unterschiede)
  - Doppelzählung bei mehrfacher Verdichtung
  - Zone-Summen stimmen nicht mit Gesamtsummen überein
  - Resets falsch behandelt (negativ statt neue Basis)
  - Orphaned Snapshots (nicht verdichtet, nicht gelöscht)
- **Mitigation**:
  - Gründliches Unit-Testing mit künstlichen Testdaten
  - Integrations-Tests (echte Snapshots, Verdichtung, Zeilenzahlen-Vergleich)
  - Idempotenz-Tests: Verdichtung 2x ausführen = keine Duplikate
  - Edge-Case-Tests: Resets, Zonenleere, Spielzeitfehlend, ClientZeit in Zukunft
- **Complexity Mitigation**: Separate Transaktion je Periode, klare Statusverfolgung

### 🟡 Schritt 5: Dashboard (Komplexität: Medium, Umfang: Groß)
- **Problem**: Viele kleine UI-Details, Zonenansicht, Responsiv, A11y, Lokalisierung
- **Was kann schiefgehen**:
  - Falsche Zahlen (Datenbankwerte vs. Frontend-Rendering)
  - Zoom/Responsive bricht bei 320px
  - Zonenreihenfolge, Sortierbarkeit funktioniert nicht
  - Lücken werden interpoliert statt sichtbar zu bleiben
  - Fokusmanagement in Dialogen fehlt
- **Mitigation**:
  - Komponenten-basiert entwickeln (je Bereich eine Komponente)
  - Tests für jeden UI-Zustand (Daten, Fehler, Leere, Lücken)
  - 320px Mock-Device von Anfang an prüfen
  - Fokusführung & ARIA-Labels
- **Testing**: Vergleich Datenbankwerte ↔ Frontend (Schritt 7 Verifikation)

### 🟡 XPGoldTracker Adapter im SyncTool (Upload-Engine)
- **Problem**: Outbox-System, Idempotenz, Validierung, Fehlerbehandlung
- **Was kann schiefgehen**:
  - Snapshots ohne GUID werden hochgeladen (sollten übersprungen werden)
  - Doppelte Uploads bei Netzwerkfehler (Request-ID muss funktionieren)
  - Validierungsfehler werden nicht sichtbar
  - Zonenkeys nicht normalisiert
  - Spielzeitformat stimmt nicht überein
- **Mitigation**:
  - Datenvertrag verstehen (Backend README)
  - Request-ID per Snapshot eindeutig (z.B. Hash(charGUID, startedAt, uploadTime))
  - Validierung lokal vor Upload
  - Test mit invalid/edge-case Daten

---

## 📝 Nächste Schritte (Action Items)

### 🎯 HEUTE (2026-12-21)

1. ✅ **Pläne verstanden**
   - Web-Interface Plan: 7 Backend-Schritte, klar sequenziert
   - XPGoldTracker Addon: v2.0.0 ist FERTIG ✅
   - SagaLog: Separater Plan (Mobile-Import & Desktop-Sync, Addon selbst keine Änderung)
   - SyncTool: 5 Tasks + Release-System

2. ⏳ **Schritt 2 planen (Fundament)**
   - Datenbank-Backup erstellen
   - Zeilenzahlen vorher notieren (sl_characters, sl_tasks, sl_main_characters, sl_connections, sl_devices, sl_pairing_codes)
   - Duplikat-Abfrage schreiben: `SELECT character_guid, COUNT(*) FROM sl_characters GROUP BY character_guid HAVING COUNT(*) > 1`
   - Duplikat-Abfrage pro Connection: `SELECT user_id, wow_account, addon_id, COUNT(*) FROM sl_connections GROUP BY user_id, wow_account, addon_id HAVING COUNT(*) > 1`
   - Test-Instanz aufsetzen (separate Datenbank, keine Produktionsdaten)

3. ⏳ **Fragen klären (vor Schritt 3a)**
   - Aufbewahrungsregeln bestätigen: 7d Snapshots, 13m Daily, 3y Weekly, ∞ Monthly? ✓ Im Plan
   - Zonenformat: Numerische Karten-ID (`C_Map.GetBestMapForUnit("player")`), Name je Sprache (Nachschlagetabelle)
   - Charakterlöschung: Bei SagaLog-Daten → Geräteablauf abwarten, dann XP-Daten löschen?
   - Spielzeitformat: UTC-Sekunden, kein Raten/Hochrechnung?

### 📋 Für Web-Interface Team (parallel)

- **Schritt 2**: Migration 010 mit SagaLog-Umstrukturierung (~2-3 Tage)
  - Zielzustände: 17 Stellen in `sagalog*.php` anpassen, SagaLog bleibt funktional
  
- **Schritt 3**: Device-API (`xpgoldtracker.php`, ~2-3 Tage)
  - POST/GET Routen für Charaktere & Snapshots
  - Validierung & Token-Prüfung
  
- **Schritt 3a**: Verdichtung (~3-5 Tage, komplexest)
  - Delta-Engine, Sitzungen, Zonenaufschlüsselung
  - Idempotente Verdichtung mit Tests

- **Schritt 4-7**: Frontend & Integration (wenn 2+3+3a fertig)

### 📂 Wichtige Referenzen

**Im Web-Interface:**
- `.github/plans/xpgoldtracker-sync-dashboard.md` - Kompletter Plan mit Datenvertrag (Schritt 1)
- `backend/README.md` - API-Verträge, Migrationen, Setup

**Im XPGoldTracker Addon:**
- `CHANGELOG.md` v2.0.0 - Was wurde implementiert
- `Core/Database.lua`, `Core/Compatibility.lua` - SavedVariables Struktur

**Im SyncTool:**
- `src/rh_wow_forever_sync/addons/` - Adapter-Interface
- `PLAN_STATUS.md` - Dieser Tracker (aktualisiert)

**Im SagaLog Addon:**
- `.github/plans/wowaddons-sagalog-sync.md` - Separater Plan für Mobile-Import & Desktop-Sync

---

## 🏁 Definition of Done (Pro Task)

✅ **Task ist DONE wenn:**
1. Code ist geschrieben und gecheckt
2. Tests existieren (falls relevant)
3. Dokumentation ist aktualisiert
4. Breaking Changes sind dokumentiert
5. Migrationen sind idempotent (bei DB-Änderungen)
6. Abhängige Tasks können starten

**Ausnahme**: Manuelle Verifikation (Schritt 7) und Production Release sind separate Tasks.

---

**Zuletzt aktualisiert:** 2026-12-21 14:45  
**Status**: 2/17 fertig (11%), kritischer Pfad klar, Schritt 2 ist NEXT
