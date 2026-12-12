# SPDX-License-Identifier: Apache-2.0
"""Shorten every wait in an asciinema v2 take and move the marks to match.

    python3 video/cast_cut.py TAKE.cast MARKS.txt OUT.cast OUT-MARKS.json [--idle S]

A pause longer than S seconds (default 1.2) becomes S seconds on screen, so
the take never shows how long a run on the target took. MARKS.txt holds lines
"NAME SECONDS" written by video/play.sh; OUT-MARKS.json maps each NAME to its
second in the shortened take.
"""
import argparse
import json


def shorten(times, idle):
    """List of event times -> (new times, function mapping an old time to a new time)."""
    removed = []  # (old time where a gap ends, total seconds removed up to it)
    new, total, prev = [], 0.0, 0.0
    for t in times:
        if t - prev > idle:
            total += (t - prev) - idle
            removed.append((t, total))
        new.append(round(t - total, 6))
        prev = t

    def moved(t):
        cut = 0.0
        for end, upto in removed:
            if end <= t:
                cut = upto
            else:
                break
        return round(t - cut, 3)
    return new, moved


def read_cast(path):
    with open(path, encoding="utf-8") as f:
        header = json.loads(f.readline())
        events = [json.loads(line) for line in f if line.strip()]
    return header, events


def read_marks(path):
    marks = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                name, sec = line.split()
                marks[name] = float(sec)
    return marks


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("take")
    ap.add_argument("marks")
    ap.add_argument("out")
    ap.add_argument("out_marks")
    ap.add_argument("--idle", type=float, default=1.2)
    a = ap.parse_args(argv)
    header, events = read_cast(a.take)
    times, moved = shorten([e[0] for e in events], a.idle)
    header.pop("timestamp", None)
    header.pop("idle_time_limit", None)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(json.dumps(header) + "\n")
        for t, e in zip(times, events):
            f.write(json.dumps([t, e[1], e[2]]) + "\n")
    marks = {name: moved(sec) for name, sec in read_marks(a.marks).items()}
    with open(a.out_marks, "w", encoding="utf-8") as f:
        json.dump(marks, f, indent=1)
        f.write("\n")
    print(f"cast_cut.py: {len(events)} events, {times[-1] if times else 0:.1f} s of take, {len(marks)} marks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
