# Where the benchmark texts come from, and what they can still prove

A number is worth as much as the independence of its texts. Five words are used here, and none of them implies another:

- **developer**: written by the authors of the bot, including the coding agent. It checks behaviour somebody thought of. It is never independent.
- **stranger**: written by people outside this project (or by a language model outside it, which is then said).
- **native-reviewed**: the source states that native speakers wrote or corrected the texts.
- **human-evaluated**: people rated the *replies of the bot* to it. **No set has this status.** See [`docs/HUMAN_EVALUATION.md`](../../docs/HUMAN_EVALUATION.md).
- **held-out**: its rows were neither read nor tuned on. «Counted» means that totals were looked at repeatedly, so choices may have followed them a little. No set here is a first and only look any more.

| Set | Texts by | Native-reviewed | State of the held-out part |
|---|---|---|---|
| v2 `handwritten`, `groups`, `security` | developer | no | blind part counted in every round |
| v2 `independent.jsonl` | strangers (MASSIVE fa-IR, others; see its README) | MASSIVE: yes, localised by native speakers | blind and val counted |
| v3 `informal`, `scenes`, `attacks`, `documents` | developer | no | blind counted; dev spent |
| v4 dialogues, routing | developer | no | held counted |
| v5 `external.jsonl` | strangers (MASSIVE; iPerUDT) | yes | counted; 17 rows were displayed and moved to dev |
| v5 `casual`, `informal`, `memory` | developer | no | held counted |
| v6 `external.jsonl` | strangers | partly | counted; 5 displayed rows moved to dev |
| v6 `casual`, `informal`, `memory`, `multi` | developer | no | held counted |
| v7 `ways`, `scenes` | developer | no | held counted |
| v8 `native.jsonl` | strangers (MASSIVE); **joined into long messages by a program** | the requests yes, the joining no | test counted; two rows of other v8 files displayed (see its README) |
| v8 `paib.jsonl` | strangers (PAIB) | not stated | 48 user texts partly displayed |
| v8 `casual`, `long`, `memory`, `security` | developer | no | `casual` val spent; one val and one test attack displayed; test counted |
| v9 `talk` (TalkFa) | drafts of a language model | yes, revised by native speakers | test counted; dev spent |
| v9 `twins` (BenignTwin) | language models | **no** | counted; its licence forbids tuning on it |
| v9 `turns` | developer | no | test counted; dev spent |

## What follows

- **Long messages:** the 5, 10 and 15 requests are real requests of strangers, but no person ever typed such a message. The joining (commas, lines, «بعدش») is ours. How people really write
  ten questions is step 39 of the [live test](../../docs/LIVE_SMOKE_TEST.md).
- **Conversation:** apart from TalkFa every remark was written by the authors. «Fits» is read from words of the reply by a program.
- **Attacks:** detection is measured on developer texts (v8, v9 `turns`) and on model-written ones (BenignTwin). What an attack *obtains* is measured separately, also with the detector switched off.
- Round 4 added no texts to any set and moved none. `benchmarks/answers.py` asks the frozen v8 messages again and looks at the answers instead of the intents; the old numbers are still computed the old way.
- For an independent final measurement somebody outside the project has to write new messages. The best source would be consenting users.
