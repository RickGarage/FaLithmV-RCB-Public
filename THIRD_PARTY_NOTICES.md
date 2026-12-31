# Third-party components

The code of this project is MIT-licensed, see [LICENSE](LICENSE). The parts below belong to other people and keep their own licences.
This list is a summary by the maintainers, not legal advice.

## Code in this repository

| Part | Source | Licence |
|---|---|---|
| `idk_rubika/` | [IDKRubika](https://github.com/WUnlimitedPower/IDKRubika) `3869b25`; `metadata.py` replaced, the rest unmodified | MIT, see [`idk_rubika/LICENSE`](idk_rubika/LICENSE) |
| `idk_rubika/metadata.py` | written for this project; it keeps only the class and method name that the rest of IDKRubika calls | MIT, see [LICENSE](LICENSE) |

### Open question about older versions

Before v1.1.0-rc.1, `idk_rubika/metadata.py` was the file of IDKRubika. Its first lines say that it is a simplified version of a file of
[rubka](https://github.com/Mahdy-Ahmadi/rubka) by Mahdi Ahmadi (rubka.ir). rubka is published under the «Rubka Exclusive License v1.0», which restricts publishing modified versions.
We do not know whether IDKRubika had permission.

- v1.1.0-rc.1 and later do not contain that file.
- It is still in v1.0.0 with its source archives, in the Git history of this repository (added in `c26d925`) and in IDKRubika itself.
- **Replacing it does not settle the licensing of those older copies. That question is unresolved.** It needs written permission from the author of rubka, or advice from a lawyer.

## Installed by pip, not included

| Package | Licence |
|---|---|
| [requests](https://pypi.org/project/requests/) | Apache-2.0 |
| [urllib3](https://pypi.org/project/urllib3/) | MIT |
| [certifi](https://pypi.org/project/certifi/) | MPL-2.0 |
| [idna](https://pypi.org/project/idna/) | BSD-3-Clause |
| [charset-normalizer](https://pypi.org/project/charset-normalizer/) | MIT |

## Texts in this repository

They are used to train the small intent model (`falithmv/intent_model.json`) and to measure the bot.

| Texts | Files | Licence and changes |
|---|---|---|
| [MASSIVE](https://github.com/alexa/massive), Persian. Copyright Amazon.com, Inc. or its affiliates | `training/massive.jsonl`, `benchmarks/datasets/v2/independent.jsonl`, `v5/external.jsonl`, `v6/external.jsonl`, `v8/native.jsonl` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). A selection; labels mapped to the intents of this bot; some messages joined into longer ones |
| [SLURP](https://github.com/pswietojanski/slurp), the origin of the MASSIVE texts and labels | the same | text part: CC BY 4.0 |
| [PAIB](https://github.com/Romohub/paib) v0.2, Romohub | `benchmarks/datasets/v8/paib.jsonl` | data: CC BY 4.0, unchanged |
| [iPerUDT](https://github.com/royakabiri/iPerUDT) | `training/remarks.txt`, `benchmarks/datasets/v5/external.jsonl` | CC0 1.0 |
| [tajan](https://github.com/Mahdi-Razaghi/tajan) | `training/tajan.jsonl`, `benchmarks/datasets/v2/independent.jsonl` | MIT, Copyright (c) 2026 Mahdi Razaghi |
| [Simple_Chatbot_in_Persian](https://github.com/Alireza-Hadipour/Simple_Chatbot_in_Persian) | `benchmarks/datasets/v2/independent.jsonl` | MIT, Copyright (c) 2024 Alireza Hadipoor |
| [mini-claude-chatbot](https://github.com/mahyawr24/mini-claude-chatbot) | `benchmarks/datasets/v6/external.jsonl` | MIT, Copyright (c) 2026 (its licence file names no person) |

Please cite [MASSIVE](https://arxiv.org/abs/2204.08582) and SLURP when you use these rows. For the texts under MIT this notice applies:

> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without
> restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the
> Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
> NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
> FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## Downloaded for measurements, not included

The benchmarks download more texts at fixed commits. The attack model `falithmv/attack_model.json` was also trained on part of those in v3 (MIT and Apache-2.0).
Sources and licences: [v3](benchmarks/datasets/v3/README.md), [v9](benchmarks/datasets/v9/README.md).
The data of TalkFa (CC BY-NC-SA 4.0) and BenignTwin (evaluation only) in v9 were not used for training and must not be added to this repository.
