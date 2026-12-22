# Contributing to WoW Addon SyncTool

⚠️ **PLEASE READ: This project does NOT accept external contributions or pull requests.**

This is a **personal passion project** maintained by a single developer. While the code is public under the MIT License for reference and learning, we are not accepting:

- 🚫 Pull Requests
- 🚫 Feature Requests via Issues
- 🚫 Bug Reports via Issues
- 🚫 Code Reviews
- 🚫 Collaborators

## Why No Collaboration?

This project is intentionally maintained as a personal project to:
- Maintain a clear vision and design direction
- Avoid complexity from external dependencies/requirements
- Keep the codebase stable and predictable
- Preserve control over release cycles

## What CAN You Do?

✅ **Fork the project** - Create your own version and modify it however you like  
✅ **Learn from the code** - Use it as reference or educational material  
✅ **Use the tool** - Install and run it for your own WoW addon needs  
✅ **Report critical security issues** - See Security section below  

## Security Issues

If you discover a **critical security vulnerability**, please email: **robinhandle86@gmail.com**

Do NOT open a public issue. Please give me reasonable time to patch before public disclosure.

## Development Setup (For Your Own Fork)

If you want to fork and develop your own version:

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

This creates `dist\RHWoWSync.exe`.

The Windows CI validation, release requirements, artifact layout, and manual
annotated-tag publication process are documented in [RELEASES.md](RELEASES.md).

## Architecture Decisions

- **Lua Parser**: Custom implementation in `lua_data.py` to avoid external Lua dependencies
- **Atomic Writes**: Using temp files and rename operations for safety
- **SQLite Storage**: Local database for reliable sync state and conflict tracking
- **System Tray**: Lightweight presence without requiring always-on windows
- **HTTPS Only**: Security requirement for API communication

## Code Style (For Your Fork)

- Follow PEP 8
- Use type hints where practical (Python 3.11+)
- Keep functions focused and well-documented
- Comment complex logic, not obvious code

## Testing (For Your Fork)

- Write tests for new functionality
- Tests should be in `tests/` directory
- Use descriptive test names
- Aim for coverage of critical paths (sync logic, conflict resolution)

## Security Considerations

- Never store passwords or API tokens in code
- Always use HTTPS for API communication
- Validate all external data (Lua files, API responses)
- Use secure token handling for device pairing

## License

This project is licensed under the **MIT License**. See [LICENSE](LICENSE) for details.

You are free to fork and modify this code, but contributions to this repository are not accepted.

---

**Thank you for respecting the vision and boundaries of this personal project!** ✨
