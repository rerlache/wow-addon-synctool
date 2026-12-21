# RH - WoW Forever Tools: Sync Client

**Bidirectional sync companion** for World of Warcraft addons with web portal integration.

A Python-based Windows system tray companion application for seamless synchronization of addon data (tasks, history, completions, deletions) between your World of Warcraft installation and the [RH - WoW Forever Tools web portal](https://github.com/rerlache/wow-addons/tree/main/web-interface).

Part of the **RH - WoW Forever Tools** suite of World of Warcraft addons crafted as a passion project.

## Features

- 🔄 **Bidirectional Sync**: Automatically synchronize addon data with the web portal
- 💾 **Durable Storage**: Local SQLite database for reliable data management
- 🔐 **Secure**: HTTPS-only API communication with device pairing
- ⏱️ **Smart Timing**: File watching (2s) and web polling (30s) for efficient sync
- 🛡️ **Safe**: Atomic writes, never touches SavedVariables directly
- 🎮 **Multi-Character**: Sync all characters in a WoW account
- 🪟 **System Tray**: Lightweight Windows system tray application
- 🧩 **Multi-Addon Ready**: Designed to support multiple addons with web-sync

## Quick Start

### Requirements

- Python 3.11+
- Windows OS
- An addon with sync support and a compatible web API

### Installation

1. Clone this repository
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Run the application:
   ```bash
   python app.py
   ```

### Configuration

1. Select your addon's SavedVariables file and `.toc` file
2. Enter your web API base URL (HTTPS required)
3. Generate a device-pairing code from the web portal
4. Enter the pairing code in the tool
5. Copy the connection command into WoW and `/reload`

## Project Structure

```
├── app.py              # Main Windows tray application entry point
├── sync.py             # Core synchronization engine
├── lua_data.py         # Lua SavedVariables parser
├── windows.py          # Windows-specific utilities
├── requirements.txt    # Python dependencies
├── build.ps1           # PowerShell build script for executable
├── SagaLogSync.spec    # PyInstaller specification
└── tests/              # Test suite
```

## Development

### Running Tests

```bash
python -m pytest tests/
```

### Building Windows Executable

```powershell
.\build.ps1
```

This requires PyInstaller and creates `SagaLogSync.exe` in the `dist/` folder.

## Architecture

The sync tool consists of three main components:

- **Lua Parser** (`lua_data.py`): Reads and parses WoW's Lua-format SavedVariables files
- **Sync Engine** (`sync.py`): Handles all synchronization logic, conflict resolution, and API communication
- **UI Layer** (`app.py`, `windows.py`): Provides Windows system tray interface and user configuration

## Extending to Other Addons

This sync client is designed from the ground up to support multiple addons. To add support for a new addon:

1. **Addon Requirements**:
   - Must have a sync-enabled version that writes to `Core/SyncInbox.lua`
   - Must write data in the expected JSON format with `syncId`, `type`, `text`, etc.

2. **API Requirements**:
   - HTTPS endpoint following the v2 API specification
   - Device pairing endpoint
   - Connection status endpoint
   - Conflict resolution capability

3. **Configuration Steps**:
   - Update path validation in `app.py` as needed
   - Register the addon in the web portal
   - The sync engine (`sync.py`) is addon-agnostic and should work with minimal changes

Currently integrated addons:
- **SagaLog** (Tasks & History sync)

## License

See LICENSE file for details.
