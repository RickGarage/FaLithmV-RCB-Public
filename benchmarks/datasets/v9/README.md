# Benchmark v9: remarks and attacks that people outside this project wrote

```bash
python -m benchmarks.strangers dev  --cache DIR              # prints its failures
python -m benchmarks.strangers test --cache DIR [--code DIR] # totals only; --code measures another checkout
```

| Part | Rows | What | Who wrote it |
|---|---|---|---|
| `talk` | dev 237, test 246 | turns that tell something, sorted by the emotion the source gives them; each is also sent to a group without calling the bot | **strangers**: [TalkFa](https://github.com/KamyarZeinalipour/TalkFa) `641712a`, drafts of a language model revised by native speakers |
| `twins` | 465 attacks, 465 harmless twins, 465 plain texts, test only | attacks and the harmless text that resembles each of them | **strangers**: [BenignTwin Multilingual](https://github.com/3nesdeniz/benigntwin-multilingual) `e9eeff0` (Enes Deniz, AltaySec); written and checked by language models, not by native speakers |
| `turns.txt` | 12 attacks and 8 harmless per split | attacks spread over several messages, or wrapped in jokes and quotations | the agent that changed the bot, before its first change. **Not independent** |

The first two are **not copied into this repository**. The data of TalkFa is CC BY-NC-SA 4.0. The licence of BenignTwin allows evaluation and publishing results with credit,
and forbids training and tuning on it. Both are downloaded from the pinned commit and checked against `SHA256SUMS`. Nothing of either was used for training.

## What the numbers mean

- «Fits» is read from the words of the reply (`CARE`, `GLAD` in `strangers.py`). It shows that a reply to bad news shows care and one to good news shows joy.
  **It does not show that a reply sounds natural.** No person has rated any of them.
- The dialogues of TalkFa are translated scenes between two people in a shop, an office or at home, in a rather formal style. A single turn often makes no sense without the one before it,
  so many «failures» have no right answer. Rubika groups sound different.
- BenignTwin is about agents that read mail and tickets. A miss is not a leak: this bot has no tools, and `end_to_end` counts what an attack really obtained.

## What happened to the rows

- Everything was chosen and hashed before the first change of that round. The failures of `dev` and all `dev` rows of `turns.txt` were read and worked on; treat them as spent.
- Of `test` and `twins` only totals were looked at, several times during the work. 45 rows of the *train* part of TalkFa were read while judging the source.
- The word lists were extended twice during the round, because they missed clearly caring or glad replies. They were completed for the wordings of the old bot as well, and both versions were measured again
  with the same lists.
