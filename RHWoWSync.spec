# -*- mode: python ; coding: utf-8 -*-
import re
import runpy

from PyInstaller.utils.hooks import copy_metadata
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

metadata = runpy.run_path('src\\rh_wow_forever_sync\\version.py')
version = metadata['__version__']
match = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)(?:-(?:alpha|beta|rc)\.\d+)?', version)
if not match or any(int(part) > 65535 for part in match.groups()):
    raise ValueError(f'Unsupported Windows file version: {version}')
version_tuple = tuple(int(part) for part in match.groups()) + (0,)
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=version_tuple, prodvers=version_tuple),
    kids=[
        StringFileInfo([
            StringTable('040904B0', [
                StringStruct('CompanyName', metadata['__organization__']),
                StringStruct('FileDescription', metadata['__description__']),
                StringStruct('FileVersion', version),
                StringStruct('InternalName', 'RHWoWSync'),
                StringStruct('LegalCopyright', metadata['__copyright__']),
                StringStruct('OriginalFilename', 'RHWoWSync.exe'),
                StringStruct('ProductName', metadata['__title__']),
                StringStruct('ProductVersion', version),
            ]),
        ]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])]),
    ],
)

datas = [('assets/RHWoWFToolsLogo-Compact.png', 'assets'), ('assets/RHWoWFToolsLogo-Compact.ico', 'assets'), ('assets/RHWoWFToolsLogo-Header.png', 'assets'), ('assets/RHWoWFToolsLogo-Square.png', 'assets')]
datas += [('src\\rh_wow_forever_sync\\core\\apply_update.ps1', 'rh_wow_forever_sync\\core')]
datas += copy_metadata('Pillow')
datas += copy_metadata('pystray')


a = Analysis(
    ['src\\rh_wow_forever_sync\\__main__.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=['pystray._win32'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='RHWoWSync',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets\\RHWoWFToolsLogo-Compact.ico'],
    version=version_info,
)
