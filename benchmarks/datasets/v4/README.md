# Benchmark v4: conversations with context

`dialogues.txt` holds scenes of several messages in the areas `memory`, `context`, `followup`, `casual`, `server` and `search`.
The format is described at the top of the file.

- Written by the author of the bot, not by independent people. No real chats were used.
- `dev`: failures are printed, read and fixed. It is a regression check, not an estimate of quality.
- `held`: failures are only counted. Do not print or tune on them.
- `routing.txt`: single questions, facts and everyday ones, written after the first full run to find facts that were no longer looked up. Read and fixed.
- A reply passes when it contains one of the accepted words. This does not measure whether a person would find it natural.

`python -m benchmarks.dialogue` also sends 800 messages by other people (blind part of v3) and counts searches and stock reactions.
`--code DIR` runs the same scenes on another checkout; `results/dialogue-baseline.json` was made that way from commit `9255e6d`.
