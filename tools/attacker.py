#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""twinslot attacker: builds broken update packages and replays them through the
update check (build/host/bin/ts-verify). Python standard library only.

  attacker.py mutate --seed N --count K [--out FILE]
      seeded corpus: the same seed and count always give the same bytes
  attacker.py llm --propose --count K [--out FILE] [--from-file JSON]
      ask an OpenAI-compatible chat endpoint for attack packages. Reads
      TWINSLOT_LLM_URL, TWINSLOT_LLM_MODEL and TWINSLOT_LLM_KEY; without them it
      prints a message and exits 0. Every proposal is checked against the
      operation schema (tools/attacker_ops.py) and dropped when it fails.
  attacker.py replay [--corpus FILE] [--bin DIR] [--report-dir DIR] [--jsonl]
      run every package through ts-verify; write REPORT.md and report.json.
      --jsonl also prints one line per package (scripts/qnx-attacker.sh).
      Exit 1 when a mutated package is accepted or the control is not.

Each package lists operations on a copy of scenarios/attacks/update-ok. The
attacker only changes what the update server sends (repo/); the control
package changes nothing and must be accepted.
"""
import argparse
import hashlib
import json
import os
import pathlib
import random
import subprocess
import sys
import tempfile
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import attacker_ops as ops  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = "scenarios/attacks/update-ok"
CORPUS = ROOT / "scenarios" / "generated" / "corpus.jsonl"
CLIENT = ROOT / "config" / "client.conf"
REPORT_DIR = ROOT / "results" / "attacker"
EXAMPLES = 6


def conf(path):
    out = {}
    for line in pathlib.Path(path).read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def max_meta():
    return int(conf(CLIENT)["max_meta_bytes"])


def line(obj):
    return json.dumps(obj, separators=(",", ":"), sort_keys=True)


def write_corpus(out, header, packages):
    out = pathlib.Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(line(p) + "\n" for p in packages)
    out.write_text(line(header) + "\n" + body)
    print("%d packages written to %s (sha256 %s)" % (len(packages), out,
                                                   hashlib.sha256(out.read_bytes()).hexdigest()))


def mutate(args):
    rng = random.Random(args.seed)
    base_tree = ops.Tree(ROOT / BASE)
    limit = max_meta()
    packages = [{"id": "control", "origin": "control", "ops": []}]
    alone = 0
    while len(packages) - 1 < args.count:
        # First every operation on its own (redrawn until it changes the
        # package), then 1..3 stacked operations.
        names = [ops.OPS[alone]] if alone < len(ops.OPS) else rng.sample(ops.OPS, rng.randint(1, 3))
        package = [ops.random_op(rng, name, base_tree) for name in names]
        if not ops.materialize(ROOT / BASE, package, limit).changed():
            continue
        alone += 1
        packages.append({"id": "m%04d" % len(packages), "origin": "mutate", "ops": package})
    write_corpus(args.out, {"corpus": "twinslot-attacker", "base": BASE, "generator": "mutate",
                            "seed": args.seed, "count": args.count}, packages)
    return 0


PROMPT = """You attack a software update client for a car ECU. It follows Uptane-style
rules: two repositories (director, image), each with timestamp, snapshot and
targets metadata signed with Ed25519, plus one image file. You control only the
files the update server sends. Propose %d different attack packages that try to
make the client accept something it must refuse. Answer with JSON only:
{"packages": [[operation, ...], ...]} where each package has 1 to 4 operations
and each operation is one of these objects (name and parameter types):
%s
repo is "director" or "image"; role is "timestamp", "snapshot" or "targets";
path is a list of keys inside the signed part, e.g. ["targets", "vehicle-app", "length"]."""


def describe_schema():
    rows = []
    for name, spec in ops.SCHEMA.items():
        params = ", ".join("%s: %s" % (p, r[0] if len(r) == 1 else "%s %d..%d" % r) for p, r in spec.items())
        rows.append('{"op": "%s"%s}' % (name, (", " + params) if params else ""))
    return "\n".join(rows)


def ask_llm(count):
    url, model, key = (os.environ.get("TWINSLOT_LLM_" + k) for k in ("URL", "MODEL", "KEY"))
    if not url or not model:
        return None
    body = json.dumps({"model": model, "stream": False, "temperature": 0.7, "messages": [
        {"role": "user", "content": PROMPT % (count, describe_schema())}]}).encode()
    req = urllib.request.Request(url.rstrip("/") + "/chat/completions", data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    if key:
        req.add_header("Authorization", "Bearer " + key)
    with urllib.request.urlopen(req, timeout=120) as resp:
        reply = json.loads(resp.read())
    return reply["choices"][0]["message"]["content"]


def parse_proposals(text):
    """Return (packages, rejected) from a model answer; fenced JSON is accepted."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    try:
        doc = json.loads(text)
    except ValueError as e:
        return [], ["answer is not JSON: %s" % e]
    raw = doc.get("packages") if isinstance(doc, dict) else None
    if not isinstance(raw, list):
        return [], ['answer has no "packages" list']
    good, bad = [], []
    for i, package in enumerate(raw):
        try:
            good.append(ops.validate_package(package))
        except ops.SchemaError as e:
            bad.append("package %d: %s" % (i, e))
    return good, bad


def llm(args):
    if args.from_file:
        text = pathlib.Path(args.from_file).read_text()
    else:
        text = ask_llm(args.count)
        if text is None:
            print("llm: set TWINSLOT_LLM_URL and TWINSLOT_LLM_MODEL (and TWINSLOT_LLM_KEY if the "
                  "endpoint needs one) to ask a model; nothing written")
            return 0
    good, bad = parse_proposals(text)
    for reason in bad:
        print("llm: dropped %s" % reason, file=sys.stderr)
    limit, packages = max_meta(), [{"id": "control", "origin": "control", "ops": []}]
    for package in good[:args.count]:
        if ops.materialize(ROOT / BASE, package, limit).changed():
            packages.append({"id": "l%04d" % len(packages), "origin": "llm", "ops": package})
        else:
            print("llm: dropped a package that changes nothing", file=sys.stderr)
    write_corpus(args.out, {"corpus": "twinslot-attacker", "base": BASE, "generator": "llm",
                            "proposed": len(good) + len(bad), "schema_rejected": len(bad)}, packages)
    return 0


def run_verify(bin_dir, scenario):
    r = subprocess.run([str(pathlib.Path(bin_dir) / "ts-verify"), "--client", str(CLIENT),
                        "--scenario", str(scenario), "--jsonl"], capture_output=True, text=True, check=False)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"verdict": "ERROR", "reason": "exit-%d" % r.returncode}


def replay(args):
    import attacker_report as report
    corpus = pathlib.Path(args.corpus)
    lines = corpus.read_text().splitlines()
    header, packages = json.loads(lines[0]), [json.loads(x) for x in lines[1:]]
    limit, results = max_meta(), []
    with tempfile.TemporaryDirectory() as tmp:
        for p in packages:
            dest = pathlib.Path(tmp) / p["id"]
            ops.materialize(ROOT / header["base"], p["ops"], limit).write(dest)
            v = run_verify(args.bin, dest)
            results.append({"id": p["id"], "origin": p["origin"], "ops": [o["op"] for o in p["ops"]],
                            "verdict": v["verdict"], "reason": v["reason"]})
            if args.jsonl:
                print(line(dict(results[-1], event="package")), flush=True)
    rel = corpus.resolve().relative_to(ROOT) if corpus.resolve().is_relative_to(ROOT) else corpus.name
    summary = report.summarize(header, str(rel), hashlib.sha256(corpus.read_bytes()).hexdigest(), results)
    report.write(pathlib.Path(args.report_dir), summary, packages, EXAMPLES)
    print("attacker: %d packages, %d rejected, %d mutated accepted, control %s" % (
        summary["packages"], summary["rejected"], summary["mutated_accepted"], summary["control"]),
        file=sys.stderr if args.jsonl else sys.stdout)
    return 0 if summary["mutated_accepted"] == 0 and summary["control"] == "ACCEPTED" else 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog="attacker.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mutate")
    m.add_argument("--seed", type=int, required=True)
    m.add_argument("--count", type=int, required=True)
    m.add_argument("--out", default=str(CORPUS))
    g = sub.add_parser("llm")
    g.add_argument("--propose", action="store_true", required=True)
    g.add_argument("--count", type=int, default=12)
    g.add_argument("--out", default=str(CORPUS.with_name("llm.jsonl")))
    g.add_argument("--from-file")
    r = sub.add_parser("replay")
    r.add_argument("--corpus", default=str(CORPUS))
    r.add_argument("--bin", default=str(ROOT / "build" / "host" / "bin"))
    r.add_argument("--report-dir", default=str(REPORT_DIR))
    r.add_argument("--jsonl", action="store_true", help="one JSON line per package on stdout")
    args = ap.parse_args(argv)
    return {"mutate": mutate, "llm": llm, "replay": replay}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
