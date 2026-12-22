"""Read RHToolsCore metadata without requiring the addon."""

from pathlib import Path

from ..base import AddonAdapter
from ..sagalog.reader import LuaDataError, read_assignment


class RHToolsCoreAdapter(AddonAdapter):
    @property
    def addon_id(self) -> str:
        return "rhtoolscore"

    @property
    def addon_name(self) -> str:
        return "RHToolsCore"

    def validate_forever_folder(self, forever_folder: Path) -> dict:
        root = forever_folder.resolve(strict=True)
        if not root.is_dir() or root.name != "_forever_":
            raise ValueError("Select the '_forever_' folder")
        files = list((root / "WTF" / "Account").glob("*/SavedVariables/RHToolsCore.lua"))
        if not files:
            raise FileNotFoundError("RHToolsCore SavedVariables not found")
        if len(files) != 1:
            raise LuaDataError("Multiple RHToolsCore accounts found")
        return {"saved": files[0]}

    def read_saved_variables(self, lua_file: Path) -> dict:
        data = read_assignment(lua_file, b"RHToolsDB")
        if type(data.get("schemaVersion")) is not int or data["schemaVersion"] != 1:
            raise LuaDataError("Unsupported RHToolsCore schema")
        for field in ("registeredAddons", "syncMetadata", "settings"):
            if not isinstance(data.get(field), dict):
                raise LuaDataError(f"Invalid RHToolsCore {field}")
        return data

    def sync(self, **kwargs) -> None:
        raise NotImplementedError("RHToolsCore has no supported portal sync protocol")
