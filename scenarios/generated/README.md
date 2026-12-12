# Generated attack packages

`corpus.jsonl` is written by `python3 tools/attacker.py mutate`. Its first line records the
generator, the seed and the count, so anyone can rebuild the same bytes. Every other line is one
package: an id, its origin (`control` or `mutate`) and the operations applied to a copy of
`scenarios/attacks/update-ok`. Do not edit by hand. The replay report is in
[`results/attacker/`](../../results/attacker/REPORT.md).
