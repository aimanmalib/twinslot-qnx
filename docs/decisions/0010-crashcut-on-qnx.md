# 0010 Crash-cut on the QNX target: the installer holds, another process kills it

Status: accepted.

## Context

The host crash-cut (ADR 0004) kills `ts-run` from inside: at crash point k it sends `SIGKILL` to itself.
That proves the order of writes and the recovery rule of `src/core/install.c`. On QNX the installer is a
separate process, `ts-agent`, started by the supervisor `ts-launch` next to the resource manager
`ts-slotd` and the application. The QNX question is different: when that process dies from outside, does
the supervisor notice, keep the right slot running, and does the next start finish the install?

## Decision

1. **`ts-agent --hold-at K` stops itself at crash point K** (`SIGSTOP`) after it logs a `hold` event
   with its pid. `scripts/qnx-cut-on-target.sh` then sends `kill -9` from its own shell, another process.
   A self-kill would not test the QNX path; a kill on a timer would hit a random point and could not walk
   every point. The hold makes the point exact and the kill external.
2. **Only pids this run started are signalled.** The held pid must equal the `ts-agent` pid that
   `ts-launch` reported when it spawned it; otherwise nothing is sent and the cut fails.
3. **One cut is one ssh call and one file** (`results/qnx/crashcut/<scenario>-kNN.jsonl`): the cut run, the
   resume (or the next update check when no journal exists yet), `ts-run --check`, a comparison of the
   trusted metadata with the update's, and one more resume that must be idle (exit 5). The runner cuts
   k = 1, 2, ... until a run reaches no point k; that last file is the uncut install, so the number of
   points is measured on QNX, and `tools/qnx_crashcut.py` requires it to equal the host run's, step by step.
4. **Two cuts aimed at QNX processes:** `kill -9` to `ts-slotd` while `ts-agent` holds at the trial
   point (the install must still commit; the state file, not the resource manager, is the truth), and
   `kill -9` to the new application during its trial boot (the trial must fail and roll back).
5. **The run files are committed as written, with the commit they ran**, the same rule as ADR 0009.
   `results/qnx/crashcut.md` is exactly what the checker writes; `tests/test_target_crashcut.py` checks that and
   that fifteen kinds of broken copy fail.

## Result

At commit `6372ceb` (the kit of `a90fa0d`, unchanged): 21 crash points for the healthy new version and 21 for the faulty one, the same
points as the host. All 44 cuts recover: 42 at crash points, plus the `ts-slotd` cut (committed on
version 2) and the application cut (rolled back to version 1). No `ts-*` process was left on the target.

## Not covered

A `SIGKILL` is not a power loss: no test here drops the power, so the `fsync` calls are untested
against real storage. The QNX image runs in a virtual machine.
