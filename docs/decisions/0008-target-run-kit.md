# 0008 A target run kit that is tested before the target is free

Status: accepted.

## Context

The QNX process layer (ADR 0005) is written but has not run on a QNX 8.0 target. The target is a
QEMU guest on one shared laptop, and other work has it first. Time on it is short, so everything
that does not need QNX should already be written and tested when it is my turn: copying the source,
building it natively, playing each scenario, stopping what the run started and checking the result.
A trial boot that fails also needs a scenario of its own; until now every committed update image was
healthy.

## Decision

1. **Three host scripts, one target script.** `scripts/qnx-sync.sh` sends `git archive HEAD` to
   `~/twinslot/src` on the target and writes the commit to `src/REVISION`. `scripts/qnx-build.sh`
   runs `make qnx` there with `nice`. `scripts/qnx-run.sh` refuses to run unless `REVISION` is the
   local `HEAD`, then makes one SSH call per scenario to `scripts/qnx-on-target.sh` (POSIX `sh`,
   so it does not depend on bash being installed on the target) and stores its output as `results/qnx/<name>.jsonl`.
   SSH settings live in environment variables read by `scripts/qnx-lib.sh`; the repository only knows
   the alias `qnx-target`. The work folder must be a plain name under the target user's home.
2. **Only `ts-launch` gets `sudo -n`.** It locks its abilities and switches back to the calling user
   before it starts anything (ADR 0005). It now prints its own pid in the `abilities` event, because a
   normal user cannot find or signal the `sudo` process above it.
3. **The run stops only its own pids.** The pids come from the run's own events (`abilities`,
   `spawn`, `start`, `ready`, `app`). After the run, any of them still alive is killed with `kill -9`
   and reported as a `leftover` line. A run that does not end within `TS_RUN_LIMIT` seconds is stopped
   the same way and its end line says `"timeout":true`. Nothing is stopped by name.
4. **No clock in the results.** The header carries `uname -a` with the host name replaced by
   `qnx-target`, the commit and the scenario name. Paths are made relative to the work folder. The
   checker rejects any event field that looks like a time or a duration.
5. **Trial scenarios.** `scripts/make-trial.sh` (sharing `scripts/scenario-lib.sh` with
   `make-attacks.sh`) builds `scenarios/trial/v2-bad` (the new application crashes) and `v2-silent`
   (it never sends a heartbeat). Both are signed correctly, so the update check accepts them; their
   `scenario.conf` adds `outcome = ROLLED-BACK`. The attack set and its counts are unchanged.
6. **EACCES probe.** The `eacces` run plays `v2-silent`, whose trial keeps `ts-slotd` up for the whole
   trial, and writes `/dev/twinslot/active` from the run shell once `ts-slotd` is ready. The checker
   wants the shell to see EACCES and `ts-slotd` to log the refusal.
7. **Checked, not eyeballed.** `tools/qnx_results.py` compares each run with its scenario (COMMITTED,
   REJECTED with the named reason, or ROLLED-BACK; a trial verdict for every accepted update) and
   writes `results/qnx/RUN.md`. `tests/test_qnx_run.py` drives the target script on the host with a
   stand-in `ts-launch` (`tests/qnx_stub/`) and the real host `ts-run`.

## Consequences

- When the target is free, the first run is: sync, build, run. Build errors in `src/qnx/` are the
  expected first finding; the host compile check uses a stand-in for the QNX headers.
- The stand-in proves the run script's own rules (pids, limit, header, probe), not QNX behaviour.
- The probe test is skipped when the suite runs as root, because root can write a read-only file.

## Rollback

Revert the commit. The QNX layer and the host tests do not depend on these scripts; `tsq.c` would
lose the pid in its `abilities` event.
