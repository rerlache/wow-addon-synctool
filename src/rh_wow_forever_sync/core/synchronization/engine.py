"""Durable, single-device SagaLog v2 sync."""

import csv
import hashlib
import http.client
import io
import json
import os
import re
import sqlite3
import subprocess
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from typing import Any

from ...addons.sagalog.reader import Reader, array, json_data, literal, read_saved

GUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z")
TYPES = {"text", "quest", "item", "item_name", "legacy", "boss", "rep", "prof", "level"}
CANONICAL = {"syncId", "type", "text", "details", "tags", "done", "completedAt"}
FIELDS = ("characterId", "type", "text", "details", "tags", "payload", "location", "done", "completedAt")


class SyncError(ValueError):
    pass


class WowRunningError(SyncError):
    pass


class ApiError(SyncError):
    def __init__(self, status: int, code: str, response: dict):
        super().__init__(f"API HTTP {status}: {code}")
        self.status, self.code, self.response = status, code, response


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SyncError("API redirects are not allowed; configure the final HTTPS URL")


class Api:
    def __init__(self, base: str, connection: str = "", token: str = ""):
        parsed = urllib.parse.urlsplit(base)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise SyncError("An HTTPS API base URL without credentials/query/fragment is required")
        if connection and not GUID.fullmatch(connection):
            raise SyncError("Invalid connection GUID")
        if token and not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", token):
            raise SyncError("Invalid device token")
        self.base, self.connection, self.token = base.rstrip("/"), connection, token
        self.opener = urllib.request.build_opener(NoRedirect())

    def call(self, method: str, route: str, body: dict | None = None, *, pairing: bool = False) -> dict:
        if not pairing and (not self.connection or not self.token):
            raise SyncError("A paired device and connection are required")
        path = "/sagalog/pairing/redeem" if pairing else f"/sagalog/{self.connection}/v2/{route}"
        data = None if body is None else json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if data is not None and len(data) > 1_000_000:
            raise SyncError("API request exceeds 1 MB")
        headers = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "SagaLogSync/1.0"}
        if not pairing:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=20) as response:
                raw = response.read(16 * 1024 * 1024 + 1)
        except urllib.error.HTTPError as error:
            raw = error.read(64 * 1024)
            try:
                response = json.loads(raw)
                code = response["error"]["code"]
                if not isinstance(code, str) or not re.fullmatch(r"[A-Z_]{1,80}", code):
                    raise ValueError("Invalid error code")
            except (ValueError, KeyError, TypeError):
                raise SyncError(f"API HTTP {error.code}: invalid error response") from None
            raise ApiError(error.code, code, response) from None
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError):
            raise SyncError("API unreachable or TLS verification failed; changes remain queued") from None
        if len(raw) > 16 * 1024 * 1024:
            raise SyncError("API response exceeds 16 MiB")
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise SyncError("API response must be an object")
        return result


def atomic_write(path: Path, source: str) -> None:
    data = source.encode("ascii")
    if len(data) > 16 * 1024 * 1024:
        raise SyncError("Addon file exceeds 16 MiB")
    descriptor, temporary = tempfile.mkstemp(prefix=".sagalog-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def require_wow_stopped() -> None:
    """Fail closed if Windows cannot reliably enumerate running processes."""
    if os.name != "nt":
        raise SyncError("Windows process enumeration is required before writing the addon inbox")
    try:
        result = subprocess.run(
            ["tasklist.exe", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        rows = list(csv.reader(io.StringIO(result.stdout)))
    except (OSError, subprocess.SubprocessError, csv.Error) as error:
        raise SyncError("Could not check whether World of Warcraft is running") from error
    if not rows or any(len(row) < 2 or not row[1].strip().isdigit() for row in rows):
        raise SyncError("Could not interpret the Windows process list")
    if any(row[0].lower().startswith("wow") and row[0].lower().endswith(".exe") for row in rows):
        raise WowRunningError("Close World of Warcraft before updating addon files")


def write_addon_inbox(path: Path, source: str) -> None:
    require_wow_stopped()
    data = path.read_bytes()
    if data == source.encode("ascii"):
        return
    descriptor, backup = tempfile.mkstemp(prefix=path.name + ".", suffix=".bak", dir=path.parent)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    require_wow_stopped()
    if path.read_bytes() != data:
        raise SyncError(f"Addon inbox changed during backup; original saved as {backup}")
    atomic_write(path, source)


def lua_equal(left: Any, right: Any) -> bool:
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(lua_equal(left[key], right[key]) for key in left)
    if type(left) is bool or type(right) is bool:
        return type(left) is type(right) and left == right
    return left == right


@contextmanager
def saved_import_lock(path: Path):
    if os.name != "nt":
        raise SyncError("Windows file locking is required before importing SavedVariables")
    import msvcrt

    with path.with_name(path.name + ".sync.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise SyncError("Another process is importing these SavedVariables") from error
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def import_saved_inbox(path: Path, inbox: dict, account_id: str, connection_id: str) -> None:
    """Apply a pending batch only when its saved-data preconditions still hold."""
    require_wow_stopped()
    with saved_import_lock(path):
        _import_saved_inbox(path, inbox, account_id, connection_id)


def _import_saved_inbox(path: Path, inbox: dict, account_id: str, connection_id: str) -> None:
    original = path.read_bytes()
    db = Reader(original).assignment(b"SagaLogDB")
    if (
        type(db.get("schemaVersion")) is not int
        or db["schemaVersion"] < 2
        or db.get("syncAccountId") != account_id
        or db.get("syncConnectionId") != connection_id
        or not isinstance(db.get("chars"), dict)
        or inbox.get("accountId") != account_id
        or inbox.get("connectionId") != connection_id
    ):
        raise SyncError("SavedVariables or inbox do not match the selected account and connection")
    batch = inbox.get("batchId")
    through = inbox.get("through")
    entries = inbox.get("entries")
    if (
        inbox.get("version") != 2
        or not isinstance(batch, str)
        or not GUID.fullmatch(batch)
        or type(through) is not int
        or through < 1
        or not isinstance(entries, list)
        or len(entries) > 100
    ):
        raise SyncError("Invalid pending import batch")
    previous_through = db.get("syncThrough", 0)
    if type(previous_through) is not int or through <= previous_through:
        raise SyncError("Pending import has an outdated or invalid sequence")

    tasks: dict[str, tuple[str, str, int, dict]] = {}
    for char_key, character in db["chars"].items():
        if not isinstance(char_key, str) or not isinstance(character, dict):
            raise SyncError("Invalid SavedVariables character")
        for location in ("active", "history"):
            for index, task in enumerate(array(character.get(location)), 1):
                if not isinstance(task, dict):
                    raise SyncError("Invalid SavedVariables task")
                task_id = task.get("syncId")
                if not isinstance(task_id, str) or not GUID.fullmatch(task_id) or task_id in tasks:
                    raise SyncError("Missing or duplicate task syncId; offline import stopped")
                tasks[task_id] = (char_key, location, index, task)

    changes = []
    seen = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise SyncError("Invalid pending import entry")
        task_id, char_key = entry.get("id"), entry.get("charKey")
        if (
            not isinstance(task_id, str)
            or not GUID.fullmatch(task_id)
            or task_id in seen
            or not isinstance(char_key, str)
            or char_key not in db["chars"]
            or type(entry.get("deleted")) is not bool
        ):
            raise SyncError("Invalid or duplicate pending import entry")
        seen.add(task_id)
        current = tasks.get(task_id)
        expected = Reader(literal(entry.get("expected")).encode("ascii")).value()
        if not lua_equal(current[3] if current else None, expected) or (
            current and (current[0] != char_key or current[1] != entry.get("expectedLocation"))
        ):
            raise SyncError("Import conflict: local task changed; no SavedVariables were modified")
        task = entry.get("task")
        if not entry["deleted"]:
            if (
                not isinstance(task, dict)
                or task.get("syncId") != task_id
                or task.get("type") not in TYPES
                or not isinstance(task.get("text"), str)
                or type(task.get("done")) is not bool
                or entry.get("location") not in ("active", "history")
                or (entry["location"] == "history" and not task["done"])
            ):
                raise SyncError("Invalid pending import task")
            task = Reader(literal(task).encode("ascii")).value()
        changes.append((entry, current, task))

    deleted = db.get("syncDeleted")
    if deleted is not None and not isinstance(deleted, dict):
        raise SyncError("Invalid addon deletion records")
    for entry, current, task in changes:
        if current:
            char_key, location, index, _ = current
            source = array(db["chars"][char_key][location])
            # Earlier removals can shift indices, so identify the task again.
            index = next(i for i, item in enumerate(source) if item.get("syncId") == entry["id"])
            source.pop(index)
            db["chars"][char_key][location] = {i: item for i, item in enumerate(source, 1)}
        if not entry["deleted"]:
            if deleted is not None:
                deleted.pop(entry["id"], None)
            destination = db["chars"][entry["charKey"]][entry["location"]]
            items = array(destination)
            if current and current[1] == entry["location"]:
                items.insert(index, task)
            else:
                items.append(task)
            db["chars"][entry["charKey"]][entry["location"]] = {i: item for i, item in enumerate(items, 1)}
    db["syncThrough"] = through
    db["syncReceipt"] = {"batchId": batch, "accepted": True, "through": through}
    source = "SagaLogDB = " + literal(db) + "\n"
    if not lua_equal(Reader(source.encode("ascii")).assignment(b"SagaLogDB"), db):
        raise SyncError("SavedVariables cannot be serialized safely")
    descriptor, backup = tempfile.mkstemp(prefix=path.name + ".", suffix=".bak", dir=path.parent)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(original)
        stream.flush()
        os.fsync(stream.fileno())
    require_wow_stopped()
    if path.read_bytes() != original:
        raise SyncError(f"SavedVariables changed during import; original saved as {backup}")
    atomic_write(path, source)


class Store:
    def __init__(self, path: Path, binding: dict):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL)")
        row = self.db.execute("SELECT body FROM state WHERE id=1").fetchone()
        self.state = (
            json.loads(row[0])
            if row
            else {
                "binding": binding,
                "base": {},
                "outbox": None,
                "pending": None,
                "charactersHash": None,
                "conflict": None,
                "ackThrough": 0,
            }
        )
        if self.state["binding"] != binding:
            self.db.close()
            raise SyncError("Local queue belongs to another account, device or installation")

    def save(self) -> None:
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO state(id,body) VALUES(1,?)",
                (json.dumps(self.state, ensure_ascii=False, allow_nan=False),),
            )

    def close(self) -> None:
        self.db.close()


def content(task: dict) -> dict:
    return {key: task[key] for key in FIELDS}


def addon_task(task: dict) -> dict:
    raw = deepcopy(task["payload"])
    raw.update(
        syncId=task["id"],
        type=task["type"],
        text=task["text"],
        details=task["details"],
        tags=task["tags"],
        done=task["done"],
    )
    raw.pop("completedAt", None)
    if task["completedAt"] is not None:
        raw["completedAt"] = task["completedAt"]
    return raw


def validate_remote(task: Any) -> dict:
    if not isinstance(task, dict) or set(FIELDS + ("id", "revision", "deleted")) - set(task):
        raise SyncError("Incomplete task from API")
    if (
        not isinstance(task["id"], str)
        or not GUID.fullmatch(task["id"])
        or not isinstance(task["characterId"], str)
        or not GUID.fullmatch(task["characterId"])
        or type(task["revision"]) is not int
        or task["revision"] < 1
        or type(task["deleted"]) is not bool
        or not isinstance(task["type"], str)
        or task["type"] not in TYPES
        or not isinstance(task["payload"], dict)
        or not isinstance(task["text"], str)
        or not task["text"].strip()
        or len(task["text"]) > 2000
        or not isinstance(task["details"], str)
        or len(task["details"]) > 2000
        or not isinstance(task["tags"], list)
        or not all(isinstance(tag, str) and tag.strip() for tag in task["tags"])
        or type(task["done"]) is not bool
        or task["location"] not in ("active", "history")
        or (task["location"] == "history" and not task["done"])
        or (
            task["completedAt"] is not None
            and (
                not isinstance(task["completedAt"], str)
                or not task["completedAt"].strip()
                or len(task["completedAt"]) > 32
            )
        )
    ):
        raise SyncError("Invalid task from API")
    payload = task["payload"]

    def positive(value: Any) -> bool:
        return type(value) is int and 0 < value <= 2147483647

    def text(value: Any, limit: int) -> bool:
        return isinstance(value, str) and bool(value.strip()) and len(value) <= limit

    valid = {
        "text": lambda: True,
        "quest": lambda: positive(payload.get("id")),
        "legacy": lambda: positive(payload.get("id")),
        "item": lambda: positive(payload.get("id")) and positive(payload.get("count")),
        "item_name": lambda: text(payload.get("name"), 2000) and positive(payload.get("count")),
        "level": lambda: positive(payload.get("level")),
        "prof": lambda: text(payload.get("prof"), 200) and positive(payload.get("rank")),
        "rep": lambda: (positive(payload.get("faction")) or text(payload.get("faction"), 200))
        and type(payload.get("standing")) is int
        and 1 <= payload["standing"] <= 8,
        "boss": lambda: positive(payload.get("npcID"))
        or (
            isinstance(payload.get("npcID"), list)
            and 1 <= len(payload["npcID"]) <= 100
            and all(positive(value) for value in payload["npcID"])
        ),
    }
    if not valid[task["type"]]() or len(json.dumps(payload).encode()) > 65536:
        raise SyncError("Invalid type-specific task payload from API")
    return task


def local_snapshot(db: dict, character_ids: dict[str, str]) -> tuple[dict, dict]:
    tasks, raw_tasks = {}, {}
    for char_key, character in db["chars"].items():
        if not isinstance(character, dict) or char_key not in character_ids:
            raise SyncError("Character mapping incomplete; refusing partial synchronization")
        for location in ("active", "history"):
            for raw in array(character[location]):
                if not isinstance(raw, dict):
                    raise SyncError("Invalid addon task")
                if raw.get("type") == "auto_buff":
                    continue
                sync_id = raw.get("syncId")
                if not isinstance(sync_id, str) or not GUID.fullmatch(sync_id) or sync_id in tasks:
                    raise SyncError("Missing or duplicate task syncId; update addon and /reload")
                if raw.get("type") not in TYPES or not isinstance(raw.get("text"), str):
                    raise SyncError("Unsupported addon task type or missing text")
                tags = array(raw["tags"]) if "tags" in raw else ([raw["tag"]] if raw.get("tag") else [])
                tasks[sync_id] = dict(
                    characterId=character_ids[char_key],
                    type=raw["type"],
                    text=raw["text"],
                    details=raw.get("details", ""),
                    tags=tags,
                    payload=json_data({key: value for key, value in raw.items() if key not in CANONICAL}),
                    location=location,
                    done=raw.get("done", False),
                    completedAt=raw.get("completedAt"),
                )
                raw_tasks[sync_id] = {"task": json_data(raw), "location": location, "charKey": char_key}
    return tasks, raw_tasks


class Engine:
    def __init__(
        self, api: Api, store: Store, saved: Path, inbox: Path, account_id: str, stop: threading.Event | None = None
    ):
        self.api, self.store = api, store
        self.saved, self.inbox, self.account_id = saved, inbox, account_id
        self.stop = stop

    def check_stopping(self) -> None:
        if self.stop and self.stop.is_set():
            raise SyncError("Companion is stopping; unfinished changes remain queued")

    def write_inbox(self, inbox: dict) -> None:
        write_addon_inbox(self.inbox, "local _, ns = ...\nns.SyncInbox = " + literal(inbox) + "\n")

    def characters(self, db: dict) -> dict[str, str]:
        entries = []
        for key, char in db["chars"].items():
            if not isinstance(key, str) or not isinstance(char, dict):
                raise SyncError("Invalid character data")
            entries.append(
                dict(
                    guid=char.get("guid"),
                    legacyKey=None if char.get("guid") else key,
                    name=char.get("name", key),
                    ruleset=None,
                    consented=True,
                )
            )
        digest = hashlib.sha256(json.dumps(entries, sort_keys=True).encode()).hexdigest()
        if digest != self.store.state["charactersHash"]:
            for offset in range(0, len(entries), 100):
                self.check_stopping()
                self.api.call("POST", "characters", {"characters": entries[offset : offset + 100]})
            self.store.state["charactersHash"] = digest
            self.store.save()
        result, cursor = {}, None
        while True:
            self.check_stopping()
            response = self.api.call("GET", "characters" + (f"?cursor={cursor}" if cursor else ""))
            if not isinstance(response.get("characters"), list):
                raise SyncError("Invalid API character list")
            for char in response["characters"]:
                if not isinstance(char, dict):
                    raise SyncError("Invalid API character entry")
                key = char["guid"] or char["legacyKey"]
                if key in result or not GUID.fullmatch(char["id"]):
                    raise SyncError("Duplicate or invalid API character mapping")
                result[key] = char["id"]
            following = response["nextCursor"]
            if following is None:
                break
            if not isinstance(following, str) or not GUID.fullmatch(following) or following == cursor:
                raise SyncError("Invalid API character cursor")
            cursor = following
        # An explicitly selected account may not import another installation's characters.
        return {key: value for key, value in result.items() if key in db["chars"]}

    def flush_outbox(self) -> None:
        state = self.store.state
        request = state["outbox"]
        if request is None:
            return
        try:
            task = validate_remote(self.api.call("POST", "tasks", request)["task"])
        except ApiError as error:
            if error.code != "SYNC_CONFLICT":
                raise
            state["conflict"] = {
                "taskId": request["taskId"],
                "request": request,
                "conflictId": error.response["conflictId"],
            }
            state["outbox"] = None
            self.store.save()
            raise SyncError("Sync conflict: resolve it on the website; no local task was overwritten") from None
        if task["id"] != request["taskId"]:
            raise SyncError("API returned another task for the pending request")
        state["base"][task["id"]] = task
        state["outbox"] = None
        self.store.save()

    def cycle(self) -> str:
        self.check_stopping()
        db = read_saved(self.saved)
        if (
            type(db.get("schemaVersion")) is not int
            or db["schemaVersion"] < 2
            or db.get("syncAccountId") != self.account_id
            or not isinstance(db.get("chars"), dict)
        ):
            raise SyncError("Wrong account or outdated/incomplete SavedVariables; update addon and /reload")
        if db.get("syncConnectionId") != self.api.connection:
            raise SyncError("Enable this connection in the addon and /reload: /sagalogsync " + self.api.connection)
        for character in db["chars"].values():
            if not isinstance(character, dict) or "active" not in character or "history" not in character:
                raise SyncError("Incomplete SavedVariables character; synchronization stopped")
        state = self.store.state
        pending = state["pending"]
        if pending:
            receipt = db.get("syncReceipt", {})
            if not isinstance(receipt, dict):
                raise SyncError("Invalid persisted import receipt")
            if pending["inbox"]["entries"] and receipt.get("batchId") != pending["inbox"]["batchId"]:
                try:
                    self.write_inbox(pending["inbox"])
                    import_saved_inbox(self.saved, pending["inbox"], self.account_id, self.api.connection)
                except WowRunningError:
                    return "WoW laeuft: Import wartet auf das Addon oder das Beenden des Spiels."
                db = read_saved(self.saved)
                receipt = db.get("syncReceipt", {})
            if pending["inbox"]["entries"] and receipt.get("accepted") is not True:
                self.write_inbox({})
                state["pending"] = None
                self.store.save()
                raise SyncError("Import wegen lokaler Aenderungen abgebrochen; erneuter Abgleich folgt.")
            if pending["inbox"]["entries"] and receipt.get("through") != pending["inbox"]["through"]:
                raise SyncError("Invalid persisted import confirmation")
            # The receipt is read from disk, never inferred from an inbox write.
            self.api.call("POST", "ack", {"through": pending["inbox"]["through"], "persisted": True})
            state["ackThrough"] = pending["inbox"]["through"]
            for task in pending["tasks"]:
                previous = state["base"].get(task["id"])
                if previous is None or previous["revision"] <= task["revision"]:
                    state["base"][task["id"]] = task
            state["pending"] = None
            self.store.save()
            try:
                self.write_inbox({})
            except WowRunningError:
                return "Import bestaetigt; Inbox bleibt unveraendert, solange WoW laeuft."
        self.flush_outbox()
        characters = self.characters(db)
        local, raw = local_snapshot(db, characters)
        deleted = db.get("syncDeleted", {})
        if not isinstance(deleted, dict):
            raise SyncError("Invalid addon deletion records")
        conflict = state["conflict"]
        if conflict and conflict.get("resolution") and state["ackThrough"] >= conflict["sequence"]:
            state["conflict"] = conflict = None
            self.store.save()
        if conflict:
            request = conflict["request"]
            imported = state["base"].get(conflict["taskId"])
            resolution_imported = (
                conflict.get("resolution") and imported and imported["revision"] >= conflict["resolution"]["revision"]
            )
            if not resolution_imported and local.get(conflict["taskId"]) != request.get("task"):
                updated = dict(request, requestId=str(uuid.uuid4()), deleted=conflict["taskId"] not in local)
                updated.pop("task", None)
                if not updated["deleted"]:
                    updated["task"] = local[conflict["taskId"]]
                state["outbox"] = updated
                self.store.save()
                self.flush_outbox()
            if not conflict.get("resolution"):
                status = self.api.call("GET", "conflicts/" + conflict["conflictId"])
                if status.get("resolved") is not True:
                    raise SyncError("Sync conflict pending: resolve it on the website before continuing")
                conflict["resolution"] = validate_remote(status["task"])
                conflict["sequence"] = status["sequence"]
            if (
                conflict["resolution"]["id"] != conflict["taskId"]
                or type(conflict["sequence"]) is not int
                or conflict["sequence"] < 1
            ):
                raise SyncError("Invalid API conflict resolution")
            self.store.save()
        if not conflict:
            for sync_id in sorted(set(local) | set(deleted)):
                self.check_stopping()
                previous = state["base"].get(sync_id)
                is_deleted = sync_id not in local
                if is_deleted and (previous is None or previous["deleted"]):
                    continue
                if not is_deleted and previous and not previous["deleted"] and content(previous) == local[sync_id]:
                    continue
                request = dict(
                    requestId=str(uuid.uuid4()),
                    taskId=sync_id,
                    baseRevision=previous["revision"] if previous else 0,
                    deleted=is_deleted,
                )
                if not is_deleted:
                    request["task"] = local[sync_id]
                state["outbox"] = request
                self.store.save()
                self.flush_outbox()
        response = self.api.call("GET", "changes")
        through = response["through"]
        if type(through) is not int or through < 0 or not isinstance(response["changes"], list):
            raise SyncError("Invalid API change stream")
        latest, sequences, sequence = {}, {}, response["acknowledgedThrough"]
        for change in response["changes"]:
            if type(change["sequence"]) is not int or change["sequence"] <= sequence:
                raise SyncError("API changes are not strictly ordered")
            sequence = change["sequence"]
            task = validate_remote(change["task"])
            latest[task["id"]], sequences[task["id"]] = task, sequence
        if sequence != through:
            raise SyncError("API change watermark mismatch")
        if conflict and conflict["taskId"] in latest:
            task_id = conflict["taskId"]
            if latest[task_id]["revision"] < conflict["resolution"]["revision"]:
                latest[task_id] = conflict["resolution"]
        if not latest:
            return "Synchronisiert. Warte auf gespeicherte Addon- oder Webaenderungen."
        reverse = {value: key for key, value in characters.items()}
        entries = []
        for sync_id, task in latest.items():
            previous = state["base"].get(sync_id)
            if previous and previous["revision"] >= task["revision"]:
                continue
            if task["characterId"] not in reverse:
                raise SyncError("Web task belongs to a character not present in the selected account")
            current = raw.get(sync_id)
            entries.append(
                dict(
                    id=sync_id,
                    charKey=reverse[task["characterId"]],
                    deleted=task["deleted"],
                    location=task["location"],
                    task=addon_task(task),
                    expected=current["task"] if current else None,
                    expectedLocation=current["location"] if current else None,
                )
            )
        inbox = dict(
            version=2,
            accountId=self.account_id,
            connectionId=self.api.connection,
            batchId=str(uuid.uuid4()),
            through=through,
            entries=entries,
        )
        state["pending"] = {"inbox": inbox, "tasks": list(latest.values())}
        self.store.save()
        if not entries:
            # All records are echoes of this device's already persisted uploads.
            self.api.call("POST", "ack", {"through": through, "persisted": True})
            state["ackThrough"] = through
            state["pending"] = None
            self.store.save()
            return "Addon-Aenderungen uebertragen und bestaetigt."
        try:
            self.write_inbox(inbox)
            import_saved_inbox(self.saved, inbox, self.account_id, self.api.connection)
        except WowRunningError:
            return "WoW laeuft: Import wartet auf das Addon oder das Beenden des Spiels."
        return "Webaenderungen lokal importiert; Portalbestaetigung folgt."
