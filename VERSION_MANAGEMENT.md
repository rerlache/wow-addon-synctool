# Version Management Guide

Dieses Projekt nutzt **zentrale Versionsverwaltung** – alle Versionen und Metadaten werden an einem Ort verwaltet und automatisch in Build & Release Pipeline genutzt.

---

## 📋 Single Source of Truth

**Einzige Versionsdatei:** [`src/rh_wow_forever_sync/version.py`](src/rh_wow_forever_sync/version.py)

```python
VERSION = "1.0.0"
AUTHOR = "rerlache"
COPYRIGHT = "Copyright (c) 2024 rerlache"
PROJECT_NAME = "RH Forever Sync"
DESCRIPTION = "World of Warcraft addon synchronization tool"
```

---

## 🔄 Automatische Integration Überall

| Komponente | Liest Version Von | Nutzt Für |
|-----------|------------------|-----------|
| **Build-Script** (`build.ps1`) | `version.py` | EXE-Dateiname, Versionsnummer in Info |
| **Release-Workflow** (`.github/workflows/release.yml`) | `version.py` | Validierung, GitHub Release, ZIP-Namen |
| **Python-Paket** (`__init__.py`) | `version.py` | Runtime `--version` Flag |
| **Changelog** (`CHANGELOG.md`) | Manuell | Dokumentation der Änderungen pro Version |

---

## 🚀 Versionsnummer Aktualisieren

### Methode 1: Automatisiert (Empfohlen)

```powershell
# Version aktualisieren + Changelog + Git-Tag automatisch erstellen
.\update-version.ps1 -NewVersion "1.0.1" -Message "Bugfixes and improvements"
```

Das Skript:
- ✅ Aktualisiert `version.py`
- ✅ Aktualisiert `CHANGELOG.md` mit Datum
- ✅ Erstellt Git-Commit
- ✅ Erstellt Git-Tag (`v1.0.1`)
- ✅ Zeigt nächste Schritte an

**Nach dem Skript:**
```bash
git push origin main --tags
```

GitHub Actions startet automatisch den Release-Workflow! 🎉

---

### Methode 2: Manuell (wenn nötig)

**Schritt 1:** `version.py` aktualisieren
```python
VERSION = "1.0.1"  # Alte Version war "1.0.0"
```

**Schritt 2:** Git-Tag erstellen
```bash
git add src/rh_wow_forever_sync/version.py
git commit -m "Release v1.0.1

- Bugfix für XY
- Verbesserung von Z"
git tag -a v1.0.1 -m "Version 1.0.1"
```

**Schritt 3:** Pushen mit Tags
```bash
git push origin main --tags
```

---

## ⚠️ Wichtige Regeln

| ✅ Richtig | ❌ Falsch | Warum |
|-----------|---------|-------|
| `version.py` → `v1.0.0` Tag | Tag und Code unterscheiden | Workflow validiert Übereinstimmung |
| Semantic Versioning (1.2.3) | Willkürliche Nummern | Standard für Releases |
| `v` Prefix in Git-Tag | Kein Prefix (`1.0.0`) | GitHub Actions erkennt nur `v`-Tags |
| Erst Code, dann Tag | Tag ohne Commit | Tag muss einen Commit referenzieren |

---

## 🔍 Debugging & Verifikation

### Version im Build überprüfen
```powershell
# Beim Ausführen zeigt build.ps1 die Version:
.\build.ps1
# Output: ✓ Version gelesen: 1.0.0
```

### Version in der EXE überprüfen
```bash
RHWoWSync.exe --version
# Output: RH Forever Sync v1.0.0
```

### Git-Tags überprüfen
```bash
git tag -l
# Output: v1.0.0, v1.0.1, etc.
```

### Release-Workflow-Status
1. GitHub → "Actions" Tab
2. "Release Build" Workflow
3. Klick auf den neuesten Run

---

## 📚 Weitere Informationen

**Siehe auch:**
- [build.ps1](build.ps1) – Build-Script mit automatischer Versionserkennung
- [.github/workflows/release.yml](.github/workflows/release.yml) – Release-Workflow mit Validierung
- [src/rh_wow_forever_sync/version.py](src/rh_wow_forever_sync/version.py) – Die zentrale Versionsdatei
- [CHANGELOG.md](CHANGELOG.md) – Versionshistorie und Änderungen

