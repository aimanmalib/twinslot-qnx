# SPDX-License-Identifier: Apache-2.0
"""The committed QNX target runs (results/qnx/): one run per scenario plus the
EACCES probe, all from one commit on a QNX 8.0 system, all passing
tools/qnx_results.py, and RUN.md exactly what that checker writes for them."""

import json
import pathlib
import subprocess
import tempfile
import unittest

from tests.helpers import ROOT

RESULTS = ROOT / "results" / "qnx"
SCENARIOS = ROOT / "scenarios"


def header(path):
    with path.open(encoding="utf-8") as f:
        return json.loads(f.readline())


def expected_runs():
    names = {d.name for group in ("attacks", "trial") for d in (SCENARIOS / group).iterdir() if d.is_dir()}
    return names | {"eacces"}


class CommittedTargetRuns(unittest.TestCase):
    def runs(self):
        return sorted(RESULTS.glob("*.jsonl"))

    def test_every_scenario_and_the_probe_ran_on_the_target(self):
        self.assertEqual({p.stem for p in self.runs()}, expected_runs())

    def test_all_runs_come_from_one_commit_on_qnx_8(self):
        heads = [header(p) for p in self.runs()]
        self.assertEqual({h["target"] for h in heads}, {"qnx"})
        self.assertEqual(len({h["repo"] for h in heads}), 1)
        for p, h in zip(self.runs(), heads):
            with self.subTest(run=p.stem):
                self.assertEqual(h["scenario"], p.stem)
                self.assertTrue(h["system"].startswith("QNX qnx-target 8.0.0 "), h["system"])

    def test_checker_passes_them_and_run_md_is_its_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = pathlib.Path(tmp) / "RUN.md"
            r = subprocess.run(["python3", str(ROOT / "tools" / "qnx_results.py"), "--results", str(RESULTS),
                                "--report", str(report)], capture_output=True, text=True, check=False)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(report.read_text(encoding="utf-8"),
                             (RESULTS / "RUN.md").read_text(encoding="utf-8"))

    def test_another_process_got_eacces(self):
        lines = [json.loads(x) for x in (RESULTS / "eacces.jsonl").read_text(encoding="utf-8").splitlines()]
        probes = [x for x in lines if x["event"] == "probe"]
        self.assertEqual([x["result"] for x in probes], ["EACCES"])


if __name__ == "__main__":
    unittest.main()
