#!/usr/bin/env python3
"""Read-only raw-byte SHA-256 verifier for existing R2 master manifest objects.

Usage: python scripts/verify_r2_manifest_bytes.py /path/to/downloaded/r2/root
Directory must contain manifests/<sha256>.json original downloaded bytes.
No network, JSON parsing, cloud writes, or normalizing of line endings occurs.
Exit 0 only if all four original-byte digests match; otherwise exit 1.
"""
import hashlib
import sys
from pathlib import Path

EXPECTED = (
    "e91ee2277f20c4983d691735b0879f1de87498a7e0e6a1f8585dc9fb33ce9034",
    "228441eec997363a7fb505eb4e13445a8bddf7b6d367a72eece974fa83559296",
    "bf31c7e0ab1852cbf2bfdcafcf6217295cb4d5457a3b8afa957ca4b8f0c93416",
    "d81535cf0cea77af64dfc70afd038c8064c80ed5b7eb89d7f7f388f5c516b825",
)

def verify(root: Path) -> bool:
    ok = True
    for expected in EXPECTED:
        p = root / "manifests" / (expected + ".json")
        if not p.is_file():
            print("HOLD MISSING", p)
            ok = False
            continue
        content = p.read_bytes()
        actual = hashlib.sha256(content).hexdigest()
        match = actual == expected
        print(("PASS " if match else "DELTA RAW_SHA256_MISMATCH "), p.name,
              "bytes=", len(content), "observed_sha256=", actual)
        ok = ok and match
    return ok

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: verify_r2_manifest_bytes.py ROOT_DIR")
    sys.exit(0 if verify(Path(sys.argv[1])) else 1)
