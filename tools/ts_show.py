# SPDX-License-Identifier: Apache-2.0
"""Print a twinslot run (the JSON lines a run writes) as short lines a person can read.

    python3 tools/ts_show.py [FILE ...]            # whole runs, one line per event
    python3 tools/ts_show.py --brief FILE ...      # one line per run: name, outcome, reason
    ssh ... qnx-on-target.sh ... | python3 tools/ts_show.py   # live, from stdin

Lines are printed as they arrive, so a live run on the target reads like a log.
Process ids are left out (they change every run). Nothing here measures time.
Colour is used when stdout is a terminal, or with --color.
"""
import argparse
import json
import sys

COLOURS = {"dim": "38;2;127;149;141", "ok": "38;2;127;211;168", "bad": "38;2;240;147;127",
           "warn": "38;2;242;192;111", "head": "1;38;2;244;241;234"}
OUTCOME_COLOUR = {"COMMITTED": "ok", "IDLE": "dim", "REJECTED": "bad", "ROLLED-BACK": "warn"}
QUIET = {"spawn", "exit", "stop", "done", "end", "phase-end", "trial-request", "trusted"}


class Painter:
    def __init__(self, on):
        self.on = on

    def __call__(self, kind, text):
        if not self.on or kind not in COLOURS:
            return text
        return f"\033[{COLOURS[kind]}m{text}\033[0m"


def outcome_kind(detail):
    """Colour name for a ts-agent outcome detail such as 'REJECTED: expired (...)'."""
    head = detail.split(":", 1)[0].strip()
    return OUTCOME_COLOUR.get(head, "head")


def line_for(ev, paint):
    """One readable line for one event, or None when the event adds nothing to read."""
    e = ev.get("event")
    role = ev.get("role", "")
    who = paint("dim", f"{role:<16}") if role else ""
    if e == "run":
        return paint("head", f"run {ev.get('scenario', '?')} on {ev.get('system', '?')}")
    if e == "phase":
        names = {"cut": "first run, to be cut", "resume": "ts-launch starts again",
                 "again": "once more, nothing left to do"}
        return paint("head", f"--- {names.get(ev.get('phase'), ev.get('phase'))} ---")
    if e == "abilities":
        state = "locked" if ev.get("locked") else "NOT locked"
        return f"{who}uid {ev.get('uid')}, abilities {state} (kept: {ev.get('kept')})"
    if e == "ready":
        return f"{who}/dev/twinslot ready"
    if e == "writer":
        return f"{who}only ts-agent may write /dev/twinslot"
    if e == "reconcile":
        pend = ev.get("pending")
        extra = "" if pend in (None, "-") else f", pending {pend}"
        return f"{who}slot {ev.get('active')} active, version {ev.get('version')}{extra}"
    if e == "app":
        kind = "ok" if ev.get("behaviour") == "healthy" else "bad"
        return f"{who}version {ev.get('version')} runs, " + paint(kind, str(ev.get("behaviour")))
    if e == "start":
        return f"{who}started" + (" (resumes from its journal)" if ev.get("resume") else "")
    if e == "step":
        step, detail = ev.get("step", ""), ev.get("detail", "")
        if step == "outcome":
            return f"{who}" + paint(outcome_kind(detail), detail)
        return f"{who}{step:<9} {detail}"
    if e == "result":
        return None
    if e in ("refused", "probe"):
        where = ev.get("file", "")
        if not where.startswith("/dev/"):
            where = f"/dev/twinslot/{where}"
        return f"{who}write to {where} refused: " + paint("bad", ev.get("errno") or ev.get("result", ""))
    if e == "announce":
        return f"{who}/dev/twinslot/{ev.get('file')} = {ev.get('value')}"
    if e == "announce-failed":
        return f"{who}could not announce {ev.get('file')}: {ev.get('error')}"
    if e == "trial-boot":
        return f"{who}trial boot: {ev.get('beats_needed')} heartbeats needed within {ev.get('max_ticks')} ticks"
    if e == "trial":
        kind = "ok" if ev.get("verdict") == "healthy" else "bad"
        return f"{who}trial " + paint(kind, str(ev.get("verdict"))) + f" ({ev.get('beats')} heartbeats)"
    if e == "hold":
        return f"{who}holds at crash point {ev.get('k')} ({ev.get('step')}, {ev.get('what')})"
    if e == "kill":
        return paint("bad", f"kill -9 {role} at crash point {ev.get('k')}")
    if e == "continue":
        return f"{who}continues past crash point {ev.get('k')}"
    if e == "uncut":
        return paint("dim", f"no crash point {ev.get('k')}: the install ran to its end")
    if e == "package":
        kind = "ok" if ev.get("verdict") == "REJECTED" or ev.get("id") == "control" else "bad"
        ops = "+".join(ev.get("ops") or []) or "(no change)"
        return f"{ev.get('id', '?'):<8}{ops:<38}" + paint(kind, f"{ev.get('verdict')} {ev.get('reason')}")
    if e == "codelab":
        line = ev.get("line", "")
        kind = "bad" if line.startswith("REJECTED") else ("ok" if line.startswith("ACCEPTED") else "dim")
        return paint("dim", f"codelab {ev.get('step', ''):<13}") + paint(kind, line)
    if e == "check":
        return paint("ok" if ev.get("ok") else "bad", f"check: {ev.get('detail')}")
    if e in QUIET:
        return None
    return paint("dim", f"{e}")


def show(lines, out, paint):
    """Print each event line as it comes; returns the outcome detail of the run's last result."""
    last = ""
    tally = {"packages": 0, "rejected": 0, "accepted": 0}
    for raw in lines:
        raw = raw.strip()
        if not raw.startswith("{"):
            continue
        try:
            ev = json.loads(raw)
        except ValueError:
            continue
        if ev.get("event") == "step" and ev.get("step") == "outcome":
            last = ev.get("detail", "")
        if ev.get("event") == "package" and ev.get("id") != "control":
            tally["packages"] += 1
            tally["rejected" if ev.get("verdict") == "REJECTED" else "accepted"] += 1
        text = line_for(ev, paint)
        if text is not None:
            out.write(text + "\n")
            out.flush()
    if tally["packages"]:
        kind = "ok" if tally["accepted"] == 0 else "bad"
        out.write(paint(kind, "broken packages: {packages}, rejected {rejected}, accepted {accepted}".format(**tally)) + "\n")
    return last


def brief(path):
    """(scenario, outcome detail) for one run file; the detail of its last ts-agent outcome."""
    name, detail = path, ""
    with open(path, encoding="utf-8") as f:
        for raw in f:
            raw = raw.strip()
            if not raw.startswith("{"):
                continue
            ev = json.loads(raw)
            if ev.get("event") == "run":
                name = ev.get("scenario", path)
            if ev.get("event") == "step" and ev.get("step") == "outcome":
                detail = ev.get("detail", "")
    return name, detail


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*")
    ap.add_argument("--brief", action="store_true", help="one line per run file")
    ap.add_argument("--color", action="store_true", help="colour even when stdout is not a terminal")
    a = ap.parse_args(argv)
    try:
        return run(a, ap)
    except BrokenPipeError:  # the reader (head, a closed ssh) went away
        sys.stderr.close()
        return 0


def run(a, ap):
    paint = Painter(a.color or sys.stdout.isatty())
    if a.brief:
        if not a.files:
            ap.error("--brief needs run files")
        for path in a.files:
            name, detail = brief(path)
            sys.stdout.write(f"{name:<20} " + paint(outcome_kind(detail), detail or "no outcome") + "\n")
        return 0
    if not a.files:
        show(sys.stdin, sys.stdout, paint)
        return 0
    for path in a.files:
        with open(path, encoding="utf-8") as f:
            show(f, sys.stdout, paint)
    return 0


if __name__ == "__main__":
    sys.exit(main())
