# SPDX-License-Identifier: Apache-2.0
"""Crypto facade against published vectors: RFC 8032 (Ed25519) and FIPS 180-4 (SHA-256)."""
import hashlib
import json
import random
import unittest

from tests.helpers import CRYPTO, ROOT, run_driver

_RAW = json.loads((ROOT / "tests" / "vectors" / "rfc8032-ed25519.json").read_text())
VECTORS = [dict(zip(_RAW["columns"], row)) for row in _RAW["rows"]]

# FIPS 180-4 / NIST CSRC example values for SHA-256.
SHA256_FIPS = [
    ("abc", b"abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
    ("empty", b"", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
    ("448-bit", b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq",
     "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"),
]


def _ed25519(v):
    return run_driver("test_crypto", "ed25519", v["seed"], v["pub"], v["message"] or "-", v["sig"])


def _verify(pub, msg, sig):
    r = run_driver("test_crypto", "verify", pub, msg or "-", sig)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout.strip()


def _flip(hex_str, index):
    data = bytearray.fromhex(hex_str)
    data[index] ^= 0x01
    return data.hex()


class Backend(unittest.TestCase):
    def test_backend_is_the_one_requested(self):
        r = run_driver("test_crypto", "backend")
        self.assertEqual(r.stdout.strip(), CRYPTO)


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


class Ed25519Verify(unittest.TestCase):
    def test_published_signatures_are_valid(self):
        for v in VECTORS:
            with self.subTest(vector=v["name"]):
                self.assertEqual(_verify(v["pub"], v["message"], v["sig"]), "valid")

    def test_one_changed_signature_byte_is_refused(self):
        v = VECTORS[2]
        for index in (0, 31, 32, 63):
            with self.subTest(byte=index):
                self.assertEqual(_verify(v["pub"], v["message"], _flip(v["sig"], index)), "invalid")

    def test_changed_message_is_refused(self):
        v = VECTORS[2]
        self.assertEqual(_verify(v["pub"], _flip(v["message"], 1), v["sig"]), "invalid")

    def test_other_public_key_is_refused(self):
        self.assertEqual(_verify(VECTORS[0]["pub"], VECTORS[1]["message"], VECTORS[1]["sig"]), "invalid")

    def test_all_zero_public_key_is_refused(self):
        v = VECTORS[1]
        self.assertEqual(_verify("00" * 32, v["message"], v["sig"]), "invalid")


class Sha256(unittest.TestCase):
    def test_fips_180_4_vectors(self):
        for name, msg, digest in SHA256_FIPS:
            with self.subTest(vector=name):
                r = run_driver("test_crypto", "sha256", msg.hex() or "-", digest)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_matches_hashlib_on_seeded_random_input(self):
        rng = random.Random(8032)
        for length in (1, 55, 56, 63, 64, 65, 1000, 4096):
            msg = bytes(rng.randrange(256) for _ in range(length))
            with self.subTest(length=length):
                r = run_driver("test_crypto", "sha256", msg.hex(), hashlib.sha256(msg).hexdigest())
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_wrong_digest_is_reported(self):
        r = run_driver("test_crypto", "sha256", "616263", hashlib.sha256(b"abd").hexdigest())
        self.assertEqual(r.returncode, 1)
        self.assertIn("digest differs", r.stdout)


if __name__ == "__main__":
    unittest.main()
