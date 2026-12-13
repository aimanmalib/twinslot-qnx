# 0014 Shorter project description in the submission text

Status: accepted.

## Context

The project description in `docs/hantar/HANTAR.md` (the text between the `huraian mula` and
`huraian akhir` markers) had grown as each target result landed. The same counts were told up to three
times: in «What it does», in «QNX connection» and in «Accomplishments that I'm proud of». A judge reads
this text in the submission form, so the limit for it is 900 words, counted as whitespace-separated
tokens of the text between the markers.

## Decision

The description is rewritten to stay under that limit. It keeps:

- the disclaimer and the «Uptane-style, not a conformant implementation» line;
- the credits for jsmn 1.1.0 and the platform OpenSSL 3 library;
- every count that `tests/test_hantar.py` recomputes from `results/`, in the exact phrases the tests
  check, including the `kill -9` result of 42 of 42 on the host and 44 of 44 on the QNX target;
- the Director and Image repository terms, unchanged;
- all ten form sections, with the four labelled judging criteria.

What goes: repeated counts, the run-by-run detail that the result files already hold, and long
explanations that the README and the decision records give in full. No count or claim is added. The
sentence under «Accomplishments that I'm proud of» is unchanged, because a test builds it from the
results.

## Consequences

- `tests/test_hantar.py` is unchanged and still passes; any new count in the text must still come from
  `results/`.
- Readers who want the detail follow the links to the README, `results/` and the codelab.
- To go back, revert the commit; the longer text also passes every test.
