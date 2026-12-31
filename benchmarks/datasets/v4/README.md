# Benchmark v4: conversations with context

`dialogues.txt` holds scenes of several messages in the areas `memory`, `context`, `followup`, `casual`, `server` and `search`.
The format is described at the top of the file.

- Written by the author of the bot, not by independent people. No real chats were used.
- `dev`: failures are printed, read and fixed. It is a regression check, not an estimate of quality.
- `held`: failures are only counted. Do not print or tune on them.
- `routing.txt`: single questions, facts and everyday ones, written after the first full run to find facts that were no longer looked up. Read and fixed.
- Changed for v1.1.0-rc.1, because the product changed and not to raise a number. The bot used to call one real server the worst and to recommend another. It does neither by default now.
  Two rows expected the first sentence; they now expect a refusal to name a worst server (one `dev`, one `held`). Three questions about a server the bot has no data on are now expected to be
  looked up (two `dev`, one `held`). `server` scenes run with a recommendation configured, as an operator would do it; `tests/test_dialogue.py` checks the default. Scoring and gates are the same.
- A reply passes when it contains one of the accepted words. This does not measure whether a person would find it natural.

`python -m benchmarks.dialogue` also sends 800 messages by other people (blind part of v3) and counts searches and stock reactions.
`--code DIR` runs the same scenes on another checkout; `results/dialogue-baseline.json` was made that way from commit `9255e6d`.
