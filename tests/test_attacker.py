# SPDX-License-Identifier: Apache-2.0
"""The attacker (tools/attacker.py): a seeded corpus of broken update packages,
the schema that guards model proposals, the replay report, and the sabotage
control that proves the corpus can catch a missing check."""
import hashlib
import http.server
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest

from tests.helpers import BUILD, CRYPTO, ROOT, make_host

TOOL = ROOT / "tools" / "attacker.py"
CORPUS = ROOT / "scenarios" / "generated" / "corpus.jsonl"
REPORT = ROOT / "results" / "attacker"
sys.path.insert(0, str(ROOT / "tools"))
import attacker_ops  # noqa: E402


def attacker(*args, env=None):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("TWINSLOT_LLM_")}
    clean.update(env or {})
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True,
                          check=False, env=clean)


def header():
    return json.loads(CORPUS.read_text().splitlines()[0])


class Corpus(unittest.TestCase):
    def test_same_seed_same_corpus(self):
        with tempfile.TemporaryDirectory() as tmp:
            sha = []
            for name, seed in (("a", 11), ("b", 11), ("c", 12)):
                out = pathlib.Path(tmp) / name
                r = attacker("mutate", "--seed", str(seed), "--count", "40", "--out", str(out))
                self.assertEqual(r.returncode, 0, r.stderr)
                sha.append(hashlib.sha256(out.read_bytes()).hexdigest())
            self.assertEqual(sha[0], sha[1])
            self.assertNotEqual(sha[0], sha[2])

    def test_committed_corpus_rebuilds_from_its_seed(self):
        h = header()
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "corpus.jsonl"
            r = attacker("mutate", "--seed", str(h["seed"]), "--count", str(h["count"]), "--out", str(out))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(out.read_bytes(), CORPUS.read_bytes())

    def test_every_operation_is_tried_alone_and_changes_the_package(self):
        packages = [json.loads(x) for x in CORPUS.read_text().splitlines()[1:]]
        alone = {p["ops"][0]["op"] for p in packages if len(p["ops"]) == 1}
        self.assertEqual(alone, set(attacker_ops.OPS))
        self.assertEqual(packages[0], {"id": "control", "origin": "control", "ops": []})
        import attacker
        limit = attacker.max_meta()
        for p in packages[1:]:
            self.assertTrue(attacker_ops.materialize(ROOT / h_base(), p["ops"], limit).changed(), p["id"])

    def test_attacker_never_touches_the_vehicle_side(self):
        tree = attacker_ops.Tree(ROOT / h_base())
        for name in attacker_ops.OPS:
            op = attacker_ops.random_op(attacker_ops.random.Random(1), name, tree)
            t = attacker_ops.materialize(ROOT / h_base(), [op], 65536)
            with tempfile.TemporaryDirectory() as tmp:
                t.write(pathlib.Path(tmp) / "s")
                for part in ("trusted", "installed", "scenario.conf"):
                    a, b = ROOT / h_base() / part, pathlib.Path(tmp) / "s" / part
                    files = sorted(p.relative_to(a) for p in a.rglob("*")) if a.is_dir() else [None]
                    for rel in files:
                        x, y = (a / rel, b / rel) if rel else (a, b)
                        if x.is_file():
                            self.assertEqual(x.read_bytes(), y.read_bytes(), "%s %s" % (name, x))


def h_base():
    return header()["base"]


class Schema(unittest.TestCase):
    def check(self, package):
        with self.assertRaises(attacker_ops.SchemaError):
            attacker_ops.validate_package(package)

    def test_rejects_broken_proposals(self):
        self.check([])
        self.check([{"op": "rm-rf"}])
        self.check([{"op": "sig-drop", "repo": "director", "role": "targets"}])
        self.check([{"op": "sig-drop", "repo": "elsewhere", "role": "targets", "index": 0}])
        self.check([{"op": "sig-drop", "repo": "image", "role": "root", "index": 0}])
        self.check([{"op": "image-append", "bytes": -5}])
        self.check([{"op": "image-append", "bytes": True}])
        self.check([{"op": "image-append", "bytes": 3, "path": "/etc/passwd"}])
        self.check([{"op": "json-garbage", "repo": "image", "role": "targets", "at": 1, "text": "\x07"}])
        self.check([{"op": "field-set", "repo": "image", "role": "targets", "path": [], "value": 1}])
        self.check([{"op": "image-flip", "offset": 1, "xor": 1}] * 5)

    def test_accepts_a_good_proposal(self):
        ok = [{"op": "field-set", "repo": "image", "role": "targets",
               "path": ["targets", "vehicle-app", "length"], "value": 99}]
        self.assertEqual(attacker_ops.validate_package(ok), ok)

    def test_llm_answer_is_filtered_by_the_schema(self):
        answer = "```json\n" + json.dumps({"packages": [
            [{"op": "image-append", "bytes": 64}],
            [{"op": "format-disk"}],
            [{"op": "sig-drop", "repo": "image", "role": "targets", "index": 1}],
            [{"op": "image-append", "bytes": "lots"}]]}) + "\n```"
        good, bad = attacker_ops_proposals(answer)
        self.assertEqual(len(good), 2)
        self.assertEqual(len(bad), 2)
        self.assertEqual(attacker_ops_proposals("not json")[0], [])


def attacker_ops_proposals(text):
    import attacker
    return attacker.parse_proposals(text)


class Llm(unittest.TestCase):
    def test_without_settings_it_explains_and_exits_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "llm.jsonl"
            r = attacker("llm", "--propose", "--out", str(out))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("TWINSLOT_LLM_URL", r.stdout)
            self.assertFalse(out.exists())

    def test_chat_endpoint_round_trip(self):
        answer = json.dumps({"packages": [[{"op": "sig-corrupt", "repo": "image", "role": "targets",
                                            "index": 0, "pos": 3}], [{"op": "nope"}]]})
        seen = {}

        class Fake(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                seen["path"] = self.path
                seen["auth"] = self.headers.get("Authorization")
                seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                data = json.dumps({"choices": [{"message": {"content": answer}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out = pathlib.Path(tmp) / "llm.jsonl"
                r = attacker("llm", "--propose", "--count", "2", "--out", str(out), env={
                    "TWINSLOT_LLM_URL": "http://127.0.0.1:%d/v1" % srv.server_port,
                    "TWINSLOT_LLM_MODEL": "test-model", "TWINSLOT_LLM_KEY": "test-key"})
                self.assertEqual(r.returncode, 0, r.stderr)
                lines = [json.loads(x) for x in out.read_text().splitlines()]
                self.assertNotIn("test-model", out.read_text())
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(seen["path"], "/v1/chat/completions")
        self.assertEqual(seen["auth"], "Bearer test-key")
        self.assertIs(seen["body"]["stream"], False)
        self.assertEqual(lines[0]["schema_rejected"], 1)
        self.assertEqual([p["origin"] for p in lines[1:]], ["control", "llm"])


class Replay(unittest.TestCase):
    def replay(self, bin_dir, report_dir):
        make_host()
        return attacker("replay", "--corpus", str(CORPUS), "--bin", str(bin_dir), "--report-dir", str(report_dir))

    def test_nothing_broken_is_accepted_and_the_report_is_committed(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = self.replay(BUILD / "bin", tmp)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            summary = json.loads((pathlib.Path(tmp) / "report.json").read_text())
            self.assertEqual(summary["mutated_accepted"], 0)
            self.assertEqual(summary["control"], "ACCEPTED")
            self.assertEqual(summary["packages"], header()["count"])
            self.assertEqual(summary["errors"], 0)
            self.assertGreaterEqual(len(summary["by_reason"]), 8)
            if CRYPTO == "openssl":
                for name in ("REPORT.md", "report.json"):
                    self.assertEqual((pathlib.Path(tmp) / name).read_text(), (REPORT / name).read_text(), name)

    def test_sabotage_without_length_check_is_caught(self):
        made = subprocess.run(["make", "-C", str(ROOT), "host-sabotage-length", "CRYPTO=" + CRYPTO],
                              capture_output=True, text=True, check=False)
        self.assertEqual(made.returncode, 0, made.stderr[-2000:])
        sabotage = BUILD.parent / BUILD.name.replace("host", "host-sabotage-length", 1) / "bin"
        with tempfile.TemporaryDirectory() as tmp:
            r = self.replay(sabotage, tmp)
            self.assertEqual(r.returncode, 1, r.stdout)
            summary = json.loads((pathlib.Path(tmp) / "report.json").read_text())
        self.assertGreater(summary["mutated_accepted"], 0)
        accepted = [x for x in summary["results"] if x["verdict"] == "ACCEPTED" and x["origin"] != "control"]
        self.assertTrue(all("image-append" in x["ops"] for x in accepted))


if __name__ == "__main__":
    unittest.main()
