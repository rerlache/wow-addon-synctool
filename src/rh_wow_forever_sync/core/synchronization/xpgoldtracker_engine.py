# -*- coding: utf-8 -*-
"""XPGoldTracker synchronization engine - device-to-server only (upload)."""

import hashlib
import json
import logging
import requests
import sqlite3
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List, Dict, Any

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
            conn.execute("""
                CREATE TABLE IF NOT EXISTS xp_outbox (
                    id TEXT PRIMARY KEY,
                    character_guid TEXT NOT NULL,
                    character_name TEXT NOT NULL,
                    snapshot_json TEXT NOT NULL,
                    request_id TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    uploaded_at TEXT,
                    retry_count INTEGER DEFAULT 0,
                    last_error TEXT,
                    status TEXT DEFAULT 'pending'
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_outbox_status 
                ON xp_outbox(status)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_outbox_character 
                ON xp_outbox(character_guid)
            """)
            conn.commit()

    def add_snapshot(self, character_guid: str, character_name: str, snapshot: dict) -> str:
        """
        Add a snapshot to the outbox.
        
        Args:
            character_guid: Character GUID
            character_name: Character name
            snapshot: Snapshot data to upload
        
        Returns:
            str: Outbox record ID
        """
        record_id = str(uuid.uuid4())
        request_id = self._generate_request_id(character_guid, snapshot)
        
        with sqlite3.connect(self.db_path) as conn:
            try:
                conn.execute("""
                    INSERT INTO xp_outbox 
                    (id, character_guid, character_name, snapshot_json, request_id, created_at, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    record_id,
                    character_guid,
                    character_name,
                    json.dumps(snapshot, default=str),
                    request_id,
                    datetime.utcnow().isoformat(),
                    "pending"
                ))
                conn.commit()
                logger.info(f"Added snapshot to outbox: {character_name} ({character_guid})")
                return record_id
            except sqlite3.IntegrityError:
                # Duplicate request_id = already in outbox
                logger.debug(f"Snapshot already in outbox: {character_name} ({character_guid})")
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
            rows = conn.execute("""
                SELECT * FROM xp_outbox
                WHERE status = 'pending'
                ORDER BY created_at ASC
                LIMIT ?
            """, (limit,)).fetchall()
        
        return [dict(row) for row in rows]

    def mark_uploaded(self, record_id: str) -> None:
        """
        Mark a snapshot as successfully uploaded.
        
        Args:
            record_id: Outbox record ID
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                UPDATE xp_outbox
                SET status = 'uploaded', uploaded_at = ?, retry_count = 0
                WHERE id = ?
            """, (datetime.utcnow().isoformat(), record_id))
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
                conn.execute("""
                    UPDATE xp_outbox
                    SET status = 'failed', last_error = ?, retry_count = ?
                    WHERE id = ?
                """, (error, retry_count, record_id))
            else:
                conn.execute("""
                    UPDATE xp_outbox
                    SET status = 'failed', last_error = ?, retry_count = retry_count + 1
                    WHERE id = ?
                """, (error, record_id))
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
            cursor = conn.execute("""
                DELETE FROM xp_outbox
                WHERE status IN ('uploaded', 'failed')
                AND created_at < ?
            """, (cutoff.isoformat(),))
            conn.commit()
            return cursor.rowcount

    @staticmethod
    def _generate_request_id(character_guid: str, snapshot: dict) -> str:
        """
        Generate a unique request ID for idempotent uploads.
        
        Uses character GUID + startedAt time as basis for idempotency.
        
        Args:
            character_guid: Character GUID
            snapshot: Snapshot data
        
        Returns:
            str: Request ID (40 chars, hex)
        """
        # Idempotency key: character + session start time
        # This ensures the same session won't be uploaded twice
        totals = snapshot.get("totals", {})
        session = snapshot.get("session", {})
        
        # Use session startedAt if available, else totals startedAt
        started_at = session.get("startedAt") or totals.get("startedAt") or 0
        
        key_data = f"{character_guid}:{started_at}".encode("utf-8")
        request_id = hashlib.sha1(key_data).hexdigest()
        
        return request_id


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

    def sync(self, connection_id: str, characters: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Synchronize XPGoldTracker data for multiple characters.
        
        Flow:
        1. Report characters to backend
        2. Get last confirmed snapshot per character
        3. Queue new snapshots for upload
        4. Upload in batch (max 50)
        5. Confirm uploads
        
        Args:
            connection_id: Connection ID for this device
            characters: List of character snapshots with 'character' and 'totals' fields
        
        Returns:
            dict: Sync result with status, uploaded count, errors
        """
        result = {
            "addon": "xpgoldtracker",
            "connection_id": connection_id,
            "uploaded": 0,
            "failed": 0,
            "errors": [],
            "not_synced": [],  # Characters without GUID
        }

        if not characters:
            LOGGER.info("No XPGoldTracker characters to sync")
            return result

        # Filter out characters without GUID
        valid_chars = []
        for char in characters:
            char_meta = char.get("character", {})
            if not char_meta.get("guid"):
                result["not_synced"].append(char_meta.get("name", "Unknown"))
                continue
            valid_chars.append(char)

        if not valid_chars:
            LOGGER.warning(f"XPGoldTracker: {len(result['not_synced'])} characters not synced (no GUID)")
            return result

        # Step 1: Report characters to backend
        try:
            char_list = [
                {
                    "guid": c["character"]["guid"],
                    "name": c["character"]["name"],
                    "class": c["character"]["class"],
                    "level": c["character"]["level"],
                    "faction": c["character"]["faction"],
                    "race": c["character"]["race"],
                }
                for c in valid_chars
            ]
            # Make HTTP POST request to report characters
            base_url = self.api_client.base.rstrip('/')
            url = f"{base_url}/xpgoldtracker/{connection_id}/v1/characters"
            headers = {"Authorization": f"Bearer {self.api_client.token}"}
            response = requests.post(url, json={"characters": char_list}, headers=headers, timeout=20)
            response.raise_for_status()
            LOGGER.info(f"Reported {len(char_list)} characters to backend")
        except Exception as e:
            result["errors"].append(f"Failed to report characters: {str(e)}")
            LOGGER.error(f"Failed to report characters: {e}")
            return result

        # Step 2: Queue snapshots for upload
        for char in valid_chars:
            char_guid = char["character"]["guid"]
            char_name = char["character"]["name"]
            self.outbox.add_snapshot(char_guid, char_name, char)

        # Step 3: Get pending snapshots and upload
        pending = self.outbox.get_pending_snapshots(limit=50)
        if not pending:
            LOGGER.info("No pending snapshots to upload")
            return result

        # Step 4: Batch upload
        snapshots_to_upload = []
        for record in pending:
            snapshot = json.loads(record["snapshot_json"])
            snapshots_to_upload.append({
                "request_id": record["request_id"],
                "character_guid": record["character_guid"],
                "snapshot": snapshot,
            })

        try:
            # Make HTTP POST request to upload snapshots
            base_url = self.api_client.base.rstrip('/')
            url = f"{base_url}/xpgoldtracker/{connection_id}/v1/snapshots"
            headers = {"Authorization": f"Bearer {self.api_client.token}"}
            response = requests.post(url, json={"snapshots": snapshots_to_upload}, headers=headers, timeout=20)
            response.raise_for_status()
            LOGGER.info(f"Uploaded {len(snapshots_to_upload)} snapshots")

            # Step 5: Mark as uploaded
            for record in pending:
                self.outbox.mark_uploaded(record["id"])
            
            result["uploaded"] = len(pending)

        except Exception as e:
            # Mark as failed and retry later
            error_msg = str(e)
            for record in pending:
                self.outbox.mark_failed(record["id"], error_msg)
            
            result["failed"] = len(pending)
            result["errors"].append(f"Upload failed: {error_msg}")
            LOGGER.error(f"XPGoldTracker upload failed: {e}")

        # Cleanup old records
        cleaned = self.outbox.cleanup_old_records(days=30)
        if cleaned > 0:
            LOGGER.debug(f"Cleaned up {cleaned} old outbox records")

        return result


__all__ = ["XPGoldTrackerOutbox", "XPGoldTrackerSyncEngine"]
