# WoW Addon SyncTool

**RH - WoW: Forever Tool SyncClient** — Sync your data from addons to the web-portal

A Python-based Windows system tray companion application for bidirectional synchronization of World of Warcraft addon data (tasks, history, completions, deletions) with a web-based portal.

Originally developed for [SagaLog](https://github.com/rerlache/SagaLog), this tool is now a standalone project designed to support multiple addons with web-sync capabilities.

## Features

- 🔄 **Bidirectional Sync**: Automatically synchronize addon data with a web portal
- 💾 **Durable Storage**: Local SQLite database for reliable data management
- 🔐 **Secure**: HTTPS-only API communication with device pairing
- ⏱️ **Smart Timing**: File watching (2s) and web polling (30s) for efficient sync
- 🛡️ **Safe**: Atomic writes, never touches SavedVariables directly
- 🎮 **Multi-Character**: Sync all characters in a WoW account
- 🪟 **System Tray**: Lightweight Windows system tray application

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

To add support for a new addon:

1. Ensure the addon has a sync-enabled version with Lua sync code
2. Create a compatible web API endpoint (following SagaLog's v2 API specification)
3. Update path validation in `app.py` as needed
4. The sync engine (`sync.py`) is addon-agnostic and should work with minimal changes

## License

See LICENSE file for details.
