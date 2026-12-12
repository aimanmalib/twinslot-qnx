# 0006 The attacker: seeded broken packages, a schema, and a sabotage control

Status: accepted.

## Context

The six named attacks in `scenarios/attacks/` (0003) prove that each check exists. They do not
show what happens when an attacker combines tricks, or tries one I did not think of. I want a tool
that keeps producing new broken update packages, replays them through the same update check the
installer uses, and fails loudly when one is accepted.

## Decision

1. **The attacker controls only the server side.** A package is a list of operations on a copy of
   `scenarios/attacks/update-ok`. Operations change files under `repo/` only: the image bytes,
   metadata fields, signatures, whole files (deleted, swapped between roles or repositories,
   replayed from the previous release), raw JSON (cut, garbage, repeated keys, padded past
   `max_meta_bytes` from `config/client.conf`) and a new root file (replayed or forged). The
   vehicle side (`trusted/`, `installed/`, the clock in `scenario.conf`) is never touched, and a
   test checks that.
2. **Operations are data, checked by one schema.** `tools/attacker_ops.py` holds the list of
   operations and the allowed type and range of every parameter. The same validator guards the
   seeded generator and proposals from a language model, so a model can never ask for anything
   outside that list (no paths, no commands).
3. **Seeded generator for the committed corpus.** `tools/attacker.py mutate --seed N --count K`
   first uses every operation on its own, then stacks one to three. The same seed and count give
   the same bytes; the committed `scenarios/generated/corpus.jsonl` stores its seed in its first
   line and a test rebuilds it. A package that changes nothing is drawn again. The first package
   is the untouched control and must be accepted.
4. **Model proposals are optional.** `attacker.py llm --propose` asks any OpenAI-compatible chat
   endpoint named by `TWINSLOT_LLM_URL`, `TWINSLOT_LLM_MODEL` and `TWINSLOT_LLM_KEY`. Without
   them it says so and exits 0. Proposals that fail the schema are dropped and counted; the model
   name is not written to the corpus. The tests use a local fake endpoint, so CI needs no network.
5. **Replay and report.** `attacker.py replay` runs every package through `ts-verify` and writes
   `results/attacker/REPORT.md` and `report.json`: packages, rejected by reason, accepted (must be
   0), and outcomes per operation. No clock and no durations, so the committed report is
   compared byte for byte in the tests. Exit 1 when a broken package is accepted.
6. **Sabotage control.** `make host-sabotage-length` builds a test-only `ts-verify` that hashes
   the signed prefix of the image and silently drops extra bytes. The corpus must catch it: at
   least one package is accepted, and every accepted one appends bytes to the image.

## Not done

- The attacker does not hold signing keys, so it cannot produce a validly signed package with a
  wrong meaning (that is the job of the partial-key scenario and the `ts-repo` cases in
  `tests/test_verify.py`). Most stacked packages stop at the first broken file, which is why
  `snapshot-mismatch` and `malformed` lead the table.
- Replaying the corpus on the QNX target is planned with the target runs.
