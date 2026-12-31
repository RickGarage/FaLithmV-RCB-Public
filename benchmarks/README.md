# Benchmarks

```bash
pip install -r requirements.txt
python -m benchmarks.run                    # everything, about twelve minutes; writes results/latest.json and REPORT.md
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
| `social` | personal facts, projects, member behavior, server questions, casual talk |
| `conversation` | variation, tone, participation, bursts (objective proxies) |
| `naturalness` | robotic patterns in whole conversations (proxies, separate from intent accuracy) |
| `independent` | benchmark v2: other authors, blind split; see [its README](datasets/v2/README.md) |
| `chat` | benchmark v3: informal chat, group scenes, long messages, attacks; see [its README](datasets/v3/README.md) |
| `dialogue` | conversations with context: memory, follow-ups, small talk, servers, and how often the web is searched; see [its README](datasets/v4/README.md) |
| `quality` | benchmark v5: unseen requests of other people, slang, memory from telling to deleting, casual remarks; see [its README](datasets/v5/README.md); benchmark v6 repeats this with newer messages and adds several questions in one message, see [its README](datasets/v6/README.md) |
| `understanding` | benchmark v7: one intention in many wordings, conversations, and whether training is kept apart; see [its README](datasets/v7/README.md) |
| `unseen` | benchmark v8: messages of native speakers alone and joined, finding old messages again, long messages, disguised attacks, remarks; see [its README](datasets/v8/README.md) |
| `answers` | the joined messages of v8 again, but judged by their *answers*: was each request answered, named as unknown, or lost? Also whether short messages with a feeling get a reply to it |
| (own command) | benchmark v9: remarks and attacks of strangers, downloaded, never part of the full run: `python -m benchmarks.strangers test --cache DIR`; see [its README](datasets/v9/README.md) |
| `performance` | latency, concurrency, database, recovery |
| `rubika` | IDKRubika against a local mock API |

`gates.json` holds the quality limits; a failed gate gives exit code 1. The run needs no token. The `chat` category downloads texts of other people from GitHub
once and checks them; everything else works offline. `python -m benchmarks.chat dev --own --gates` skips the download and is what CI runs.
The baseline needs the full git history (`git fetch --unshallow` in a shallow clone).

`python -m benchmarks.independent dev` prints the failures of the development split; for `blind` only totals exist.
`results/before-hardening.json` and `results/independent-baseline.json` hold the values measured before the hardening work.

The full run is a workflow of its own (`benchmarks.yml`): weekly, by hand, or when a pull request gets the label `benchmark`.

`python -m benchmarks.quality held --code DIR --marks FILE` sends the same messages to another checkout (`--set v6` for the newer set); `python -m benchmarks.quality compare OLD NEW` then counts
what was gained and lost. `results/quality-baseline.json` was made that way.

**The rules of `answers` were made stricter twice in round 4, after results had been seen.** At first a request the bot had called a repetition counted as answered whenever the "same" request
was answered. Now two wishes for a joke are two, and a repetition must share 60% of its words. Both rules hit the old version harder, which merged different questions about the clock.
On the 40 unread messages per size, requests lost only in company (5 / 10 / 15) and messages answered or honestly named:

| Rules | Lost, `1c4e7c3` | Lost, round 4 | Honest, `1c4e7c3` | Honest, round 4 |
|---|---|---|---|---|
| first | 3.5 / 4.5 / 3.3% | 3.5 / 4.5 / 3.3% | 27.5 / 10 / 0% | 27.5 / 10 / 0% |
| two jokes are two | 6.0 / 9.8 / 10.0% | 3.5 / 4.5 / 3.3% | 22.5 / 5 / 0% | 27.5 / 10 / 0% |
| both (in use) | 6.5 / 11.8 / 13.8% | 3.5 / 5.0 / 3.8% | 22.5 / 5 / 0% | 27.5 / 10 / 0% |

With the first rules the old version answered slightly more requests (61.0 / 63.0 / 61.7% against 60.0 / 62.0 / 60.3%) and 10% of the messages of five completely, against 7.5%.
So the gain is that different requests are no longer merged. Nothing else improved on these messages.

`python -m benchmarks.blind build DIR --old CHECKOUT` makes blind rating pages for people, `score` turns the ratings into numbers per version. **No page has been filled in yet.**
[`datasets/PROVENANCE.md`](datasets/PROVENANCE.md) lists who wrote each set and what its numbers can still prove.

Some gates guard a single category (short informal messages, weather, attacks noticed, long messages), because a good total can hide a bad one. They stand just under the measured
value: they show a step back, they do not say that the value is good. `python -m benchmarks.human` makes rating sheets for people and computes their agreement. No sheet has been filled in yet; see
[`docs/HUMAN_EVALUATION.md`](../docs/HUMAN_EVALUATION.md). `results/chat-baseline.json` and `results/before-review.json` hold the values from before the
pre-merge review.

Do not tune on `heldout` / `held` / `blind` rows. When a dataset changes, raise `DATASET_VERSION` and run the baseline again.
