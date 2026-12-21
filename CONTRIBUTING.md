# Contributing to WoW Addon SyncTool

Thank you for your interest in contributing! This document provides guidelines for developing this project.

## Development Setup

1. Clone the repository
2. Create a virtual environment:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   ```
3. Install development dependencies:
   ```bash
   pip install -r requirements.txt
   pip install -r requirements-build.txt
   ```

## Project Structure

- **app.py**: Windows system tray application and configuration UI
- **sync.py**: Core synchronization engine and API client
- **lua_data.py**: Lua SavedVariables file parsing
- **windows.py**: Windows-specific integration (file locking, etc.)
- **tests/**: Test suite

## Running Tests

```bash
python -m pytest tests/ -v
```

## Building

### For Development

Simply run the Python files directly:
```bash
python app.py
```

### For Distribution

Build a Windows executable using PyInstaller:
```powershell
.\build.ps1
```

This creates `dist\SagaLogSync.exe`.

## Architecture Decisions

- **Lua Parser**: Custom implementation in `lua_data.py` to avoid external Lua dependencies
- **Atomic Writes**: Using temp files and rename operations for safety
- **SQLite Storage**: Local database for reliable sync state and conflict tracking
- **System Tray**: Lightweight presence without requiring always-on windows
- **HTTPS Only**: Security requirement for API communication

## Adding Support for New Addons

To extend this tool for a new addon:

1. **Addon Requirements**:
   - Must have Lua sync code that writes to `Core/SyncInbox.lua`
   - Must write data in the expected JSON format with `syncId`, `type`, `text`, etc.

2. **API Requirements**:
   - HTTPS endpoint following SagaLog v2 API specification
   - Device pairing endpoint
   - Connection status endpoint
   - Conflict resolution capability

3. **Minimal Code Changes**:
   - Update path validation in `app.py:validate_paths()`
   - The sync engine in `sync.py` is addon-agnostic
   - Build configuration may need updates

## Code Style

- Follow PEP 8
- Use type hints where practical (Python 3.11+)
- Keep functions focused and well-documented
- Comment complex logic, not obvious code

## Testing

- Write tests for new functionality
- Tests should be in `tests/` directory
- Use descriptive test names
- Aim for coverage of critical paths (sync logic, conflict resolution)

## Security Considerations

- Never store passwords or API tokens in code
- Always use HTTPS for API communication
- Validate all external data (Lua files, API responses)
- Use secure token handling for device pairing

## Reporting Issues

- Use GitHub Issues for bug reports
- Include Python version, Windows version, and error messages
- For sync issues, include relevant log excerpts (redacted if necessary)

## License

By contributing, you agree that your contributions will be licensed under the same license as the project (MIT).
