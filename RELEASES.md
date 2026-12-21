# 🚀 Release-Management

Dieses Dokument erklärt die Release-Strategie für das RH WoW Forever Sync Tool.

---

## 📋 Übersicht

| Aspekt | Details |
|--------|---------|
| **Versionierung** | Semantic Versioning (MAJOR.MINOR.PATCH) |
| **Changelog** | [CHANGELOG.md](./CHANGELOG.md) |
| **Automatisierung** | GitHub Actions Workflows |
| **Distribution** | ZIP-Paket mit EXE + README + CHANGELOG |
| **Zugriff** | Privates Repo → Manuelles Hosting erforderlich |

---

## 📦 Release-Paket Struktur

```
RHWoWSync-v0.2.0-win64.zip
├── RHWoWSync.exe          (22 MB) - Ausführbare Anwendung
├── README.md              (5.5 KB) - Installationsleitfaden
└── CHANGELOG.md           (2 KB) - Versionsgeschichte
```

**Gesamtgröße**: ~22-23 MB

---

## 🚀 Schnell-Start: Release erstellen

### Option A: Automatisch mit GitHub Actions (empfohlen)

```bash
# 1. Changelog aktualisieren (CHANGELOG.md)
# 2. Version aktualisieren (src/rh_wow_forever_sync/__init__.py)
# 3. Committen
git add CHANGELOG.md src/rh_wow_forever_sync/__init__.py
git commit -m "chore: Release v0.2.0"

# 4. Tag erstellen und pushen → GitHub Actions übernimmt automatisch
git tag -a v0.2.0 -m "Release v0.2.0"
git push origin v0.2.0

# ✅ Workflow läuft automatisch! Sieh GitHub → Actions
```

**Workflow macht:**
- ✅ Baut EXE mit PyInstaller
- ✅ Packt ZIP mit README/CHANGELOG
- ✅ Erstellt GitHub Release
- ✅ Lädt Artefakte hoch

### Option B: Lokal mit PowerShell Script

```bash
cd I:\DEV\personal\wow-addons\SyncTool
.\scripts\release.ps1 -Version "0.2.0" -CreateGitTag
```

**Script fragt dich:**
1. Abhängigkeiten installieren?
2. EXE bauen?
3. ZIP packen?
4. Git Tag erstellen?
5. Tag pushen?

---

## ⚠️ Wichtig: Privates Repo

**GitHub Releases sind bei privaten Repos NICHT öffentlich zugänglich!**

### Wie teilt man Releases dann?

#### Option 1: Manuelles Hosting (empfohlen)
1. **Download ZIP** aus [GitHub Releases](https://github.com/rerlache/wow-addon-synctool/releases)
2. **Upload zu**: Eigener Server, Google Drive, Dropbox, etc.
3. **Share Link** mit Nutzern

#### Option 2: CurseForge / WoWInterface
- Wenn das Addon veröffentlicht wird, können Releases dort hochgeladen werden
- Automatische Verteilung an Millionen von Nutzern

#### Option 3: Repo öffentlich machen
- GitHub → Settings → Visibility → **Public**
- Dann sind Releases automatisch öffentlich
- **Warnung**: Quellencode wird öffentlich!

---

## 📝 Changelog-Konvention

Nutze diese Kategorien im [CHANGELOG.md](./CHANGELOG.md):

```markdown
## [0.2.0] - 2026-12-21

### Added
- Neue Features hier...

### Changed
- Verhaltensänderungen...

### Deprecated
- Veraltete Features...

### Removed
- Entfernte Features...

### Fixed
- Bug-Fixes...

### Security
- Sicherheits-Patches...

### Technical
- Dependencies, Build-Änderungen...
```

---

## 🔧 Workflow-Dateien

### `.github/workflows/release.yml`
Triggert bei Tags `v*.*.*`

```yaml
on:
  push:
    tags:
      - 'v[0-9]+.[0-9]+.[0-9]+*'
```

**Jobs:**
1. Checkout
2. Python Setup (3.11)
3. Dependencies
4. PyInstaller Build
5. ZIP Paketierung
6. GitHub Release erstellen

### `.github/workflows/build-test.yml`
Testet Builds auf Push/PR zu main/develop

---

## 📂 Wichtige Dateien

| Datei | Zweck |
|-------|-------|
| [CHANGELOG.md](./CHANGELOG.md) | Versionsgeschichte + Release Notes |
| [RELEASE_README.md](./RELEASE_README.md) | Benutzerhandbuch für Distribution |
| [docs/RELEASE-WORKFLOW.md](./docs/RELEASE-WORKFLOW.md) | Detaillierte Workflow-Dokumentation |
| [scripts/release.ps1](./scripts/release.ps1) | PowerShell Script für lokale Releases |
| `.github/workflows/release.yml` | GitHub Actions Workflow |
| `.github/workflows/build-test.yml` | Build-Test Workflow |

---

## ✅ Release-Checkliste

Vor jedem Release:

```
□ CHANGELOG.md aktualisiert
□ Version in __init__.py angepasst
□ Lokaler Build erfolgreich (.\build.ps1)
□ Tests grün (pytest tests/)
□ Git Status sauber (git status)
□ Auf main/master Branch
□ Code gepusht
□ Release Notes reviewt
```

---

## 🐛 Häufige Probleme

### "Workflow ist fehlgeschlagen"
- GitHub → Actions → Failed Workflow → Details
- Meist: Dependencies nicht installiert oder Icon fehlt

### "ZIP ist beschädigt"
- Prüfe Struktur: `unzip -l RHWoWSync-v0.2.0-win64.zip`
- Sollte anzeigen: RHWoWSync.exe, README.md, CHANGELOG.md

### "Release ist nicht sichtbar"
- Privates Repo? → GitHub Release ist nicht öffentlich!
- Siehe "Wichtig: Privates Repo" oben

---

## 🎯 Nächste Versionen

| Version | Ziel | Status |
|---------|------|--------|
| **0.1.0** | Initial Release | ✅ Done |
| **0.2.0** | XPGoldTracker Support | 🏗️ In Arbeit |
| **0.2.1** | Bug-Fixes | ⏳ Geplant |
| **0.3.0** | Weitere AddOns | 📋 Geplant |
| **1.0.0** | Produktionsreife | 🎯 Ziel |

---

## 📖 Weitere Ressourcen

- 📄 [Changelog-Standard](https://keepachangelog.com/)
- 🏷️ [Semantic Versioning](https://semver.org/)
- ⚙️ [GitHub Actions](https://docs.github.com/en/actions)
- 🔨 [PyInstaller](https://pyinstaller.org/)
- 🧪 [Build-Test Workflow](docs/RELEASE-WORKFLOW.md)

---

## 👤 Maintainers

- **rerlache**: Repository Owner

---

**Letzte Aktualisierung**: 2026-12-21  
**Nächste Review**: Nach Release v0.2.0
