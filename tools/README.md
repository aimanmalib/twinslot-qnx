# tools

Host-side helpers. Keys produced by these tools are TEST KEYS. Do not use them in a vehicle.

- `ts-repo.c`: key generation, signing and publishing of a test update repository from
  `config/release.conf`.
- `ts-verify.c`: runs one update check on a scenario folder and prints the verdict.
- `attacker.py` (with `attacker_ops.py` and `attacker_report.py`): builds broken update packages
  from a seed or from optional model proposals, replays them through `ts-verify` and writes
  `results/attacker/`. See [ADR 0006](../docs/decisions/0006-seeded-attacker.md).

```sh
python3 tools/attacker.py mutate --seed 7304 --count 150   # rebuild the committed corpus
python3 tools/attacker.py replay                           # results/attacker/REPORT.md
```
