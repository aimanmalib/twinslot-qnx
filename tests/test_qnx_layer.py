# SPDX-License-Identifier: Apache-2.0
"""The QNX process layer (src/qnx/, docs/decisions/0005), checked on the host.

The trial boot verdict and the demo image behaviour live in src/core/trial.c,
so their logic is tested here with the C driver tests/c/test_trial. The QNX
files themselves only build on a QNX 8.0 target; on the host they are
compile-checked against tests/qnx_shim (our own C mistakes) and their shape
is checked: QNX-only guard, the QNX calls the design rests on, and no copy of
the installer or verifier logic.
"""
import pathlib
import re
import subprocess
import tempfile
import unittest

from tests.helpers import ROOT, run_driver

QNX = ROOT / "src" / "qnx"
PROCESSES = ["ts-launch", "ts-slotd", "ts-agent", "ts-vehicle-app"]


def trial(beats, ticks, events):
    r = run_driver("test_trial", "run", str(beats), str(ticks), events)
    assert r.returncode == 0, r.stderr
    return r.stdout.splitlines()


def app(text):
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "image"
        p.write_text(text)
        r = run_driver("test_trial", "app", str(p))
    return r.stdout.strip()


class TrialJudge(unittest.TestCase):
    def test_enough_heartbeats_in_time_is_healthy(self):
        self.assertEqual(trial(3, 5, "btbtb")[-1], "final healthy beats 3 ticks 2")

    def test_silence_until_the_last_tick_fails(self):
        out = trial(3, 3, "btbtt")
        self.assertEqual(out[-2], "t failed")
        self.assertEqual(out[-1], "final failed beats 2 ticks 3")

    def test_fault_fails_at_once(self):
        self.assertEqual(trial(3, 20, "bf")[-1], "final failed beats 1 ticks 0")

    def test_verdict_never_changes(self):
        self.assertEqual(trial(1, 2, "bf")[-1], "final healthy beats 1 ticks 0")
        out = trial(2, 1, "tbbb")
        self.assertEqual(out[-1], "final failed beats 0 ticks 1")

    def test_boot_conf_has_a_usable_trial_policy(self):
        r = run_driver("test_trial", "policy", str(ROOT / "config" / "boot.conf"))
        self.assertEqual(r.returncode, 0, r.stdout)
        beats, ticks, tick = map(int, re.fullmatch(r"beats (\d+) ticks (\d+) tick_msec (\d+)\n", r.stdout).groups())
        self.assertGreaterEqual(ticks, beats)
        self.assertGreater(tick, 0)

    def test_policy_with_fewer_ticks_than_heartbeats_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "boot.conf"
            p.write_text("heartbeats_needed = 5\ntrial_max_ticks = 4\ntick_msec = 10\n")
            r = run_driver("test_trial", "policy", str(p))
        self.assertEqual((r.returncode, r.stdout), (1, "invalid\n"))


class DemoImage(unittest.TestCase):
    def test_scenario_images_are_healthy_demo_images(self):
        images = sorted(ROOT.glob("scenarios/attacks/*/installed/vehicle-app"))
        self.assertTrue(images)
        for p in images:
            self.assertRegex(app(p.read_text()), r"^version \d+ behaviour healthy$", p)

    def test_behaviour_line(self):
        self.assertEqual(app("demo, version 2\nbehaviour = crash\n"), "version 2 behaviour crash")
        self.assertEqual(app("demo, version 3\nbehaviour = silent\n"), "version 3 behaviour silent")

    def test_unknown_behaviour_or_no_version_is_invalid(self):
        self.assertEqual(app("demo, version 2\nbehaviour = explode\n"), "invalid")
        self.assertEqual(app("demo without a number\n"), "invalid")


class QnxLayerShape(unittest.TestCase):
    def sources(self):
        return sorted(QNX.glob("*.c"))

    def test_one_source_per_process_plus_shared_helpers(self):
        names = {p.stem for p in self.sources()}
        self.assertEqual(names, set(PROCESSES) | {"tsq"})

    def test_every_file_is_qnx_only_licensed_and_short(self):
        for p in self.sources() + [QNX / "tsq.h"]:
            text = p.read_text()
            self.assertIn("SPDX-License-Identifier: Apache-2.0", text.splitlines()[0], p)
            self.assertLessEqual(len(text.splitlines()), 400, p)
            if p.suffix == ".c":
                self.assertIn("#if defined(__QNX__)", text, p)

    def test_the_qnx_calls_the_design_rests_on_are_used(self):
        text = "\n".join(p.read_text() for p in self.sources())
        for call in ["resmgr_attach", "iofunc_open_default", "name_attach", "name_open", "MsgSendPulse",
                     "MsgReceive", "MsgReply", "posix_spawn", "procmgr_ability", "timer_create", "devctl"]:
            self.assertRegex(text, r"\b%s\(" % call, call)

    def test_refused_writer_gets_eacces(self):
        text = (QNX / "ts-slotd.c").read_text()
        self.assertRegex(text, r"ctp->info\.pid != S\.writer\)[\s\S]{0,200}return EACCES;")
        self.assertRegex(text, r"ctp->info\.pid != getppid\(\)\)\s*\{\s*return EPERM;")

    def test_no_installer_or_verifier_logic_is_copied(self):
        text = "\n".join(p.read_text() for p in self.sources())
        for core_only in ["ts_verify_update", "ts_state_save", "ts_write_atomic", "ts_slot_clear",
                          "ts_copy_capped", "ts_image_matches", "trial_boots++", "trial_boots +="]:
            self.assertFalse(core_only in text, core_only)
        agent = (QNX / "ts-agent.c").read_text()
        self.assertIn("ts_install_update(", agent)
        self.assertIn("ts_install_resume(", agent)
        launch = (QNX / "ts-launch.c").read_text()
        for verdict in ["ts_trial_beat(", "ts_trial_tick(", "ts_trial_fault(", "ts_trial_policy_load("]:
            self.assertIn(verdict, launch)

    def test_host_build_gives_stubs_not_qnx_programs(self):
        for name in PROCESSES:
            r = subprocess.run(["gcc", "-std=c11", "-D_POSIX_C_SOURCE=200809L", "-Wall", "-Wextra", "-Werror",
                                "-fsyntax-only", "-Iinclude", "src/qnx/%s.c" % name],
                               cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_qnx_syntax_check_passes(self):
        r = subprocess.run(["make", "-s", "qnx-syntax"], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("files ok", r.stdout)

    def test_qnx_syntax_check_catches_a_mistake(self):
        broken = (QNX / "ts-agent.c").read_text().replace("ts_install_resume(&a, &res)", "ts_install_resume(&a)")
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "ts-broken.c"
            p.write_text(broken)
            r = subprocess.run(["make", "-s", "qnx-syntax", "QNX_SRC=%s" % p], cwd=ROOT,
                               capture_output=True, text=True, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ts_install_resume", r.stderr)


if __name__ == "__main__":
    unittest.main()
