# SPDX-License-Identifier: Apache-2.0
"""Uptane-style update check: the committed attack scenarios, extra cases built with
tools/ts-repo in a temporary folder, and the strict parser unit cases (tests/c/test_verify.c)."""
import filecmp
import json
import pathlib
import shutil
import subprocess
import tempfile
import unittest

from tests.helpers import BUILD, ROOT, make_host, run_driver

ATTACKS = ROOT / "scenarios" / "attacks"
CLIENT = ROOT / "config" / "client.conf"
RELEASE = ROOT / "config" / "release.conf"
SIX_ATTACKS = ["arbitrary-software", "rollback", "freeze", "mix-and-match", "endless-data", "partial-key"]


def conf(path):
    out = {}
    for line in pathlib.Path(path).read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            key, val = line.split("=", 1)
            out[key.strip()] = val.strip()
    return out


def verify(*args):
    make_host()
    return subprocess.run([str(BUILD / "bin" / "ts-verify"), "--client", str(CLIENT), *args],
                          capture_output=True, text=True, check=False)


class CommittedScenarios(unittest.TestCase):
    def expect(self, name):
        sc = conf(ATTACKS / name / "scenario.conf")
        r = verify("--scenario", str(ATTACKS / name))
        self.assertEqual(r.stdout.split(" (")[0].split(" vehicle-app")[0].strip(), sc["expect"], r.stdout + r.stderr)
        self.assertEqual(r.returncode, 0 if sc["expect"] == "ACCEPTED" else 1)

    def test_update_ok_is_accepted(self):
        self.expect("update-ok")

    def test_arbitrary_software_is_rejected(self):
        self.expect("arbitrary-software")

    def test_rollback_is_rejected(self):
        self.expect("rollback")

    def test_freeze_is_rejected(self):
        self.expect("freeze")

    def test_mix_and_match_is_rejected(self):
        self.expect("mix-and-match")

    def test_endless_data_is_rejected(self):
        self.expect("endless-data")

    def test_partial_key_is_rejected(self):
        self.expect("partial-key")

    def test_six_attacks_fail_for_six_different_reasons(self):
        reasons = {conf(ATTACKS / n / "scenario.conf")["expect"] for n in SIX_ATTACKS}
        self.assertEqual(len(reasons), 6)
        self.assertEqual(sorted(p.name for p in ATTACKS.iterdir()), sorted(SIX_ATTACKS + ["update-ok"]))

    def test_scenarios_rebuild_byte_for_byte(self):
        make_host()
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run(["bash", str(ROOT / "scripts" / "make-attacks.sh"), tmp],
                               capture_output=True, text=True, check=False, env={"PATH": "/usr/bin:/bin",
                                                                                "TS_BIN": str(BUILD / "bin")})
            self.assertEqual(r.returncode, 0, r.stderr)
            cmp = filecmp.dircmp(tmp, ATTACKS)
            diffs = []

            def walk(d, rel=""):
                diffs.extend(rel + x for x in d.left_only + d.right_only + d.diff_files)
                for name, sub in d.subdirs.items():
                    walk(sub, rel + name + "/")
            walk(cmp)
            self.assertEqual(diffs, [])

    def test_runner_passes_all_and_catches_a_wrong_verdict(self):
        r = subprocess.run(["bash", str(ROOT / "scripts" / "run-attacks.sh")], capture_output=True, text=True,
                           check=False, env={"PATH": "/usr/bin:/bin", "TS_BIN": str(BUILD / "bin")})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("7/7 scenarios gave the expected verdict", r.stdout)
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(ATTACKS, tmp, dirs_exist_ok=True)
            sc = pathlib.Path(tmp) / "update-ok" / "scenario.conf"
            sc.write_text(sc.read_text().replace("expect = ACCEPTED", "expect = REJECTED rollback"))
            r = subprocess.run(["bash", str(ROOT / "scripts" / "run-attacks.sh"), tmp], capture_output=True,
                               text=True, check=False, env={"PATH": "/usr/bin:/bin", "TS_BIN": str(BUILD / "bin")})
            self.assertEqual(r.returncode, 1)
            self.assertIn("6/7", r.stdout)
            self.assertRegex(r.stdout, r"update-ok +ACCEPTED +FAIL")

    def test_committed_attacks_jsonl_is_current(self):
        """The dashboard replays results/host/attacks.jsonl; it must match a fresh run."""
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "attacks.jsonl"
            r = subprocess.run(["bash", str(ROOT / "scripts" / "run-attacks.sh"), "--jsonl", str(out)],
                               capture_output=True, text=True, check=False,
                               env={"PATH": "/usr/bin:/bin", "TS_BIN": str(BUILD / "bin")})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

            def lines(path):
                rows = [json.loads(line) for line in path.read_text().splitlines()]
                rows[0].pop("system")
                return rows
            fresh = lines(out)
            self.assertEqual(fresh, lines(ROOT / "results" / "host" / "attacks.jsonl"),
                             "results/host/attacks.jsonl is stale: run scripts/run-attacks.sh --jsonl "
                             "results/host/attacks.jsonl")
        scen = [x for x in fresh if x["event"] == "scenario"]
        verdicts = [x for x in fresh if x["event"] == "verify"]
        self.assertEqual(len(scen), len(verdicts))
        self.assertEqual(len(scen), len([d for d in ATTACKS.iterdir() if d.is_dir()]))
        for s, v in zip(scen, verdicts):
            got = v["verdict"] if v["verdict"] == "ACCEPTED" else v["verdict"] + " " + v["reason"]
            self.assertEqual(got, s["expect"], s["name"])
            self.assertTrue(s["pass"])

    def test_jsonl_output_is_one_json_line(self):
        r = verify("--scenario", str(ATTACKS / "rollback"), "--jsonl")
        line = json.loads(r.stdout)
        self.assertEqual((line["verdict"], line["reason"]), ("REJECTED", "rollback"))


class BuiltCases(unittest.TestCase):
    """Cases beyond the six attacks, published fresh with ts-repo."""

    def setUp(self):
        make_host()
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        rel = conf(RELEASE)
        self.now = str(int(rel["issued_at"]) + int(rel["check_after"]))
        self.ecu = rel["ecu"]
        self.image = self.tmp / "app"
        self.image.write_text("new image\n")
        self.evil = self.tmp / "evil"
        self.evil.write_text("evil image\n")

    def publish(self, name, *overrides, image=None):
        out = self.tmp / name
        r = subprocess.run([str(BUILD / "bin" / "ts-repo"), "publish", "--conf", str(RELEASE), "--image",
                            str(image or self.image), "--out", str(out), *overrides],
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        return out

    def trusted_from(self, src):
        dst = self.tmp / ("trusted-" + src.name)
        for repo in ("director", "image"):
            (dst / repo).mkdir(parents=True)
            for f in ("root", "timestamp", "snapshot", "targets"):
                shutil.copy(src / repo / (f + ".json"), dst / repo)
        return dst

    def check(self, trusted, repo, installed="1", *extra):
        return verify("--trusted", str(trusted), "--repo", str(repo), "--ecu", self.ecu, "--now", self.now,
                      "--installed", installed, *extra)

    def old_and_new(self, *overrides):
        old = self.publish("old", "release_version=1", "meta_version=1", *overrides)
        return self.trusted_from(old), self.publish("new", *overrides)

    def assertVerdict(self, r, text, code):
        self.assertTrue(r.stdout.startswith(text), r.stdout + r.stderr)
        self.assertEqual(r.returncode, code)

    def test_director_and_image_must_agree(self):
        trusted, _ = self.old_and_new()
        repo = self.publish("split", "director_image=" + str(self.evil))
        self.assertVerdict(self.check(trusted, repo), "REJECTED director-image-mismatch", 1)

    def test_root_rotation_signed_by_old_and_new_keys_is_followed(self):
        trusted, _ = self.old_and_new()
        repo = self.publish("rotated", "root_version=2")
        self.assertVerdict(self.check(trusted, repo), "ACCEPTED vehicle-app version 2", 0)

    def test_root_rotation_without_the_old_keys_is_rejected(self):
        trusted, _ = self.old_and_new()
        repo = self.publish("rotated", "root_version=2", "root_cross_sign=0")
        self.assertVerdict(self.check(trusted, repo), "REJECTED signature-quorum", 1)

    def test_one_key_signing_twice_counts_once(self):
        trusted, repo = self.old_and_new("director.timestamp.keys=2", "director.timestamp.quorum=2")
        path = repo / "director" / "timestamp.json"
        self.assertVerdict(self.check(trusted, repo), "ACCEPTED", 0)
        head, sigs = path.read_text().rstrip("\n").split(',"signatures":[')
        first = sigs.rstrip("]}").split("},{")[0].strip("{}")
        path.write_text(head + ',"signatures":[{' + first + "},{" + first + "}]}\n")
        self.assertVerdict(self.check(trusted, repo), "REJECTED signature-quorum", 1)

    def test_oversized_metadata_is_not_parsed(self):
        trusted, repo = self.old_and_new()
        limit = int(conf(CLIENT)["max_meta_bytes"])
        (repo / "director" / "timestamp.json").write_text(" " * (limit + 1))
        self.assertVerdict(self.check(trusted, repo), "REJECTED metadata-too-large", 1)

    def test_role_file_in_the_wrong_place_is_rejected(self):
        trusted, repo = self.old_and_new()
        shutil.copy(repo / "image" / "snapshot.json", repo / "image" / "timestamp.json")
        self.assertVerdict(self.check(trusted, repo), "REJECTED wrong-type", 1)

    def test_truncated_metadata_is_malformed(self):
        trusted, repo = self.old_and_new()
        path = repo / "image" / "timestamp.json"
        path.write_text(path.read_text()[:-20])
        self.assertVerdict(self.check(trusted, repo), "REJECTED malformed", 1)

    def test_short_image_is_rejected(self):
        trusted, repo = self.old_and_new()
        target = repo / "image" / "targets" / "vehicle-app"
        target.write_bytes(target.read_bytes()[:-1])
        self.assertVerdict(self.check(trusted, repo), "REJECTED length-short", 1)

    def test_missing_snapshot_is_rejected(self):
        trusted, repo = self.old_and_new()
        (repo / "image" / "snapshot.json").unlink()
        self.assertVerdict(self.check(trusted, repo), "REJECTED missing-file", 1)

    def test_installed_version_means_no_update(self):
        trusted, repo = self.old_and_new()
        self.assertVerdict(self.check(trusted, repo, "2"), "NO-UPDATE", 3)

    def test_target_older_than_installed_is_rollback(self):
        trusted, repo = self.old_and_new()
        self.assertVerdict(self.check(trusted, repo, "3"), "REJECTED rollback", 1)

    def test_other_ecu_gets_no_update(self):
        trusted, repo = self.old_and_new()
        r = verify("--trusted", str(trusted), "--repo", str(repo), "--ecu", "other-ecu", "--now", self.now,
                   "--installed", "1")
        self.assertVerdict(r, "NO-UPDATE", 3)

    def test_commit_stores_new_metadata_and_blocks_replay(self):
        trusted, repo = self.old_and_new()
        old_repo = self.tmp / "old"
        self.assertVerdict(self.check(trusted, old_repo), "NO-UPDATE", 3)  # v1 is fine before the update
        self.assertVerdict(self.check(trusted, repo, "1", "--commit"), "ACCEPTED", 0)
        self.assertEqual((trusted / "image" / "targets.json").read_bytes(),
                         (repo / "image" / "targets.json").read_bytes())
        self.assertVerdict(self.check(trusted, old_repo, "2"), "REJECTED rollback", 1)

    def test_rejected_update_leaves_trusted_state_alone(self):
        trusted, repo = self.old_and_new()
        before = {p: p.read_bytes() for p in trusted.rglob("*.json")}
        (repo / "image" / "targets" / "vehicle-app").write_text("evil image\n")
        self.assertVerdict(self.check(trusted, repo, "1", "--commit"), "REJECTED", 1)
        self.assertEqual({p: p.read_bytes() for p in trusted.rglob("*.json")}, before)


class ParserCases(unittest.TestCase):
    def test_every_parser_case_passes(self):
        names = run_driver("test_verify", "list").stdout.split()
        self.assertGreaterEqual(len(names), 12)
        for name in names:
            with self.subTest(name):
                r = run_driver("test_verify", "run", name)
                self.assertEqual((r.returncode, r.stdout.strip()), (0, "ok"), r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
