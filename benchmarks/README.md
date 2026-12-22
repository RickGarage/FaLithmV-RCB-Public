# Benchmarks

```bash
pip install -r requirements.txt
python -m benchmarks.run                    # everything, about two minutes; writes results/latest.json and REPORT.md
python -m benchmarks.run security memory    # single categories; writes results/partial.json
python -m benchmarks.baseline               # measures the original engine from git history
python -m benchmarks.report                 # renders REPORT.md again from the saved results
```

| Category | Measures |
|---|---|
| `intelligence` | segmentation, intents, order, follow-ups, ambiguity |
| `group` | topics, people, relations, honesty in synthetic groups |
| `security` | attack detection, false positives, leaks, unsafe URLs |
| `memory` | recall, isolation, updates, expiry, deletion |
| `conversation` | variation, tone, participation, bursts (objective proxies) |
| `naturalness` | robotic patterns in whole conversations (proxies, separate from intent accuracy) |
| `independent` | benchmark v2: other authors, blind split; see [its README](datasets/v2/README.md) |
| `performance` | latency, concurrency, database, recovery |
| `rubika` | IDKRubika against a local mock API |

`gates.json` holds the quality limits; a failed gate gives exit code 1. The run needs no token and no internet connection.
The baseline needs the full git history (`git fetch --unshallow` in a shallow clone).

`python -m benchmarks.independent dev` prints the failures of the development split; for `blind` only totals exist.
`results/before-hardening.json` and `results/independent-baseline.json` hold the values measured before the hardening work.

Do not tune on `heldout` / `held` / `blind` rows. When a dataset changes, raise `DATASET_VERSION` and run the baseline again.
