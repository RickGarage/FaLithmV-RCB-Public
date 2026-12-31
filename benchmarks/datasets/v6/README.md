# Benchmark v6: does it still work on messages it has never seen?

Used by `python -m benchmarks.quality dev|held --set v6`. `dev` prints its failures, `held` only counts them. Do not print or tune on held rows.

| File | Rows | What | Author |
|---|---|---|---|
| `external.jsonl` | 510 requests to an assistant, 126 chat messages | single messages; also joined to two, three and five. All of them are held | other people, see below |
| `informal.txt` | 15 dev, 57 held | slang, typos, half Persian half English, sarcasm | author of the bot |
| `multi.txt` | 14 dev, 39 held | several questions in one message, often about one shared subject | author of the bot |
| `memory.txt` | 37 dev, 40 held scenes | telling, asking, correcting, deleting, other people, other chats | author of the bot |
| `casual.txt` | 13 dev, 74 held | remarks that ask for nothing, with the mood a reply must not contradict | author of the bot |

## Sources of `external.jsonl`

| Source | Used for | Licence |
|---|---|---|
| [mini-claude-chatbot](https://github.com/mahyawr24/mini-claude-chatbot), `intents.json` | chat messages; the tag of the source decides the label | MIT |
| [MASSIVE](https://github.com/alexa/massive), Persian | recipes, news, dates, greetings and factual questions no earlier set has used | CC BY 4.0, © Amazon |

Commits and labels are in `build.py`. Rows that also occur in a training file or an earlier evaluation set are dropped by the script; nobody chose rows by
reading them. `training/train_intent.py` refuses every sentence of this set. MASSIVE is also a training source, so its rows are unseen but not unfamiliar in style.

## What happened to the rows

- All held parts were written and their checksums stored **before** the first change they measure.
- 37 development scenes were added to `memory.txt` later. The held scenes were not touched.
- **Five held rows were displayed by mistake** when the heads of the files were printed (1 informal, 2 multi, 2 casual). They were moved to dev and both older versions
  were measured again without them. `SHA256SUMS` was renewed after these two changes.
- The held totals of the new version were measured twice: once before and once after a last round of fixes. Those fixes came from a list of slang messages
  written separately, not from held rows.

## Limits

- The author of the bot wrote four of the five files. Real group chats of other people are missing.
- Small groups: one memory scene is 2.5 points, one casual remark 1.4.
- A casual reply passes when it does not contradict the mood, is not a stock phrase and triggers no search. **This says nothing about whether it is funny or natural.**
