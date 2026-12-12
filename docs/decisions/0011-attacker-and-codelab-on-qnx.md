# 0011 Attacker corpus and codelab on the QNX target: the same replay, the target's own binaries

Status: accepted.

## Context

The attacker corpus (ADR 0006) and the codelab (`docs/tutorial.md`, ADR 0007) were proved on the host only.
The verifier is portable C11, but a judge reading "150 broken packages, none accepted" should not have to
take on trust that the `ts-verify` built natively on QNX 8.0 gives the same answers, or that the codelab's
patch builds and works there.

## Decision

1. **Same code path, target binaries.** The QNX target has Python 3, so `scripts/qnx-attacker-on-target.sh`
   runs the committed `tools/attacker.py replay` there, pointed at the `ts-verify` that `make qnx` built on
   the target. No second replay implementation exists. `replay --jsonl` prints one line per package so the
   run comes back as a run file like every other target run.
2. **Compared package by package with the host.** `tools/qnx_attacker.py` requires the target to replay
   exactly the packages of `results/attacker/report.json` with the same verdict and reason, the control
   accepted and no broken package accepted. Matching counts alone would hide two packages trading reasons.
3. **The codelab runs as written.** In a scratch copy of the synced source on the target, the page's own
   blocks (read by `tools/codelab.py`, also used by `tests/test_tutorial.py`) run in order: build, attack
   (must print the page's "before" line), patch, build, attack (must print the "after" line). `--bin`
   swaps `build/host/bin` for `build/qnx/bin`; nothing else in the commands changes.
4. **No root, nothing left running.** `ts-verify` only reads files, so these runs start no background
   process and use no `sudo`. Scratch files stay under the work folder (`run/`), `TMPDIR` included.
5. **Results are committed as written,** with the header rule of ADR 0009 (host name replaced, commit,
   no clock): `results/qnx/attacker/{attacker,codelab}.jsonl` and the generated `results/qnx/attacker.md`.

## Consequences

The README and submission text can say the corpus and the codelab were run on QNX 8.0, with a file to point
at. A change to the corpus, the verifier or the codelab makes the committed target files stale; the tests
compare them with the host report and the page, so a stale run fails instead of passing silently.
