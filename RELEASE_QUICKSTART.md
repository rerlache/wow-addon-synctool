# Release Quick-Start

1. Tests und Windows-Build wie in [RELEASES.md](RELEASES.md) prüfen.
2. Die numerische Basisversion in
   [version.py](src/rh_wow_forever_sync/version.py) aktualisieren.
3. Für Stable-Releases einen nichtleeren, versionsgenauen Abschnitt in
   [CHANGELOG.md](CHANGELOG.md) ergänzen. `[Unreleased]` beibehalten.
4. Änderungen committen und nach `main` pushen.
5. Einen annotierten Tag erstellen und pushen:

```powershell
git tag -a v1.2.3 -m "Release v1.2.3"
git push origin v1.2.3
```

Für eine Vorabversion z. B. `v1.2.3-rc.1` statt `v1.2.3` verwenden. Der
Tag-Push startet den Release-Workflow; ein gewöhnlicher Push auf `main`
veröffentlicht nichts. Weitere Regeln und Artefakte: [RELEASES.md](RELEASES.md).
