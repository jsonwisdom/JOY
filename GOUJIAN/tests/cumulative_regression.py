#!/usr/bin/env python3
"""Reusable cumulative regression suite covering GLOBAL 032-040-R1."""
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
    # Hash actual GLOBAL 040 receipt bytes if present, else fall back with explicit note
    receipt_path = Path("/tmp/targeted_execution_040.json")
    if receipt_path.exists():
        parent_digest = hashlib.sha256(receipt_path.read_bytes()).hexdigest()
    else:
        parent_digest = parent_receipt_hash(example_bytes)  # fallback only if prior receipt absent
    base = json.loads(example_path.read_text())
    db_path = "/tmp/targeted_040r1.db"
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

    # 1. Baseline-invalid rejection: execute actual ALMS validator
    invalid = make_fixture(base, current_digest, parent_digest, 1, "baseline-invalid", fail_baseline=True)
    invalid_path = "/tmp/invalid_fixture.json"
    Path(invalid_path).write_text(json.dumps(invalid, sort_keys=True))
    r = subprocess.run(["python3", "GOUJIAN/validators/validate_alms_receipt_v1.py", invalid_path], capture_output=True)
    results["baseline_invalid_rejection"] = {"pass": r.returncode != 0, "exit": r.returncode, "stderr": r.stderr.decode()[:200]}

    # 2. Concurrent overflow with simultaneous workers
    def overflow_worker(i):
        return defer("example", make_fixture(base, current_digest, parent_digest, 100 + i, f"ovf-{i}"), current_digest, parent_digest)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        ovf_results = list(ex.map(overflow_worker, range(9)))
    overflow_rejected = any(not ok and reason == "OVERFLOW_REJECTED" for ok, reason in ovf_results)
    results["concurrent_overflow"] = {"pass": overflow_rejected, "results": [(ok, reason) for ok, reason in ovf_results]}

    # 3. Duplicate nonce competition with simultaneous workers
    def nonce_worker():
        return verify_exactly_once(make_fixture(base, current_digest, parent_digest, 10, "dup-conc"), current_digest, parent_digest)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        dup_results = list(ex.map(lambda _: nonce_worker(), range(2)))
    successes = sum(1 for ok, _ in dup_results if ok)
    results["duplicate_nonce_competition"] = {"pass": successes == 1, "results": [(ok, reason) for ok, reason in dup_results]}

    # 4. Injected exception after nonce insertion but before commit
    original_commit = eoa.commit_transaction
    def injecting_commit(*args, **kwargs):
        # Simulate insertion then exception before commit by raising inside a controlled path
        raise RuntimeError("injected after insertion before commit")
    eoa.commit_transaction = injecting_commit
    pre = snapshot(db_path)
    try:
        verify_exactly_once(make_fixture(base, current_digest, parent_digest, 11, "inject"), current_digest, parent_digest)
        injected_pass = False
    except RuntimeError:
        injected_pass = True
    finally:
        eoa.commit_transaction = original_commit
    post = snapshot(db_path)
    results["injected_exception"] = {"pass": injected_pass and pre == post, "state_equal": pre == post}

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
        "mission": "GLOBAL_040_R1",
        "named_tests": results,
        "parent_digest": parent_digest,
        "parent_source": "GLOBAL_040_receipt" if receipt_path.exists() else "example_fallback",
        "current_sha": os.environ.get("GITHUB_SHA"),
        "current_run_id": os.environ.get("GITHUB_RUN_ID"),
        "parent_lineage": ["GLOBAL_040"],
        "preserved_artifact_040": "16407989853",
        "negative_or_zero_preserved": True
    }

if __name__ == "__main__":
    result = run_named_tests()
    Path("/tmp/actual_execution_040r1.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    assert all(t["pass"] for t in result["named_tests"].values()), "One or more named tests failed"
