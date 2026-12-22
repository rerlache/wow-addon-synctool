# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.4] - 2026-12-23

### Fixed
- Skip and log uninitialized per-character XPGoldTracker data while continuing
  to synchronize valid account-wide and per-character data.
- Continue rejecting malformed SavedVariables and duplicate character GUIDs.

## [1.1.3] - 2026-12-22

### Changed
- Improved the connection setup screen with a selectable Connection ID and
  copyable SagaLog and XPGoldTracker commands.
- Added English and German setup guidance explaining optional web synchronization,
  the distinction between connection and account IDs, and the in-game steps.

## [1.1.2] - 2026-12-22

### Added
- A confirmed update installation button with checksum verification, runtime check,
  application restart and an executable backup.
- Settings and About pages, including access from the system-tray menu.
- Configurable logging, redacted log export and WoW launcher controls.
- GitHub release checks with stable and beta channels and checksum-verified download support.
- Queue editor and WoW account selection.
- XPGoldTracker-Addon-Support (einseitige Synchronisierung: Gerät → Server)
- Dynamisches Addon-Registry-System für erweiterbare Multi-Addon-Unterstützung
- Validierung von SavedVariablesPerCharacter-Daten mit GUID-Prüfung
- Snapshot-Extraktion mit Item-Limit und Zone-Mapping
- Automatischer Build mit PyInstaller (Single-File EXE, 22MB)

### Changed
- Improved multi-addon synchronization, XPGoldTracker integration and SavedVariables handling.
- Release builds now include SHA-256 checksums.
- Projekstruktur umgestellt auf modulares Addon-System (`src/rh_wow_forever_sync/addons/`)
- Build.ps1 optimiert für `--onefile` PyInstaller-Output
- Verbesserte Fehlerbehandlung bei nicht aktiver Virtual Environment

### Fixed
- Update checks recognize releases that lack a checksum file while blocking automatic downloads for them.
- Build-Fehler durch Cleanup des dist-Ordners bei aktiven EXE-Prozessen

Update installation requires confirmation; automatic downloads are not yet available.

## [0.1.0] - 2026-12-21

### Added
- Initial stable release as standalone project
- Support for multi-addon synchronization framework
- Windows system tray application
- Device pairing and secure token management
- Bidirectional sync with web portal (SagaLog)
- SQLite-based local storage
- Comprehensive test suite (23 tests)
- Modern Python packaging (setup.py, pyproject.toml)
- Developer documentation (CONTRIBUTING.md)

### Changed
- Rebranded from SagaLog-specific tool to RH - WoW Forever Tools platform
- Updated UI to support addon-agnostic path selection
- Modernized asset branding with RH - WoW Forever Tools logo
- Generalized sync command from `/sagalogsync` to `/rhaddonSync`
- Internationalized UI (English/German support ready)

### Removed
- SagaLog-specific icon assets (SagaLog.ico, SagaLog.jpg)
- Hardcoded SagaLog path validation
- German-only UI strings (now supports both English and German)

## Notes

This is the foundation for the RH - WoW Forever Tools ecosystem. The sync client is designed to support multiple addons with web synchronization capabilities, starting with SagaLog and expanding to other addons as they receive sync support.






