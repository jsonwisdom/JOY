"""Synthetic, no-network acceptance tests for the original-byte R2 verifier."""
import hashlib
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "verify_r2_manifest_bytes.py"
spec = importlib.util.spec_from_file_location("verify_r2_manifest_bytes", MODULE_PATH)
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)


class RawManifestVerificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "manifests").mkdir()
        self.payloads = [b"one\r\n", b"two\n", b"{}\r\n", b"four\x00"]
        self.expected = tuple(hashlib.sha256(p).hexdigest() for p in self.payloads)
        for digest, content in zip(self.expected, self.payloads):
            (self.root / "manifests" / (digest + ".json")).write_bytes(content)
        self.patch = patch.object(verifier, "EXPECTED", self.expected)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_original_bytes_match(self):
        self.assertTrue(verifier.verify(self.root))

    def test_mutated_newlines_are_detected(self):
        path = self.root / "manifests" / (self.expected[0] + ".json")
        path.write_bytes(b"one\n")
        self.assertFalse(verifier.verify(self.root))

    def test_missing_manifest_is_hold(self):
        path = self.root / "manifests" / (self.expected[1] + ".json")
        path.unlink()
        self.assertFalse(verifier.verify(self.root))


if __name__ == "__main__":
    unittest.main()
