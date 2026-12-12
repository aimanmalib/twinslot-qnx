#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check QNX target runs (results/qnx/*.jsonl) against what each scenario expects
and write results/qnx/RUN.md. Python standard library only.

  qnx_results.py --results DIR [--report FILE] [--scenarios DIR]

A run file comes from scripts/qnx-run.sh (scripts/qnx-on-target.sh on the
target). It passes when:
  - its first line is the run header: target qnx, a QNX system line whose host
    name is replaced by "qnx-target", a 40-hex commit, its own scenario name;
  - its last line is the end line: no timeout, and no pid this run started was
    left alive (no "leftover" line);
  - ts-agent's result is the outcome the scenario expects: COMMITTED for an
    accepted update, REJECTED with the named reason for an attack, the
    "outcome" line of scenarios/trial/* (ROLLED-BACK);
  - an accepted update went through a trial boot (a "trial" verdict line);
  - "eacces" (v2-silent with --probe): the other process got EACCES and
    ts-slotd logged the refusal;
  - no event carries a wall-clock time or a duration.
Exit 0 only when there is at least one run file and every run passes.
"""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHA = re.compile(r"^[0-9a-f]{40}$")
TIME_KEY = re.compile(r"^(time|ts|clock|elapsed|duration|wall).*|.*_(ms|us|ns|sec|secs|seconds)$")
PROBE_RUN = {"eacces": "v2-silent"}


def conf(path):
    out = {}
    for line in path.read_text().splitlines():
        if " = " in line and not line.startswith("#"):
            k, v = line.split(" = ", 1)
            out[k.strip()] = v.strip()
    return out


def scenario_dir(name, scenarios):
    name = PROBE_RUN.get(name, name)
    for group in ("attacks", "trial"):
        d = scenarios / group / name
        if (d / "scenario.conf").is_file():
            return d
    return None


def expected(name, scenarios):
    """(outcome, reason or None) the installer must end with, or None for an unknown scenario."""
    d = scenario_dir(name, scenarios)
    if d is None:
        return None
    c = conf(d / "scenario.conf")
    if "outcome" in c:
        return c["outcome"], None
    if c["expect"] == "ACCEPTED":
        return "COMMITTED", None
    verdict, reason = c["expect"].split(" ", 1)
    return verdict, reason


def load_events(path):
    """(events, problems) of one JSON-lines run file."""
    try:
        events = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    except json.JSONDecodeError as e:
        return [], [f"not JSON lines: {e}"]
    return events, ([] if events else ["empty"])


def run_problems(events, name):
    """What every target run file must get right: header, end line, no pid
    left alive, no time field. Used here and by tools/qnx_crashcut.py."""
    problems = []
    head, end = events[0], events[-1]
    system = str(head.get("system", "")).split()
    if head.get("event") != "run" or head.get("target") != "qnx":
        problems.append("first line is not a qnx run header")
    if len(system) < 3 or system[0] != "QNX" or system[1] != "qnx-target" or not system[2].startswith("8.0"):
        problems.append("system is not 'QNX qnx-target 8.0...'")
    if not SHA.match(str(head.get("repo", ""))):
        problems.append("no commit in the header")
    if head.get("scenario") != name:
        problems.append(f"header names scenario {head.get('scenario')!r}")
    if end.get("event") != "end":
        problems.append("no end line")
    elif end.get("timeout") is not False:
        problems.append("the run hit its time limit")
    for e in events:
        if e.get("event") == "leftover":
            problems.append(f"pid {e.get('pid')} was still alive at the end")
        bad = [k for k in e if k != "timeout" and TIME_KEY.match(k)]
        if bad:
            problems.append(f"time field {bad[0]!r} in a {e.get('event')} event")
    return problems


def check_run(path, scenarios):
    """List of problems with one run file; empty = pass. Also returns the agent outcome."""
    name = path.name[:-len(".jsonl")]
    events, problems = load_events(path)
    if problems:
        return problems, None
    problems = run_problems(events, name)
    want = expected(name, scenarios)
    results = [e for e in events if e.get("event") == "result" and e.get("role") == "ts-agent"]
    outcome = results[-1].get("outcome") if results else None
    if want is None:
        problems.append("no scenario with this name")
    elif outcome != want[0]:
        problems.append(f"outcome {outcome}, expected {want[0]}")
    elif want[1] is not None:
        details = [e.get("detail", "") for e in events
                   if e.get("event") == "step" and e.get("step") == "outcome"]
        if not any(d.startswith(f"REJECTED: {want[1]}") for d in details):
            problems.append(f"rejected, but not for {want[1]}")
    if want is not None and want[0] in ("COMMITTED", "ROLLED-BACK") \
            and not any(e.get("event") == "trial" for e in events):
        problems.append("no trial boot verdict")
    if name in PROBE_RUN:
        probe = [e for e in events if e.get("event") == "probe"]
        if not probe or probe[-1].get("result") != "EACCES":
            problems.append(f"probe result {probe[-1].get('result') if probe else None}, expected EACCES")
        if not any(e.get("event") == "refused" and e.get("errno") == "EACCES" for e in events):
            problems.append("ts-slotd did not log the refusal")
    return problems, outcome


def report(runs, head):
    passed = sum(1 for _, problems, _ in runs if not problems)
    lines = [
        "# QNX target runs",
        "",
        "Generated by `tools/qnx_results.py` from `results/qnx/*.jsonl` (written by",
        "`scripts/qnx-run.sh` on the target). Do not edit by hand.",
        "",
        f"- System: `{head.get('system', '?')}`",
        f"- Commit: `{head.get('repo', '?')}`",
        f"- Runs matching their scenario: **{passed}/{len(runs)}**",
        "",
        "| Run | Outcome | Check |",
        "|---|---|---|",
    ]
    for name, problems, outcome in runs:
        lines.append(f"| `{name}` | {outcome or '-'} | {'pass' if not problems else 'FAIL: ' + '; '.join(problems)} |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--results", required=True, type=pathlib.Path)
    ap.add_argument("--report", type=pathlib.Path)
    ap.add_argument("--scenarios", type=pathlib.Path, default=ROOT / "scenarios")
    a = ap.parse_args(argv)
    files = sorted(a.results.glob("*.jsonl"))
    runs = []
    for f in files:
        problems, outcome = check_run(f, a.scenarios)
        runs.append((f.name[:-len(".jsonl")], problems, outcome))
        print(f"{runs[-1][0]:<20} {outcome or '-':<12} {'pass' if not problems else 'FAIL ' + '; '.join(problems)}")
    if not runs:
        print("no run files", file=sys.stderr)
        return 1
    if a.report:
        first = json.loads(files[0].read_text().splitlines()[0])
        a.report.write_text(report(runs, first))
    passed = sum(1 for _, p, _ in runs if not p)
    print(f"{passed}/{len(runs)} runs matched their scenario")
    return 0 if passed == len(runs) else 1


if __name__ == "__main__":
    sys.exit(main())
