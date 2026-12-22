"""Restricted SavedVariables reader. Never evaluates Lua code."""

import re
from pathlib import Path
from typing import Any

MAX_BYTES = 16 * 1024 * 1024
MAX_NUMBER = 1.7976931348623157e308
NUMBER = re.compile(rb"-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
NAME = re.compile(rb"[A-Za-z_][A-Za-z_0-9]*")
LONG_COMMENT = re.compile(rb"--\[(=*)\[")


class LuaDataError(ValueError):
    pass


class Reader:
    def __init__(self, source: bytes):
        if len(source) > MAX_BYTES:
            raise LuaDataError("SavedVariables exceeds 16 MiB")
        self.source = source.removeprefix(b"\xef\xbb\xbf")
        self.pos = 0
        self.nodes = 0

    def space(self) -> None:
        while self.pos < len(self.source):
            if self.source[self.pos] in b" \t\r\n":
                self.pos += 1
            elif self.source.startswith(b"--", self.pos):
                block = LONG_COMMENT.match(self.source, self.pos)
                if block:
                    closing = b"]" + block.group(1) + b"]"
                    end = self.source.find(closing, block.end())
                    if end < 0:
                        raise LuaDataError("Unterminated Lua block comment")
                    self.pos = end + len(closing)
                else:
                    end = self.source.find(b"\n", self.pos)
                    self.pos = len(self.source) if end < 0 else end + 1
            else:
                break

    def take(self, token: bytes) -> bool:
        self.space()
        if self.source.startswith(token, self.pos):
            self.pos += len(token)
            return True
        return False

    def require(self, token: bytes) -> None:
        if not self.take(token):
            raise LuaDataError(f"Expected {token!r} at byte {self.pos}")

    def value(self, depth: int = 0) -> Any:
        self.nodes += 1
        if depth > 32 or self.nodes > 200_000:
            raise LuaDataError("SavedVariables nesting/node limit exceeded")
        self.space()
        if self.take(b"{"):
            result: dict[Any, Any] = {}
            index = 1
            while not self.take(b"}"):
                if self.take(b"["):
                    key = self.value(depth + 1)
                    if type(key) not in (str, int, float):
                        raise LuaDataError("Invalid table key")
                    self.require(b"]")
                    self.require(b"=")
                    value = self.value(depth + 1)
                else:
                    self.space()
                    start = self.pos
                    name = NAME.match(self.source, start)
                    if name:
                        self.pos = name.end()
                    if name and self.take(b"="):
                        key = name[0].decode("ascii")
                        value = self.value(depth + 1)
                    else:
                        self.pos = start
                        key, value = index, self.value(depth + 1)
                        index += 1
                if key in result:
                    raise LuaDataError("Duplicate table key")
                if value is not None:
                    result[key] = value
                if not self.take(b",") and not self.take(b";"):
                    self.require(b"}")
                    break
            return result
        self.space()
        if self.pos < len(self.source) and self.source[self.pos] in b"\"'":
            quote = self.source[self.pos]
            self.pos += 1
            output = bytearray()
            escapes = {97: 7, 98: 8, 102: 12, 110: 10, 114: 13, 116: 9, 118: 11, 92: 92, 34: 34, 39: 39}
            while self.pos < len(self.source):
                char = self.source[self.pos]
                self.pos += 1
                if char == quote:
                    return output.decode("utf-8")
                if char in (10, 13):
                    raise LuaDataError("Unescaped newline in Lua string")
                if char == 92:
                    if self.pos >= len(self.source):
                        break
                    char = self.source[self.pos]
                    self.pos += 1
                    if 48 <= char <= 57:
                        digits = bytes([char])
                        while len(digits) < 3 and self.pos < len(self.source) and 48 <= self.source[self.pos] <= 57:
                            digits += self.source[self.pos : self.pos + 1]
                            self.pos += 1
                        char = int(digits)
                        if char > 255:
                            raise LuaDataError("Lua byte escape exceeds 255")
                    elif char in escapes:
                        char = escapes[char]
                    elif char == 10:
                        char = 10
                    else:
                        raise LuaDataError("Unsupported Lua escape")
                output.append(char)
            raise LuaDataError("Unterminated Lua string")
        number = NUMBER.match(self.source, self.pos)
        if number:
            self.pos = number.end()
            text = number[0].decode("ascii")
            value = float(text) if any(c in text for c in ".eE") else int(text)
            if not -MAX_NUMBER <= value <= MAX_NUMBER:
                raise LuaDataError("Non-finite number")
            return value
        name = NAME.match(self.source, self.pos)
        if name and name[0] in (b"true", b"false", b"nil"):
            self.pos = name.end()
            return {b"true": True, b"false": False, b"nil": None}[name[0]]
        raise LuaDataError(f"Unsupported Lua data at byte {self.pos}")

    def optional_assignment(self, name: bytes) -> dict | None:
        self.require(name)
        self.require(b"=")
        result = self.value()
        self.take(b";")
        self.space()
        if self.pos != len(self.source) or (result is not None and not isinstance(result, dict)):
            raise LuaDataError("Expected exactly one data-table assignment")
        return result

    def assignment(self, name: bytes) -> dict:
        result = self.optional_assignment(name)
        if result is None:
            raise LuaDataError("Expected exactly one data-table assignment")
        return result


def _read_source(path: Path) -> bytes:
    before = path.stat()
    if before.st_size > MAX_BYTES:
        raise LuaDataError("SavedVariables exceeds 16 MiB")
    with path.open("rb") as stream:
        source = stream.read(MAX_BYTES + 1)
    after = path.stat()
    if (before.st_ino, before.st_mtime_ns, before.st_size) != (after.st_ino, after.st_mtime_ns, after.st_size):
        raise LuaDataError("WoW is writing SavedVariables; retrying later")
    return source


def read_assignment(path: Path, name: bytes) -> dict:
    return Reader(_read_source(path)).assignment(name)


def read_optional_assignment(path: Path, name: bytes) -> dict | None:
    return Reader(_read_source(path)).optional_assignment(name)


def read_saved(path: Path) -> dict:
    return read_assignment(path, b"SagaLogDB")


def array(value: Any) -> list:
    if not isinstance(value, dict) or set(value) != set(range(1, len(value) + 1)):
        raise LuaDataError("Expected a complete contiguous Lua array")
    return [value[index] for index in range(1, len(value) + 1)]


def json_data(value: Any) -> Any:
    if isinstance(value, dict):
        if value and all(type(key) is int for key in value):
            return [json_data(item) for item in array(value)]
        if not all(isinstance(key, str) for key in value):
            raise LuaDataError("Mixed or unsupported Lua table keys in task payload")
        return {key: json_data(item) for key, item in value.items()}
    return value


def literal(value: Any, depth: int = 0) -> str:
    if depth > 32:
        raise LuaDataError("Import nesting limit exceeded")
    if value is None:
        return "nil"
    if type(value) is bool:
        return "true" if value else "false"
    if isinstance(value, str):
        return (
            '"'
            + "".join(
                chr(byte) if 32 <= byte < 127 and byte not in (34, 92) else f"\\{byte:03d}"
                for byte in value.encode("utf-8")
            )
            + '"'
        )
    if type(value) in (float, int) and -MAX_NUMBER <= value <= MAX_NUMBER:
        return repr(value)
    if isinstance(value, list):
        return "{" + ",".join(literal(item, depth + 1) for item in value) + "}"
    if isinstance(value, dict):
        return (
            "{"
            + ",".join(
                f"[{literal(key, depth + 1)}]={literal(item, depth + 1)}"
                for key, item in value.items()
                if item is not None
            )
            + "}"
        )
    raise LuaDataError(f"Unsupported import value: {type(value).__name__}")
