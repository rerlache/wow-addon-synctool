# RH - WoW Forever Tools: Sync Client

**Bidirectional sync companion** for World of Warcraft addons with web portal integration.

A Python-based Windows system tray companion application for seamless synchronization of addon data (tasks, history, completions, deletions) between your World of Warcraft installation and the [RH - WoW Forever Tools web portal](https://github.com/rerlache/wow-addons/tree/main/web-interface).

Part of the **RH - WoW Forever Tools** suite of World of Warcraft addons crafted as a passion project.

## Features

- 🔄 **Bidirectional Sync**: Automatically synchronize addon data with the web portal
- 💾 **Durable Storage**: Local SQLite database for reliable data management
- 🔐 **Secure**: HTTPS-only API communication with device pairing
- ⏱️ **Smart Timing**: File watching (2s) and web polling (30s) for efficient sync
- 🛡️ **Safe**: Guarded, backed-up and atomic addon imports
- 🎮 **Multi-Character**: Sync all characters in a WoW account
- 🪟 **System Tray**: Lightweight Windows system tray application
- 🧩 **Modular**: Addon-agnostic design supporting multiple addons with web-sync
- ⚙️ **Settings**: Central settings for updates, logging and the WoW: Forever game launcher
- ℹ️ **About**: Update status, repository and local application version

RHToolsCore is optional: SagaLog and XPGoldTracker data can be read without it.
The XPGoldTracker reader supports both the legacy account-wide `XPGoldTrackerDB`
and current per-character `XPGoldDB` SavedVariables. The tray setup and portal
upload are not yet compatible with the current per-character format and API;
do not rely on XPGoldTracker portal sync. RHToolsCore metadata is read-only and
has no portal synchronization.

An uninitialized per-character `XPGoldDB = nil` file is skipped without
discarding valid account-wide data; its file path and the reason are logged.
Malformed sources and duplicate character GUIDs still stop XPGoldTracker sync.

HTTPS requests use the operating system's trusted certificate authorities,
including on Windows. The bundled Requests CA store is also retained.
Only trust certificates and TLS-inspection software approved for your network.

XPGoldTracker diagnostics in `%LOCALAPPDATA%\RHWoWSync\sync.log` identify the
catalog and SavedVariables stages, the number of sources and snapshots, and
account-filter counts. A catalog failure occurs before addon data is read;
inspect the preceding catalog error for the cause. The added diagnostics do
not include tokens or SavedVariables contents.
Character data without a portal account ID is accepted only from the WoW
account selected during pairing; explicitly conflicting account IDs are
rejected. Uploads remain queued until the portal confirms the submitted
character IDs and capture times.
Character registration accepts either `id` or `characterId` from the portal;
invalid, conflicting or ambiguous identifiers are rejected.
Snapshot uploads use the portal's `requestId` and flat snapshot format. The
request ID is stable when retrying the same queued records. Queue
deduplication tracks snapshot content rather than only the session start.

SagaLog imports are staged in its addon inbox. When WoW is closed, the client
validates the complete batch and its local preconditions, backs up SavedVariables,
and applies it atomically; the portal is acknowledged only after the receipt is
persisted. While WoW is running, SavedVariables and the inbox are not modified:
an already staged batch can be imported by the addon, otherwise it remains queued
until the game closes. The inbox and SavedVariables backups are kept next to their
original files. Process enumeration fails closed, but cannot prevent WoW from
starting in the small interval after the final check.

### Queue editor

Open **Queue** in the configured SyncTool window to inspect SagaLog requests and
XPGoldTracker snapshots. The sync worker stops after any active request finishes
and returns to its previous pause state when the queue window closes. Select an
editable entry to change its JSON fields. Before saving, the tool backs up the
database, archives the original and creates a new request identity; archived
entries remain read-only.
The queue window has a minimum size and keeps its action buttons visible when resized.

Only basic local schema checks are performed; the portal may still reject an
edit. If the previous request actually reached the portal, a replacement can
cause a conflict or duplicate data. Editing a queue entry does not change
SavedVariables: a later sync can upload a different current local value.

## Quick Start

### Requirements

- Python 3.12+
- Windows OS
- An addon with sync support and a compatible web API

### Installation

1. Clone this repository
2. Create and activate virtual environment:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   ```

3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. Run the application:
   ```bash
   python -m rh_wow_forever_sync
   ```

### Building Windows Executable

```powershell
.\build.ps1 -OutputDirectory "dist"
```

This creates a standalone `dist\RHWoWSync\RHWoWSync.exe` with no Python installation required.

## Project Structure

```
src/rh_wow_forever_sync/
├── __init__.py          # Package info and version
├── __main__.py          # Entry point for python -m execution
├── ui/
│   └── tray.py         # Tkinter + pystray Windows tray UI
├── core/
│   ├── synchronization/
│   │   └── engine.py   # Core sync logic and API client
│   ├── api/            # API client (placeholder)
│   ├── authentication/ # Authentication (placeholder)
│   ├── config/         # Configuration management (placeholder)
│   ├── logging/        # Logging setup (placeholder)
│   └── wow/            # WoW-specific helpers (placeholder)
├── addons/
│   ├── base.py         # AddonAdapter abstract base class
│   ├── registry.py     # Addon registration system
│   ├── sagalog/
│   │   ├── adapter.py  # SagaLog validation, path resolution
│   │   ├── manifest.py # Addon metadata (name, ID, version)
│   │   └── reader.py   # Lua SavedVariables parser
│   └── xpgoldtracker/  # Placeholder for future addon
└── utils/
    └── windows.py      # Windows DPAPI encryption, Mutex

assets/                 # Application resources
├── RHWoWFToolsLogo-Compact.png   # Tray icon source
├── RHWoWFToolsLogo-Compact.ico   # Window/file icon
├── RHWoWFToolsLogo-Header.png    # UI header image
└── RHWoWFToolsLogo-Square.png    # Square variant

build.ps1              # PowerShell build script for executable
setup.py               # Package configuration for installation
requirements.txt       # Python dependencies
```

## Configuration

When you run the sync tool:

1. **Select Addon Folder**: Choose the `_forever_` folder (or the game edition folder for your WoW installation)
2. **Select WoW account**: If multiple folders exist under `WTF\Account`, choose
   the desired account in the dropdown. A single account is selected automatically.
   Existing pairings retain the account recorded in their SavedVariables paths.
3. **Validation**: The tool auto-detects the addon structure:
   - `.toc` file in `_forever_\Interface\addons\<AddonName>\`
   - SavedVariables in `_forever_\WTF\Account\<Account>\SavedVariables\<AddonName>.lua`
   - SyncInbox in `_forever_\Interface\addons\<AddonName>\Core\SyncInbox.lua`
4. **API Setup**: Configure HTTPS connection to your web portal
5. **Device Pairing**: Generate and exchange pairing codes with the web portal
6. **Addon connection**: The paired window shows your Connection ID and a Copy
   button for it and each addon command. The Connection ID links an addon to
   RHWoWSync; it is distinct from the Account ID and is not a password or API
   token. Web synchronization is optional for the addons.
7. **Activate each desired addon**: Copy its complete command from the window
   (with your actual Connection ID), enter it in WoW, type `/reload`, exit WoW,
   then select **Sync Now**:
   - SagaLog: `/sagalogsync <Connection-ID>`
   - XPGoldTracker: `/xgtsync <Connection-ID>`

   XPGoldTracker portal sync has the compatibility limitation noted above.
8. **Automatic Sync**: The tool handles subsequent syncs in the background

If the portal reports that the device has been revoked, the client opens setup
again. A network failure or another API error does not reset the pairing.
After a new pairing, the old configuration is backed up and the previous
device's local queues remain separate; pending changes are not transferred
automatically to the new device.

### Settings and About

Open **Settings** from the configured application window or the system tray
menu. The central page contains General, Updates, Logging, Game Launcher and
About sections. Settings are stored with the existing
`%LOCALAPPDATA%\RHWoWSync\config.json` configuration and preserve unknown or
older fields.

- General: start minimized, tray minimization, Windows autostart consent,
  language-independent notifications.
- Updates: automatic update checks, Beta Access and update status. Use
  **Install Update** to confirm a verified download, stop synchronization and
  restart with the new EXE. The previous EXE is retained as a backup beside it.
  Automatic downloads are not yet available. Releases without `SHA256SUMS.txt`
  are shown with a warning and cannot be installed by the button. Older releases
  can be viewed under About > Open GitHub Releases.
- Logging: file logging, log level, size and backup limits, rotation and
  diagnostic export. Tokens and common credential fields are redacted.
- Game Launcher: direct `Wow.exe` launch or Battle.net launch, duplicate
  detection, launch delay and a manual executable fallback.
- About: installed version, update channel, update status and GitHub Releases.

## Development

### Architecture

The sync ecosystem is split into layers:

- **Lua Parser** (`addons/sagalog/reader.py`): Parses WoW's Lua SavedVariables format (read-only)
- **Addon Adapter** (`addons/*/adapter.py`): Addon-specific validation, path resolution, and sync hooks
- **Sync Engine** (`core/synchronization/engine.py`): Handles all sync logic, conflicts, and API communication
- **UI Layer** (`ui/tray.py`, `utils/windows.py`): Windows system tray interface and configuration

### Adding a New Addon

To add support for a new addon (e.g., XPGoldTracker):

1. **Create addon module**:
   ```
   src/rh_wow_forever_sync/addons/xpgoldtracker/
   ├── __init__.py
   ├── manifest.py
   ├── adapter.py
   └── reader.py (optional, if custom SavedVariables parsing needed)
   ```

2. **Implement `manifest.py`**:
   ```python
   ADDON_NAME = "XPGoldTracker"
   ADDON_ID = "xpgoldtracker"
   SYNC_VERSION = 1
   SYNC_FILES = ["Core/Sync.lua", "Core/SyncInbox.lua"]
   ```

3. **Implement `adapter.py`**:
   ```python
   from ..base import AddonAdapter
   
   class XPGoldTrackerAdapter(AddonAdapter):
       addon_id = "xpgoldtracker"
       addon_name = "XP Gold Tracker"
       
       def validate_forever_folder(self, folder: Path) -> dict:
           # Validate addon structure, return {toc, saved, inbox, addon_folder}
           ...
       
       def read_saved_variables(self, path: Path) -> dict:
           # Parse SavedVariables.lua and return structured data
           ...
   ```

4. **Register in `addons/registry.py`**:
   ```python
   from .xpgoldtracker.adapter import XPGoldTrackerAdapter
   
   ADAPTERS = {
       "sagalog": SagaLogAdapter,
       "xpgoldtracker": XPGoldTrackerAdapter,
   }
   ```

5. **Update UI** (optional): Modify `ui/tray.py` to let users select which addon to sync

### Running Tests

```bash
python -m pytest tests/
```

## Addon Integration Checklist

For a new addon to work with this sync tool:

- [ ] Addon has sync-enabled version with `Core/Sync.lua` and `Core/SyncInbox.lua`
- [ ] Addon writes sync data in expected format: `{syncId, type, text, details, tags, done, completedAt}`
- [ ] Web API has pairing, status, and sync endpoints (HTTPS)
- [ ] Addon adapter created with `validate_forever_folder()` and `read_saved_variables()`
- [ ] Adapter registered in `addons/registry.py`
- [ ] `.toc` file includes both sync support files in file list

## Deployment

The built `dist\RHWoWSync\` directory is fully standalone:
- No Python installation required
- No external dependencies needed
- Just copy to desired location and run `RHWoWSync.exe`

For end users, distribute the entire `RHWoWSync` folder.

## Known Limitations

- Windows only (uses DPAPI for credential encryption)
- Requires HTTPS API connection
- Supports one WoW account per installation

## License

See LICENSE file for details.

