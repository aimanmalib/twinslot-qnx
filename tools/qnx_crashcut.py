#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check the crash-cut runs on the QNX target (results/qnx/crashcut/*.jsonl,
written by `scripts/qnx-run.sh --crashcut`) and write the report (results/qnx/crashcut.md).
Python standard library only.

  qnx_crashcut.py --results DIR [--report FILE] [--host FILE] [--scenarios DIR]

Files and what each must show:
  <scenario>-kNN.jsonl   ts-agent held at crash point NN and got `kill -9` from
                         the run script (same pid as the ts-agent ts-launch
                         started; ts-launch saw it end on signal 9); the next
                         start finished the install. The last one has an
                         "uncut" line: the install never reached point NN, so
                         it has N = NN - 1 points, cut at 1..N
  update-ok-slotd.jsonl  ts-slotd got `kill -9` while ts-agent held at the
                         trial point; the install still finished
  update-ok-app.jsonl    the new application got `kill -9` in its trial boot;
                         the trial failed and the update rolled back
Every cut then needs: the outcome the scenario expects (update-ok COMMITTED on
the new version, v2-bad ROLLED-BACK on the installed one), `ts-run --check`
OK on that version, the new metadata trusted, and one more resume idle
(exit 5). The common rules of tools/qnx_results.py apply (QNX 8.0 header with
"qnx-target", one commit for all files, end line, no pid left, no time field).
With --host (default results/host/crashcut.jsonl) the points must be the
host run's: same count per trial and the same step at every k.
Exit 0 only when every file passes.
"""
import argparse
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from qnx_results import ROOT, conf, load_events, run_problems  # noqa: E402

TRIALS = {"update-ok": ("ok", "COMMITTED"), "v2-bad": ("fail", "ROLLED-BACK")}
EXTRA = {"update-ok-slotd": ("update-ok", "ts-slotd", "COMMITTED"),
         "update-ok-app": ("update-ok", "ts-vehicle-app", "ROLLED-BACK")}
CUT = re.compile(r"^(?P<scen>[a-z0-9-]+?)-k(?P<k>\d+)$")


def scenario_conf(scen, scenarios):
    for group in ("attacks", "trial"):
        f = scenarios / group / scen / "scenario.conf"
        if f.is_file():
            return conf(f)
    return None


def phases(events):
    """{phase: [events]} in file order; the events after the last phase-end are under None."""
    out, cur = {}, None
    for e in events:
        if e.get("event") == "phase":
            cur = e.get("phase")
            out[cur] = []
        elif e.get("event") == "phase-end":
            out.setdefault(cur, []).append(e)
            cur = None
        else:
            out.setdefault(cur, []).append(e)
    return out


def first(events, **kw):
    return next((e for e in events if all(e.get(k) == v for k, v in kw.items())), None)


def rc_of(evs):
    end = first(evs or [], event="phase-end")
    return end.get("rc") if end else None


def recovery(events, scen, outcome, scenarios):
    """Problems with what happened after the cut, and how it recovered."""
    problems = []
    ph = phases(events)
    results = [e for e in events if e.get("event") == "result" and e.get("role") == "ts-agent"
               and e not in ph.get("again", [])]
    got = results[-1].get("outcome") if results else None
    if got != outcome:
        problems.append(f"outcome {got}, expected {outcome}")
    c = scenario_conf(scen, scenarios) or {}
    accepted = first(events, event="step", step="check") or {}
    m = re.search(r"version (\d+)", accepted.get("detail", ""))
    version = (m.group(1) if m else "?") if outcome == "COMMITTED" else c.get("installed", "?")
    check = first(events, event="check") or {}
    if check.get("ok") is not True or f" version {version} " not in check.get("detail", ""):
        problems.append(f"device check: {check.get('detail', 'missing')}")
    if (first(events, event="trusted") or {}).get("new_metadata") is not True:
        problems.append("the new metadata is not the trusted metadata")
    if rc_of(ph.get("again")) != 5:
        problems.append(f"a second resume was not idle (exit {rc_of(ph.get('again'))})")
    how = "next check" if "next" in ph else "resume" if "resume" in ph else "same run"
    return problems, f"{got}, version {version} ({how})"


def check_cut(path, scenarios):
    """(problems, summary row) for one cut file."""
    name = path.name[:-len(".jsonl")]
    events, problems = load_events(path)
    if problems:
        return problems, {}
    problems = run_problems(events, name)
    head = events[0]
    ph = phases(events)
    cut = ph.get("cut", [])
    kill = first(events, event="kill")
    m = CUT.match(name)
    if name in EXTRA:
        scen, role, outcome = EXTRA[name]
    elif m and m.group("scen") in TRIALS:
        scen, role, outcome = m.group("scen"), "ts-agent", TRIALS[m.group("scen")][1]
    else:
        return problems + ["not a crash-cut file name"], {}
    row = {"name": name, "scen": scen, "mode": head.get("cut", {}).get("mode"), "k": head.get("cut", {}).get("k")}
    hold = first(cut, event="hold")
    if hold:
        row["point"] = f"{hold.get('step')}: {hold.get('what')}"
    if m and int(m.group("k")) != row["k"]:
        problems.append(f"file is point {m.group('k')}, header says {row['k']}")
    if first(events, event="uncut") is not None:
        row["uncut"] = True
        if hold is not None or kill is not None:
            problems.append("the uncut run was cut")
        r = [e for e in cut if e.get("event") == "result"]
        if not r or r[-1].get("outcome") != outcome:
            problems.append(f"uncut outcome {r[-1].get('outcome') if r else None}, expected {outcome}")
        row["after"] = f"{r[-1].get('outcome') if r else '-'} (no cut)"
        return problems, row
    if not kill or kill.get("sent") is not True or kill.get("role") != role:
        problems.append(f"no kill -9 sent to {role}")
    else:
        spawned = first(cut, event="spawn", role="ts-agent") or {}
        if role != "ts-vehicle-app":
            if not hold or hold.get("k") != row["k"] or hold.get("pid") != spawned.get("pid"):
                problems.append("ts-agent did not hold at this point")
        if role != "ts-agent" and first(cut, event="spawn", role=role, pid=kill.get("pid")) is None:
            problems.append(f"the killed pid is not the {role} this run started")
        if role == "ts-agent" and kill.get("pid") != spawned.get("pid"):
            problems.append("the killed pid is not the ts-agent this run started")
        if first(cut, event="exit", role=role, signal=9) is None:
            problems.append(f"ts-launch did not see {role} end on signal 9")
    if role == "ts-slotd" and (not hold or hold.get("step") != "trial" or first(cut, event="continue") is None):
        problems.append("ts-slotd was not killed at the trial point with ts-agent continuing")
    if role == "ts-vehicle-app" and (first(cut, event="trial") or {}).get("verdict") != "failed":
        problems.append("the trial boot of the killed application did not fail")
    more, row["after"] = recovery(events, scen, outcome, scenarios)
    return problems + more, row


def host_points(path):
    """{trial: [step: what, ...]} from the host crash-cut JSON lines, or None."""
    if not path or not path.is_file():
        return None
    out = {}
    for line in path.read_text().splitlines():
        e = json.loads(line)
        if e.get("event") == "cut":
            out.setdefault(e["trial"], []).append(f"{e['step']}: {e['what']}")
    return out


def report(rows, head, counts):
    cuts = [r for r in rows if not r.get("uncut")]
    passed = sum(1 for r in cuts if not r["problems"])
    uncut = [r for r in rows if r.get("uncut")]
    lines = [
        "# Crash-cut test on QNX 8.0",
        "",
        "Generated by `tools/qnx_crashcut.py` from `results/qnx/crashcut/*.jsonl` (written by",
        "`scripts/qnx-run.sh --crashcut` on the target). Do not edit by hand.",
        "",
        "For every crash point k of one install, the installer process `ts-agent` stops",
        "at point k, gets `kill -9` from another process, and `ts-launch` is started",
        "again: it must finish the install from its journal (or, with no journal yet,",
        "the next update check installs again). Then `ts-run --check` must pass, the",
        "new metadata must be trusted, and one more resume must find nothing to do.",
        "Two more cuts: `kill -9` to `ts-slotd` (the `/dev/twinslot` resource manager)",
        "at the trial point, and to the new application during its trial boot.",
        "",
        f"- System: `{head.get('system', '?')}`",
        f"- Commit: `{head.get('repo', '?')}`",
        f"- Crash points: update-ok {counts.get('update-ok', '?')}, v2-bad {counts.get('v2-bad', '?')}",
        f"- Cuts recovered: **{passed}/{len(cuts)}**",
        f"- Uncut installs with the expected outcome: {sum(1 for r in uncut if not r['problems'])}/{len(uncut)}",
        "",
        "| run | killed | at | after | check |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        killed = {"agent": "ts-agent", "slotd": "ts-slotd", "app": "new application"}.get(r.get("mode"), "-")
        if r.get("uncut"):
            killed = "nothing"
        lines.append(f"| `{r['name']}` | {killed} | {r.get('point', '-')} | {r.get('after', '-')} | "
                     f"{'pass' if not r['problems'] else 'FAIL: ' + '; '.join(r['problems'])} |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--results", required=True, type=pathlib.Path)
    ap.add_argument("--report", type=pathlib.Path)
    ap.add_argument("--host", type=pathlib.Path, default=ROOT / "results" / "host" / "crashcut.jsonl")
    ap.add_argument("--scenarios", type=pathlib.Path, default=ROOT / "scenarios")
    a = ap.parse_args(argv)
    files = sorted(a.results.glob("*.jsonl"))
    if not files:
        print("no run files", file=sys.stderr)
        return 1
    rows = []
    for f in files:
        problems, row = check_cut(f, a.scenarios)
        row = dict(row, name=f.name[:-len(".jsonl")], problems=problems)
        rows.append(row)
    repos = {json.loads(f.read_text().splitlines()[0]).get("repo") for f in files}
    host = host_points(a.host)
    counts = {}
    for scen, (trial, _) in TRIALS.items():
        ks = sorted(r["k"] for r in rows if r.get("scen") == scen and r.get("mode") == "agent"
                    and not r.get("uncut"))
        uncut = [r for r in rows if r.get("scen") == scen and r.get("uncut")]
        n = len(ks)
        counts[scen] = n
        err = None
        if len(uncut) != 1 or ks != list(range(1, n + 1)) or uncut[0].get("k") != n + 1:
            err = f"points of {scen} are not 1..N with the uncut run at N + 1"
        elif host is not None:
            points = [r.get("point") for r in sorted(rows, key=lambda r: r.get("k") or 0)
                      if r.get("scen") == scen and r.get("mode") == "agent" and r.get("point")]
            if points != host.get(trial):
                err = f"points of {scen} differ from the host run's {trial} trial"
        if err:
            (uncut[0] if uncut else rows[0])["problems"].append(err)
    for scen in EXTRA:
        if not any(r["name"] == scen for r in rows):
            rows[0]["problems"].append(f"{scen}.jsonl is missing")
    if len(repos) != 1:
        rows[0]["problems"].append("the files come from more than one commit")
    for r in rows:
        print(f"{r['name']:<18} {r.get('after', '-'):<36} {'pass' if not r['problems'] else 'FAIL ' + '; '.join(r['problems'])}")
    cuts = [r for r in rows if not r.get("uncut")]
    passed = sum(1 for r in cuts if not r["problems"])
    failed = sum(1 for r in rows if r["problems"])
    if a.report:
        a.report.write_text(report(rows, json.loads(files[0].read_text().splitlines()[0]), counts))
    print(f"{passed}/{len(cuts)} cuts recovered; {len(rows) - len(cuts)} uncut runs; {failed} files failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
