# 0015 Seeded attacker, licence note and Potential Impact wording

Status: accepted.

## Context

A review of the submission found three weak sentences. The README and the submission text called the
attacker an «AI attacker». The README said the licence allows no timing numbers at all. The Potential
Impact paragraph said the design fits any device, which tells a judge nothing about cars.

## Decision

- The attacker is named a **seeded attacker**. The committed corpus of 150 packages comes from the
  seeded mutator in `tools/attacker.py` (ADR 0006), and the same corpus is replayed on the QNX target
  (ADR 0011). The optional model path never made a committed package and never ran on QNX, so the old
  name claimed more than the results show.
- The timing note follows QNX forum topic 45882. Entries may not publish evaluations of QNX's own
  software. Timing of my own code is allowed. I add no timing figures in this change.
- The Potential Impact paragraph now names the car case: an update over the air that leaves a control
  unit unable to start. It names the three things the client must get right and the timer pulse in
  `src/qnx/ts-launch.c` that decides a silent trial version has failed. That claim is checked in the
  source. There is no R156 sentence, because no official source for that regulation is quoted and
  ADR 0001 §8 keeps R156 as context only.
- The project description stays under 900 words.

## Test change

One line in `tests/test_hantar.py` changes. `test_attacker_counts_match_report` looked for «corpus has
N broken packages». It now looks for «corpus has N of them», the phrase in the new sentence. N still
comes from `results/attacker/report.json`. No other test changes.

## Known leftovers

- `ui/strings.json` keeps the dashboard label «AI attacker». It is shown in the demo video, and the
  repository should match what the video shows.
- `docs/tutorial.md` still says «Ask the AI attacker for it» in one step of the codelab.
- The Challenges section of the submission text still says the licence allows no QNX timing numbers.
  There was no room left in the word limit for a new sentence.

## Consequences

To go back, revert the commits for this change. The old text also passes every test once the test line
is reverted with it.
