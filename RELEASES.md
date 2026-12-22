# Release-Prozess

RHWoWSync ist eine eigenständige Windows-Anwendung, kein WoW-Addon. Der
Release-Prozess veröffentlicht ausschließlich auf GitHub; es gibt keine
CurseForge-Integration.

## Validierung

[validate.yml](.github/workflows/validate.yml) läuft bei Pushes auf `main`
und `develop`, bei Pull Requests und vor jedem Release:

1. Windows x64 und Python 3.11 einrichten; die Build-Abhängigkeiten aus
   [requirements-build.txt](requirements-build.txt) installieren.
2. Python-Syntax prüfen und alle Tests ausführen.
3. Die bestehende Ruff-Konfiguration verwenden. Python-Code in `src` und
   `tests` wird vollständig geprüft; verbleibende Verstöße blockieren die
   Validierung.
4. Mit PyInstaller und [RHWoWSync.spec](RHWoWSync.spec) eine Onefile-EXE
   bauen. EXE-Metadaten, ZIP-Inhalt und Dateihashes prüfen und die entpackte
   EXE mit `--check` starten.

Ein erfolgreicher Push auf `main` veröffentlicht **kein** Release.

## Versionen und Changelog

- Stable: `vX.Y.Z`, z. B. `v1.2.3`.
- Pre-Release: `vX.Y.Z-alpha.N`, `vX.Y.Z-beta.N` oder `vX.Y.Z-rc.N`,
  z. B. `v1.2.3-rc.1`.
- Alle Zahlen sind nichtnegative Dezimalzahlen ohne führende Nullen. Die drei
  Windows-Versionskomponenten dürfen höchstens 65535 sein.
- Tags müssen annotiert sein. Andere Tags lösen ebenfalls den Workflow aus,
  werden aber abgelehnt.
- `__version__` in [version.py](src/rh_wow_forever_sync/version.py) enthält
  die vollständige Version einschließlich eines möglichen Pre-Release-Zusatzes.
  `__version_info__` wird daraus abgeleitet und enthält die numerischen
  Komponenten. Der Workflow gleicht die vollständige Version mit dem Tag ab.
- Der Abschnitt `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md) bleibt für
  unveröffentlichte Änderungen erhalten. Für einen Stable-Tag ist genau ein
  nichtleerer Abschnitt `## [X.Y.Z]` erforderlich. Bei einem Pre-Release wird
  `## [X.Y.Z-rc.N]` bzw. der jeweilige exakte Abschnitt verwendet, falls
  vorhanden; andernfalls weist der Release-Text ausdrücklich auf den fehlenden
  versionsbezogenen Eintrag hin. `[Unreleased]` wird nie als Ersatz verwendet.
  Doppelte oder leere passende Abschnitte führen zum Fehler.

## Veröffentlichung per Git-Tag

Nach erfolgreicher lokaler Prüfung und Aktualisierung von Version und
Changelog die Release-Metadaten vor dem Taggen prüfen:

```powershell
python scripts\release_metadata.py --tag v1.2.3 --notes release-notes.md
```

Tag durch die vorgesehene Version ersetzen und die erzeugten Release Notes
prüfen. Danach den Commit auf `main` pushen, einen annotierten Tag auf diesem
Commit erstellen und einzeln pushen:

```powershell
# Stable:
git tag -a v1.2.3 -m "Release v1.2.3"
git push origin v1.2.3

# Alternativ, für ein Pre-Release:
git tag -a v1.2.3-rc.1 -m "Pre-release v1.2.3-rc.1"
git push origin v1.2.3-rc.1
```

[release.yml](.github/workflows/release.yml) prüft Tag und Metadaten, führt
die vollständige Validierung aus und prüft, ob ein Release bereits existiert.
Anschließend erstellt er zunächst einen Entwurf mit beiden Artefakten und
veröffentlicht ihn erst nach erfolgreichem Upload. Pre-Releases werden als
solche markiert. Bestehende Releases oder Assets werden nicht überschrieben;
ein bereits vorhandener Entwurf muss vor einem erneuten Versuch manuell
untersucht werden. Releases derselben Tag-Version laufen nicht parallel.
Ein erneuter Lauf verwendet weiterhin den Commit des Tags; spätere Änderungen
an Version oder Changelog auf `main` korrigieren den vorhandenen Tag nicht.

## Artefakte

- `RHWoWSync.exe`
- `RHWoWSync-vX.Y.Z-win64.zip` bzw. z. B.
  `RHWoWSync-v1.2.3-rc.1-win64.zip` für ein Pre-Release
- `SHA256SUMS.txt` mit SHA-256-Prüfsummen für EXE und ZIP

Das ZIP enthält im Wurzelverzeichnis genau `RHWoWSync.exe` und `README.md`
(aus [RELEASE_README.md](RELEASE_README.md)). Icons und benötigte
Python-Ressourcen sind gemäß Spec in der Onefile-EXE eingebettet. Der
Laufzeitcheck prüft unter anderem die gepackten Pillow-/pystray-Metadaten,
Icons und DPAPI; er ersetzt keinen vollständigen interaktiven Anwendungstest.
Die Prüfsummendatei erkennt Übertragungsfehler, beweist aber nicht die
Authentizität des Herausgebers: Wer das Release verändern kann, kann auch
die Prüfsummen ersetzen. Für stärkeren Schutz sind Codesignierung oder
verifizierbare Build-Attestierungen gesondert einzurichten.

## Lokale Prüfung

```powershell
python -m pip install -r requirements-build.txt pytest==8.3.5 ruff==0.11.13
python -m compileall -q src tests scripts
python -m pytest tests -v --tb=short
python -m ruff check scripts\release_metadata.py tests\test_release_metadata.py
python -m ruff check src tests --statistics
python -m PyInstaller --noconfirm --clean --distpath dist RHWoWSync.spec
.\scripts\package.ps1 -ExePath dist\RHWoWSync.exe -ArchivePath test-package.zip -Version "1.2.3"
```

Beim letzten Befehl `1.2.3` durch die aktuelle Basisversion ersetzen und
einen noch nicht existierenden ZIP-Pfad wählen. Ältere lokale Release-Skripte
bilden nicht diesen CI-Prozess ab; insbesondere können sie Tags erstellen.
