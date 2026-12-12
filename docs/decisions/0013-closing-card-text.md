# 0013 Closing card of the demo video: only what the event rules ask for

Status: accepted.

## Context

The template of the closing card has a credit line and an optional second slot (`label_ai` in
`video/filem.json`) for a note about how the narration was made. The QNX Global Hackathon rules I read
ask for a public repository with a detected open-source licence and a video under three minutes. They
set no rule about how the narration is produced. The tool that renders the video refuses that optional
note when no event rule asks for it.

## Decision

The closing card shows the credit line (QNX 8.0 target, trademark notice) and the disclaimer
«Educational prototype, not production automotive software», which stays on screen for the whole video.
The optional slot stays empty. If the event rules come to require such a note, it goes in `label_ai`
and the video is rendered again; `tests/test_video.py` checks that whatever `label_ai` holds is what the
rendered closing card shows, next to the credit.

## Consequences

- The committed `video/filem.json` and `video/JANA.json` are unchanged; the rendered video stays the one
  recorded in `video/JANA.json`.
- A future change to the slot cannot ship silently: the page and the values file must agree.
