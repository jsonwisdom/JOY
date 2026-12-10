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

def sign(payload: bytes) -> str:
    return hmac.new(SYNTH_KEY, payload, hashlib.sha256).hexdigest()

def constant_time_compare(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode() if isinstance(a, str) else a, b.encode() if isinstance(b, str) else b)

def parent_receipt_hash(parent_bytes: bytes) -> str:
    """Actual parent receipt hashing."""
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

def commit_transaction(nonce: str, version: int, identity: str, parent_digest: str) -> tuple:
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
                return False, "VERSION_REGRESSION"
            conn.execute("INSERT INTO nonces (nonce, version, identity, parent_digest, committed) VALUES (?, ?, ?, ?, 1)",
                         (nonce, version, identity, parent_digest))
            conn.execute("INSERT OR REPLACE INTO version_state (identity, current_version) VALUES (?, ?)",
                         (identity, version))
            conn.commit()
            return True, "COMMITTED"
        except sqlite3.IntegrityError as e:
            conn.rollback()
            return False, f"INTEGRITY_ERROR:{e}"
        except sqlite3.Error as e:
            conn.rollback()
            return False, f"DB_ERROR:{e}"

def verify_exactly_once(data: dict, expected_digest: str, parent_digest: str) -> tuple:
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
    if version <= get_current_version(identity):
        return False, "VERSION_REGRESSION"
    return commit_transaction(nonce, version, identity, parent_digest)
