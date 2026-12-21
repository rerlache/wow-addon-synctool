# Release Quick-Start

## 🚀 In 5 Minuten einen Release erstellen

```
┌─────────────────────────────────────────────────────────────┐
│                   RELEASE ERSTELLEN                          │
└─────────────────────────────────────────────────────────────┘

SCHRITT 1: Code ändern und testen
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  ✓ Neue Features implementiert
  ✓ Bugs gefixt
  ✓ Tests grün (pytest tests/)
  ✓ Lokaler Build ok (.\build.ps1)

SCHRITT 2: CHANGELOG.md aktualisieren
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  ÖFFNE: CHANGELOG.md
  
  FINDE:    ## [Unreleased]
  
  ÄNDERE ZU:
  
  ## [0.2.0] - 2026-12-21
  
  ### Added
  - XPGoldTracker-Support
  - Feature 1
  - Feature 2
  
  ### Fixed
  - Bug 1
  
  ## [Unreleased]
  
  (Alle Unreleased-Einträge nach unten verschieben)

SCHRITT 3: Version aktualisieren
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  ÖFFNE: src/rh_wow_forever_sync/__init__.py
  
  ÄNDERE:
    __version__ = "0.2.0"

SCHRITT 4: Committen
━━━━━━━━━━━━━━━━━━
  git add CHANGELOG.md src/rh_wow_forever_sync/__init__.py
  git commit -m "chore: Release v0.2.0"
  git push origin main

SCHRITT 5: Release-Tag erstellen und pushen
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  git tag -a v0.2.0 -m "Release v0.2.0"
  git push origin v0.2.0

🎉 FERTIG!
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  → GitHub Actions startet automatisch
  → Build durchführen
  → ZIP mit README/CHANGELOG packen
  → Release erstellen
  → Artefakte hochladen
  
  Beobachte unter: GitHub → Actions
```

---

## 📊 Was GitHub Actions für dich macht

```
GIT TAG: v0.2.0 gepusht
           ↓
GitHub erkennt Tag
           ↓
release.yml Workflow triggert
           ↓
  ┌────────┴────────┐
  ↓                 ↓
Checkout          Setup Python
  ↓                 ↓
Build EXE        Install Deps
  ↓                 ↓
Zip packen       └────────┬────────┘
  ↓                       ↓
Create Release ←────────┘
  ↓
Upload Artefakte
  ↓
✅ FERTIG
```

---

## 🎁 Release-Paket Inhalt

Nach dem automatischen Build erhältst du:

```
GitHub Release: v0.2.0
├── 📦 RHWoWSync-v0.2.0-win64.zip
│   ├── RHWoWSync.exe     (22 MB)  ← Ausführbare App
│   ├── README.md         (5 KB)   ← Benutzeranleitung
│   └── CHANGELOG.md      (2 KB)   ← Versionshistorie
├── 💾 dist/RHWoWSync.exe
└── 📄 CHANGELOG.md
```

**ZIP-Größe**: ~22-23 MB

---

## 🌐 Verteilung (Wichtig!)

**Das Repo ist privat → GitHub Release ist nicht öffentlich!**

```
┌─────────────────────────────────────────────┐
│  GitHub Release (NICHT öffentlich)          │
│  ↓                                          │
│  Download ZIP von deinem Konto              │
│  ↓                                          │
│  Upload zu öffentlicher Quelle:             │
│  • Eigene Website/Server                    │
│  • Google Drive / Dropbox                   │
│  • CurseForge (wenn Addon dort)             │
│  • WoWInterface                             │
│  ↓                                          │
│  Share Link mit Nutzern                     │
└─────────────────────────────────────────────┘
```

---

## 🔧 Lokale Alternative (wenn GitHub Actions nicht funktioniert)

```bash
cd I:\DEV\personal\wow-addons\SyncTool

# Script starten (fragt nach Bestätigungen)
.\scripts\release.ps1 -Version "0.2.0" -CreateGitTag
```

**Output:**
```
📦 Release-Paket erstellt in: releases/RHWoWSync-v0.2.0-win64.zip
🏷️  Git Tag erstellt: v0.2.0
✅ Prüfe: git push origin v0.2.0
```

---

## ✅ Nach dem Release

```
□ ZIP heruntergeladen von GitHub Release
□ ZIP zu öffentlicher Quelle hochgeladen
□ Download-Link mit Nutzern geteilt
□ CHANGELOG in Ankündigung erwähnt
□ Nächste Version im CHANGELOG planung (`[Unreleased]`)
```

---

## 📋 Tipps

| Problem | Lösung |
|---------|--------|
| GitHub Actions fehlgeschlagen | Sieh Logs: GitHub → Actions → Failed |
| ZIP beschädigt | Prüfe ZIP-Struktur: `unzip -l *.zip` |
| Release nicht sichtbar | Privates Repo! Siehe oben: "Verteilung" |
| Alte EXE blockiert | `taskkill /IM RHWoWSync.exe /F` vor Build |
| Tag nicht gepusht | `git push origin v0.2.0` (nicht nur commit) |

---

## 🎓 Nächste Lektionen

- [Vollständiger Workflow Guide](./docs/RELEASE-WORKFLOW.md)
- [Changelog-Konvention](./CHANGELOG.md)
- [Release Management](./RELEASES.md)
- [Semantic Versioning](https://semver.org/)

---

**Du bist bereit! 🚀 Erstelle jetzt dein Release mit `git push origin v0.2.0`**
