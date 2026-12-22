# Version Management

Die Anwendungsversion und ihre numerischen Komponenten stehen in
[version.py](src/rh_wow_forever_sync/version.py). Vor einem Release müssen
`__version__` und `__version_info__` auf die Basisversion `X.Y.Z` gesetzt
werden. Auch bei Pre-Releases bleibt die Anwendungsversion numerisch; der
Zusatz wie `-rc.1` steht im Git-Tag und im GitHub Release.

Der Workflow prüft, dass die Basisversion im Tag mit `__version__`
übereinstimmt. PyInstaller übernimmt die Anwendungsversion und Metadaten
aus derselben Datei in die EXE. Die Version in
[pyproject.toml](pyproject.toml) ist separate Paketmetadaten und steuert den
Windows-Release nicht.

Tagformate, Changelog-Regeln und die manuelle Veröffentlichung sind in
[RELEASES.md](RELEASES.md) beschrieben. Das alte Skript
[update-version.ps1](update-version.ps1) erstellt selbst Commits und Tags,
unterstützt die hier definierten Pre-Release-Tags nicht und ist deshalb nicht
Bestandteil des dokumentierten Release-Prozesses.
