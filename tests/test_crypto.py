# SPDX-License-Identifier: Apache-2.0
"""Crypto facade against published vectors (RFC 8032 Ed25519) and Python's hashlib (SHA-512)."""
import hashlib
import json
import unittest

from tests.helpers import ROOT, run_driver

_RAW = json.loads((ROOT / "tests" / "vectors" / "rfc8032-ed25519.json").read_text())
VECTORS = [dict(zip(_RAW["columns"], row)) for row in _RAW["rows"]]


def _ed25519(v):
    return run_driver("test_crypto", "ed25519", v["seed"], v["pub"], v["message"] or "-", v["sig"])


class Ed25519Rfc8032(unittest.TestCase):
    def _check(self, index):
        r = _ed25519(VECTORS[index])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.strip(), "ok")

    def test_rfc8032_test1_empty_message(self):
        self._check(0)

    def test_rfc8032_test2_one_byte(self):
        self._check(1)

    def test_rfc8032_test3_two_bytes(self):
        self._check(2)

    def test_wrong_signature_is_reported(self):
        v = dict(VECTORS[1])
        v["sig"] = VECTORS[2]["sig"]
        r = _ed25519(v)
        self.assertEqual(r.returncode, 1)
        self.assertIn("signature differs", r.stdout)


class Sha512(unittest.TestCase):
    def test_matches_hashlib(self):
        for msg in (b"", b"abc", bytes(range(256)) * 3):
            with self.subTest(length=len(msg)):
                r = run_driver("test_crypto", "sha512", msg.hex() or "-",
                               hashlib.sha512(msg).hexdigest())
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_wrong_digest_is_reported(self):
        r = run_driver("test_crypto", "sha512", "616263", hashlib.sha512(b"abd").hexdigest())
        self.assertEqual(r.returncode, 1)


if __name__ == "__main__":
    unittest.main()
