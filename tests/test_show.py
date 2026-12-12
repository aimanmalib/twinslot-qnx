# SPDX-License-Identifier: Apache-2.0
"""tools/ts_show.py and scripts/qnx-show.sh, on the host with the committed QNX runs.

- every event kind in results/qnx/ is either printed or deliberately quiet;
- no process id reaches the screen, and colour is off unless asked;
- --brief gives each run's own outcome line;
- qnx-show.sh, with a stand-in ssh, streams a target run through ts_show.py,
  passes --cut to the crash-cut script and refuses a target not at HEAD.
"""
import glob
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

from tests.helpers import ROOT
from tests.test_qnx_run import clean_env

sys.path.insert(0, str(ROOT / "tools"))
import ts_show  # noqa: E402

RUNS = sorted(glob.glob(str(ROOT / "results" / "qnx" / "*.jsonl")))
CUTS = sorted(glob.glob(str(ROOT / "results" / "qnx" / "crashcut" / "*.jsonl")))
ATTACK = sorted(glob.glob(str(ROOT / "results" / "qnx" / "attacker" / "*.jsonl")))


def events(paths):
    for p in paths:
        with open(p, encoding="utf-8") as f:
            for raw in f:
                if raw.strip():
                    yield p, json.loads(raw)


def head():
    # The commit a stand-in git reports as HEAD, so these tests also run from an exported tree (no .git).
    return "5" * 40


class Show(unittest.TestCase):
    def test_every_event_kind_is_printed_or_quiet_on_purpose(self):
        self.assertTrue(RUNS and CUTS and ATTACK)
        plain = ts_show.Painter(False)
        for path, ev in events(RUNS + CUTS + ATTACK):
            text = ts_show.line_for(ev, plain)
            if text is None:
                self.assertTrue(ev["event"] in ts_show.QUIET or ev["event"] == "result", (path, ev))
            else:
                self.assertNotEqual(text, ev["event"], f"no reading for {ev['event']} in {path}")

    def test_no_pid_on_screen_and_no_colour_by_default(self):
        for path in RUNS + CUTS[:3]:
            pids = {str(ev["pid"]) for _, ev in events([path]) if "pid" in ev}
            out = io.StringIO()
            with open(path, encoding="utf-8") as f:
                ts_show.show(f, out, ts_show.Painter(False))
            text = out.getvalue()
            self.assertNotIn("\033[", text)
            for pid in pids:
                self.assertNotIn(pid, text, path)

    def test_brief_is_the_last_outcome_of_each_run(self):
        r = subprocess.run([sys.executable, "tools/ts_show.py", "--brief", *RUNS], cwd=ROOT,
                           capture_output=True, text=True, check=True)
        lines = r.stdout.splitlines()
        self.assertEqual(len(lines), len(RUNS))
        for path, line in zip(RUNS, lines):
            outcomes = [ev["detail"] for _, ev in events([path])
                        if ev["event"] == "step" and ev.get("step") == "outcome"]
            self.assertTrue(line.startswith(pathlib.Path(path).stem), line)
            self.assertTrue(line.endswith(outcomes[-1]), line)

    def test_attacker_replay_ends_with_its_tally(self):
        out = io.StringIO()
        with open(ROOT / "results" / "qnx" / "attacker" / "attacker.jsonl", encoding="utf-8") as f:
            ts_show.show(f, out, ts_show.Painter(False))
        pk = [ev for _, ev in events([ROOT / "results" / "qnx" / "attacker" / "attacker.jsonl"])
              if ev["event"] == "package" and ev["id"] != "control"]
        bad = sum(ev["verdict"] != "REJECTED" for ev in pk)
        self.assertEqual(out.getvalue().splitlines()[-1],
                         f"broken packages: {len(pk)}, rejected {len(pk) - bad}, accepted {bad}")

    def test_cut_run_shows_the_kill_and_the_recovery(self):
        out = io.StringIO()
        with open(ROOT / "results" / "qnx" / "crashcut" / "update-ok-k04.jsonl", encoding="utf-8") as f:
            last = ts_show.show(f, out, ts_show.Painter(False))
        text = out.getvalue()
        self.assertIn("kill -9 ts-agent at crash point 4", text)
        self.assertIn("resumes from its journal", text)
        self.assertLess(text.index("kill -9"), text.index("COMMITTED"))
        self.assertEqual(last, "IDLE: nothing in progress")


class ShowScript(unittest.TestCase):
    def target(self, home, rev, scenario_file):
        src = home / "twinslot" / "src"
        (src / "scripts").mkdir(parents=True)
        (src / "REVISION").write_text(rev + "\n")
        for name in ("qnx-on-target.sh", "qnx-cut-on-target.sh"):
            (src / "scripts" / name).write_text(f'echo "args $*" > "$HOME/args"\ncat "{scenario_file}"\n')
        fake = home / "fake-ssh"
        fake.write_text('#!/bin/sh\nshift\nexec sh -c "$1"\n')
        fake.chmod(0o755)
        bin_dir = home / "bin"
        bin_dir.mkdir()
        git = bin_dir / "git"
        git.write_text(f'#!/bin/sh\n[ "$*" = "rev-parse HEAD" ] && echo {head()} && exit 0\nexit 1\n')
        git.chmod(0o755)
        path = f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}"
        return clean_env(HOME=str(home), TS_SSH=str(fake), TS_QNX_PATH="/usr/bin:/bin", PATH=path)

    def show(self, rev, scenario_file, *args):
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)
            env = self.target(home, rev, scenario_file)
            r = subprocess.run(["bash", str(ROOT / "scripts" / "qnx-show.sh"), *args], capture_output=True,
                               text=True, check=False, env=env)
            args_seen = (home / "args").read_text() if (home / "args").exists() else ""
            return r, args_seen

    def test_streams_a_scenario_run_in_readable_lines(self):
        r, seen = self.show(head(), ROOT / "results" / "qnx" / "freeze.jsonl", "freeze")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ts-agent        REJECTED: expired (director timestamp.json)", r.stdout)
        self.assertIn("args freeze scenarios/attacks/freeze", seen)

    def test_cut_goes_to_the_crash_cut_script_with_its_point(self):
        r, seen = self.show(head(), ROOT / "results" / "qnx" / "crashcut" / "update-ok-k04.jsonl",
                            "--cut", "update-ok", "4")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("args update-ok-k04 scenarios/attacks/update-ok agent 4", seen)
        self.assertIn("kill -9 ts-agent at crash point 4", r.stdout)

    def test_bad_input_and_a_target_not_at_head_are_refused(self):
        run = ROOT / "results" / "qnx" / "freeze.jsonl"
        for args in (["no-such"], ["--cut", "update-ok", "x"]):
            r, seen = self.show(head(), run, *args)
            self.assertEqual(r.returncode, 2, args)
            self.assertEqual(seen, "")
        r, seen = self.show("0" * 40, run, "freeze")
        self.assertEqual(r.returncode, 2)
        self.assertIn("run scripts/qnx-sync.sh", r.stderr)
        self.assertEqual(seen, "")


if __name__ == "__main__":
    unittest.main()
