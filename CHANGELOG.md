# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-21

### Added
- Initial stable release as standalone project
- Support for multi-addon synchronization framework
- Windows system tray application
- Device pairing and secure token management
- Bidirectional sync with web portal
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
