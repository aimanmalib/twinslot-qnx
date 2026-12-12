# SPDX-License-Identifier: Apache-2.0
"""The demo video's terminal kit (video/), checked on the host.

- video/cast_cut.py caps every wait and moves the marks with it;
- video/play.sh types and runs each step, shows its exit status, writes marks;
- video/steps.txt only runs scripts/qnx-show.sh modes that exist;
- the words on screen (video/filem.json) are the counts and reasons in results/qnx/,
  the terminal cuts start at the take's marks and stay inside the take, and the
  spoken lines carry no timing figure;
- video/srt.py writes the burnt-in captions as SubRip.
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


def filem():
    return json.loads((VIDEO / "filem.json").read_text())


class Words(unittest.TestCase):
    def test_counts_on_screen_are_the_committed_counts(self):
        t = filem()["teks"]
        qnx = ROOT / "results" / "qnx"
        run = re.search(r"Runs matching their scenario: \*\*(\d+)/(\d+)\*\*", (qnx / "RUN.md").read_text())
        cut = re.search(r"Cuts recovered: \*\*(\d+)/(\d+)\*\*", (qnx / "crashcut.md").read_text())
        pk = [json.loads(x) for x in (qnx / "attacker" / "attacker.jsonl").read_text().splitlines() if x.strip()]
        pk = [e for e in pk if e["event"] == "package" and e["id"] != "control"]
        accepted = sum(e["verdict"] != "REJECTED" for e in pk)
        self.assertEqual(t["n1"], "%s/%s" % run.groups())
        self.assertEqual(t["n2"], "%s/%s" % cut.groups())
        self.assertEqual(t["n3"], "%d/%d" % (accepted, len(pk)))

    def test_the_six_reasons_are_the_six_attack_runs(self):
        t = filem()["teks"]
        reasons = set()
        for d in (ROOT / "scenarios" / "attacks").iterdir():
            if d.name == "update-ok":
                continue
            for line in (ROOT / "results" / "qnx" / (d.name + ".jsonl")).read_text().splitlines():
                ev = json.loads(line)
                if ev.get("step") == "outcome":
                    reasons.add(ev["detail"].split(":", 1)[1].split("(")[0].strip())
        self.assertEqual({t["h%d" % i] for i in range(1, 7)}, reasons)

    def test_terminal_cuts_follow_the_take(self):
        t = filem()["teks"]
        marks = json.loads((VIDEO / "assets" / "marks.json").read_text())
        events = [json.loads(x) for x in (VIDEO / "assets" / "take.cast").read_text().splitlines()[1:]]
        end = events[-1][0]
        self.assertEqual(t["m_t1"], 0)
        self.assertAlmostEqual(t["m_t2"], marks["update"], delta=0.1)
        self.assertAlmostEqual(t["m_t3"], marks["rollback"], delta=0.1)
        self.assertAlmostEqual(t["m_t4"], marks["attacker"], delta=0.1)
        clips = [(t["t_t%d" % i], t["d_t%d" % i], t["m_t%d" % i]) for i in range(1, 6)]
        for (start, dur, media), nxt in zip(clips, clips[1:] + [(t["t_angka"], 0, 0)]):
            self.assertLessEqual(media + dur, end + 1.0)
            self.assertAlmostEqual(start + dur, nxt[0], delta=0.05)
        self.assertAlmostEqual(t["t_t1"] + t["d_term"], t["t_angka"], delta=0.05)
        self.assertLessEqual(t["t_tutup"] + t["d_tutup"], filem()["tempoh"])
        self.assertLess(filem()["tempoh"], 180)

    def test_spoken_lines_carry_no_timing_and_no_dash(self):
        skrip = json.loads((VIDEO / "skrip.json").read_text())
        ids = [v["id"] for v in filem()["suara"]]
        self.assertEqual(ids, [b["id"] for b in skrip["baris"]])
        for b in skrip["baris"]:
            for text in (b["sari"], b.get("baca", "")):
                self.assertNotRegex(text, r"\d ?(ms|s|seconds?|minutes?)\b|\u2014|threshold", b["id"])
        self.assertIn("not production automotive software", filem()["teks"]["penafian"])


class ClosingCard(unittest.TestCase):
    def test_card_shows_the_credit_and_the_label_slot_as_rendered(self):
        teks = filem()["teks"]
        page = (VIDEO / "index.html").read_text()
        close = re.search(r'<div id="s-close".*?<div class="fine">(.*?)</div>', page, re.S)
        self.assertIsNotNone(close, "closing scene s-close has no fine line")
        self.assertEqual(close.group(1).strip(), (teks["kredit"] + " " + teks["label_ai"]).strip())
        self.assertIn("{{label_ai}}", (VIDEO / "index.tmpl").read_text())
        note = re.search(r'<div id="note"[^>]*data-duration="([\d.]+)"[^>]*>(.*?)</div>', page, re.S)
        self.assertEqual(note.group(2).strip(), teks["penafian"])
        self.assertEqual(float(note.group(1)), filem()["tempoh"])


class Srt(unittest.TestCase):
    def test_captions_become_subrip_in_time_order(self):
        sys.path.insert(0, str(VIDEO))
        import srt  # noqa: E402
        page = ('<div id="cap-b-0" class="clip cap" data-start="62.50" data-duration="1.25" data-track-index="30">'
                '<span>second &amp; last</span></div>'
                '<div id="cap-a-0" class="clip cap" data-start="0.40" data-duration="2.00" data-track-index="30">'
                '<span>first</span></div>')
        self.assertEqual(srt.srt(srt.captions(page)),
                         "1\n00:00:00,400 --> 00:00:02,400\nfirst\n\n"
                         "2\n00:01:02,500 --> 00:01:03,750\nsecond & last\n\n")


if __name__ == "__main__":
    unittest.main()
