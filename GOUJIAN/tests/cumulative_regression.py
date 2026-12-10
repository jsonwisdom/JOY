#!/usr/bin/env python3
"""Reusable cumulative regression suite covering GLOBAL 032-040-R2."""
import hashlib
import json
import os
import sqlite3
import time
import subprocess
import concurrent.futures
from pathlib import Path
from datetime import datetime, timezone
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "validators"))
import exactly_once_authority as eoa
from exactly_once_authority import verify_exactly_once, defer, retry_deferred, sign, parent_receipt_hash, get_current_version, DB_PATH

def make_fixture(base, current_digest, parent_digest, version, nonce_suffix, fail_baseline=False):
    data = json.loads(json.dumps(base))
    data["receipt_id"] = f"reg-{nonce_suffix}"
    ts = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    data["claim"]["timestamp"] = ts
    data["integrity"]["time_hex64"] = hashlib.sha256(ts.encode()).hexdigest()
    nonce = f"regression-{nonce_suffix}"
    data["claim"]["nonce"] = nonce
    data["claim"]["source_identity"] = "example"
    data["claim"]["source_version"] = version
    payload = json.dumps({
        "digest": current_digest,
        "nonce": nonce,
        "version": version,
        "identity": "example",
        "parent": parent_digest,
        "timestamp": ts
    }, sort_keys=True).encode()
    data["claim"]["signature"] = sign(payload)
    if fail_baseline:
        data["witness_chain"] = data["witness_chain"][:2]
    return data

def snapshot(db_path):
    if not Path(db_path).exists():
        return b""
    return Path(db_path).read_bytes()

def run_named_tests():
    example_path = Path("GOUJIAN/examples/ALMS_RECEIPT_VALID_EXAMPLE_V1.json")
    example_bytes = example_path.read_bytes()
    current_digest = hashlib.sha256(example_bytes).hexdigest()
    # Require actual GLOBAL 040 receipt bytes from artifact 16407989853
    receipt_path = Path("/tmp/targeted_execution_040.json")
    if not receipt_path.exists():
        raise RuntimeError("Actual GLOBAL 040 receipt bytes required from artifact 16407989853; example fallback prohibited")
    parent_digest = hashlib.sha256(receipt_path.read_bytes()).hexdigest()
    base = json.loads(example_path.read_text())
    db_path = "/tmp/targeted_040r2.db"
    eoa.set_db_path(db_path)
    Path(db_path).unlink(missing_ok=True)
    results = {}

    # Cumulative completion: init 1-3, defer 5-6, commit 4, retry
    for v in (1, 2, 3):
        ok, reason = verify_exactly_once(make_fixture(base, current_digest, parent_digest, v, f"init-{v}"), current_digest, parent_digest)
        assert ok, reason
    defer("example", make_fixture(base, current_digest, parent_digest, 5, "def-5"), current_digest, parent_digest)
    defer("example", make_fixture(base, current_digest, parent_digest, 6, "def-6"), current_digest, parent_digest)
    ok4, reason4 = verify_exactly_once(make_fixture(base, current_digest, parent_digest, 4, "corr-4"), current_digest, parent_digest)
    retry_results = retry_deferred("example")
    final_version = get_current_version("example")
    with sqlite3.connect(db_path) as conn:
        nonce_count = conn.execute("SELECT COUNT(*) FROM nonces").fetchone()[0]
        deferred_count = conn.execute("SELECT COUNT(*) FROM deferred").fetchone()[0]
    results["cumulative_completion"] = {
        "pass": ok4 and final_version == 6 and nonce_count == 6 and deferred_count == 0,
        "final_version": final_version,
        "nonce_count": nonce_count,
        "deferred_count": deferred_count,
        "retry": retry_results
    }

    # 1. Baseline-invalid rejection: execute actual ALMS validator and validate diagnostics
    invalid = make_fixture(base, current_digest, parent_digest, 1, "baseline-invalid", fail_baseline=True)
    invalid_path = "/tmp/invalid_fixture.json"
    Path(invalid_path).write_text(json.dumps(invalid, sort_keys=True))
    r = subprocess.run(["python3", "GOUJIAN/validators/validate_alms_receipt_v1.py", invalid_path], capture_output=True, text=True)
    diagnostic_ok = r.returncode != 0 and "witness_chain must contain at least 4" in (r.stderr + r.stdout)
    results["baseline_invalid_rejection"] = {"pass": diagnostic_ok, "exit": r.returncode, "stderr": (r.stderr + r.stdout)[:300]}

    # 2. Concurrent overflow with simultaneous workers
    def overflow_worker(i):
        return defer("example", make_fixture(base, current_digest, parent_digest, 100 + i, f"ovf-{i}"), current_digest, parent_digest)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        ovf_results = list(ex.map(overflow_worker, range(9)))
    overflow_rejected = any(not ok and reason == "OVERFLOW_REJECTED" for ok, reason in ovf_results)
    results["concurrent_overflow"] = {"pass": overflow_rejected, "results": [(ok, reason) for ok, reason in ovf_results]}

    # 3. Duplicate nonce competition with simultaneous workers at version 7
    def nonce_worker():
        return verify_exactly_once(make_fixture(base, current_digest, parent_digest, 7, "dup-v7"), current_digest, parent_digest)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        dup_results = list(ex.map(lambda _: nonce_worker(), range(2)))
    successes = sum(1 for ok, _ in dup_results if ok)
    rejections = sum(1 for ok, reason in dup_results if not ok and reason in ("DUPLICATE_NONCE", "NONCE_REPLAY"))
    results["duplicate_nonce_competition"] = {"pass": successes == 1 and rejections == 1, "results": [(ok, reason) for ok, reason in dup_results]}

    # 4. Injected exception inside actual SQLite transaction after INSERT
    original_commit = eoa.commit_transaction
    def injecting_commit(nonce, version, identity, parent_digest, deferred_id=None):
        with eoa.get_conn() as conn:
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
                # Inject after INSERT, before further updates and commit
                raise RuntimeError("injected after INSERT before commit")
            except RuntimeError:
                conn.rollback()
                raise
            except Exception as e:
                conn.rollback()
                return False, f"DB_ERROR:{e}"
    eoa.commit_transaction = injecting_commit
    pre = snapshot(db_path)
    pre_counts = {}
    with sqlite3.connect(db_path) as conn:
        for table in ("nonces", "version_state", "deferred"):
            pre_counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    try:
        verify_exactly_once(make_fixture(base, current_digest, parent_digest, 12, "inject"), current_digest, parent_digest)
        injected_pass = False
    except RuntimeError:
        injected_pass = True
    finally:
        eoa.commit_transaction = original_commit
    post = snapshot(db_path)
    post_counts = {}
    with sqlite3.connect(db_path) as conn:
        for table in ("nonces", "version_state", "deferred"):
            post_counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    results["injected_exception"] = {
        "pass": injected_pass and pre == post and pre_counts == post_counts,
        "state_equal": pre == post,
        "counts_equal": pre_counts == post_counts,
        "pre_counts": pre_counts,
        "post_counts": post_counts
    }

    # 5. Independent process restart via separate Python process
    final_before = get_current_version("example")
    check_script = f'''
import sys
sys.path.insert(0, "GOUJIAN/validators")
import exactly_once_authority as eoa
eoa.set_db_path("{db_path}")
print(eoa.get_current_version("example"))
'''
    r = subprocess.run(["python3", "-c", check_script], capture_output=True, text=True)
    final_after = int(r.stdout.strip()) if r.returncode == 0 else -1
    results["independent_process_restart"] = {"pass": final_before == final_after, "before": final_before, "after": final_after}

    return {
        "mission": "GLOBAL_040_R2",
        "named_tests": results,
        "parent_digest": parent_digest,
        "parent_source": "GLOBAL_040_receipt_16407989853",
        "current_sha": os.environ.get("GITHUB_SHA"),
        "current_run_id": os.environ.get("GITHUB_RUN_ID"),
        "parent_lineage": ["GLOBAL_040"],
        "preserved_failed_040r1": "48551389651",
        "preserved_artifact_040r1": "16406903784",
        "negative_or_zero_preserved": True
    }

if __name__ == "__main__":
    result = run_named_tests()
    Path("/tmp/surgical_repair_040r2.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    assert all(t["pass"] for t in result["named_tests"].values()), "One or more named tests failed"
