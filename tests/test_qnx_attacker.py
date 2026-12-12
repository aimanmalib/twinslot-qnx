# SPDX-License-Identifier: Apache-2.0
"""The kit that replays the attacker corpus and the codelab on the QNX target:
- scripts/qnx-attacker-on-target.sh in attacker mode, run here against the host
  ts-verify in a scratch work folder, prints one line per package with the
  verdicts of the committed host replay;
- tools/codelab.py gives the page's blocks, with --bin swapping the binaries;
- tools/qnx_attacker.py passes a good pair of runs and fails each kind of bad one.
"""
import copy
import json
import pathlib
import shutil
import subprocess
import tempfile
import unittest

from tests.helpers import BUILD, ROOT, make_host
from tools.codelab import block

HOST_REPORT = json.loads((ROOT / "results" / "attacker" / "report.json").read_text())
SHA = "0123456789abcdef0123456789abcdef01234567"
SYSTEM = "QNX qnx-target 8.0.0 2025/07/30-19:24:33EDT x86_64pc x86_64"


def head(mode):
    return {"event": "run", "target": "qnx", "system": SYSTEM, "repo": SHA,
            "scenario": mode, "script": "scripts/qnx-attacker.sh"}


def end(rc=0):
    return {"event": "end", "rc": rc, "timeout": False}


def good_attacker():
    pkgs = [dict(r, event="package") for r in HOST_REPORT["results"]]
    return [head("attacker"), *pkgs, end()]


def good_codelab():
    lines = {"before": block("before").strip(), "after": block("after").strip()}
    steps = [("build-before", 0), ("before", 0), ("patch", 0), ("build-after", 0), ("after", 1)]
    return [head("codelab"),
            *({"event": "codelab", "step": s, "rc": rc, "line": lines.get(s, "clang ...")} for s, rc in steps),
            end()]


class Checker(unittest.TestCase):
    def check(self, attacker, codelab):
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            for name, events in (("attacker", attacker), ("codelab", codelab)):
                if events is not None:
                    (d / f"{name}.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
            r = subprocess.run(["python3", str(ROOT / "tools" / "qnx_attacker.py"), "--results", tmp,
                                "--report", str(d / "attacker.md")], capture_output=True, text=True, check=False)
            md = (d / "attacker.md").read_text() if (d / "attacker.md").exists() else ""
        return r, md

    def test_good_runs_pass_and_the_report_counts_them(self):
        r, md = self.check(good_attacker(), good_codelab())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        n = HOST_REPORT["packages"]
        self.assertIn(f"| broken packages replayed | {n} |", md)
        self.assertIn("| **accepted (must be 0)** | **0** |", md)
        self.assertIn(f"| {n + 1}/{n + 1} |", md)
        self.assertIn("lifetime-too-long", md)

    def test_each_kind_of_bad_run_fails(self):
        def changed(fn):
            a, c = good_attacker(), good_codelab()
            fn(a, c)
            return a, c

        def accept(a, c):
            a[2].update(verdict="ACCEPTED", reason="none")

        def reason(a, c):
            a[2]["reason"] = "rollback" if a[2]["reason"] != "rollback" else "malformed"

        def other_commit(a, c):
            c[0]["repo"] = "f" * 40

        cases = {
            "broken package accepted": changed(accept),
            "another reason than the host": changed(reason),
            "a package missing": changed(lambda a, c: a.pop(3)),
            "control refused": changed(lambda a, c: a[1].update(verdict="REJECTED", reason="malformed")),
            "linux header": changed(lambda a, c: a[0].update(system="Linux qnx-target 6.8")),
            "time field": changed(lambda a, c: a[1].update(elapsed_ms=3)),
            "codelab before line differs": changed(lambda a, c: c[2].update(line="REJECTED malformed (x)")),
            "codelab after accepted": changed(lambda a, c: c[5].update(rc=0, line=block("before").strip())),
            "codelab patch failed": changed(lambda a, c: c[3].update(rc=1)),
            "codelab step missing": changed(lambda a, c: c.pop(4)),
            "different commits": changed(other_commit),
            "codelab file missing": (good_attacker(), None),
        }
        for name, (a, c) in cases.items():
            with self.subTest(case=name):
                r, _ = self.check(copy.deepcopy(a), copy.deepcopy(c) if c is not None else None)
                self.assertEqual(r.returncode, 1, r.stdout)


class Codelab(unittest.TestCase):
    def test_bin_option_swaps_the_build_folder(self):
        r = subprocess.run(["python3", str(ROOT / "tools" / "codelab.py"), "attack", "--bin", "build/qnx/bin"],
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("build/host/bin", r.stdout)
        self.assertEqual(r.stdout, block("attack").replace("build/host/bin", "build/qnx/bin"))

    def test_unknown_block_is_an_error(self):
        r = subprocess.run(["python3", str(ROOT / "tools" / "codelab.py"), "nope"],
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 2)


class OnTargetReplay(unittest.TestCase):
    def test_attacker_mode_prints_the_host_verdict_for_every_package(self):
        self.assertEqual(make_host().returncode, 0)
        with tempfile.TemporaryDirectory() as tmp:
            top = pathlib.Path(tmp) / "twinslot"
            shutil.copytree(ROOT, top / "src", ignore=shutil.ignore_patterns(".git", "build", "__pycache__"))
            (top / "src" / "REVISION").write_text(SHA + "\n")
            r = subprocess.run(["sh", "src/scripts/qnx-attacker-on-target.sh", "attacker"], cwd=top,
                               env={"PATH": "/usr/bin:/bin", "TS_TARGET_BIN": str(BUILD / "bin")},
                               capture_output=True, text=True, check=False)
            leftover = sorted(p.name for p in (top / "run" / "attacker" / "tmp").iterdir())
        self.assertEqual(r.returncode, 0, r.stderr)
        events = [json.loads(x) for x in r.stdout.splitlines()]
        self.assertEqual(events[0]["scenario"], "attacker")
        self.assertEqual(events[0]["repo"], SHA)
        self.assertEqual(events[0]["system"].split()[1], "qnx-target")
        self.assertEqual(events[-1], end())
        got = [{k: v for k, v in e.items() if k != "event"} for e in events[1:-1]]
        self.assertEqual(got, HOST_REPORT["results"])
        self.assertEqual(leftover, [], "the replay left scratch packages behind")


class CommittedTargetRuns(unittest.TestCase):
    """results/qnx/attacker/ came from the QNX target, passes the checker, and
    results/qnx/attacker.md is exactly what the checker writes for it."""

    def test_committed_runs_pass_and_the_report_is_current(self):
        runs = ROOT / "results" / "qnx" / "attacker"
        self.assertEqual(sorted(p.name for p in runs.glob("*.jsonl")), ["attacker.jsonl", "codelab.jsonl"])
        with tempfile.TemporaryDirectory() as tmp:
            md = pathlib.Path(tmp) / "attacker.md"
            r = subprocess.run(["python3", str(ROOT / "tools" / "qnx_attacker.py"), "--results", str(runs),
                                "--report", str(md)], capture_output=True, text=True, check=False)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(md.read_text(), (ROOT / "results" / "qnx" / "attacker.md").read_text())
        heads = [json.loads(p.read_text().splitlines()[0]) for p in sorted(runs.glob("*.jsonl"))]
        self.assertTrue(all(h["system"].startswith("QNX qnx-target 8.0") for h in heads))


if __name__ == "__main__":
    unittest.main()
