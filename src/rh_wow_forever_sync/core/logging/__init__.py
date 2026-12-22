# -*- coding: utf-8 -*-
"""Central logging setup and redaction for RHWoWSync."""

import logging
import logging.handlers
import re
from pathlib import Path

SENSITIVE_KEYS = re.compile(
    r"(authorization|cookie|password|passwd|secret|session|token|bearer)",
    re.IGNORECASE,
)


def redact(text: str) -> str:
    text = re.sub(r"(?i)(bearer\s+[A-Za-z0-9_.-]+)", "Bearer [REDACTED]", text)
    pattern = r"(?i)((?:authorization|cookie|password|passwd|secret|session|token)\s*[=:]\s*)\S+"
    text = re.sub(pattern, r"\1[REDACTED]", text)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(str(record.msg))
        if record.args:
            record.args = tuple(redact(str(arg)) if isinstance(arg, str) else arg for arg in record.args)
        return True


def configure_logging(directory: Path, options: dict) -> logging.Logger:
    directory.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, "_rhwowsync_managed", False):
            root.removeHandler(handler)
            handler.close()

    level_name = str(options.get("level", "INFO")).upper()
    level = getattr(logging, level_name, logging.INFO)
    root.setLevel(level)
    logger = logging.getLogger("RHWoWSync")
    logger.setLevel(level)

    if options.get("enabled", True):
        max_bytes = int(options.get("max_size_mb", 10)) * 1024 * 1024
        backup_count = int(options.get("backup_count", 5)) if options.get("rotation_enabled", True) else 0
        handler = logging.handlers.RotatingFileHandler(
            directory / "sync.log",
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        handler._rhwowsync_managed = True
        handler.setLevel(level)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        handler.addFilter(RedactingFilter())
        root.addHandler(handler)
    return logger


def open_log_folder(directory: Path) -> None:
    os_startfile(directory)


def os_startfile(directory: Path) -> None:
    import os

    os.startfile(directory)
