# 0009 First runs on the QNX 8.0 target: keep the platform crypto, commit the runs as recorded

Status: accepted.

## Context

ADR 0002 chose OpenSSL 3 from the platform for Ed25519 and SHA-256, with Monocypher fetched at build
time as a second path only if the target's OpenSSL could not do Ed25519. That had to be measured on the
target, not guessed. ADR 0008 described the run kit; it had only run against a stand-in.

## What happened

At commit `65557b4`, `scripts/qnx-sync.sh` and `scripts/qnx-build.sh` built every library, tool, test
driver and QNX process natively with the target's clang and `-Wall -Wextra -Werror`, with no change to the
code. `scripts/qnx-run.sh` then played the seven update scenarios, the two trial scenarios and the
`EACCES` probe. All 10 runs match their scenario (`results/qnx/RUN.md`). The accepted update verifies
Ed25519 signatures through the target's own OpenSSL, and the attacks fail for the same reasons as on the
host. No `ts-*` process was left on the target after the runs.

## Decision

1. **The platform OpenSSL stays the only crypto path on QNX.** The Monocypher second path is not used and
   stays out of the repository; `scripts/fetch-monocypher.sh` remains for a target without Ed25519.
2. **The run files are committed exactly as `scripts/qnx-run.sh` wrote them**, together with the commit
   they ran (in each header). A host test (`tests/test_target_results.py`) checks that there is one run
   per scenario plus the probe, that all come from one commit on QNX 8.0, and that `RUN.md` is exactly
   what `tools/qnx_results.py` writes for them. Later code changes do not rewrite these files; a new
   target run replaces the whole set.
3. **The README and the submission text take their QNX counts from `RUN.md`**, and
   `tests/test_hantar.py` recomputes them.

## Undo

Delete `results/qnx/` and `tests/test_target_results.py`; the README and submission text then fail
their tests until their QNX sentences are removed.
