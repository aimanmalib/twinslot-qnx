# SPDX-License-Identifier: Apache-2.0
"""The crash-cut runs on the QNX target (results/qnx/crashcut/) and their
checker, tools/qnx_crashcut.py:

- the committed runs pass the checker and results/qnx/crashcut.md is its report;
- they come from one commit on QNX 8.0 and have as many crash points per
  trial as the host crash-cut run (results/host/crashcut.jsonl), same steps;
- every way a cut can go wrong (copied from a committed run and broken)
  fails the checker.
"""
import json
import pathlib
import shutil
import subprocess
import tempfile
import unittest

from tests.helpers import ROOT

RESULTS = ROOT / "results" / "qnx" / "crashcut"
CHECKER = ROOT / "tools" / "qnx_crashcut.py"


def lines(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def host_points(trial):
    return sum(1 for e in lines(ROOT / "results" / "host" / "crashcut.jsonl")
               if e["event"] == "cut" and e["trial"] == trial)


def check(results, report=None):
    args = ["python3", str(CHECKER), "--results", str(results)] + (["--report", str(report)] if report else [])
    return subprocess.run(args, capture_output=True, text=True, check=False)


class CommittedCrashCut(unittest.TestCase):
    def test_checker_passes_them_and_crashcut_md_is_its_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = pathlib.Path(tmp) / "CRASHCUT.md"
            r = check(RESULTS, report)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(report.read_text(encoding="utf-8"),
                             (RESULTS.parent / "crashcut.md").read_text(encoding="utf-8"))

    def test_one_commit_on_qnx_8(self):
        heads = [lines(p)[0] for p in RESULTS.glob("*.jsonl")]
        self.assertEqual({h["target"] for h in heads}, {"qnx"})
        self.assertEqual(len({h["repo"] for h in heads}), 1)
        for h in heads:
            self.assertTrue(h["system"].startswith("QNX qnx-target 8.0.0 "), h["system"])

    def test_every_host_crash_point_was_cut_on_the_target(self):
        for scen, trial in [("update-ok", "ok"), ("v2-bad", "fail")]:
            with self.subTest(scen):
                n = host_points(trial)
                cuts = [p for p in RESULTS.glob(f"{scen}-k*.jsonl")
                        if not any(e["event"] == "uncut" for e in lines(p))]
                self.assertEqual(len(cuts), n)
                kills = [e for p in cuts for e in lines(p) if e["event"] == "kill"]
                self.assertEqual({(e["role"], e["sent"]) for e in kills}, {("ts-agent", True)})

    def test_slotd_and_application_cuts(self):
        for name, role, outcome in [("update-ok-slotd", "ts-slotd", "COMMITTED"),
                                    ("update-ok-app", "ts-vehicle-app", "ROLLED-BACK")]:
            with self.subTest(name):
                ev = lines(RESULTS / f"{name}.jsonl")
                self.assertIn({"event": "exit", "role": role, "signal": 9},
                              [{k: e.get(k) for k in ("event", "role", "signal")} for e in ev])
                results = [e["outcome"] for e in ev if e["event"] == "result"]
                self.assertEqual(results, [outcome, "IDLE"])


class CheckerCatches(unittest.TestCase):
    """Each broken copy of a committed run must fail the checker."""

    def broken(self, name, fix):
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            for p in RESULTS.glob("*.jsonl"):
                shutil.copy(p, d / p.name)
            ev = lines(d / name)
            ev = fix(ev)
            if ev is None:
                (d / name).unlink()
            else:
                (d / name).write_text("".join(json.dumps(e) + "\n" for e in ev), encoding="utf-8")
            return check(d)

    def test_the_copy_itself_passes(self):
        self.assertEqual(self.broken("update-ok-k04.jsonl", lambda ev: ev).returncode, 0)

    def test_each_broken_cut_fails(self):
        def drop(event, **kw):
            return lambda ev: [e for e in ev if not (e["event"] == event
                                                     and all(e.get(k) == v for k, v in kw.items()))]

        def change(event, key, value):
            def fix(ev):
                for e in ev:
                    if e["event"] == event:
                        e[key] = value
                return ev
            return fix

        def rc_again(ev):
            for e in ev:
                if e["event"] == "phase-end" and e["phase"] == "again":
                    e["rc"] = 0
            return ev

        cases = {
            "no kill sent": ("update-ok-k04.jsonl", change("kill", "sent", False)),
            "killed another pid": ("update-ok-k04.jsonl", change("kill", "pid", 1)),
            "agent not seen dying on signal 9": ("update-ok-k04.jsonl", drop("exit", role="ts-agent", signal=9)),
            "held at another point": ("update-ok-k04.jsonl", change("hold", "k", 5)),
            "wrong outcome": ("v2-bad-k07.jsonl", change("result", "outcome", "COMMITTED")),
            "device check broken": ("update-ok-k10.jsonl", change("check", "ok", False)),
            "old metadata trusted": ("update-ok-k10.jsonl", change("trusted", "new_metadata", False)),
            "second resume not idle": ("update-ok-k10.jsonl", rc_again),
            "pid left alive": ("update-ok-k10.jsonl", lambda ev: ev[:-1] + [{"event": "leftover", "pid": 9}, ev[-1]]),
            "time field": ("update-ok-k10.jsonl", lambda ev: ev[:-1] + [{"event": "app", "elapsed_ms": 3}, ev[-1]]),
            "a point missing": ("update-ok-k12.jsonl", lambda ev: None),
            "slotd run missing": ("update-ok-slotd.jsonl", lambda ev: None),
            "app trial did not fail": ("update-ok-app.jsonl", change("trial", "verdict", "healthy")),
            "point differs from the host": ("update-ok-k03.jsonl", change("hold", "what", "elsewhere")),
            "another commit": ("update-ok-k03.jsonl", change("run", "repo", "0" * 40)),
        }
        for why, (name, fix) in cases.items():
            with self.subTest(why):
                r = self.broken(name, fix)
                self.assertEqual(r.returncode, 1, why + "\n" + r.stdout[-400:])


if __name__ == "__main__":
    unittest.main()
