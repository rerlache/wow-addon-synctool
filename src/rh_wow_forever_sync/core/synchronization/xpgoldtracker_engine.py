# -*- coding: utf-8 -*-
"""XPGoldTracker synchronization engine - device-to-server only (upload)."""

import hashlib
import json
import logging
import sqlite3
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

import requests

from ..api.http import system_trust_session

LOGGER = logging.getLogger("RHWoWSync")


class XPGoldTrackerOutbox:
    """Local outbox for XPGoldTracker snapshots (before upload)."""

    def __init__(self, db_path: Path):
        """
        Initialize the outbox database.

        Args:
            db_path: Path to the SQLite outbox database
        """
        self.db_path = db_path.resolve()
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        """Create outbox tables if they don't exist."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS xp_outbox (
                    id TEXT PRIMARY KEY,
                    character_guid TEXT NOT NULL,
                    character_name TEXT NOT NULL,
                    character_uuid TEXT,
                    snapshot_json TEXT NOT NULL,
                    request_id TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    uploaded_at TEXT,
                    retry_count INTEGER DEFAULT 0,
                    last_error TEXT,
                    status TEXT DEFAULT 'pending'
                )
            """)
            columns = {row[1] for row in conn.execute("PRAGMA table_info(xp_outbox)")}
            if "character_uuid" not in columns:
                conn.execute("ALTER TABLE xp_outbox ADD COLUMN character_uuid TEXT")
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_outbox_status
                ON xp_outbox(status)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_outbox_character
                ON xp_outbox(character_guid)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_outbox_uuid
                ON xp_outbox(character_uuid)
            """)
            conn.commit()

    def add_snapshot(self, character_guid: str, character_name: str, snapshot: dict, character_uuid: str = None) -> str:
        """
        Add a snapshot to the outbox.

        Args:
            character_guid: Character GUID (for idempotency only)
            character_name: Character name
            snapshot: Snapshot data to upload
            character_uuid: Backend-assigned character UUID (for submission to API)

        Returns:
            str: Outbox record ID, or None if already queued
        """
        record_id = str(uuid.uuid4())
        request_id = self._generate_request_id(character_guid, snapshot)

        with sqlite3.connect(self.db_path) as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO xp_outbox
                    (id, character_guid, character_name, character_uuid, snapshot_json, request_id, created_at, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        record_id,
                        character_guid,
                        character_name,
                        character_uuid,
                        json.dumps(snapshot, default=str),
                        request_id,
                        datetime.utcnow().isoformat(),
                        "pending",
                    ),
                )
                conn.commit()
                LOGGER.info(
                    "[XP] Queued snapshot: %s (GUID=%s, UUID=%s), record_id=%s, request_id=%s",
                    character_name,
                    character_guid,
                    character_uuid,
                    record_id,
                    request_id,
                )
                return record_id
            except sqlite3.IntegrityError:
                # Duplicate request_id = already in outbox
                LOGGER.debug(
                    f"[XP] Snapshot already queued: {character_name} (GUID={character_guid}, request_id={request_id})"
                )
                return None

    def get_pending_snapshots(self, limit: int = 50) -> List[Dict[str, Any]]:
        """
        Get pending snapshots ready for upload.

        Args:
            limit: Maximum number of snapshots to retrieve

        Returns:
            list: Pending snapshot records
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT * FROM xp_outbox
                WHERE status = 'pending'
                ORDER BY created_at ASC
                LIMIT ?
            """,
                (limit,),
            ).fetchall()

        return [dict(row) for row in rows]

    def mark_uploaded(self, record_id: str) -> None:
        """
        Mark a snapshot as successfully uploaded.

        Args:
            record_id: Outbox record ID
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                UPDATE xp_outbox
                SET status = 'uploaded', uploaded_at = ?, retry_count = 0
                WHERE id = ?
            """,
                (datetime.utcnow().isoformat(), record_id),
            )
            conn.commit()

    def mark_failed(self, record_id: str, error: str, retry_count: int = None) -> None:
        """
        Mark a snapshot as failed (and increment retry count).

        Args:
            record_id: Outbox record ID
            error: Error message
            retry_count: Explicit retry count (if None, increments)
        """
        with sqlite3.connect(self.db_path) as conn:
            if retry_count is not None:
                conn.execute(
                    """
                    UPDATE xp_outbox
                    SET status = 'failed', last_error = ?, retry_count = ?
                    WHERE id = ?
                """,
                    (error, retry_count, record_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE xp_outbox
                    SET status = 'failed', last_error = ?, retry_count = retry_count + 1
                    WHERE id = ?
                """,
                    (error, record_id),
                )
            conn.commit()

    def cleanup_old_records(self, days: int = 30) -> int:
        """
        Delete old uploaded/failed records.

        Args:
            days: Delete records older than N days

        Returns:
            int: Number of deleted records
        """
        cutoff = datetime.utcnow() - timedelta(days=days)
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """
                DELETE FROM xp_outbox
                WHERE status IN ('uploaded', 'failed')
                AND created_at < ?
            """,
                (cutoff.isoformat(),),
            )
            conn.commit()
            return cursor.rowcount

    @staticmethod
    def _generate_request_id(character_guid: str, snapshot: dict) -> str:
        """
        Generate a unique request ID for idempotent uploads.

        Uses character GUID and snapshot content, excluding capture time and local path.

        Args:
            character_guid: Character GUID
            snapshot: Snapshot data

        Returns:
            str: Stable content identifier
        """
        content = {key: value for key, value in snapshot.items() if key not in {"capturedAt", "_lua_file"}}
        key_data = json.dumps(
            [character_guid, content], sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        return "v2:" + hashlib.sha256(key_data).hexdigest()


class XPGoldTrackerSyncEngine:
    """Synchronization engine for XPGoldTracker (upload only, device → server)."""

    def __init__(self, api_client, outbox: XPGoldTrackerOutbox, logger_obj=None):
        """
        Initialize the sync engine.

        Args:
            api_client: API client for backend communication
            outbox: XPGoldTrackerOutbox instance
            logger_obj: Logger instance (optional, unused - uses global LOGGER)
        """
        self.api_client = api_client
        self.outbox = outbox

    def sync(
        self,
        connection_id: str,
        characters: List[Dict[str, Any]],
        account_id: str = None,
        language: str = "en",
        *,
        source_account_verified: bool = False,
    ) -> Dict[str, Any]:
        """
        Synchronize XPGoldTracker data for multiple characters.

        Flow:
        1. Filter characters by account_id (if provided)
        2. Report characters to backend (get backend UUIDs)
        3. Queue snapshots with UUID mapping
        4. Upload pending snapshots
        5. Mark confirmed uploads

        Args:
            connection_id: Connection ID for this device
            characters: List of character snapshots with 'character' and 'totals' fields
            account_id: Account ID to filter characters (optional)
            language: Locale for snapshot data (e.g., 'en', 'de')
            source_account_verified: Sources were restricted to the selected WoW account

        Returns:
            dict: Sync result with status, uploaded count, errors
        """
        result = {
            "addon": "xpgoldtracker",
            "connection_id": connection_id,
            "account_id": account_id,
            "language": language,
            "uploaded": 0,
            "failed": 0,
            "errors": [],
            "not_synced": [],
            "uuid_mapping": {},  # GUID -> UUID mapping from backend
        }

        LOGGER.info(
            "[XP] Starting XPGoldTracker sync: connection_id=%s, account_id=%s, language=%s",
            connection_id,
            account_id,
            language,
        )

        if not characters:
            LOGGER.info("[XP] No XPGoldTracker characters to sync")
            return result

        # Phase 1a: Filter out characters without GUID
        valid_chars = []
        for char in characters:
            char_meta = char.get("character", {})
            if not char_meta.get("guid"):
                char_name = char_meta.get("name", "Unknown")
                result["not_synced"].append(char_name)
                LOGGER.debug(f"[XP] Skipping character (no GUID): {char_name}")
                continue
            valid_chars.append(char)

        if not valid_chars:
            msg = f"No valid characters (filtered {len(result['not_synced'])} without GUID)"
            LOGGER.warning(f"[XP] {msg}")
            result["errors"].append(msg)
            return result

        LOGGER.info(f"[XP] Valid characters to sync: {len(valid_chars)}")

        # Phase 1b: Filter by account_id if provided
        if account_id:
            filtered_chars = []
            missing_account = 0
            mismatched_account = 0
            selected_account = 0
            for char in valid_chars:
                char_meta = char.get("character", {})
                char_account_id = char_meta.get("account_id")
                char_name = char_meta.get("name", "Unknown")

                if "account_id" not in char_meta and source_account_verified:
                    selected_account += 1
                    filtered_chars.append(char)
                    continue

                if char_account_id != account_id:
                    if "account_id" not in char_meta:
                        missing_account += 1
                    else:
                        mismatched_account += 1
                    LOGGER.debug(
                        "[XP] Skipping character (account mismatch): %s (expected=%s, got=%s)",
                        char_name,
                        account_id,
                        char_account_id,
                    )
                    result["not_synced"].append(f"{char_name} (account mismatch)")
                    continue

                filtered_chars.append(char)

            valid_chars = filtered_chars
            LOGGER.info(
                "[XP] stage=account_filter accepted=%d selected_account=%d "
                "missing_account_id=%d mismatched_account_id=%d",
                len(valid_chars),
                selected_account,
                missing_account,
                mismatched_account,
            )
            if not valid_chars:
                msg = f"No characters for account {account_id}"
                LOGGER.warning(f"[XP] {msg}")
                result["errors"].append(msg)
                return result

            LOGGER.info(f"[XP] After account filter: {len(valid_chars)} characters")

        # Phase 1c: Register characters with backend and get UUIDs
        try:
            char_list = []
            for c in valid_chars:
                char_meta = c.get("character", {})
                char_dict = {
                    "guid": char_meta.get("guid"),
                    "name": char_meta.get("name"),
                    "class": char_meta.get("class"),
                    "level": char_meta.get("level"),
                    "faction": char_meta.get("faction"),
                    "race": char_meta.get("race"),
                    "consented": True,  # Phase 1: Explicit consent
                }
                char_list.append(char_dict)
                LOGGER.debug(f"[XP] Registering character: {char_meta.get('name')} (GUID={char_meta.get('guid')})")

            # POST /xpgoldtracker/{connId}/v1/characters
            base_url = self.api_client.base.rstrip("/")
            url = f"{base_url}/xpgoldtracker/{connection_id}/v1/characters"
            headers = {"Authorization": f"Bearer {self.api_client.token}"}

            LOGGER.info(f"[XP] POST {url}, sending {len(char_list)} characters")
            with system_trust_session() as session:
                response = session.post(url, json={"characters": char_list}, headers=headers, timeout=20)
                response.raise_for_status()
                resp_data = response.json()
            LOGGER.info(f"[XP] Character registration response: {resp_data}")

            # Phase 1d: Extract UUID mapping from response
            if not isinstance(resp_data, dict) or not isinstance(resp_data.get("characters"), list):
                raise ValueError("Invalid character registration response")
            requested_guids = {char["guid"] for char in char_list}
            mapping = {}
            for backend_char in resp_data["characters"]:
                if not isinstance(backend_char, dict):
                    raise ValueError("Invalid character registration entry")
                guid = backend_char.get("guid")
                if not isinstance(guid, str) or guid not in requested_guids or guid in mapping:
                    raise ValueError("Unexpected or duplicate character GUID in registration response")
                ids = [backend_char[key] for key in ("id", "characterId") if key in backend_char]
                if not ids:
                    raise ValueError("Missing character UUID in registration response")
                normalized = []
                for value in ids:
                    if not isinstance(value, str):
                        raise ValueError("Invalid character UUID in registration response")
                    try:
                        canonical = str(uuid.UUID(value))
                    except ValueError:
                        raise ValueError("Invalid character UUID in registration response") from None
                    if canonical != value.lower():
                        raise ValueError("Invalid character UUID in registration response")
                    normalized.append(canonical)
                if len(set(normalized)) != 1:
                    raise ValueError("Conflicting character UUIDs in registration response")
                if normalized[0] in mapping.values():
                    raise ValueError("Duplicate character UUID in registration response")
                mapping[guid] = normalized[0]
            result["uuid_mapping"] = mapping

            if not result["uuid_mapping"]:
                msg = "Backend returned no character UUIDs"
                LOGGER.error(f"[XP] {msg}")
                result["errors"].append(msg)
                return result

            LOGGER.info(
                f"[XP] Registered {len(char_list)} characters, got {len(result['uuid_mapping'])} UUIDs from backend"
            )

        except requests.exceptions.HTTPError as e:
            status_code = e.response.status_code
            resp_text = e.response.text[:500]  # Limit error text

            if status_code == 409:
                msg = f"Character registration conflict (409): {resp_text}"
                LOGGER.error(f"[XP] {msg}")
            elif status_code == 422:
                msg = f"Character validation failed (422): {resp_text}"
                LOGGER.error(f"[XP] {msg}")
            elif status_code == 403:
                msg = f"Character registration forbidden (403): {resp_text}"
                LOGGER.error(f"[XP] {msg}")
            else:
                msg = f"Character registration failed ({status_code}): {resp_text}"
                LOGGER.error(f"[XP] {msg}")

            result["errors"].append(msg)
            return result

        except Exception as e:
            msg = f"Failed to register characters: {str(e)}"
            result["errors"].append(msg)
            LOGGER.error(f"[XP] {msg}")
            return result

        # Phase 1e: Queue snapshots with UUID for upload
        for char in valid_chars:
            char_guid = char["character"]["guid"]
            char_name = char["character"]["name"]
            char_uuid = result["uuid_mapping"].get(char_guid)

            if not char_uuid:
                LOGGER.warning(f"[XP] No UUID for character: {char_name} ({char_guid})")
                result["not_synced"].append(f"{char_name} (no UUID)")
                continue

            self.outbox.add_snapshot(char_guid, char_name, char, char_uuid)

        # Phase 1f: Get pending snapshots and upload
        pending = self.outbox.get_pending_snapshots(limit=50)
        if not pending:
            LOGGER.info("[XP] No pending snapshots to upload")
            return result

        if any(not record.get("character_uuid") for record in pending):
            msg = "Pending XPGoldTracker snapshots lack a confirmed character UUID; reconciliation is required"
            LOGGER.error("[XP] %s", msg)
            result["errors"].append(msg)
            return result

        LOGGER.info(f"[XP] Found {len(pending)} pending snapshots to upload")

        # Phase 1g: Batch upload (Phase 2: Set characterId from UUID)
        snapshots_to_upload = []
        submitted_records = []
        for record in pending:
            snapshot = json.loads(record["snapshot_json"])
            snapshot.pop("_lua_file", None)
            snapshot.pop("character", None)
            char_uuid = record.get("character_uuid")
            char_guid = record["character_guid"]
            char_name = record["character_name"]

            # Phase 1: Use backend UUID (not GUID) for submission
            if not char_uuid:
                LOGGER.warning(f"[XP] Snapshot record missing UUID: {char_name} (ID={record['id']})")
                continue

            # Phase 2: Set characterId in snapshot from UUID
            snapshot["characterId"] = char_uuid

            # Phase 2: Validate snapshot schema per contract
            schema_version = snapshot.get("schemaVersion")
            captured_at = snapshot.get("capturedAt")
            locale = snapshot.get("locale")

            if schema_version != 10:
                LOGGER.error(f"[XP] Snapshot {char_name}: Invalid schemaVersion={schema_version} (must be 10)")
                result["failed"] += 1
                result["errors"].append(f"Snapshot {char_name}: Invalid schema version")
                continue

            if not isinstance(captured_at, int) or captured_at <= 0:
                LOGGER.error(f"[XP] Snapshot {char_name}: Invalid capturedAt={captured_at}")
                result["failed"] += 1
                result["errors"].append(f"Snapshot {char_name}: Invalid capture time")
                continue

            if not locale or locale not in {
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
            }:
                LOGGER.error(f"[XP] Snapshot {char_name}: Invalid locale={locale}")
                result["failed"] += 1
                result["errors"].append(f"Snapshot {char_name}: Invalid locale")
                continue

            # Phase 2: Validate required stats objects
            if "totals" not in snapshot or not isinstance(snapshot["totals"], dict):
                LOGGER.error(f"[XP] Snapshot {char_name}: Missing totals")
                result["failed"] += 1
                result["errors"].append(f"Snapshot {char_name}: Missing totals")
                continue

            if "session" not in snapshot or not isinstance(snapshot["session"], dict):
                LOGGER.error(f"[XP] Snapshot {char_name}: Missing session")
                result["failed"] += 1
                result["errors"].append(f"Snapshot {char_name}: Missing session")
                continue

            # Phase 2: Log snapshot details
            LOGGER.info(
                "[XP] Snapshot: %s (UUID=%s, GUID=%s, schema=10, locale=%s, capturedAt=%s)",
                char_name,
                char_uuid,
                char_guid,
                locale,
                captured_at,
            )

            snapshots_to_upload.append(snapshot)
            submitted_records.append(record)

        if not snapshots_to_upload:
            msg = "No valid snapshots to upload"
            LOGGER.warning(f"[XP] {msg}")
            result["errors"].append(msg)
            return result

        ordered = sorted(zip(submitted_records, snapshots_to_upload), key=lambda item: item[0]["id"])
        submitted_records = [record for record, _ in ordered]
        snapshots_to_upload = [snapshot for _, snapshot in ordered]
        request_name = json.dumps([record["id"] for record in submitted_records], separators=(",", ":"))
        request_id = str(uuid.uuid5(uuid.NAMESPACE_URL, "RHWoWSync:XPGoldTracker:v1:" + request_name))
        expected_receipts = {(entry["characterId"], entry["capturedAt"]) for entry in snapshots_to_upload}
        if len(expected_receipts) != len(snapshots_to_upload):
            msg = "Cannot upload snapshots with ambiguous character and capture time"
            LOGGER.error("[XP] %s", msg)
            result["errors"].append(msg)
            return result

        try:
            # POST /xpgoldtracker/{connId}/v1/snapshots
            base_url = self.api_client.base.rstrip("/")
            url = f"{base_url}/xpgoldtracker/{connection_id}/v1/snapshots"
            headers = {"Authorization": f"Bearer {self.api_client.token}"}

            LOGGER.info(f"[XP] POST {url}, uploading {len(snapshots_to_upload)} snapshots")
            with system_trust_session() as session:
                response = session.post(
                    url, json={"requestId": request_id, "snapshots": snapshots_to_upload}, headers=headers, timeout=20
                )
                response.raise_for_status()
                resp_data = response.json()
            LOGGER.info(f"[XP] Upload response: {resp_data}")

            receipts = resp_data.get("snapshots") if isinstance(resp_data, dict) else None
            if not isinstance(receipts, list) or len(receipts) != len(expected_receipts):
                raise ValueError("Invalid snapshot upload confirmation")
            confirmed = set()
            for receipt in receipts:
                if (
                    not isinstance(receipt, dict)
                    or not isinstance(receipt.get("characterId"), str)
                    or type(receipt.get("capturedAt")) is not int
                ):
                    raise ValueError("Invalid snapshot upload confirmation")
                confirmed.add((receipt["characterId"], receipt["capturedAt"]))
            if confirmed != expected_receipts:
                raise ValueError("Snapshot upload confirmation does not match submitted data")

            for record in submitted_records:
                self.outbox.mark_uploaded(record["id"])

            result["uploaded"] = len(submitted_records)
            LOGGER.info(f"[XP] Marked {len(submitted_records)} snapshots as uploaded")

        except requests.exceptions.HTTPError as e:
            status_code = e.response.status_code
            resp_text = e.response.text[:500]

            if status_code == 409:
                msg = f"Snapshot conflict (409): {resp_text}"
                LOGGER.error(f"[XP] {msg}")
            elif status_code == 422:
                msg = f"Snapshot validation failed (422): {resp_text}"
                LOGGER.error(f"[XP] {msg}")
            elif status_code == 403:
                msg = f"Snapshot forbidden (403): {resp_text}"
                LOGGER.error(f"[XP] {msg}")
            else:
                msg = f"Snapshot upload failed ({status_code}): {resp_text}"
                LOGGER.error(f"[XP] {msg}")

            result["failed"] += len(submitted_records)
            result["errors"].append(msg)
            return result

        except Exception as e:
            msg = f"Upload failed: {str(e)}"
            result["errors"].append(msg)

            result["failed"] += len(submitted_records)
            LOGGER.error(f"[XP] {msg}")
            return result

        # Phase 1i: Cleanup old records
        cleaned = self.outbox.cleanup_old_records(days=30)
        if cleaned > 0:
            LOGGER.debug(f"[XP] Cleaned up {cleaned} old outbox records")

        LOGGER.info(f"[XP] Sync completed: {result['uploaded']} uploaded, {result['failed']} failed")
        return result


__all__ = ["XPGoldTrackerOutbox", "XPGoldTrackerSyncEngine"]
