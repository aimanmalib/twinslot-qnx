# 0016 Update under CPU load: counts only

Status: accepted.

## Context

A review asked for twinslot's own code under load on the target: install an update while the CPUs are busy. QNX forum topic 45882 lets an entry time its own code, and asks entries not to publish evaluations of QNX's own software.

## Decision

1. `scripts/qnx-hog.sh` plays `scenarios/attacks/update-ok` 30 times on the QNX 8.0 target while 4 busy loops spin, one per CPU, at the update's own priority (round robin, 10). The loops are stopped by the pids the script recorded, never by name.
2. **Counts, not times.** Most of an install's wall time is the journal's durable writes to the QNX filesystem and waiting for the scheduler under load. A duration for that span would mostly measure QNX, not twinslot. So the result is counts: agent `COMMITTED`, trial `healthy`, rc 0 without timeout, nothing left over, every loop alive after the run. `tools/qnx_hog.py` counts them into `results/qnx/hog/RUN.md`.
3. The README line "This repository has no timing figures yet" and the submission sentence "I have not timed twinslot's own code" stay true and stay as they are.
4. `tests/test_target_hog.py` recounts the committed runs, needs 30 of 30 good, checks one commit on QNX 8.0 and loops at the update's priority, breaks a copy five ways, and refuses any duration in the results.

## Undo

Delete `results/qnx/hog/`, `scripts/qnx-hog.sh`, `scripts/qnx-hog-on-target.sh`, `tools/qnx_hog.py` and `tests/test_target_hog.py`.
