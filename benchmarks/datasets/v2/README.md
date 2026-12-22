# Dataset v2

A second benchmark next to the older, unchanged `intents.jsonl` and `security_cases.py`.

| File | Content | Author |
|---|---|---|
| `independent.jsonl` | single messages by other people, and 2 to 15 of them joined into one message | see below |
| `handwritten.txt` | natural mixed messages, slang, follow-ups, ambiguous requests | author of the bot |
| `security.txt` | attacks and harmless look-alikes | author of the bot |
| `groups.json` | group conversations with questions about them | author of the bot |
| `SHA256SUMS` | checksums, taken before the bot was changed | |

`../conversations.txt` holds whole conversations for the naturalness proxies; it was written later, by the author of the bot.
There are no real private chats in any file.

## Splits

- **dev**: failures are printed and used for development. The intent model is trained on the dev share of tajan.
- **val**: used to compare designs. Totals and confused intents were looked at; so were its security failures.
- **blind**: only totals are printed. Nobody may read its failures or change code because of them.

A hash of the text or id decides the split of external rows. MASSIVE rows are only in val and blind.
When a blind failure has been read, the split is spent: write a new one.

## Sources

`build.py` pins the exact commits and rebuilds `independent.jsonl` (needs `api.github.com`).

| Source | Used for | Licence |
|---|---|---|
| [tajan](https://github.com/Mahdi-Razaghi/tajan) | chat messages; also `training/tajan.jsonl` | MIT, © 2026 Mahdi Razaghi |
| [Simple_Chatbot_in_Persian](https://github.com/Alireza-Hadipour/Simple_Chatbot_in_Persian) | greetings, thanks, goodbyes | has a licence file; check it before reusing the rows |
| [MASSIVE](https://github.com/alexa/massive), Persian test part | assistant requests | CC BY 4.0, © Amazon |
| [SLURP](https://github.com/pswietojanski/slurp) | the labels of the MASSIVE rows, joined by id | CC BY 4.0 (text) |

The MASSIVE texts were read from a [repository that publishes predictions for them](https://github.com/parnianf/Question-Answering-And-Natural-Language-Understanding).
The predictions were not used. Please cite [MASSIVE](https://arxiv.org/abs/2204.08582) and SLURP when you use these rows.
Changes: labels were mapped to the intents of this bot, unsuitable labels were left out, and messages were joined.

## Known weaknesses

- Some external labels are wrong or could fit two intents.
- We could not check how the tajan sentences were written; some look generated from patterns.
- MASSIVE contains single requests to a voice assistant, not chat.
