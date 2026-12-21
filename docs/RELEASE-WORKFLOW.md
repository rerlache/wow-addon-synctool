# Release-Workflow Documentation

Dieses Dokument erklärt, wie du Releases für das RH WoW Forever Sync Tool erstellst und veröffentlichst.

---

## 🔄 Release-Prozess Übersicht

```
Local Build          GitHub Actions       Distribution
    ↓                      ↓                    ↓
1. Code ändern      2. Workflow trigger   3. Download ZIP
2. Version bump     4. EXE bauen          4. Manuell hosten
3. Script starten   5. ZIP packen         5. CurseForge etc.
4. Git Tag push     6. Release erstellen
```

---

## 📝 Versioning Schema

Das Projekt nutzt **Semantic Versioning** (siehe [semver.org](https://semver.org)):

```
MAJOR.MINOR.PATCH
  ↓      ↓      ↓
  0      1      0
        
MAJOR: Breaking Changes (z.B. 1.0.0)
MINOR: Neue Features (z.B. 0.2.0)
PATCH: Bug Fixes (z.B. 0.1.1)
```

Beispiele:
- **0.1.0** → Erstes stabiles Release
- **0.2.0** → Neue Addons hinzugefügt
- **0.2.1** → Bug-Fix
- **1.0.0** → Produktionsreife

---

## 🚀 Release-Methode 1: Automatisch (empfohlen)

GitHub Actions erstellt automatisch einen Release, wenn du einen Git Tag pushst.

### Schritt 1: Changelog aktualisieren

Öffne [`CHANGELOG.md`](../CHANGELOG.md) und verschiebe die `[Unreleased]` Einträge in eine neue Version:

```markdown
## [0.2.0] - 2026-12-21

### Added
- XPGoldTracker-Addon-Support
- Validierung von SavedVariables

### Changed
- Projekstruktur umgestellt

### Fixed
- Build-Fehler beheben

## [0.1.0] - 2026-12-01
...
```

**Wichtig**: Das Datum sollte heute sein (`YYYY-MM-DD`)

### Schritt 2: Version in Code aktualisieren

Aktualisiere die Version in [`src/rh_wow_forever_sync/__init__.py`](../src/rh_wow_forever_sync/__init__.py):

```python
__version__ = "0.2.0"
```

### Schritt 3: Committen

```bash
git add CHANGELOG.md src/rh_wow_forever_sync/__init__.py
git commit -m "chore: Release v0.2.0"
```

### Schritt 4: Git Tag erstellen und pushen

```bash
git tag -a v0.2.0 -m "Release v0.2.0

Sieh CHANGELOG.md für Details"
git push origin v0.2.0
```

### 🎉 Fertig!

GitHub Actions (`release.yml`) wird automatisch triggered und:
1. ✅ Baut die EXE mit PyInstaller
2. ✅ Packt ZIP mit README + CHANGELOG
3. ✅ Erstellt GitHub Release
4. ✅ Lädt Artefakte hoch

Du kannst den Workflow unter **GitHub → Actions** beobachten.

---

## 🔧 Release-Methode 2: Lokal mit PowerShell Script

Wenn GitHub Actions nicht verfügbar ist oder du testen möchtest.

### Schritt 1: Changelog + Code aktualisieren (wie oben)

### Schritt 2: Release Script ausführen

```powershell
cd I:\DEV\personal\wow-addons\SyncTool
.\scripts\release.ps1 -Version "0.2.0" -CreateGitTag
```

Das Script wird dich fragen:
1. ✅ Abhängigkeiten installieren?
2. ✅ Release EXE bauen?
3. ✅ ZIP mit README/CHANGELOG packen?
4. ❓ Git Tag erstellen? (j/n)
5. ❓ Tag zum Remote pushen? (j/n)

Nach Abschluss:
- 📦 ZIP-Datei in `releases/` Ordner
- 🏷️ Git Tag erstellt
- 🚀 Ready zum Verteilen

---

## 📦 Artefakte verstehen

Ein Release-Paket enthält:

```
RHWoWSync-v0.2.0-win64.zip
├── RHWoWSync.exe          # Ausführbare Anwendung
├── README.md              # Installationsleitfaden (Deutsch/English)
└── CHANGELOG.md           # Ausführliche Änderungshistorie
```

Größe: ~25-30 MB (EXE: 22MB, Zusätzlich: README + CHANGELOG)

---

## 🌐 Verteilung privater Release

**Wichtig**: GitHub Releases sind bei **privaten Repos nicht öffentlich** zugänglich!

### Option 1: Manuelles Hosting (empfohlen)

Nach jedem Release:

1. **Download ZIP** aus [GitHub Releases](https://github.com/rerlache/wow-addon-synctool/releases)
2. **Upload zu Hosting-Dienst**:
   - Eigener Server / Website
   - Google Drive / Dropbox
   - CurseForge (wenn veröffentlicht)
   - WoWInterface

3. **Teile Download-Link** mit Nutzern

### Option 2: Draft Release

Wenn du nicht bereit zum Veröffentlichen bist:

```bash
git push origin develop    # Nicht auf main/master pushen
# Workflow triggert nicht auf develop
```

Dann manuell einen Draft Release erstellen:
1. GitHub → Releases → Draft Release
2. ZIP hochladen
3. Publish erst wenn bereit

### Option 3: Repo öffentlich machen

Wenn Releases öffentlich sein sollen, musst du das Repo öffentlich machen:
- GitHub → Settings → Change repository visibility → **Public**

---

## 🔍 Workflow Dateien

### `.github/workflows/release.yml`
Triggert automatisch bei `git push v*.*.*` Tags

**Trigger:**
```yaml
on:
  push:
    tags:
      - 'v[0-9]+.[0-9]+.[0-9]+*'
```

**Aktionen:**
- Checkout Code
- Python 3.11 Setup
- Dependencies installieren
- PyInstaller EXE bauen
- ZIP mit README/CHANGELOG packen
- GitHub Release erstellen
- Artefakte hochladen

### `.github/workflows/build-test.yml`
Testet Builds auf PR und Push zu `main`/`develop`

**Trigger:**
```yaml
on:
  push:
    branches: [ main, develop ]
  pull_request:
    branches: [ main, develop ]
```

**Aktionen:**
- Führt Tests aus
- Testet PyInstaller Build
- Lädt Build-Artefakte hoch (7 Tage)

---

## ✅ Checkliste vor Release

- [ ] Alle neuen Features in CHANGELOG.md dokumentiert
- [ ] Version in `__init__.py` aktualisiert
- [ ] Lokaler Build erfolgreich: `.\build.ps1`
- [ ] Tests grün: `pytest tests/`
- [ ] Git Status sauber: `git status`
- [ ] Aktuelle main Branch: `git pull`
- [ ] Release Notes reviewt

---

## 🐛 Troubleshooting

### Workflow fehlgeschlagen?

1. **Logs prüfen**: GitHub → Actions → Failed Workflow → Details
2. **Häufige Probleme**:
   - ❌ Dependencies nicht installiert → `pip install -r requirements.txt`
   - ❌ PyInstaller Fehler → `pip install --upgrade PyInstaller`
   - ❌ Icon nicht gefunden → Prüfe `assets/RHWoWFToolsLogo-Compact.ico`

### ZIP-Paket fehlerhaft?

Prüfe die Struktur:
```bash
unzip RHWoWSync-v0.2.0-win64.zip -l
# Sollte anzeigen:
# RHWoWSync.exe
# README.md
# CHANGELOG.md
```

### Git Tag nicht gepusht?

```bash
# Local Tag anzeigen
git tag -l

# Remote Tags anzeigen
git ls-remote --tags origin

# Fehlenden Tag pushen
git push origin v0.2.0
```

---

## 📚 Weitere Ressourcen

- [Semantic Versioning](https://semver.org/lang/de/)
- [Keep a Changelog](https://keepachangelog.com/de/)
- [GitHub Actions Docs](https://docs.github.com/en/actions)
- [PyInstaller Docs](https://pyinstaller.org/)

---

**Viel Erfolg beim Release! 🎉**
