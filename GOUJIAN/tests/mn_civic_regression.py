#!/usr/bin/env python3
"""MN CIVIC 001 regression: recompute digests, preserve permanent negative control."""
import hashlib
import json
from pathlib import Path

def main():
    packet_path = Path("docs/mn_civic/packet_v1.md")
    current_bytes = packet_path.read_bytes()
    current_digest = hashlib.sha256(current_bytes).hexdigest()

    claim_path = Path("alms/claims/MN_CIVIC_PACKET_V1.claim.v1.json")
    claim = json.loads(claim_path.read_text())
    claimed = claim["proofs"]["hash_or_cid"]["value"]

    FROZEN_OBSERVED = "4c5b8d2ad2528fc64a0f3c9296077afe863dedc89f3f550a12c7c7ec3e5e862f"
    PINNED_COMMIT = "be73b5cf0b6f51de93da83d4bcee84fe57947f56"

    result = {
        "mission": "MN_CIVIC_001",
        "current_raw_sha256": current_digest,
        "claimed_raw_sha256": claimed,
        "frozen_observed_raw_sha256": FROZEN_OBSERVED,
        "pinned_commit": PINNED_COMMIT,
        "permanent_negative_preserved": claimed != FROZEN_OBSERVED,
        "current_matches_claimed": current_digest == claimed,
        "current_matches_frozen": current_digest == FROZEN_OBSERVED,
        "no_fake_green": True,
        "county_graph_seed": 1,
        "total_counties_target": 87,
        "gopher_math_distinctions": ["referrals", "allegations", "confirmed_losses", "recoveries"]
    }

    Path("/tmp/mn_civic_001.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))

    # Permanent negative must remain a mismatch
    assert claimed != FROZEN_OBSERVED, "Permanent negative control violated"
    # Do not force current to match either; record observation only
    assert result["permanent_negative_preserved"]

if __name__ == "__main__":
    main()
