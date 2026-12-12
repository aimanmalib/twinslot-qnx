# SPDX-License-Identifier: Apache-2.0
"""The codelab in docs/tutorial.md works as written: in a scratch copy of the repository
its attack is accepted, its patch applies and builds, the same attack is then refused
with the output the page shows, and the seven committed scenarios keep their verdicts."""
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

from tests.helpers import CRYPTO, ROOT

PAGE = (ROOT / "docs" / "tutorial.md").read_text()


def block(marker):
    m = re.search(r"<!-- codelab:%s -->\n```\w+\n(.*?)```" % marker, PAGE, re.S)
    if m is None:
        raise AssertionError("docs/tutorial.md has no codelab:%s block" % marker)
    return m.group(1)


def run(cwd, *cmd, stdin=None):
    return subprocess.run(cmd, cwd=cwd, input=stdin, capture_output=True, text=True, check=False)


class Codelab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.repo = pathlib.Path(cls.tmp.name) / "twinslot"
        shutil.copytree(ROOT, cls.repo, ignore=shutil.ignore_patterns(".git", "build", "__pycache__"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def make(self):
        r = run(self.repo, "make", "host", "CRYPTO=" + CRYPTO)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])

    def attack(self):
        r = run(self.repo, "bash", "-e", "-c", block("attack"))
        # ts-verify exits 0 when it accepts and 1 when it refuses; the last line says which.
        self.assertIn(r.returncode, (0, 1), r.stdout + r.stderr)
        return r.stdout.strip().splitlines()[-1]

    def test_codelab_end_to_end(self):
        self.make()
        self.assertEqual(self.attack(), block("before").strip(), "step 2 output differs from the page")
        if shutil.which("patch") is None:
            self.fail("the codelab needs the patch tool")
        r = run(self.repo, "patch", "-p1", "--no-backup-if-mismatch", stdin=block("patch"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.make()
        self.assertEqual(self.attack(), block("after").strip(), "step 4 output differs from the page")
        r = run(self.repo, "bash", "scripts/run-attacks.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("7/7 scenarios gave the expected verdict", r.stdout)

    def test_new_reason_has_a_dashboard_label_hint(self):
        # The page tells the reader which label to add; the name must match the patch.
        self.assertIn('"lifetime-too-long"', block("patch"))
        self.assertIn("r_lifetime-too-long", PAGE)


if __name__ == "__main__":
    unittest.main()
