# Benchmarks

```bash
pip install -r requirements.txt
python -m benchmarks.run                    # everything, about one minute; writes results/latest.json and REPORT.md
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
| `performance` | latency, concurrency, database, recovery |
| `rubika` | IDKRubika against a local mock API |

`gates.json` holds the quality limits; a failed gate gives exit code 1. The run needs no token and no internet connection.
The baseline needs the full git history (`git fetch --unshallow` in a shallow clone).

Do not tune on `heldout` / `held` rows. When a dataset changes, raise `DATASET_VERSION` and run the baseline again.
