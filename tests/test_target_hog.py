# SPDX-License-Identifier: Apache-2.0
"""The update-under-load runs on the QNX target (results/qnx/hog/) and their counter,
tools/qnx_hog.py:

- RUN.md is exactly what the counter writes from the committed runs, and every run is good;
- the runs come from one commit on QNX 8.0, and the busy loops ran at the update's priority;
- each way a run can go wrong (copied from a committed run and broken) is counted as bad;
- the results hold counts only: no durations.
"""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.helpers import ROOT

RESULTS = ROOT / "results" / "qnx" / "hog"
COUNTER = ROOT / "tools" / "qnx_hog.py"


def count(results, runs):
    return subprocess.run(["python3", str(COUNTER), "--results", str(results), "--runs", str(runs), "--hogs", "4"],
                          capture_output=True, text=True, check=False)


def lines(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


class CommittedHogRuns(unittest.TestCase):
    def setUp(self):
        self.files = sorted(RESULTS.glob("update-ok-*.jsonl"))

    def test_run_md_is_the_counters_report_and_all_are_good(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp, "hog")
            shutil.copytree(RESULTS, copy)
            p = count(copy, len(self.files))
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertEqual((copy / "RUN.md").read_text(encoding="utf-8"),
                             (RESULTS / "RUN.md").read_text(encoding="utf-8"))
        self.assertEqual(len(self.files), 30)
        self.assertIn(f"**all five** | **30 of 30**", (RESULTS / "RUN.md").read_text(encoding="utf-8"))

    def test_one_commit_on_qnx_and_loops_at_the_updates_priority(self):
        heads = [lines(f)[0] for f in self.files]
        self.assertEqual(len({h["repo"] for h in heads}), 1)
        for h in heads:
            self.assertRegex(h["system"], r"^QNX qnx-target 8\.0\.0 ")
        hogs = (RESULTS / "hogs").read_text(encoding="utf-8").split("\n")
        own = hogs[0].split()[1]
        loops = [x.split()[2] for x in hogs[1:] if x.startswith("hog ")]
        self.assertEqual(len(loops), 4)
        self.assertEqual(set(loops), {own})

    def test_counts_only(self):
        for f in RESULTS.iterdir():
            self.assertNotRegex(f.read_text(encoding="utf-8"), r"\d ?(ms|us|µs|ns|s)\b|\"\w*(elapsed|duration|usec|nsec|_ms|_us)\w*\":", f.name)


class CounterCatchesBadRuns(unittest.TestCase):
    def broken(self, edit):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        copy = Path(tmp.name, "hog")
        shutil.copytree(RESULTS, copy)
        f = sorted(copy.glob("update-ok-*.jsonl"))[0]
        f.write_text(edit(f.read_text(encoding="utf-8")), encoding="utf-8")
        return count(copy, 30)

    def test_each_failure_is_counted(self):
        cases = {
            "rolled back": lambda t: t.replace('"outcome":"COMMITTED"', '"outcome":"ROLLED_BACK"'),
            "silent trial": lambda t: re.sub(r'"verdict":"healthy"', '"verdict":"silent"', t),
            "timeout": lambda t: t.replace('"timeout":false', '"timeout":true'),
            "leftover": lambda t: t + '{"event":"leftover","pid":7}\n',
            "loop died": lambda t: t.replace('"alive":4', '"alive":3'),
        }
        for name, edit in cases.items():
            with self.subTest(name):
                p = self.broken(edit)
                self.assertEqual(p.returncode, 1, name)
                self.assertIn("29 of 30 good", p.stdout, name)


if __name__ == "__main__":
    unittest.main()
