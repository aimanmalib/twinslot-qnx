# SPDX-License-Identifier: Apache-2.0
"""The QNX target run kit, checked on the host without a target.

- scenarios/trial/ (v2-bad, v2-silent) rebuild byte for byte and pass the update check;
- tools/qnx_results.py passes a good run and fails each way a run can go wrong;
- scripts/qnx-on-target.sh, driven with a stand-in ts-launch (tests/qnx_stub/):
  header without the host name, pids stopped at the end (leftover reported),
  the time limit, the EACCES probe;
- scripts/qnx-cut-on-target.sh, with the same stand-in: `kill -9` goes only to
  the held ts-agent this run started, then resume, check and an idle resume;
- scripts/qnx-run.sh with a stand-in ssh refuses a target that is not at HEAD.
"""
import filecmp
import json
import os
import pathlib
import shutil
import socket
import subprocess
import tempfile
import time
import unittest

from tests.helpers import BUILD, ROOT, make_host
from tests.test_qnx_layer import app

TRIAL = ROOT / "scenarios" / "trial"
STUB = ROOT / "tests" / "qnx_stub"
SHA = "0123456789abcdef0123456789abcdef01234567"


def clean_env(**extra):
    """Host PATH, no GIT_* (a git hook would point them at the real repo)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(extra)
    return env


def dir_diffs(a, b):
    diffs = []

    def walk(d, rel=""):
        diffs.extend(rel + x for x in d.left_only + d.right_only + d.diff_files)
        for name, sub in d.subdirs.items():
            walk(sub, rel + name + "/")
    walk(filecmp.dircmp(a, b))
    return diffs


class TrialScenarios(unittest.TestCase):
    def test_rebuild_byte_for_byte(self):
        make_host()
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run(["bash", str(ROOT / "scripts" / "make-trial.sh"), tmp], capture_output=True,
                               text=True, check=False,
                               env={"PATH": "/usr/bin:/bin", "TS_BIN": str(BUILD / "bin")})
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(dir_diffs(tmp, TRIAL), [])

    def test_signed_correctly_so_the_update_check_accepts_them(self):
        make_host()
        r = subprocess.run(["bash", str(ROOT / "scripts" / "run-attacks.sh"), str(TRIAL)], capture_output=True,
                           text=True, check=False, env={"PATH": "/usr/bin:/bin", "TS_BIN": str(BUILD / "bin")})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("2/2 scenarios gave the expected verdict", r.stdout)

    def test_new_images_misbehave_and_must_roll_back(self):
        for name, behaviour in [("v2-bad", "crash"), ("v2-silent", "silent")]:
            image = (TRIAL / name / "repo" / "image" / "targets" / "vehicle-app").read_text()
            self.assertEqual(app(image), f"version 2 behaviour {behaviour}")
            self.assertIn("outcome = ROLLED-BACK", (TRIAL / name / "scenario.conf").read_text())


def event(**kw):
    return json.dumps(kw)


def good_run(name="update-ok", outcome="COMMITTED", detail="COMMITTED: slot b runs version 2", extra=()):
    lines = [
        event(event="run", target="qnx", system="QNX qnx-target 8.0.0 2025/07/30-19:22:39EDT x86_64",
              repo=SHA, scenario=name, script="scripts/qnx-run.sh"),
        event(event="abilities", role="ts-launch", pid=11, uid=1000),
        event(event="trial", role="ts-launch", verdict="pass", beats=3, ticks=3),
        event(event="step", role="ts-agent", step="outcome", detail=detail),
        event(event="result", role="ts-agent", outcome=outcome),
        *extra,
        event(event="end", rc=0, timeout=False),
    ]
    return lines


class ResultChecker(unittest.TestCase):
    def check(self, files):
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            for name, lines in files.items():
                (d / f"{name}.jsonl").write_text("\n".join(lines) + "\n")
            r = subprocess.run(["python3", str(ROOT / "tools" / "qnx_results.py"), "--results", str(d),
                                "--report", str(d / "RUN.md")], capture_output=True, text=True, check=False)
            report = (d / "RUN.md").read_text() if (d / "RUN.md").exists() else ""
        return r, report

    def test_good_runs_pass_and_the_report_counts_them(self):
        refusal = [event(event="refused", role="ts-slotd", file="active", pid=5, errno="EACCES"),
                   event(event="probe", role="other-process", file="/dev/twinslot/active", result="EACCES")]
        r, report = self.check({
            "update-ok": good_run(),
            "rollback": good_run("rollback", "REJECTED", "REJECTED: rollback (director timestamp.json version 1)"),
            "v2-bad": good_run("v2-bad", "ROLLED-BACK", "ROLLED-BACK: slot a runs version 1"),
            "eacces": good_run("eacces", "ROLLED-BACK", "ROLLED-BACK: slot a runs version 1", refusal),
        })
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("4/4 runs matched their scenario", r.stdout)
        self.assertIn("**4/4**", report)
        self.assertIn("QNX qnx-target 8.0.0", report)

    def test_each_kind_of_bad_run_fails(self):
        bad = {
            "wrong outcome": ("update-ok", good_run(outcome="REJECTED")),
            "wrong reason": ("rollback", good_run("rollback", "REJECTED", "REJECTED: expired (timestamp)")),
            "leftover pid": ("update-ok", good_run(extra=[event(event="leftover", pid=42)])),
            "timeout": ("update-ok", good_run()[:-1] + [event(event="end", rc=124, timeout=True)]),
            "host name kept": ("update-ok", [good_run()[0].replace("qnx-target", "lab-pc")] + good_run()[1:]),
            "not QNX": ("update-ok", [good_run()[0].replace('"QNX ', '"Linux ')] + good_run()[1:]),
            "time field": ("update-ok", good_run(extra=[event(event="app", elapsed_ms=12)])),
            "no trial": ("v2-bad", [x for x in good_run("v2-bad", "ROLLED-BACK") if '"trial"' not in x]),
            "probe missed": ("eacces", good_run("eacces", "ROLLED-BACK", extra=[
                event(event="probe", role="other-process", file="/dev/twinslot/active", result="missed")])),
            "unknown scenario": ("nonesuch", good_run("nonesuch")),
            "no end line": ("update-ok", good_run()[:-1]),
        }
        for why, (name, lines) in bad.items():
            with self.subTest(why):
                r, report = self.check({name: lines})
                self.assertEqual(r.returncode, 1, why + "\n" + r.stdout)
                self.assertIn("FAIL", report)

    def test_no_run_files_is_a_failure(self):
        r, _ = self.check({})
        self.assertEqual(r.returncode, 1)


class OnTarget(unittest.TestCase):
    """scripts/qnx-on-target.sh with the stand-in ts-launch and the host ts-run."""

    def setUp(self):
        make_host()
        self.tmp = tempfile.TemporaryDirectory()
        self.top = pathlib.Path(self.tmp.name)
        src = self.top / "src"
        shutil.copytree(ROOT / "config", src / "config")
        for group, name in [("attacks", "update-ok"), ("trial", "v2-silent")]:
            shutil.copytree(ROOT / "scenarios" / group / name, src / "scenarios" / group / name)
        (src / "REVISION").write_text(SHA + "\n")
        self.bin = self.top / "bin"
        self.bin.mkdir()
        (self.bin / "ts-run").symlink_to(BUILD / "bin" / "ts-run")
        (self.bin / "ts-launch").symlink_to(STUB / "ts-launch")
        self.dev = self.top / "devfs"
        self.dev.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def run_target(self, mode, scenario="scenarios/attacks/update-ok", name="update-ok", probe=None, limit="20"):
        args = ["sh", str(ROOT / "scripts" / "qnx-on-target.sh"), name, scenario] + ([probe] if probe else [])
        r = subprocess.run(args, cwd=self.top, capture_output=True, text=True, check=False, timeout=60,
                           env=clean_env(STUB_MODE=mode, TS_SUDO="", TS_TARGET_BIN=str(self.bin),
                                         TS_DEV_DIR=str(self.dev), TS_RUN_LIMIT=limit))
        self.assertEqual(r.stderr, "")
        return [json.loads(x) for x in r.stdout.splitlines()]

    def alive(self, pid):
        """True while pid runs. A killed orphan can stay a zombie until init reaps it; that is not alive."""
        stat = pathlib.Path(f"/proc/{pid}/stat")
        if stat.parent.parent.joinpath("self").exists():
            try:
                return stat.read_text().rsplit(")", 1)[1].split()[0] != "Z"
            except (FileNotFoundError, ProcessLookupError):
                return False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True

    def gone(self, pid):
        """True once pid has stopped; kill -9 is delivered asynchronously, so allow a moment."""
        for _ in range(50):
            if not self.alive(pid):
                return True
            time.sleep(0.05)
        return False

    def test_header_hides_the_host_name_and_names_the_commit(self):
        ev = self.run_target("ok")
        head = ev[0]
        self.assertEqual((head["event"], head["target"], head["repo"], head["scenario"]),
                         ("run", "qnx", SHA, "update-ok"))
        self.assertEqual(head["system"].split()[1], "qnx-target")
        self.assertNotIn(socket.gethostname(), head["system"])
        self.assertEqual(ev[-1], {"event": "end", "rc": 0, "timeout": False})
        self.assertFalse(any(e["event"] == "leftover" for e in ev))
        self.assertNotIn(str(self.top), json.dumps(ev))

    def test_a_pid_the_run_started_and_left_alive_is_reported_and_stopped(self):
        ev = self.run_target("leak")
        left = [e["pid"] for e in ev if e["event"] == "leftover"]
        spawned = [e["pid"] for e in ev if e["event"] == "spawn"]
        self.assertEqual(left, spawned)
        self.assertTrue(self.gone(left[0]))

    def test_a_run_that_never_ends_is_stopped_at_the_limit(self):
        ev = self.run_target("hang", limit="2")
        launch = [e["pid"] for e in ev if e["event"] == "abilities"]
        self.assertEqual(ev[-1]["timeout"], True)
        self.assertNotEqual(ev[-1]["rc"], 0)
        self.assertTrue(self.gone(launch[0]))

    @unittest.skipIf(os.geteuid() == 0, "root can write a read-only file, so it cannot be refused here")
    def test_probe_from_another_process_reports_eacces(self):
        active = self.dev / "active"
        active.write_text("")
        active.chmod(0o444)
        ev = self.run_target("slotd", "scenarios/trial/v2-silent", "eacces", "--probe")
        probe = [e for e in ev if e["event"] == "probe"]
        self.assertEqual(probe[0]["result"], "EACCES")
        self.assertEqual(probe[0]["file"], str(self.dev) + "/active")

    def run_cut(self, mode="agent", k="4", **env):
        args = ["sh", str(ROOT / "scripts" / "qnx-cut-on-target.sh"), "update-ok-k04",
                "scenarios/attacks/update-ok", mode, k]
        r = subprocess.run(args, cwd=self.top, capture_output=True, text=True, check=False, timeout=60,
                           env=clean_env(STUB_MODE="hold", TS_SUDO="", TS_TARGET_BIN=str(self.bin),
                                         TS_DEV_DIR=str(self.dev), TS_RUN_LIMIT="2", **env))
        self.assertEqual(r.stderr, "")
        return [json.loads(x) for x in r.stdout.splitlines()]

    def test_cut_kills_the_held_agent_then_resumes_and_checks(self):
        ev = self.run_cut()
        self.assertEqual(ev[0]["cut"], {"mode": "agent", "k": 4})
        agent = next(e["pid"] for e in ev if e["event"] == "spawn")
        kill = next(e for e in ev if e["event"] == "kill")
        self.assertEqual((kill["role"], kill["pid"], kill["sent"]), ("ts-agent", agent, True))
        self.assertTrue(self.gone(agent))
        ends = [(e["phase"], e["rc"]) for e in ev if e["event"] == "phase-end"]
        self.assertEqual(ends, [("cut", 6), ("resume", 0), ("again", 5)])
        self.assertTrue(next(e for e in ev if e["event"] == "check")["ok"])
        self.assertEqual(ev[-1], {"event": "end", "rc": 0, "timeout": False})
        self.assertFalse(any(e["event"] == "leftover" for e in ev))

    def test_cut_sends_nothing_when_the_held_pid_is_not_its_agent(self):
        ev = self.run_cut(STUB_HOLD_PID="other")
        kill = next(e for e in ev if e["event"] == "kill")
        self.assertEqual((kill["pid"], kill["sent"]), (0, False))
        self.assertIn("not the ts-agent", kill["role"])

    def test_device_init_failure_ends_the_run(self):
        (self.top / "src" / "scenarios" / "attacks" / "update-ok" / "installed" / "vehicle-app").unlink()
        ev = self.run_target("ok")
        self.assertEqual(ev[-1]["rc"], 2)
        self.assertEqual(ev[-1]["error"], "device init failed")


class HostSide(unittest.TestCase):
    def test_run_refuses_a_target_that_is_not_at_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)
            (home / "twinslot" / "src").mkdir(parents=True)
            (home / "twinslot" / "src" / "REVISION").write_text(SHA + "\n")
            fake = home / "fake-ssh"
            fake.write_text('#!/bin/sh\nshift\nexec sh -c "$1"\n')
            fake.chmod(0o755)
            r = subprocess.run(["bash", str(ROOT / "scripts" / "qnx-run.sh"), "--out", str(home / "out"),
                                "update-ok"], capture_output=True, text=True, check=False,
                               env=clean_env(HOME=str(home), TS_SSH=str(fake), TS_QNX_PATH=os.environ["PATH"]))
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("run scripts/qnx-sync.sh", r.stderr)
            self.assertFalse((home / "out" / "update-ok.jsonl").exists())

    def test_work_folder_must_stay_under_the_target_home(self):
        for bad in ["/data", "../x", "a b"]:
            r = subprocess.run(["bash", str(ROOT / "scripts" / "qnx-run.sh"), "update-ok"], capture_output=True,
                               text=True, check=False, env=clean_env(TS_QNX_DIR=bad, TS_SSH="false"))
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn("TS_QNX_DIR", r.stderr)

    def test_run_outside_a_git_checkout_stops_with_a_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            (pathlib.Path(tmp) / "scripts").mkdir()
            for f in ("qnx-run.sh", "qnx-lib.sh"):
                shutil.copy(ROOT / "scripts" / f, pathlib.Path(tmp) / "scripts" / f)
            r = subprocess.run(["bash", str(pathlib.Path(tmp) / "scripts" / "qnx-run.sh"), "update-ok"],
                               capture_output=True, text=True, check=False,
                               env=clean_env(TS_SSH="false", GIT_CEILING_DIRECTORIES=tmp))
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn("not a git checkout", r.stderr)
