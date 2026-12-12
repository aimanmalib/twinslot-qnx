# SPDX-License-Identifier: Apache-2.0
"""The demo video's terminal kit (video/), checked on the host.

- video/cast_cut.py caps every wait and moves the marks with it;
- video/play.sh types and runs each step, shows its exit status, writes marks;
- video/steps.txt only runs scripts/qnx-show.sh modes that exist.
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

from tests.helpers import ROOT
from tests.test_qnx_run import clean_env

VIDEO = ROOT / "video"


class CastCut(unittest.TestCase):
    def test_long_waits_are_capped_and_marks_follow(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            take = d / "take.cast"
            take.write_text(json.dumps({"version": 2, "width": 80, "height": 24, "timestamp": 1}) + "\n" +
                            "".join(json.dumps([t, "o", "x"]) + "\n" for t in (0.5, 1.0, 31.0, 31.5, 91.5)))
            (d / "marks.txt").write_text("a 1.0\nb 31.2\nc 91.5\n")
            subprocess.run([sys.executable, str(VIDEO / "cast_cut.py"), str(take), str(d / "marks.txt"),
                            str(d / "cut.cast"), str(d / "marks.json"), "--idle", "1"], check=True,
                           capture_output=True)
            lines = (d / "cut.cast").read_text().splitlines()
            head = json.loads(lines[0])
            self.assertNotIn("timestamp", head)
            self.assertEqual([json.loads(x)[0] for x in lines[1:]], [0.5, 1.0, 2.0, 2.5, 3.5])
            self.assertEqual(json.loads((d / "marks.json").read_text()), {"a": 1.0, "b": 2.2, "c": 3.5})


class Play(unittest.TestCase):
    def test_types_runs_and_marks(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            (d / "steps.txt").write_text("# comment\n@mark one\necho hello\n@say a note\nfalse\n@mark two\n")
            r = subprocess.run(["bash", str(VIDEO / "play.sh"), str(d / "steps.txt")], capture_output=True,
                               text=True, check=True,
                               env=clean_env(TS_MARKS=str(d / "m.txt"), TS_KEY_DELAY="0"))
            plain = re.sub(r"\033\[[0-9;]*m", "", r.stdout)
            self.assertIn("twinslot $ echo hello\nhello\n(exit 0)", plain)
            self.assertIn("# a note", plain)
            self.assertIn("(exit 1)", plain)
            names = [x.split()[0] for x in (d / "m.txt").read_text().splitlines()]
            self.assertEqual(names, ["one", "two"])


class Steps(unittest.TestCase):
    def test_every_command_is_a_qnx_show_mode_that_exists(self):
        show = (ROOT / "scripts" / "qnx-show.sh").read_text()
        modes = set(re.findall(r"^    (--[a-z]+)\)", show, re.M))
        scenarios = {p.name for p in (ROOT / "scenarios").glob("*/*") if p.is_dir()} | {"eacces"}
        marks = []
        for line in (VIDEO / "steps.txt").read_text().splitlines():
            if not line or line.startswith("#") or line.startswith(("@wait ", "@say ")):
                continue
            if line.startswith("@mark "):
                marks.append(line.split()[1])
                continue
            words = line.split()
            self.assertEqual(words[:2], ["bash", "scripts/qnx-show.sh"], line)
            rest = words[2:]
            if rest[0].startswith("--"):
                self.assertIn(rest[0], modes, line)
                rest = rest[1:]
            for w in rest:
                self.assertTrue(w in scenarios or w.isdigit(), (line, w))
        self.assertEqual(len(marks), len(set(marks)))
        self.assertIn("end", marks)


if __name__ == "__main__":
    unittest.main()
