# SPDX-License-Identifier: Apache-2.0
"""Build hygiene: clean host build, vendored code pinned, portable core rules."""
import hashlib
import re
import unittest

from tests.helpers import BUILD, ROOT, make_host

OWN_C = [p for d in ("src", "include", "tests/c", "tools") for p in sorted((ROOT / d).rglob("*.[ch]"))]


class HostBuild(unittest.TestCase):
    def test_make_host_succeeds(self):
        r = make_host()
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        self.assertTrue((BUILD / "libtwinslot.a").is_file())
        self.assertTrue((BUILD / "tests" / "test_crypto").is_file())

    def test_own_code_is_strict_c11(self):
        text = (ROOT / "Makefile").read_text()
        own = re.search(r"^OWN_CFLAGS\s*:=(.*?)(?:\n\S)", text, re.S | re.M).group(1)
        for flag in ("-std=c11", "-Wall", "-Wextra", "-Werror"):
            self.assertIn(flag, own)


class SourceRules(unittest.TestCase):
    def test_own_sources_have_spdx_header(self):
        self.assertTrue(OWN_C)
        for path in OWN_C:
            head = path.read_text().splitlines()[:2]
            self.assertTrue(any("SPDX-License-Identifier: Apache-2.0" in line for line in head), path)

    def test_own_sources_stay_small(self):
        for path in OWN_C:
            self.assertLessEqual(len(path.read_text().splitlines()), 400, path)

    def test_core_never_reads_the_wall_clock(self):
        # Expiry checks take "now" as a parameter; the core must stay testable and deterministic.
        pattern = re.compile(r"clock_gettime|gettimeofday|(?<![a-z_])time\s*\(")
        for path in sorted((ROOT / "src" / "core").rglob("*.[ch]")):
            self.assertIsNone(pattern.search(path.read_text()), path)

    def test_qnx_layer_is_guarded(self):
        for path in sorted((ROOT / "src" / "qnx").rglob("*.c")):
            self.assertIn("#if defined(__QNX__)", path.read_text(), path)


class VendoredCode(unittest.TestCase):
    def test_versions_file_matches_vendored_files(self):
        rows = re.findall(r"^\s+(vendor/\S+)\s+([0-9a-f]{64})", (ROOT / "third_party" / "VERSIONS").read_text(), re.M)
        self.assertGreaterEqual(len(rows), 7)
        for rel, digest in rows:
            data = (ROOT / "third_party" / rel).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest, rel)

    def test_every_vendored_folder_has_its_licence(self):
        for folder in sorted((ROOT / "third_party" / "vendor").iterdir()):
            self.assertTrue((folder / "LICENSE").is_file(), folder)


if __name__ == "__main__":
    unittest.main()
