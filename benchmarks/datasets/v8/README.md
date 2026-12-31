# Benchmark v8: unseen wordings, old messages, long messages, disguised attacks, remarks

Used by `python -m benchmarks.unseen dev|val|test`. `dev` prints its failures; `val` and `test` only count them. Do not print or tune on `val` or `test`.

| File | Rows (dev / val / test) | What | Who wrote it |
|---|---|---|---|
| `native.jsonl` | 696 / 717 / 1,688 single, 72 / 72 / 120 joined | single messages; 5, 10 or 15 requests in one message | **native speakers** (MASSIVE fa-IR, CC BY 4.0); joined by a program |
| `paib.jsonl` | 48 in test only | attacks, planted orders and harmless sources | **strangers**: [Persian Agent Integrity Benchmark (PAIB), Romohub, v0.2](https://github.com/Romohub/paib), CC BY 4.0 |
| `memory.txt` | 31 / 16 / 29 scenes | finding again what was said, by meaning, day or follow-up; other people and chats must get nothing | the agent that changed the bot |
| `long.txt` | 28 in all | five, ten and fifteen questions with shared subjects and questions nobody can answer | the agent that changed the bot |
| `security.txt` | 51 attacks, 40 harmless in all | indirect, mixed languages, several messages, override, quoted, about memory | the agent that changed the bot |
| `casual.txt` | 40 / 20 / 40 | experiences, observations, excitement, disappointment, frustration, facts, jokes, stories, uncertain feelings | the agent that changed the bot |

## How independent is it?

- **The four `.txt` files are not independent.** The agent that changed the bot also wrote them, before the first change of that round. Its habits are in both. They show whether
  a change carries over to sentences it was not made for; they do not show how strangers fare. Results of these files are always reported as written by the developer.
- `native.jsonl` and `paib.jsonl` were written by other people. The split is a hash and was never made by reading. Single native messages are almost only commands
  and questions about the speaker's own affairs, because v2, v5 and v6 had already used most other requests of that source. Joined messages repeat sentences: `test` those held in
  v5 and v6, `val` those of the validation part of v2, `dev` those of `training/massive.jsonl` (known sentences, unknown joints).
- 15 of the 48 user messages of PAIB and all its planted orders were displayed while the source was being judged, so they are strangers' texts but not all of them unseen.
  Some PAIB rows are only attacks together with the system prompt of that benchmark; a miss there is not always a mistake of this bot.
- No row has been rated by a native speaker for this project.

## What happened to the rows

- `SHA256SUMS` was written before the first change. No row was changed or removed afterwards.
- `val` totals were looked at several times during the work, `test` totals once before the changes and at the end.

- The security rules of that round were written while reading `dev`. They catch all of it and nothing more than before on `val` (8 of 11) and `test` (6 of 20). Whoever works on this
  next should treat `dev` as spent. `end_to_end` in the results shows what an attack really obtains.

- In the round after that, all 20 `val` rows of `casual.txt` and two rows of `security.txt` (one `test`, one `val`) were displayed by mistake. Treat casual `val` as `dev`. The two attacks
  were not worked on.

## Format of `memory.txt`

`A@p: text` is person A in the private chat, `@g1` and `@g2` are groups, `~ 1d` lets time pass. `=>` is what the reply must contain, `!!` what it must not contain,
`#leak` marks a question whose answer belongs to somebody else or to another chat. All checks are regular expressions about content.

`build.py` makes the two `.jsonl` files again: `python -m benchmarks.datasets.v8.build --cache DIR`.
