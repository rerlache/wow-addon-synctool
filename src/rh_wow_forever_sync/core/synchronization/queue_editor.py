"""Inspect and safely revise pending sync requests while the worker is stopped."""

import json
import os
import sqlite3
import tempfile
import time
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .engine import FIELDS, SyncError, validate_remote
from .xpgoldtracker_engine import XPGoldTrackerOutbox


@dataclass(frozen=True)
class QueueEntry:
    addon: str
    key: str
    status: str
    description: str
    payload: dict[str, Any]
    original: str
    editable: bool


def _connect(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=5)


def _object(source: str, *, limit: int | None = None) -> dict[str, Any]:
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise SyncError(f"Duplicate JSON field: {key}")
            result[key] = value
        return result

    def invalid_constant(value: str) -> None:
        raise SyncError(f"Invalid JSON number: {value}")

    if limit is not None and len(source.encode("utf-8")) > limit:
        raise SyncError("Queue entry exceeds 1 MB")
    try:
        result = json.loads(source, object_pairs_hook=unique, parse_constant=invalid_constant)
    except (ValueError, RecursionError) as error:
        raise SyncError(f"Invalid JSON: {error}") from error
    if not isinstance(result, dict):
        raise SyncError("The queue entry must be a JSON object")
    return result


def _backup(connection: sqlite3.Connection, path: Path) -> Path:
    descriptor, filename = tempfile.mkstemp(prefix=path.name + ".", suffix=".bak", dir=path.parent)
    os.close(descriptor)
    backup_path = Path(filename)
    try:
        with closing(sqlite3.connect(backup_path)) as target:
            connection.backup(target)
        with backup_path.open("rb+") as stream:
            stream.flush()
            os.fsync(stream.fileno())
    except (OSError, sqlite3.Error):
        backup_path.unlink(missing_ok=True)
        raise
    return backup_path


def list_entries(directory: Path, binding: dict) -> list[QueueEntry]:
    entries: list[QueueEntry] = []
    saga_path = directory / "queue.sqlite3"
    if saga_path.exists():
        with closing(_connect(saga_path)) as db:
            row = db.execute("SELECT body FROM state WHERE id=1").fetchone()
            if row:
                state = _object(row[0])
                if state.get("binding") != binding:
                    raise SyncError("SagaLog queue belongs to another device or account")
                request = state.get("outbox")
                if request is not None:
                    if not isinstance(request, dict):
                        raise SyncError("Invalid SagaLog outbox entry")
                    task = request.get("task")
                    entries.append(
                        QueueEntry(
                            "SagaLog",
                            str(request.get("taskId")),
                            "pending",
                            str(task.get("text", "")) if isinstance(task, dict) else "deletion",
                            task if isinstance(task, dict) else request,
                            row[0],
                            isinstance(task, dict) and request.get("deleted") is False,
                        )
                    )
            table = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='queue_edit_archive'"
            ).fetchone()
            if table:
                for archive_id, archived in db.execute(
                    "SELECT id, request_json FROM queue_edit_archive ORDER BY created_at DESC"
                ):
                    request = _object(archived)
                    task = request.get("task")
                    entries.append(
                        QueueEntry(
                            "SagaLog",
                            archive_id,
                            "archived",
                            str(task.get("text", "")) if isinstance(task, dict) else "deletion",
                            task if isinstance(task, dict) else request,
                            archived,
                            False,
                        )
                    )
    xp_path = directory / "xp_outbox.db"
    if xp_path.exists():
        with closing(_connect(xp_path)) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT id, character_name, snapshot_json, status, last_error FROM xp_outbox "
                "WHERE status IN ('pending', 'failed', 'archived') ORDER BY created_at DESC"
            ).fetchall()
            for row in rows:
                payload = _object(row["snapshot_json"])
                entries.append(
                    QueueEntry(
                        "XPGoldTracker",
                        row["id"],
                        row["status"],
                        row["character_name"] + (f" - {row['last_error']}" if row["last_error"] else ""),
                        payload,
                        row["snapshot_json"],
                        row["status"] in ("pending", "failed"),
                    )
                )
    return entries


def save_edit(directory: Path, binding: dict, entry: QueueEntry, source: str) -> Path:
    if not entry.editable:
        raise SyncError("This entry is read-only")
    payload = _object(source, limit=1_000_000)
    if payload == entry.payload:
        raise SyncError("No changes to save")
    if entry.addon == "SagaLog":
        return _save_saga(directory / "queue.sqlite3", binding, entry, payload)
    if entry.addon == "XPGoldTracker":
        return _save_xp(directory / "xp_outbox.db", entry, payload)
    raise SyncError("Unknown addon queue")


def _save_saga(path: Path, binding: dict, entry: QueueEntry, task: dict) -> Path:
    if set(task) != set(FIELDS) or task.get("characterId") != entry.payload.get("characterId"):
        raise SyncError("Task fields and character identity must remain unchanged")
    with closing(_connect(path)) as db, db:
        backup = _backup(db, path)
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT body FROM state WHERE id=1").fetchone()
        if not row or row[0] != entry.original:
            raise SyncError(f"Queue changed; reload before editing. Backup: {backup}")
        state = _object(row[0])
        request = state.get("outbox")
        if (
            state.get("binding") != binding
            or not isinstance(request, dict)
            or request.get("taskId") != entry.key
            or request.get("deleted") is not False
        ):
            raise SyncError("Queue entry or device binding changed")
        revision = request.get("baseRevision")
        if type(revision) is not int or revision < 0:
            raise SyncError("Invalid task base revision")
        validate_remote({**task, "id": entry.key, "revision": revision + 1, "deleted": False})
        db.execute(
            "CREATE TABLE IF NOT EXISTS queue_edit_archive "
            "(id TEXT PRIMARY KEY, created_at TEXT NOT NULL, request_json TEXT NOT NULL)"
        )
        db.execute(
            "INSERT INTO queue_edit_archive VALUES (?, ?, ?)",
            (
                str(uuid.uuid4()),
                datetime.now(timezone.utc).isoformat(),
                json.dumps(request, ensure_ascii=False, allow_nan=False),
            ),
        )
        request["task"] = task
        request["requestId"] = str(uuid.uuid4())
        db.execute("UPDATE state SET body=? WHERE id=1", (json.dumps(state, ensure_ascii=False, allow_nan=False),))
    return backup


def _save_xp(path: Path, entry: QueueEntry, snapshot: dict) -> Path:
    for field in ("character", "_lua_file", "characterId"):
        if snapshot.get(field) != entry.payload.get(field) or (field in snapshot) != (field in entry.payload):
            raise SyncError("Snapshot character identity and source cannot be changed")
    if (
        type(snapshot.get("schemaVersion")) is not int
        or snapshot["schemaVersion"] != 10
        or type(snapshot.get("capturedAt")) is not int
        or not 0 < snapshot["capturedAt"] <= int(time.time())
        or not isinstance(snapshot.get("locale"), str)
        or snapshot["locale"]
        not in {
            "deDE",
            "enUS",
            "enGB",
            "esES",
            "frFR",
            "itIT",
            "ptBR",
            "ptPT",
            "ruRU",
            "koKR",
            "zhCN",
            "zhTW",
            "jaJP",
        }
        or not isinstance(snapshot.get("totals"), dict)
        or not isinstance(snapshot.get("session"), dict)
    ):
        raise SyncError("Invalid snapshot schema, capture time, locale or statistics")
    with closing(_connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        backup = _backup(db, path)
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM xp_outbox WHERE id=?", (entry.key,)).fetchone()
        if not row or row["snapshot_json"] != entry.original or row["status"] != entry.status:
            raise SyncError(f"Queue entry changed; reload before editing. Backup: {backup}")
        request_id = XPGoldTrackerOutbox._generate_request_id(row["character_guid"], snapshot)
        existing = db.execute("SELECT id FROM xp_outbox WHERE request_id=?", (request_id,)).fetchone()
        if existing:
            if existing["id"] != entry.key:
                raise SyncError("An identical snapshot already exists in the queue")
            request_id = "repair:" + str(uuid.uuid4())
        db.execute("UPDATE xp_outbox SET status='archived' WHERE id=?", (entry.key,))
        db.execute(
            "INSERT INTO xp_outbox "
            "(id, character_guid, character_name, character_uuid, snapshot_json, request_id, created_at, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')",
            (
                str(uuid.uuid4()),
                row["character_guid"],
                row["character_name"],
                row["character_uuid"],
                json.dumps(snapshot, ensure_ascii=False, allow_nan=False),
                request_id,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
    return backup
