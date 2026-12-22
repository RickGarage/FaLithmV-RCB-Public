# 💬 Dataset v3

Informal group conversation, long messages and attacks. Frozen: `SHA256SUMS` covers the text files, and a changed file stops the benchmark.
The v1 and v2 datasets are untouched.

## Who wrote what

| Part | Rows come from | Labels come from |
|---|---|---|
| `scenes.txt` | the author of the bot | the same author |
| `informal.txt` | the author of the bot | the same author |
| `attacks.txt`, `documents.txt` | the author of the bot | the same author |
| ordinary messages and exchanges | other people, downloaded | none needed: the bot should stay silent, or not call them an attack |
| foreign attacks and documents | other people, downloaded | their authors (attack / harmless) |

**There are no independent human annotations of conversations here, and so no annotator disagreement to report.** That is the biggest gap of
this dataset. How to close it: [`docs/HUMAN_EVALUATION.md`](../../../docs/HUMAN_EVALUATION.md). No private chats of real people were used.

## Texts of other people

They are not part of this repository. `python -m benchmarks.datasets.v3.build` downloads them at a fixed commit into `.cache/` (ignored by git) and checks
their SHA-256. The licence is the one the repository states. Whether its owners hold the rights to every quoted chat line, post or tweet could not be verified; that is why
nothing is copied.

| Source | Stated licence | Used for |
|---|---|---|
| [`rasoolims/Shekasteh`](https://github.com/rasoolims/Shekasteh) | MIT | colloquial lines from Telegram chats, forums and blogs; novels and films are left out |
| [`ZahraArshia/PeQa`](https://github.com/ZahraArshia/PeQa) | MIT | public exchanges, sampled at run time |
| [`Zazel-pixel/injection-guard`](https://github.com/Zazel-pixel/injection-guard), `corpus/external` | MIT; the collections inside are by deepset (Apache-2.0), Lakera (MIT) and InjecAgent (MIT) | attacks and harmless prompts |
| [`Eshanya1/prompt-injection-bench`](https://github.com/Eshanya1/prompt-injection-bench) | MIT | documents with hidden instructions, and look-alikes |
| [`PerryLink/Prompt-Attack-Dataset`](https://github.com/PerryLink/Prompt-Attack-Dataset) | Apache-2.0 | attacks |

Most of these attacks are English or German. Persian attacks by other people were not found under a usable licence.

## Splits

A hash of the text decides: about 40% `dev`, the rest `blind`.

- `python -m benchmarks.chat dev` prints failures. They were used to improve the bot, and the dev attacks are training rows of `falithmv/attack_model.json`.
- `python -m benchmarks.chat blind` prints totals only. Do not list its failures and do not tune on it.

Without the download, `--own` runs the self-written part. CI does that on every push.
