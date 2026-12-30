# Benchmark v5: unseen requests, informal Persian, personal memory, casual talk

Used by `python -m benchmarks.quality`. `dev` prints its failures, `held` only counts them. Do not print or tune on held rows.

| File | Rows | What | Author |
|---|---|---|---|
| `external.jsonl` | 422 requests, 441 commands the bot cannot carry out, 387 remarks | single messages, no split: all of them are held | other people, see below |
| `informal.txt` | 33 dev, 93 held | slang, typos, joined words, half Persian half English, sarcasm | author of the bot |
| `memory.txt` | 23 dev, 55 held scenes | telling, asking, correcting, deleting, other people, other chats | author of the bot |
| `casual.txt` | 140 dev, 65 held | remarks that ask for nothing, with the mood a reply must not contradict | author of the bot |

## Sources of `external.jsonl`

| Source | Used for | Licence |
|---|---|---|
| [MASSIVE](https://github.com/alexa/massive), Persian, official *dev* part | requests and commands | CC BY 4.0, © Amazon |
| [iPerUDT](https://github.com/royakabiri/iPerUDT), dev part | remarks: informal sentences that end with a full stop | CC0 1.0 |

The exact commits are in `build.py`. The training files use other parts of the same sources: `training/massive.jsonl` the *train* part of MASSIVE and
`training/remarks.txt` the train part of iPerUDT. Similar wording is therefore likely, and a result on these rows says little about other sources.
`training/train_intent.py` drops every training sentence that also occurs in an evaluation set.

## What happened to the held rows

- 17 held rows of `casual.txt` were shown by mistake while a file was inspected. They were moved to dev, so held has 65 instead of 82 rows.
- One held reply of `memory.txt` was seen while a suspected leak was checked. It was no leak: the bot repeated words of the question. The scoring now ignores those.
- The first held run showed that fixes for casual talk did not carry over. 82 new dev rows were then written, without looking at held rows.
- Held totals were measured several times during development. They are better evidence than dev, but not a fully blind test.

## Limits

A casual reply passes when it does not contradict the mood, is not a stock phrase and triggers no search. **It says nothing about whether a reply
is funny or natural.** Only people can judge that, see [`docs/HUMAN_EVALUATION.md`](../../../docs/HUMAN_EVALUATION.md).
