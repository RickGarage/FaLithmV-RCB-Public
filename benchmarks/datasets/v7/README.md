# Benchmark v7: the same intention in many wordings, and conversations

Used by `python -m benchmarks.understanding dev|held`. `dev` prints its failures, `held` only counts them. Do not print or tune on held rows.

| File | Rows | What | Author |
|---|---|---|---|
| `ways.txt` | 40 dev, 90 held | one intention said in several ways, colloquial, short, indirect or with typos | author of the bot |
| `scenes.txt` | 17 dev scenes (21 judged replies), 43 held scenes (49 judged replies) | context over several turns, one thought typed in several messages, humour, questions that must not be answered with invention | author of the bot |

A line in `scenes.txt` that starts with `+` is typed quickly before the next one, `-` is not judged, `*` allows a web search. `=>` is what the reply must
contain, `!!` what it must not contain. Both are regular expressions, so the check is about content and not about a fixed reply.

## What happened to the rows

- Both files were written before the first change they measure.
- The checks were loosened **once**, after the first run on the old version and in both parts alike: more ways of saying «I don't know» count, and a search marked `*`
  is allowed instead of required, because correct replies such as «I found no source» had failed. The old versions were measured again with the same checks.
- Held totals were looked at several times while the work went on, held failures never.

## Kept apart from training

`training/overlap.py` refuses every training sentence that shares 70% or more of its three-letter pieces with a held sentence of any set (v1 to v7). Before, only
exactly equal sentences were refused. `python -m training.overlap` counts what is left; the benchmark run has a gate that this number is zero.

## Limits

- One author wrote the bot and this set. The development part passes far more often than the held part; the held number is the one to believe.
- Small groups: one fragment scene is 11 points, one humour scene 8.
- **No native speaker has rated the replies.** The humour check only sees that a reply is not solemn, wrong or a search.
