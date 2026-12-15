# Image gallery for the submission form

8 images at 1500 x 1000 (3:2), in upload order. The first one is also the thumbnail. Every terminal line in them is a line of a committed result file in `results/`; the figures are the committed pictures in `docs/media/`. `python3 scripts/gallery.py` renders them from `gallery.json`.

## 1. twinslot-qnx: a car update client for QNX 8.0

![twinslot-qnx: a car update client for QNX 8.0](1-qnx-runs.png)

10 of 10 runs on QNX 8.0 match their scenario: attacks rejected, the good update committed, bad versions rolled back.

Source: `results/qnx/RUN.md`

## 2. How it works

![How it works](2-architecture.png)

Download, a chain of signed metadata checks, then install into the inactive slot and boot it on trial.

Source: `docs/media/architecture.svg`

## 3. Six attacks, one good update

![Six attacks, one good update](3-attacks.png)

Six attacks, refused for six different reasons, and the good update accepted: 7/7 verdicts as expected.

Source: `docs/media/attacks.svg`

## 4. kill -9 in the middle of an install

![kill -9 in the middle of an install](4-kill-9.png)

Kill -9 at crash point 4 on QNX: the restart finishes the install and commits version 2. 44/44 cuts recover.

Source: `docs/media/qnx-crashcut.svg`

## 5. A bad version 2, killed at every step

![A bad version 2, killed at every step](5-rollback.png)

A faulty version 2, killed at each of 21 crash points on QNX: every time the car comes back on version 1.

Source: `results/qnx/crashcut.md`

## 6. 150 broken packages, 0 accepted

![150 broken packages, 0 accepted](6-attacker.png)

150 broken packages replayed on QNX through ts-verify: 150 rejected, 0 accepted, and 151/151 verdicts match the host.

Source: `results/qnx/attacker.md`

## 7. The update while every CPU is busy

![The update while every CPU is busy](7-cpu-load.png)

The good update played 30 times on QNX while 4 busy loops share its priority: 30 of 30 commit, every loop survives.

Source: `results/qnx/hog/RUN.md`

## 8. Replay every crash point

![Replay every crash point](8-dashboard.png)

The replay dashboard from the host runs: pick any of the 21 crash points, see both slots before the kill and after.

Source: `docs/media/dashboard.png`
