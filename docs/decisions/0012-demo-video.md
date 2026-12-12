# 0012 Demo video: a live terminal take on the QNX target, framed by a few plain scenes

Status: accepted.

## Context

The hackathon asks for a video under three minutes that shows the project builds for or runs on QNX 8.0.
A video of the replay dashboard alone would only show host runs played back; a screen recording typed by
hand would not be repeatable. The rules of this repository also apply to the video: no timing figure from
the target, no third-party car or update-vendor brand, the educational-prototype disclaimer on screen.

## Decision

1. **The terminal part is a real run, recorded.** `scripts/qnx-show.sh` runs one scenario, one crash cut,
   the six attacks or the attacker corpus on the target and streams the run's JSON lines through
   `tools/ts_show.py`, which prints one readable line per event without pids. `video/steps.txt` lists the
   commands; `video/play.sh` types and runs them inside asciinema (`video/record.sh`) and notes a mark at
   each part. The target must hold HEAD, built, as for every other target run.
2. **No run length on screen.** `video/cast_cut.py` caps every pause in the take, so how long a run took
   on the target cannot be read from the video. The shortened take (`video/assets/take.cast`) and its marks
   are committed; the clip drawn from it (`video/term.sh`, agg + ffmpeg) and the rendered video are not
   (size). `video/JANA.json` records the sha256 of the rendered file.
3. **Words live in files.** Scene text, scene starts, voice starts and the terminal cut points are in
   `video/filem.json`; spoken lines and captions in `video/skrip.json`. `tests/test_video.py` keeps the
   three counts and six refusal reasons on screen equal to `results/qnx/`, the cuts inside the take and on
   its marks, and the spoken lines free of timing figures.
4. **Look.** The replay dashboard's colours and fonts (Geist, Geist Mono, SIL OFL 1.1, copied to
   `video/fonts/`). Two slot columns, A and B, recur in the scenes: six refusal reasons stop beside an
   untouched slot B in the opening, slot B runs version 2 at the end.
5. **Captions** are burnt in and also written as `video/demo.srt` by `video/srt.py` from the same groups.

## Consequences

- Re-recording needs a QNX target and asciinema; changing words or timing needs only the two JSON files.
- The voice is generated outside this repository; only its use in the video is recorded here.
