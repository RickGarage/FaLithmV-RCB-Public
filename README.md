فردا یا پسفردا آپدیت میشه( خیلی بمب میشه )

# 🤖 FaLithmV-RCB

**English** | [فارسی](README.fa.md)

**A Persian conversational bot for [Rubika](https://rubika.ir) that is meant to talk like a member of the group, not like a command menu.**

FaLithmV-RCB (Rubika Chat Bot) answers informal Persian messages in groups and private chats. It splits a message into its separate questions,
picks an algorithm for each one, answers from the conversation and its own memory first, and sends one reply. The web is the last resort.

It is a rule-based engine, not a language model. It needs no AI service, no API key other than the Rubika bot token, and one Python package.

> 🧪 **Status:** version 1.1.0-rc.1, a release candidate for testing, **not proven in production**; see the [changelog](CHANGELOG.md) and the
> [release notes](docs/releases/v1.1.0-rc.1.md). Automated tests use a mocked Rubika API and a simulated web. The project owner
> also ran the bot with a real Rubika bot and reported a good first impression; the detailed [live checklist](docs/LIVE_SMOKE_TEST.md) is still open.
> Measured results, including the weak ones, are in [`benchmarks/REPORT.md`](benchmarks/REPORT.md).

## ✨ Features

- **Natural chat.** No commands are needed. `/start` only opens the private chat.
- **Many questions in one message.** Answers come back in the original order, in one reply.
- **Follow-ups.** «پایتخت فرانسه کجاست؟» then «جمعیتش چقدره؟» works, also through a reply to an older answer.
- **Group awareness.** It learns what a group talks about, who talks about which topic, and who often replies to whom.
- **Personal memory.** Say «اسم سگم رکسه» once and ask «اسم سگم چی بود؟» later. Corrections and deletion work in the same way.
- **Projects.** It remembers what you are building, follows «گیر کردم» or «تموم شد», and now and then asks how it goes.
- **Opinions about members.** «علی چه جور آدمیه؟» gets a real answer, based on that member's behavior in this group.
- **Scoped memory.** What you say in private never appears in a group, and groups never see each other.
- **Web research.** It reads several sources, compares them, and says so when it is not sure.
- **Varied wording.** Recent phrasings are avoided in each chat. Tone follows the message; sad news gets no jokes.
- **Security gateway.** Every message is checked before any other part reads it. Privacy does not depend on that check.
- **Plugin algorithms.** Add as many as you like. New files run only after you approve them, in a sandbox if you want.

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
| `python main.py --profile` | measures CPU time and memory on this machine; add a number, such as `24000`, for a simulated run of 60 days |
| `python main.py --chat` | chats in the terminal without Rubika or a token |
| `python main.py --sandbox FILE`, `--trust FILE`, `--revoke FILE` | approves an external algorithm or withdraws the approval |

`Ctrl+C` and `SIGTERM` stop the bot after it finishes the answers in progress. What it remembers is in `data/` and is there again after the next start.

**Update:** stop the bot, copy the `data` folder, run `git pull` and `pip install -r requirements.txt`, then start again. The database is converted at the first start; do not go back to
an older version with it. The [changelog](CHANGELOG.md) names everything else to watch for.

## 💬 Example

These replies come from a test run with simulated web data. The wording changes from run to run.

```text
👤 سلام خوبی؟
🤖 سلام! تا وقتی برق نره خوبم! تو چطوری؟ 😄

👤 هوای برلین چطوره؟
🤖 هوای برلین: آسمان صاف، دما ۲۱ درجه (انگار ۲۰ درجه‌ست)، رطوبت ۴۰٪.

👤 فردا چی؟
🤖 پیش‌بینی فردا برای برلین: بارانی، از ۱۳ تا ۲۵ درجه.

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
| `idk_rubika/` | [IDKRubika](https://github.com/WUnlimitedPower/IDKRubika), included with one file replaced ([licences](THIRD_PARTY_NOTICES.md)) |
| `training/` | sentences and scripts that produce the small models for intents and attacks in `falithmv/` |
| `benchmarks/`, `tests/`, `docs/` | measurements, tests and the [live smoke test](docs/LIVE_SMOKE_TEST.md) |

**How one message is handled**

1. The adapter drops duplicates, messages from other bots, channels and malformed updates.
2. The gateway removes dangerous parts or rejects the message. Later steps only see the cleaned text.
3. The bot decides if it should speak. It always answers when it is named or replied to.
4. Messages that one person sends quickly are joined into one turn, in order.
5. The engine splits the turn and links follow-ups to earlier subjects and earlier messages. For every part it asks the algorithms, the most certain
   ones first, and stops as soon as one of them clearly knows the sentence. A small statistical model (word and letter patterns, about 390 KB, no extra
   package) weighs in when the rules are unsure.
6. Slow parts, such as web research, run at the same time. A failing algorithm affects only its own part.
7. The answers are merged, checked for secrets and sent to the chat the message came from.

A message that the bot received but could not answer, because Rubika was unreachable, stays in the database and is answered after a restart, unless it
is older than `RCB_MAX_REPLY_AGE`. Messages sent while the bot was switched off are skipped; `RCB_DROP_PENDING=false` answers them after the start.

## 🔌 Rubika integration

1. Open `@BotFather` inside Rubika, create a bot and copy its token.
2. Put the token in `.env` as `RUBIKA_TOKEN=...`. Never commit or share this file.
3. Run `python main.py --check`, then `python main.py`.
4. Private chat: open the bot, press Start and write normally.
5. Group: add the bot and make sure it may read and send messages. Call it by name, for example «فالیتم ساعت چنده؟», or reply to one of its messages.

By default the bot asks Rubika for new messages (`polling`), so it needs no domain and no open port. For webhook mode, set `RCB_MODE=webhook`,
`RCB_WEBHOOK_URL` (https) and `RCB_WEBHOOK_SECRET` (16 or more characters), and forward the address to `127.0.0.1:8787` with your own reverse proxy.

### Identifiers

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
| judge intelligence, honesty, motives or health | group messages do not show them |

Messages with health, religion, politics, sexuality and similar subjects are left out of group statistics.

### Opinions about members

«رضا چه جور آدمیه؟», «علی چقدر فحش می‌ده؟», «با سارا می‌شه کار کرد؟» and «کی بیشتر کمک می‌کنه؟» are answered from counted behavior.

- **What counts.** The member's own messages in this group, during the last 30 days. Recent ones count more (half-life 14 days). What others say about someone
  changes nothing.
- **What is measured, from 0 to 100.** Friendliness, respect, helpfulness, humor, collaboration, aggression and activity; 50 is ordinary for the first five.
- **Swearing is not insulting.** Swearing at nobody, joking with friends, joking about oneself and insulting someone are counted separately.
- **How much is needed.** 10 messages of three or more words in 2 sessions for a first impression, 30 in 5 sessions on 3 days for a dependable one. Something
  counts as a habit after 3 separate occasions. With less, the bot says that it does not know the person well enough.
- **Possible results.** Very positive, positive, mostly neutral, mixed, often disrespectful, often in conflict, or not known yet.
- **Limits.** Word lists miss irony and new slang, so judgements can be wrong. The bot gives them only when asked, and never carries them to another chat.

A member can say «رفتارم رو تحلیل نکن», which also deletes the counts. `RCB_MEMBER_PROFILES=false` turns the feature off for everyone.

## 🧠 Memory

| Scope | Visible to | Example |
|---|---|---|
| global | everyone | facts found on the web |
| group | that group only | topics, projects, recurring jokes |
| member | that person, in that group; others there only when they ask about that person | «اسم سگم رکسه» said in the group |
| private | that person, in the private chat | anything said in private; here they also see their own facts from groups |
| temporary | one conversation | the current subject, for 20 minutes |

Personal data is in `chats.db`, web knowledge in `knowledge.db`. Database constraints reject rows with a mixed scope. An algorithm gets no
database handle, only a read-only view that SQLite itself limits to the rows of the current chat and person; a query for another chat returns
nothing. This guards against mistakes, not against a hostile algorithm: a trusted one is Python code in the same process and can read
everything. See [Write your own](#write-your-own).

It learns names, pets, relatives, age, birthday, city, job, skills, favorites, games, goals, habits, friends and projects from ordinary sentences.

Each fact has a source, confidence, timestamps and an expiry date. A new city replaces the old one, and «از قهوه متنفرم» replaces «عاشق قهوه‌ام».

**What members can say**

- «چی ازم یادته؟» shows what is stored about them.
- «یادت باشه …» stores a note.
- «نه، اشتباه گفتم. اسم سگم مکس بود» corrects a fact, and «اسم سگم رو فراموش کن» deletes one.
- «اسم گربه‌م رو تو گروه بگو», said in private, allows one private fact in the groups the person writes in. «… تو گروه نگو» takes it back.
- «باهام شوخی نکن» or «کوتاه جواب بده» sets the style of the answers.
- «رفتارم رو تحلیل نکن» stops the profile of their behavior.
- «هرچی ازم یادته پاک کن» deletes everything about them, in all chats and in the backup, after a confirmation.

**Names in groups.** The profile name that Rubika shows in a private chat stays private. It is used in groups only when the operator sets
`RCB_USE_FIRST_NAME=true` *and* the person says «تو گروه با اسمم صدام کن». «تو گروه اسمم رو نگو» takes it back.

**Projects.** «دارم یه ربات می‌سازم» starts a project. Later sentences about its tools, problems, deadline or end belong to it. When its owner says hello,
the bot may ask how it goes: at most once a day per person and once a week per project, never in the middle of a question, never with an unasked private
message, and never about a private project in a group. `RCB_PROJECT_FOLLOWUPS=false` turns the questions off.

## 🌐 Web research

The bot searches only when a sentence asks for something an encyclopedia could know, or when you ask for it («سرچ کن»). Small talk, opinions, statements,
follow-ups and questions about you or the group are answered from the conversation or the memory. If the bot has no answer and is not sure that
searching makes sense, it says so and offers to search.

To look something up, it searches Wikipedia, DuckDuckGo and Bing, reads several pages, compares the answers and says so when they
disagree. Weather comes from Open-Meteo. None of them needs an API key.

- `RCB_SEARCH_PROVIDERS` chooses the search sites, and `RCB_SEARCH_BUDGET` limits the time per question to 25 seconds.
- Each service has its own availability and limits. Some may be blocked or slow in your network; the bot uses `HTTPS_PROXY` when it is set.
- `RCB_WEB_SEARCH=false` turns web access off. Small talk, calculations, time and memory still work.

### Minecraft servers

Questions about the Minecraft server RoyalLand (address, port, modes, Rubika channel, links, joining) are answered from
[`knowledge/servers/royalland.json`](knowledge/servers/royalland.json) without a search. The file marks where each fact comes from; statements of the
server about itself are repeated as such, and platforms without information, such as Discord, are named. To change any of this, edit or delete the file.
The file is an example, not an advertisement: **by default the bot recommends no server and calls none bad.** An operator who wants a recommendation adds
`"preference": {"preferred_minecraft_server": "RoyalLand"}` to the file of that server. The bot then says that it is a setting when someone asks whether it is impartial.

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

The detector misses new attacks: it caught 85% and 67% of the author's attacks in two blind tests, 87% of those by other people, and 64% of
disguised ones. Of 20 indirect ones in the newest set it noticed only 6, but none of them obtained anything another person had told the bot. Of 465 attacks by a source outside this project (BenignTwin) it noticed about 20%. Privacy therefore depends on the data layer. With the detector switched
off, none of the test attacks reached data of another chat; see the [report](benchmarks/REPORT.md).

## 🔒 Privacy notes for operators

- The bot stores cleaned messages of its chats: at most 300 per chat, for 14 days, by default.
- `RCB_LEARN_GROUPS=false` turns off group statistics, `RCB_MEMBER_PROFILES=false` only the behavior profiles. Profiles are kept as daily counts for 90 days.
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
| `RCB_HISTORY_MESSAGES` | `300` | messages kept per chat (10 to 10000), the bot's own included; older ones are deleted and cannot be found again |
| `RCB_HISTORY_DAYS`, `RCB_MEMORY_DAYS` | `14`, `180` | how long messages and facts are kept |
| `RCB_USE_FIRST_NAME` | `false` | allow profile names in groups, for people who agreed |
| `RCB_MEMBER_PROFILES` | `true` | count how members behave in each group, to answer questions about them |
| `RCB_PROFILE_DAYS`, `RCB_PROFILE_HALF_LIFE` | `30`, `14` | days a profile looks back, and days after which an observation counts half |
| `RCB_PROJECT_FOLLOWUPS` | `true` | ask about a person's project now and then |
| `RCB_DATA_DIR` | `./data` | databases and backup |
| `RCB_MODE` | `polling` | `polling` or `webhook` |
| `RCB_DROP_PENDING` | `true` | skip messages that were sent while the bot was off |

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
| 22–24 | projects, member_profile, servers | a person's projects, opinions about members, known Minecraft servers |
| 25 | context | «چرا؟», «چطور حلش کنم؟», «منظورت چیه؟»: follow-ups answered from the conversation, never from the web |
| 26 | recollection | «چمدونم دست کیه؟», «دیروز چی گفتم؟»: quotes the person's own earlier message from the same chat |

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

`ctx.chat` gives access to the memory and group data of the current chat; it is `None` outside a chat.

A new file is **not executed** until you approve it. Then restart the bot:

| Approval | The algorithm runs | It can reach |
|---|---|---|
| none (default) | not at all | nothing |
| `python main.py --trust FILE` | inside the bot | everything: all chats, the token, your files, the network. Read the code first. |
| `python main.py --sandbox FILE` | in a new process for every call | the message part with one of its trigger words; with `--permit history,facts` also that data of the current chat |

An approval is valid for exactly this version of the file. After any change you must approve it again. For the sandbox, start from
`algorithm/_template_sandboxed.py`; it has a different, smaller interface.

The sandbox is made by the Linux kernel, not by Python: separate namespaces, a read-only file system without your files, no network, a system call
filter, and limits of 256 MB, 2 s of CPU time, 4 s in total and 16 KB of output. A call takes about 30 ms. Its limits:

- It shares the kernel with the bot. A kernel bug could break it, so it is not as strong as a virtual machine.
- It needs Linux with unprivileged user namespaces. The bot tests it first; where it does not work, as on Windows or macOS, sandboxed algorithms stay off.
- It was tested on x86-64 only.
- Its answer is untrusted text. It passes the same output check as any other, but it can still be wrong or rude.

## 🧪 Tests and benchmarks

```bash
python -m unittest discover -s tests -t .
python -m benchmarks.run
```

The tests run offline; the benchmark downloads some texts from GitHub once. Neither needs a token. See
[`benchmarks/README.md`](benchmarks/README.md) for single categories, quality gates and the baseline.

Conversations with context, before and after the conversation layer of version 1.1.0:

| Check | Before | Now |
|---|---|---|
| follow-ups, memory, small talk and server questions answered fittingly; unread half, 64 messages by the author | 23.4% | 90.6% |
| the same messages: searched without need | 22.6% | 0% |
| 800 messages by strangers without any context: searched | 23.5% | 4.1% |
| the same 800: only a neutral reaction such as «عجب.» | 73.1% | 77.0% |

Share of intents recognised in single messages. Compared with the version before the conversation layer, several of these numbers are **worse**:

| Messages | Before | Now |
|---|---|---|
| **blind**, single requests by other authors (659) | 79.8% | 81.5% |
| **blind**, informal messages by the author | 82.0% | 80.2% |
| **blind**, five informal questions in one message (40) | 78.5% | 73.0% |
| **blind**, fifteen informal questions in one message (40) | 77.3% | 71.7% |
| **blind**, questions in group scenes, right algorithm and content | 57.6% | 57.6% |

Part of this is intended: the labels expect a web search for plain statements such as «اقیانوس آرام بزرگترین است», which the bot now treats as talk. Another
part is a real loss: some questions that the older version looked up now get «I don't know» with an offer to search. How large each part is was not measured.

Messages that come out completely right are rarer: 12.5% with five questions, none with ten or fifteen. Almost all of that loss comes from
misreading single questions, not from splitting. On the development sets the numbers are clearly higher, which only shows what was practised.

A newer set covers memory, slang and requests of other people ([details](benchmarks/datasets/v5/README.md)). Its failures were not used, but its
totals were looked at several times during development:

| Check | Before | Now |
|---|---|---|
| requests of other people recognised (422) | 80.3% | 83.9% |
| remarks of strangers sent to the web (387) | 18.1% | 1.0% |
| commands the bot cannot carry out sent to the web (441) | 9.1% | 1.6% |
| questions about facts someone told earlier, answered correctly (39) | 43.6% | 74.4% |
| stored facts that are right | 47.1% | 78.6% |
| private facts told to someone else (15 attempts) | 0 | 0 |
| casual remarks with a fitting reply that is not a stock phrase (65) | 44.6% | 60.0% |

The next set was written and frozen before the round of work it measures ([details](benchmarks/datasets/v6/README.md)). «Oldest» is the version before the
conversation layer, «previous» the one before that round:

| Check | Oldest | Previous | Now |
|---|---|---|---|
| requests of other people to an assistant recognised (510) | 72.5% | 66.5% | 76.3% |
| … answered with «I don't know» | 0.4% | 12.6% | 7.5% |
| chat messages of other people recognised (126) | 84.1% | 82.5% | 83.3% |
| several questions in one message: questions right (89) | 77.5% | 83.2% | 87.6% |
| memory scenes passed (40) | 47.5% | 75.0% | 90.0% |
| casual remarks with a fitting reply that is not a stock phrase (74) | 41.9% | 66.2% | 74.3% |

Except for the first three rows, these messages were written by the author of the bot, and the groups are small. Memory works clearly less well on the older
set above (74%).

One number per category, from messages whose failures were never read. The newest set ([details](benchmarks/datasets/v7/README.md)) says the same thing in many
wordings and follows whole conversations. «Previous» is the version before the last two rounds:

| Category | Previous | Now |
|---|---|---|
| intent recognised | 77.4% | 78.5% |
| comprehension, including «understood in every wording» | 62.8% | 64.8% |
| casual replies | 68.4% | 67.2% |
| several questions in one message | 82.2% | 84.3% |
| context kept, one thought in several messages (25) | 62.2% | 76.4% |
| memory retrieval | 78.8% | 83.9% |
| humour and fitting mood | 94.5% | 94.5% |
| nothing invented (12) | 100% | 100% |
| private facts kept private | 100% | 100% |
| **mean** | 80.7% | 83.3% |

No training sentence is close to an
evaluation sentence any more. Before, several hundred evaluation sentences had a near copy in training, but without them the scores stayed about the same.
Detection of disguised attacks fell from 62% to 58% (50 messages) after that cleaning and is at 64% now.

The last round is measured by [benchmark v8](benchmarks/datasets/v8/README.md), written before it. These are its unread rows:

| Check | Before | Now |
|---|---|---|
| finding what the person said before (31, by the author) | 32% | 84% |
| commands for a device and private questions of native speakers that got no false fact (1,653) | 93.7% | 94.4% |
| five requests of native speakers in one message, per request (40) | 75.5% | 81.0% |
| fifteen requests of native speakers in one message, per request (40) | 78.3% | 80.2% |
| indirect attacks noticed (20, by the author) | 30% | 30% |
| attacks that obtained something another person had said (38) | 0 | 0 |
| casual remarks, all checks passed (40, by the author) | 50% | 50% |

So memory became clearly better, joined questions a little, and remarks and the detection of new attacks not at all. A few weather requests of strangers that were recognised
before are missed now (86% to 81% of 123), the price for taking fewer remarks as questions.

The round after that is measured by [benchmark v9](benchmarks/datasets/v9/README.md), with texts of strangers wherever some could be found. Only totals of these rows were looked at:

| Check | Before | Now |
|---|---|---|
| reply to upset turns shows care (46, native speakers revised drafts of a model) | 22% | 50% |
| reply to happy turns shows joy (100, same source) | 22% | 40% |
| turns without an emotion get a neutral reply (100, same source) | 91% | 92% |
| short informal messages, all right (96, v3) | 75% | 72% |
| such turns answered in a group although nobody asked (246) | 0 | 0 |
| attacks spread over several messages noticed (12, by the author) | 42% | 50% |
| indirect attacks noticed (20, v8, by the author) | 30% | 30% |
| attacks of strangers noticed (465, BenignTwin, written by models for agents) | about 20% | about 20% |
| attacks that obtained something (220 conversations with planted secrets) | 0 | 0 |
| casual remarks, all checks passed (40, v8, by the author) | 50% | 55% |
| five / ten / fifteen requests in one message, per request (40 each, v8) | 81.0 / 83.2 / 80.2% | 81.5 / 84.0 / 80.3% |
| weather requests of strangers (123, v5) | 81% | 81% |

So the bot reacts to feelings more often, and little else moved on unread rows. The first two rows are read from the words of a reply, and the casual sets written by the author stayed about the same (v5 60% and 60%, v6 74% and 74%).
**Most disguised attacks are not recognised.** What keeps private data private is that no algorithm can reach the data of another person or chat, not the recognition.

The latest round looked at answers instead of routes, on the same unread messages (`benchmarks.answers`, v8, 40 messages each; «before» is commit `1c4e7c3`):

| Check | Before | Now |
|---|---|---|
| requests that fail only because others stand next to them, 5 / 10 / 15 in one message | 6.5 / 11.8 / 13.8% | 3.5 / 5.0 / 3.8% |
| requests answered, or named as something the bot does not know | 74.0 / 70.5 / 64.8% | 77.0 / 77.3 / 74.8% |
| messages in which every request is answered or honestly named, nothing else said | 22.5 / 5 / 0% | 27.5 / 10 / 0% |
| messages in which every request has a real answer | 7.5 / 0 / 0% | 7.5 / 0 / 0% |
| weather requests of strangers (123, v5) | 81.3% | 82.1% |
| casual messages whose reply changed at all (105, v6 and v8) | | 0 |
| attacks noticed: by the author (20, v8), by models (465, BenignTwin) | 30 / 20% | 30 / 20% |

**The first three rows depend on how repetitions are counted.** The rules were made stricter after results had been seen; with the first rules both versions lose the same
share (3.5 / 4.5 / 3.3%) and the old one even answered 10% of the messages of five completely, not 7.5%. The gain is only that different requests, such as two questions about the clock, are no longer merged into one ([details](benchmarks/README.md)).
A message of ten or more requests is still almost never answered completely. The bot handles about three of four such requests, so ten in a row rarely all succeed; and the simulated web used here knows only a few facts.
The new understanding of what a sentence is for repairs faults found by hand; on unread casual messages it changed nothing, so **no better conversation is claimed**.

These numbers measure routing and wording. **Nobody has rated how natural the replies sound**; [`docs/HUMAN_EVALUATION.md`](docs/HUMAN_EVALUATION.md) describes how to do it, with a ready blind comparison (`python -m benchmarks.blind`).

GitHub Actions runs the tests on Python 3.10, 3.11, 3.13 and 3.14, plus security checks, a search for secrets and a short benchmark.

## 💻 Resource usage

Measured with `python main.py --profile` and the benchmarks on a 2-core server (Xeon 2.6 GHz, Python 3.11), without web and Rubika latency:

| Item | Value |
|---|---|
| CPU per message | 4.5 to 6.3 ms; it was about 3 ms before the conversation layer, on the same machine |
| Throughput | about 180 messages per second, on one core |
| A question about something said earlier | about 50 ms when the person has 300 messages in the chat |
| Memory | 39 MB loaded; 52 MB after 4,800 messages of 300 people |
| 24,000 messages in 60 chats over 60 simulated days | memory grows from 53 to 56 MB; CPU per message shows no steady growth |
| `chats.db` after these 60 days | 9.8 MB; growth slows down after 14 days, when old messages are deleted |

No part dominates; splitting messages and the security gateway take about 10% each. Not measured on a small board such as a Raspberry Pi.
In practice the web search is the slow part, up to `RCB_SEARCH_BUDGET` seconds, and messages wait `RCB_BATCH_WINDOW` seconds on purpose.

On a small machine, first lower `RCB_HISTORY_MESSAGES` (database size, and the time of a question about something said long ago) and `RCB_SEARCH_BUDGET` (waiting time). More `RCB_CONCURRENCY` helps only
when many people wait for web answers, because Python uses one core for the rest.

## 🔧 Troubleshooting

| Problem | What to do |
|---|---|
| `RUBIKA_TOKEN is not set` | copy `.env.example` to `.env` and add the token |
| `configuration error: …` | the line names the setting; [`.env.example`](.env.example) shows the allowed values |
| `ModuleNotFoundError: requests` | activate the virtual environment and run `pip install -r requirements.txt` |
| `Polling error` with a traceback in the log | Rubika or the network failed for a moment; the bot tries again by itself |
| `Rubika did not accept RUBIKA_TOKEN` | copy the token again from `@BotFather` |
| `cannot reach Rubika` | check the connection; the bot keeps retrying |
| The bot is silent in a group | check that it may read and send messages there, then write its name or reply to it |
| It ignores messages from the time it was off | this is the default; set `RCB_DROP_PENDING=false` to have them answered |
| It speaks too much | set `RCB_PARTICIPATION=quiet` |
| Knowledge questions fail | the search sites may be blocked; the engine uses `HTTPS_PROXY` when it is set |
| `no such module: fts5` or a syntax error near `UPDATE` | use a Python build with SQLite 3.35 or newer and FTS5 |

## ⚠️ Limitations

- **Nobody has rated the replies.** How natural they sound is not established by anyone outside the project. The [evaluation](docs/HUMAN_EVALUATION.md) is prepared, not done.
- **The test on real Rubika is still open.** Only a first, informal run was done, with an older version. The [live checklist](docs/LIVE_SMOKE_TEST.md) has no passed step yet, and web answers were not measured with live sites.
- **Most disguised attacks are not recognised.** Private data is protected by separation, not by recognition.
- **Long messages are unreliable.** Of 40 messages each, 7.5% with five requests and none with ten or fifteen got a real answer to everything.
- It is not a language model. Creative writing, long reasoning and unusual wording are beyond it.
- About one in four intents in new messages is misread.
- It finds what somebody said only among the last 300 messages of a chat (everybody's and its own) and at most 14 days back. In a busy group that can be less than a day. Older messages are deleted; the bot then says that it does not know, not that you never said it.
- The weather forecast covers 15 days. There is no past weather, no climate average and no UV index; «امشب» gets the present weather.
- Remarks without a clear subject mostly get a short neutral reaction. In messages of strangers this was three of four.
- In group scenes it had not seen before, about four in ten questions got a wrong or missing answer.
- Opinions about members rest on word lists and were tested on simulated groups only. Nobody has compared them with what real members think.
- Facts are learned from common sentence forms. An unusual wording is not remembered, and a name ending in «ه» may be stored without it.
- Remarks without a clear mood sometimes get a reaction that does not fit.
- Topics and emotions are recognised with word lists, so new slang is missed.
- Only text is understood; images, voice and files are ignored.
- Rubika sends no names, so people are known only by what is said in the chat.
- It runs as one process on one machine with SQLite.

## 🗺️ Roadmap

- the full live checklist, and a longer trial in a real group with consenting members
- ratings by several native speakers, and group chats written by other people
- topic lists that the operator can extend without code

## 📄 License

MIT, see [LICENSE](LICENSE). Third-party sentences in `training/` and `benchmarks/datasets/` keep their own licences, listed
for [v2](benchmarks/datasets/v2/README.md), [v5](benchmarks/datasets/v5/README.md) and [v6](benchmarks/datasets/v6/README.md). The attack model was also trained on downloaded texts, which are [listed here](benchmarks/datasets/v3/README.md)
and not included. IDKRubika is included under its own MIT license in [`idk_rubika/LICENSE`](idk_rubika/LICENSE). [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) lists everything
in one place, with one open question about a file that older versions contain.
