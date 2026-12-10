#!/usr/bin/env python3
"""Exactly-once authority verifier with durable SQLite nonce store."""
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

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("CREATE TABLE IF NOT EXISTS nonces (nonce TEXT PRIMARY KEY, version INTEGER, committed INTEGER)")
    conn.commit()
    return conn

def nonce_seen(nonce: str) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT 1 FROM nonces WHERE nonce = ?", (nonce,)).fetchone()
        return row is not None

def commit_nonce(nonce: str, version: int):
    with get_conn() as conn:
        try:
            conn.execute("INSERT INTO nonces (nonce, version, committed) VALUES (?, ?, 1)", (nonce, version))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False  # explicit duplicate rejection

def verify_exactly_once(data: dict, expected_digest: str, parent_digest: str) -> bool:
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
        return False
    if nonce_seen(nonce):
        return False
    return commit_nonce(nonce, version)
