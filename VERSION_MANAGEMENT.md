# Version Management

Die Anwendungsversion steht in [version.py](src/rh_wow_forever_sync/version.py).
Vor einem Release wird `__version__` auf die vollständige Version gesetzt,
z. B. `1.2.3` oder `1.2.3-rc.1`. Die numerischen Komponenten in
`__version_info__` werden daraus abgeleitet.

Der Workflow prüft, dass die vollständige Version im Tag mit `__version__`
übereinstimmt. PyInstaller übernimmt die Anwendungsversion und Metadaten
aus derselben Datei in die EXE. Die Version in
[pyproject.toml](pyproject.toml) ist separate Paketmetadaten und steuert den
Windows-Release nicht.

Tagformate, Changelog-Regeln und die manuelle Veröffentlichung sind in
[RELEASES.md](RELEASES.md) beschrieben. Das alte Skript
[update-version.ps1](update-version.ps1) erstellt selbst Commits und Tags
und ist deshalb nicht Bestandteil des dokumentierten manuellen
Release-Prozesses.
