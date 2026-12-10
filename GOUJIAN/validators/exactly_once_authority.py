#!/usr/bin/env python3
"""Exactly-once authority verifier with durable SQLite nonce store and transactional integrity."""
import hashlib
import hmac
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SYNTH_KEY = b"isolated-synthetic-test-key-v1"
DB_PATH = "/tmp/exactly_once_nonces.db"
MAX_DEFERRED = 8

def set_db_path(path: str):
    global DB_PATH
    DB_PATH = path

def sign(payload: bytes) -> str:
    return hmac.new(SYNTH_KEY, payload, hashlib.sha256).hexdigest()

def constant_time_compare(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode() if isinstance(a, str) else a, b.encode() if isinstance(b, str) else b)

def parent_receipt_hash(parent_bytes: bytes) -> str:
    return hashlib.sha256(parent_bytes).hexdigest()

def migrate_schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS nonces (
        nonce TEXT PRIMARY KEY,
        version INTEGER,
        identity TEXT,
        parent_digest TEXT,
        committed INTEGER
    )""")
    conn.execute("CREATE TABLE IF NOT EXISTS version_state (identity TEXT PRIMARY KEY, current_version INTEGER)")
    conn.execute("""CREATE TABLE IF NOT EXISTS deferred (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        identity TEXT,
        data TEXT,
        expected_digest TEXT,
        parent_digest TEXT
    )""")
    cols = {row[1] for row in conn.execute("PRAGMA table_info(nonces)").fetchall()}
    if "parent_digest" not in cols:
        conn.execute("ALTER TABLE nonces ADD COLUMN parent_digest TEXT")
    conn.commit()

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    migrate_schema(conn)
    return conn

def nonce_seen(nonce: str) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT 1 FROM nonces WHERE nonce = ?", (nonce,)).fetchone()
        return row is not None

def get_current_version(identity: str) -> int:
    with get_conn() as conn:
        row = conn.execute("SELECT current_version FROM version_state WHERE identity = ?", (identity,)).fetchone()
        return row[0] if row else 0

def commit_transaction(nonce: str, version: int, identity: str, parent_digest: str, deferred_id=None) -> tuple:
    with get_conn() as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("SELECT 1 FROM nonces WHERE nonce = ?", (nonce,)).fetchone():
                conn.rollback()
                return False, "DUPLICATE_NONCE"
            current = conn.execute("SELECT current_version FROM version_state WHERE identity = ?", (identity,)).fetchone()
            current_ver = current[0] if current else 0
            if version <= current_ver:
                conn.rollback()
                return False, "STALE_VERSION"
            if version > current_ver + 1:
                conn.rollback()
                return False, "OUT_OF_ORDER"
            conn.execute("INSERT INTO nonces (nonce, version, identity, parent_digest, committed) VALUES (?, ?, ?, ?, 1)",
                         (nonce, version, identity, parent_digest))
            conn.execute("INSERT OR REPLACE INTO version_state (identity, current_version) VALUES (?, ?)",
                         (identity, version))
            if deferred_id is not None:
                conn.execute("DELETE FROM deferred WHERE id = ?", (deferred_id,))
            conn.commit()
            return True, "COMMITTED"
        except sqlite3.IntegrityError as e:
            conn.rollback()
            return False, f"INTEGRITY_ERROR:{e}"
        except sqlite3.Error as e:
            conn.rollback()
            return False, f"DB_ERROR:{e}"

def defer(identity: str, data: dict, expected_digest: str, parent_digest: str) -> tuple:
    with get_conn() as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            count = conn.execute("SELECT COUNT(*) FROM deferred WHERE identity = ?", (identity,)).fetchone()[0]
            if count >= MAX_DEFERRED:
                conn.rollback()
                return False, "OVERFLOW_REJECTED"
            conn.execute("INSERT INTO deferred (identity, data, expected_digest, parent_digest) VALUES (?, ?, ?, ?)",
                         (identity, json.dumps(data), expected_digest, parent_digest))
            conn.commit()
            return True, "DEFERRED"
        except sqlite3.Error as e:
            conn.rollback()
            return False, f"DB_ERROR:{e}"

def retry_deferred(identity: str) -> list:
    with get_conn() as conn:
        rows = conn.execute("SELECT id, data, expected_digest, parent_digest FROM deferred WHERE identity = ? ORDER BY id", (identity,)).fetchall()
    results = []
    for row_id, data_str, expected_digest, parent_digest in rows:
        data = json.loads(data_str)
        ok, reason = verify_exactly_once(data, expected_digest, parent_digest, deferred_id=row_id)
        results.append((ok, reason))
    return results

def verify_exactly_once(data: dict, expected_digest: str, parent_digest: str, deferred_id=None) -> tuple:
    claim = data.get("claim", {})
    nonce = claim.get("nonce", "")
    version = claim.get("source_version", 0)
    sig = claim.get("signature", "")
    ts = claim.get("timestamp", "")
    identity = claim.get("source_identity", "")
    payload = json.dumps({
        "digest": expected_digest,
        "nonce": nonce,
        "version": version,
        "identity": identity,
        "parent": parent_digest,
        "timestamp": ts
    }, sort_keys=True).encode()
    expected_sig = sign(payload)
    if not constant_time_compare(sig, expected_sig):
        return False, "BAD_SIGNATURE"
    if nonce_seen(nonce):
        return False, "NONCE_REPLAY"
    return commit_transaction(nonce, version, identity, parent_digest, deferred_id)
