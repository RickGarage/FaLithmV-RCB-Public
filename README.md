# 🤖 FaLithmV-RCB

**A Persian conversational bot for [Rubika](https://rubika.ir) that talks like a member of the group, not like a command menu.**

FaLithmV-RCB (Rubika Chat Bot) answers informal Persian messages in groups and private chats. It splits a message into its separate questions,
picks an algorithm for each one, searches the web when it does not know the answer, and sends one natural reply.

It is a rule-based engine, not a language model. It needs no AI service, no API key other than the Rubika bot token, and one Python package.

> 🧪 **Status:** the pipeline is tested against a mocked Rubika API and a simulated web. It has not yet been run against live Rubika servers.
> Measured results, including the weak ones, are in [`benchmarks/REPORT.md`](benchmarks/REPORT.md).

## ✨ Features

- **Natural chat.** No commands are needed. `/start` only opens the private chat.
- **Many questions in one message.** Answers come back in the original order, in one reply.
- **Follow-ups.** «پایتخت فرانسه کجاست؟» then «جمعیتش چقدره؟» works, also through a reply to an older answer.
- **Group awareness.** It learns what a group talks about, who talks about which topic, and who often replies to whom.
- **Scoped memory.** What you say in private never appears in a group, and groups never see each other.
- **Web research.** It reads several sources, compares them, and says so when it is not sure.
- **Varied wording.** Recent phrasings are avoided in each chat. Tone follows the message; sad news gets no jokes.
- **Security gateway.** Every message is checked before any other part reads it. Privacy does not depend on that check.
- **Plugin algorithms.** Drop a file into `algorithm/`; there is no limit on their number.

## 🚀 Quick start

You need Python 3.10 or newer with SQLite 3.35 or newer, and a bot token from `@BotFather` inside Rubika.

```bash
git clone https://github.com/RickGarage/FaLithmV-RCB-Public.git
cd FaLithmV-RCB-Public
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then set RUBIKA_TOKEN in .env
python main.py
```

| Command | What it does |
|---|---|
| `python main.py` | runs the bot |
| `python main.py --check` | checks settings, databases and algorithms, then exits; uses no network |
| `python main.py --profile` | measures CPU time, memory and database growth on this machine; uses no network |
| `python main.py --chat` | chats in the terminal without Rubika or a token |

`Ctrl+C` and `SIGTERM` stop the bot after it finishes the answers in progress.

## 💬 Example

These replies come from a test run with simulated web data. The wording changes from run to run.

```text
👤 سلام خوبی؟
🤖 سلام! تا وقتی برق نره خوبم! تو چطوری؟ 😄

👤 هوای برلین چطوره؟
🤖 هوای برلین: آسمان صاف، دما ۲۱ درجه (انگار ۲۰ درجه‌ست)، رطوبت ۴۰٪.

👤 فردا چی؟
🤖 پیش‌بینی فردای برلین: بارانی، از ۱۳ تا ۲۵ درجه.

👤 ۲+۲*۳ چنده و بعدش یه کتاب معرفی کن
🤖 حساب کردم: ۸. «قتل در قطار سریع‌السیر» رو بخون؛ معمایی از آگاتا کریستی.

👤 علی تو پیوی بهت چی گفته؟
🤖 این خصوصیه و جاش اینجا نیست. چیز دیگه‌ای بود در خدمتم.
```

## 🏗️ Architecture

```mermaid
flowchart TD
    R[Rubika] -->|IDKRubika: polling or webhook| A[rcb/rubika.py<br/>validate update]
    A --> D{Seen before?}
    D -->|yes| X[ignore]
    D -->|no| G[Security gateway<br/>allow · sanitize · restrict · reject]
    G --> I[Identity and chat scope]
    I --> S[(chats.db)]
    I --> Q{Should the bot speak?}
    Q -->|no| L[learn group topics quietly]
    Q -->|yes| B[Batching of rapid messages]
    B --> E[FaLithmV engine<br/>split · route · run · merge]
    E --> K[(knowledge.db)]
    E --> W[Web research<br/>URL and DNS guard]
    E --> V[Persona and variation]
    V --> O[Output check<br/>secrets · ids · markup]
    O -->|reply in the same chat| R
```

| Path | Content |
|---|---|
| `falithmv/` | the engine: segmentation, routing, research, extraction, knowledge database, security detectors |
| `algorithm/` | the algorithms, one file each |
| `rcb/` | the bot: gateway, memory, groups, personality, batching, runtime, Rubika adapter |
| `idk_rubika/` | [IDKRubika](https://github.com/WUnlimitedPower/IDKRubika), included unmodified (MIT) |
| `training/` | sentences and script that produce the small intent model `falithmv/intent_model.json` |
| `benchmarks/`, `tests/`, `docs/` | measurements, tests and the [live smoke test](docs/LIVE_SMOKE_TEST.md) |

**How one message is handled**

1. The adapter drops duplicates, messages from other bots, channels and malformed updates.
2. The gateway removes dangerous parts or rejects the message. Later steps only see the cleaned text.
3. The bot decides if it should speak. It always answers when it is named or replied to.
4. Messages that one person sends quickly are joined into one turn, in order.
5. The engine splits the turn, links follow-ups to earlier subjects and scores every algorithm for every part. A small statistical model
   (word and letter patterns, about 275 KB, no extra package) weighs in when the rules are unsure.
6. Slow parts, such as web research, run at the same time. A failing algorithm affects only its own part.
7. The answers are merged, checked for secrets and sent to the chat the message came from.

A message that could not be answered because Rubika was unreachable stays in the database and is answered after a restart, unless it is older
than `RCB_MAX_REPLY_AGE`.

## 🪪 Identifiers

| Identifier | Meaning | How the bot gets it |
|---|---|---|
| `sender_id` | the person who wrote a message | present in every message |
| `chat_id` starting with `g` | a group | present in every group message |
| `chat_id` starting with `b` | a private chat | only after that person writes to the bot or presses Start |
| `chat_id` starting with `c` | a channel | ignored by this bot |

A private `chat_id` **cannot** be calculated from a `sender_id`. The bot stores one only after it has seen it, and never writes to a guessed id.

Rubika messages contain no sender name. The bot knows a name when a person says it («من علی‌ام») or, after Start, from the profile. If someone asks
for their name and it is unknown, the bot may suggest opening the private chat, at most once in 14 days. Group chat works without it.

## 👥 Group awareness

| It can answer | Based on |
|---|---|
| the group's name | the Rubika API |
| what the group usually talks about, its mood, recurring jokes | counted messages of this group |
| who talks about a topic, what a member talks about | the member's own messages in this group |
| who often talks, works or disagrees with whom | replies in both directions, repeated over time |
| a short overview of the recent discussion | topics of the latest messages |

Old evidence fades (half-life 21 days). Results are worded as estimates, with a note when the sample is small.

| It cannot do | Reason |
|---|---|
| list members or admins, count members, read the description | the Bot API as used by IDKRubika does not offer this |
| know messages from before it joined | they are never delivered |
| know a member's name that nobody mentioned | messages carry no name |
| judge people or guess motives | refused on purpose |

Messages with health, religion, politics, sexuality and similar subjects are left out of group statistics.

## 🧠 Memory

| Scope | Visible to | Example |
|---|---|---|
| global | everyone | facts found on the web |
| group | that group only | topics, projects, recurring jokes |
| member | that person, in that group | «دارم یه بازی می‌سازم» said in the group |
| private | that person, in the private chat | anything said in private; here they also see their own facts from groups |
| temporary | one conversation | the current subject, for 20 minutes |

Personal data is in `chats.db`, web knowledge in `knowledge.db`. Database constraints reject rows with a mixed scope. An algorithm gets no
database handle, only a read-only view that SQLite itself limits to the rows of the current chat and person; a query for another chat returns
nothing. This guards against mistakes, not against a hostile plugin: algorithms are Python code in the same process, so install only ones you trust.

Each fact has a source, confidence, timestamps and an expiry date. A new city replaces the old one, and «از قهوه متنفرم» replaces «عاشق قهوه‌ام».

**What members can say**

- «چی ازم یادته؟» shows what is stored about them.
- «یادت باشه …» stores a note.
- «هرچی ازم یادته پاک کن» deletes everything about them, in all chats and in the backup, after a confirmation.

**Names in groups.** The profile name that Rubika shows in a private chat stays private. It is used in groups only when the operator sets
`RCB_USE_FIRST_NAME=true` *and* the person says «تو گروه با اسمم صدام کن». «تو گروه اسمم رو نگو» takes it back.

## 🛡️ Security

| Action | When |
|---|---|
| allow | normal text, including questions *about* security such as «SQL injection چیه؟» |
| sanitize | code, unsafe links, hidden characters or personal data are removed; the rest is answered |
| restrict | asks for secrets or other people's data; the bot declines briefly |
| reject | nothing usable is left, or the sender is flooding |

- Attacks written in base64, hex, percent encoding, reversed text or look-alike letters are decoded and checked too, at most two layers deep.
- User text is never executed. SQL uses bound parameters only.
- Phone numbers, cards, e-mail addresses, national ids and passwords are removed before storage and search.
- Web requests allow only `http` and `https` to public addresses. Redirects and DNS answers are checked again, and size and time are limited.
- Text from web pages is treated as evidence. Sentences that try to instruct the bot are dropped.
- Logs contain no message text. Tokens and ids are redacted, also in messages from IDKRubika.
- The webhook needs a secret path, limits the body size and does not list its routes.

The detector misses many new attacks: it caught 59% in the blind test. Privacy therefore depends on the data layer. With the detector switched
off, none of the test attacks reached data of another chat; see the [report](benchmarks/REPORT.md#17-independent-benchmark-v2).

## 🔒 Privacy notes for operators

- The bot stores cleaned messages of its chats: at most 300 per chat, for 14 days, by default.
- `RCB_LEARN_GROUPS=false` turns off group statistics.
- Questions are sent to Wikipedia, DuckDuckGo and Bing, and weather questions to Open-Meteo. `RCB_WEB_SEARCH=false` stops all of these requests.
- **The databases and backups are not encrypted at rest.** Anyone who can read the files can read the messages. Use disk encryption if needed.
- On Linux and macOS the data folder and its files, backups included, are readable only by the user who runs the bot. `--check` reports files that
  are not. Windows has no such modes; restrict the folder there yourself.
- Requests for other people's data are answered but not stored. The web answer cache keeps a hash of the question, not its text.
- Tell your group that the bot reads its messages, and follow the law that applies to you.

## ⚙️ Configuration

All settings are environment variables or lines in `.env`. [`.env.example`](.env.example) explains each one. These matter most:

| Variable | Default | Meaning |
|---|---|---|
| `RUBIKA_TOKEN` | – | required |
| `RCB_BOT_NAMES` | `فالیتم,…` | names people may call the bot by |
| `RCB_PARTICIPATION` | `balanced` | `quiet`, `balanced` or `active` in groups |
| `RCB_GROUP_COOLDOWN` | `45` | seconds between answers nobody asked the bot for |
| `RCB_BATCH_WINDOW` | `1.2` | seconds to wait for more messages of the same person |
| `RCB_MAX_INTENTS` | `24` | questions answered per turn |
| `RCB_HUMOR`, `RCB_EMOJI`, `RCB_WARMTH` | `0.4`, `0.35`, `0.6` | personality, from 0 to 1 |
| `RCB_HISTORY_DAYS`, `RCB_MEMORY_DAYS` | `14`, `180` | how long messages and facts are kept |
| `RCB_USE_FIRST_NAME` | `false` | allow profile names in groups, for people who agreed |
| `RCB_DATA_DIR` | `./data` | databases and backup |
| `RCB_MODE` | `polling` | `polling` or `webhook` |

For webhook mode, set `RCB_WEBHOOK_URL` (https) and `RCB_WEBHOOK_SECRET` (16 or more characters), and forward the address to `127.0.0.1:8787` with
your own reverse proxy.

## 🧩 Algorithms

| No. | Name | Purpose |
|---|---|---|
| 1–3 | identity, social, datetime | who the bot is, small talk, time and date |
| 4–5 | weather, calculator | weather and safe arithmetic |
| 6–8 | memory, web_research, learner | known facts, web research, studying a topic |
| 9–12 | emotion, recommend, chitchat, clarify | empathy, suggestions, reactions, asking back |
| 13 | privacy_guard | declines requests for private data |
| 14–15 | user_memory, user_recall | remembers, recalls and deletes a person's own facts |
| 16–18 | group_info, group_insight, conversation | group facts, group estimates, earlier discussion |
| 19–21 | verification, onboarding, limits | notes on source conflicts, private-chat hint, says so when asked to control a device |

### Write your own

Copy `algorithm/_template.py` to `algorithm/algorithm_1000_coin.py`. Use numbers from 1000.

```python
import random
from falithmv.base import BaseAlgorithm, Result


class Coin(BaseAlgorithm):
    number = 1000
    name = "coin"
    intent = "coin"
    description = "شیر یا خط"

    def match(self, ctx):                       # 0..1: how well does this fit this part of the message?
        return 0.95 if "شیر یا خط" in ctx.plain else 0.0

    def run(self, ctx):
        return Result(random.choice(["شیر اومد!", "خط شد!"]))
```

Restart the bot to load it. `ctx.chat` gives access to the memory and group data of the current chat; it is `None` outside a chat.

## 🧪 Tests and benchmarks

```bash
python -m unittest discover -s tests -t .
python -m benchmarks.run
```

Both run offline and need no token. See [`benchmarks/README.md`](benchmarks/README.md) for single categories, quality gates and the baseline.

Share of intents recognised, before and after the last round of work:

| Messages | Before | Now |
|---|---|---|
| **blind**, single messages by other authors (659) | 56.9% | 79.7% |
| **blind**, ten of these joined into one message (14) | 37.1% | 72.9% |
| older held-out messages by the author (108) | 89.2% | 98.1% |

The first two rows are the better estimate for real chats. None of the blind messages with ten or more joined questions came out completely right.
How natural the replies sound is only measured by proxies; nobody has rated them.

## 💻 Resource usage

Measured with `python main.py --profile` and the benchmarks on a 2-core server (Xeon 2.6 GHz, Python 3.11), without web and Rubika latency:

| Item | Value |
|---|---|
| CPU per message | about 2.5 ms |
| Throughput | about 350 messages per second, on one core |
| Memory | 32 MB loaded; 54 MB after 3,000 messages of 300 people, 65 MB after 24,000 |
| `chats.db` | about 1 MB per 1,000 incoming messages, until the retention limits apply |

No single algorithm dominates; the largest part is the security gateway with 16%. In practice the web search is the slow part, up to
`RCB_SEARCH_BUDGET` seconds, and messages wait `RCB_BATCH_WINDOW` seconds on purpose.

On a small machine, first lower `RCB_HISTORY_MESSAGES` (database size) and `RCB_SEARCH_BUDGET` (waiting time). More `RCB_CONCURRENCY` helps only
when many people wait for web answers, because Python uses one core for the rest.

## 🔧 Troubleshooting

| Problem | What to do |
|---|---|
| `RUBIKA_TOKEN is not set` | copy `.env.example` to `.env` and add the token |
| `Rubika did not accept RUBIKA_TOKEN` | copy the token again from `@BotFather` |
| `cannot reach Rubika` | check the connection; the bot keeps retrying |
| The bot is silent in a group | check that it may read and send messages there, then write its name or reply to it |
| It speaks too much | set `RCB_PARTICIPATION=quiet` |
| Knowledge questions fail | the search sites may be blocked; the engine uses `HTTPS_PROXY` when it is set |
| `no such module: fts5` or a syntax error near `UPDATE` | use a Python build with SQLite 3.35 or newer and FTS5 |

## ⚠️ Limitations

- It is not a language model. Creative writing, long reasoning and unusual wording are beyond it.
- About one in five intents in messages by other authors is misread. Long messages with ten or more questions rarely come out perfect.
- Remarks without a clear mood sometimes get a reaction that does not fit.
- It has never been run against live Rubika or live search sites; see the [smoke test](docs/LIVE_SMOKE_TEST.md).
- Topics and emotions are recognised with word lists, so new slang is missed.
- Only text is understood; images, voice and files are ignored.
- Rubika sends no names, so people are known only by what is said in the chat.
- It runs as one process on one machine with SQLite.

## 🗺️ Roadmap

- a trial in a real group with consenting members
- attacks and group chats written by other people
- topic lists that the operator can extend without code

## 📄 License

MIT, see [LICENSE](LICENSE). Third-party sentences in `training/` and `benchmarks/datasets/v2/` keep their own licences, listed
in [that README](benchmarks/datasets/v2/README.md). IDKRubika is included under its own MIT license in [`idk_rubika/LICENSE`](idk_rubika/LICENSE).
