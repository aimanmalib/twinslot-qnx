# SPDX-License-Identifier: Apache-2.0
"""A/B installer on the host: the kill-at-every-point crash-cut (scripts/crashcut.sh),
its sabotage control, and single cases driven through build/host/bin/ts-run."""
import json
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

from tests.helpers import BUILD, CRYPTO, ROOT, make_host

SCENARIOS = ROOT / "scenarios" / "attacks"
UPDATE = SCENARIOS / "update-ok"
CLIENT = ROOT / "config" / "client.conf"
BOOT = ROOT / "config" / "boot.conf"
REPORT = ROOT / "results" / "host" / "crashcut.md"
JSONL = ROOT / "results" / "host" / "crashcut.jsonl"
SUMMARY = re.compile(r"crashcut: (\d+)/(\d+) crash points recovered "
                     r"\(trial ok: (\d+) points, trial fail: (\d+) points\)")


def crashcut(*args):
    return subprocess.run(["bash", str(ROOT / "scripts" / "crashcut.sh"), *args],
                          capture_output=True, text=True, check=False)


class CrashCut(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        make_host()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.report = pathlib.Path(cls.tmp.name) / "crashcut.md"
        cls.jsonl = pathlib.Path(cls.tmp.name) / "crashcut.jsonl"
        cls.cut = crashcut("--bin", str(BUILD / "bin"), "--report", str(cls.report), "--jsonl", str(cls.jsonl))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_crash_point_recovers(self):
        self.assertEqual(self.cut.returncode, 0, self.cut.stdout[-2000:] + self.cut.stderr)
        m = SUMMARY.search(self.cut.stdout)
        self.assertIsNotNone(m, self.cut.stdout[-500:])
        passed, total, n_ok, n_fail = map(int, m.groups())
        self.assertEqual(passed, total)
        self.assertEqual(total, n_ok + n_fail)
        self.assertGreaterEqual(n_ok, 8)
        self.assertGreaterEqual(n_fail, 8)

    def test_every_step_kind_is_cut(self):
        for step in ("write: journal", "clear:", "copy: half written", "re-hash:", "place:",
                     "write: state", "trial:", "close: journal"):
            self.assertIn(step, self.cut.stdout)

    def test_committed_report_is_current(self):
        self.assertEqual(self.report.read_text(), REPORT.read_text(),
                         "results/host/crashcut.md is stale: run scripts/crashcut.sh --report "
                         "results/host/crashcut.md")

    def test_committed_jsonl_is_current(self):
        """The dashboard replays results/host/crashcut.jsonl; it must be this run (system line aside)."""
        def lines(path):
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            rows[0].pop("system")
            return rows
        self.assertEqual(lines(self.jsonl), lines(JSONL),
                         "results/host/crashcut.jsonl is stale: run scripts/crashcut.sh --jsonl "
                         "results/host/crashcut.jsonl")

    def test_jsonl_has_one_cut_per_point_and_both_traces(self):
        rows = [json.loads(line) for line in self.jsonl.read_text().splitlines()]
        self.assertEqual(rows[0]["event"], "run")
        cuts = [r for r in rows if r["event"] == "cut"]
        m = SUMMARY.search(self.cut.stdout)
        self.assertEqual(len(cuts), int(m.group(2)))
        self.assertTrue(all(c["pass"] for c in cuts))
        self.assertEqual([r["trial"] for r in rows if r["event"] == "trace"], ["ok", "fail"])
        results = [r["outcome"] for r in rows if r["event"] == "result"]
        self.assertEqual(results, ["COMMITTED", "ROLLED-BACK"])

    def test_sabotage_build_is_caught(self):
        """Control: state and journal overwritten in place (no rename) must fail some point."""
        made = subprocess.run(["make", "-C", str(ROOT), "host-sabotage", "CRYPTO=" + CRYPTO],
                              capture_output=True, text=True, check=False)
        self.assertEqual(made.returncode, 0, made.stderr[-2000:])
        sabotage = BUILD.parent / (BUILD.name.replace("host", "host-sabotage", 1)) / "bin"
        r = crashcut("--bin", str(sabotage))
        self.assertNotEqual(r.returncode, 0)
        self.assertRegex(r.stdout, r"(?m)^FAIL trial=\w+ k=\d+ write: state")
        m = SUMMARY.search(r.stdout)
        self.assertLess(int(m.group(1)), int(m.group(2)))


def ts_run(dev, *args, scenario=UPDATE, boot=BOOT, plain=False):
    cmd = [str(BUILD / "bin" / "ts-run"), "--dev", str(dev)]
    if not plain:
        cmd += ["--client", str(CLIENT), "--boot", str(boot), "--scenario", str(scenario)]
    return subprocess.run(cmd + list(args), capture_output=True, text=True, check=False)


def init_device(dev, scenario=UPDATE):
    r = ts_run(dev, "--init", "--image", str(scenario / "installed" / "vehicle-app"),
               "--name", "vehicle-app", "--version", "1", plain=True)
    if r.returncode != 0:
        raise AssertionError(r.stdout + r.stderr)
    shutil.copytree(scenario / "trusted", dev / "trusted")


class Device(unittest.TestCase):
    def setUp(self):
        make_host()
        self.tmp = tempfile.TemporaryDirectory()
        self.dev = pathlib.Path(self.tmp.name) / "dev"
        init_device(self.dev)

    def tearDown(self):
        self.tmp.cleanup()

    def ts_run(self, *args, **kw):
        return ts_run(self.dev, *args, **kw)

    def check(self):
        return self.ts_run("--check", plain=True)

    def point(self, name):
        """Number of the crash point whose text starts with name (uncut run on a spare device)."""
        spare = pathlib.Path(self.tmp.name) / "count"
        init_device(spare)
        out = ts_run(spare, "--points").stdout
        m = re.search(r"(?m)^point (\d+) " + re.escape(name), out)
        self.assertIsNotNone(m, out)
        return m.group(1)

    def test_update_commits_and_keeps_old_slot(self):
        r = self.ts_run()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertRegex(self.check().stdout, r"^OK slot b runs vehicle-app version 2 ")
        old = (UPDATE / "installed" / "vehicle-app").read_bytes()
        self.assertEqual((self.dev / "slots" / "a" / "vehicle-app").read_bytes(), old)

    def test_attacks_change_nothing(self):
        for attack in ("arbitrary-software", "rollback", "freeze", "mix-and-match",
                       "endless-data", "partial-key"):
            with self.subTest(attack=attack):
                dev = pathlib.Path(self.tmp.name) / attack
                init_device(dev, SCENARIOS / attack)
                before = (dev / "state").read_bytes()
                r = ts_run(dev, scenario=SCENARIOS / attack)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("REJECTED: ", r.stdout)
                self.assertEqual((dev / "state").read_bytes(), before)
                self.assertEqual(list((dev / "slots" / "b").iterdir()), [])
                self.assertFalse((dev / "journal").exists())

    def test_faulty_trial_rolls_back_and_is_not_retried(self):
        r = self.ts_run("--trial", "fail")
        self.assertEqual(r.returncode, 4, r.stdout)
        self.assertRegex(self.check().stdout, r"^OK slot a runs vehicle-app version 1 \(failed_version 2\)")
        again = self.ts_run()
        self.assertEqual(again.returncode, 3, again.stdout)
        self.assertIn("version 2 was rolled back after its trial boot", again.stdout)

    def test_interrupted_trial_counts_as_one_boot(self):
        k = self.point("trial:")
        self.assertEqual(self.ts_run("--kill-at", k).returncode, -9)
        r = self.ts_run("--resume")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("boot 2 of 2", r.stdout)

    def test_trial_boots_comes_from_boot_conf(self):
        boot = pathlib.Path(self.tmp.name) / "boot.conf"
        boot.write_text("trial_boots = 1\n")
        k = self.point("trial:")
        self.assertEqual(self.ts_run("--kill-at", k, boot=boot).returncode, -9)
        r = self.ts_run("--resume", boot=boot)
        self.assertEqual(r.returncode, 4, r.stdout)
        self.assertIn("1 of 1 trial boots used", r.stdout)

    def test_install_refuses_while_busy(self):
        self.assertEqual(self.ts_run("--kill-at", self.point("place:")).returncode, -9)
        r = self.ts_run()
        self.assertEqual(r.returncode, 2)
        self.assertIn("busy", r.stdout)

    def test_damaged_copy_is_copied_again(self):
        self.assertEqual(self.ts_run("--kill-at", self.point("place:")).returncode, -9)
        (self.dev / "slots" / "b" / "vehicle-app").write_bytes(b"bit rot\n")
        r = self.ts_run("--resume")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("copy matches signed length and SHA-256", r.stdout)
        self.assertEqual(self.check().returncode, 0)

    def test_torn_state_is_an_error_not_a_guess(self):
        state = self.dev / "state"
        state.write_bytes(state.read_bytes()[:40])
        self.assertIn("BROKEN state", self.check().stdout)
        r = self.ts_run("--resume")
        self.assertEqual(r.returncode, 2, r.stdout)

    def test_jsonl_lines_parse(self):
        r = self.ts_run("--jsonl", "--points")
        events = [json.loads(line) for line in r.stdout.splitlines()]
        self.assertEqual(events[-1]["event"], "result")
        self.assertEqual(events[-1]["outcome"], "COMMITTED")
        self.assertEqual(events[-1]["points"], sum(e["event"] == "point" for e in events))


if __name__ == "__main__":
    unittest.main()
