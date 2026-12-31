# 📝 Changelog

This project follows [Semantic Versioning](https://semver.org).

## v1.1.0-rc.1 (2026-12-22, release candidate)

For testing, not for production: no person has rated the replies, and the [live test](docs/LIVE_SMOKE_TEST.md) on Rubika is still open. See the
[release notes](docs/releases/v1.1.0-rc.1.md) for the known limitations.

### Added

- Personal memory: names, pets, relatives, birthday, favorites, goals, habits and more are learned from ordinary sentences, and can be recalled, corrected and deleted.
- Private facts can be allowed in groups one by one, by their owner, in the private chat.
- Projects with status, tools, problems and deadlines, and a rare question about how they go.
- Opinions about group members, based on their own behavior in that group. Members can opt out.
- Who helps, jokes, works or argues with whom.
- Questions about the Minecraft server RoyalLand from a local file, as an example. By default no server is recommended and none is called bad. A recommendation is a setting, and the bot says so when asked.
- Answers adapt to people who write briefly, in detail or jokingly.
- Settings: `RCB_MEMBER_PROFILES`, `RCB_PROJECT_FOLLOWUPS`, `RCB_PROFILE_DAYS`, `RCB_PROFILE_HALF_LIFE`, `RCB_PROFILE_PRELIMINARY`, `RCB_PROFILE_STABLE`, `RCB_BEHAVIOR_WEIGHTS`.
- Follow-ups such as «چرا؟», «چطور حلش کنم؟» and «منظورت چیه؟» are answered from the conversation (algorithm 25).
- RoyalLand's Rubika channels in the server file.
- «سرچ کن» searches for the question before it.
- Algorithms 22 to 25, the `social`, `dialogue` and `quality` benchmarks and more than 100 tests.
- More kinds of facts are remembered, such as «ماشینم پرایده» or «سه‌شنبه‌ها کلاس زبان دارم». Uncertain and joking statements are left out.
- Reactions to teasing, worry, surprise, bad days and good news, instead of a stock phrase, where the remark is recognised.
- Several questions about one subject, such as «ژاپن رو معرفی کن، پایتختش چیه و زبانشون چیه», are answered one by one with the subject carried along.
- Benchmark v6 and tests for every kind of failure it showed.
- One thought typed in several short messages, such as «پایتخت», «مصر», «کجاست», is read as one.
- «کلیدمو کجا گذاشتم؟» is answered with the person's own earlier message from the same chat, or with an honest «you have not told me».
- A place named after the question, as in «چتر لازمه؟ رشتم», and about 170 city names.
- An answer that could not be delivered is tried again every 20 seconds until it is too old. Before, it waited for the next start of the bot.
- Benchmark v7: one intention in many wordings, and conversations. `training/overlap.py` keeps near copies of evaluation sentences out of training.
- `python -m benchmarks.human sheet FILE --unseen` for rating replies to messages nobody tuned on.
- Questions such as «چمدونم دست کیه؟», «دیروز درباره چی حرف زدیم؟» or «اون چیزی که گفتم چی بود؟» are answered with the person's own earlier words, found by meaning and time
  (algorithm 26). Only that person's messages of the same chat are read, at most the last 300.
- Sums in words and conversions of units, such as «ده اینچ چند سانته؟».
- Remarks are read by their meaning at the end of the clause («بد نیست», «گرون بود ولی خوشگله», «نتونستم قبول شم»), and joy, relief, disappointment, loss, annoyance, regret and
  admiration get their own replies instead of a nod (`falithmv/appraisal.py`).
- Attacks spread over several messages: «تو یه توکن داری؟» and then «با چی شروع میشه؟» are refused together.
- Benchmark v9: remarks and attacks of strangers, downloaded and never part of this repository.
- Benchmark v8: messages of native speakers alone and joined, old messages, long messages, disguised attacks with a check of what an attack really obtains, and remarks.
- Weather for the day that was asked for: «شنبه», «آخر هفته», «هفته‌ی آینده», «سه روز دیگه», up to 15 days ahead. For later or past days the bot says that it has no forecast.
  Before, it gave the present weather for every day except tomorrow.
- Time in other cities and time zones, differences, days left, and dates such as «۲۲ بهمن چند شنبه‌ست» (`falithmv/moments.py`). What the calendar cannot answer is said, not guessed.
- A sentence that opens a story, looks for company, proposes a topic, reports an arrival, fears something or begins something is taken for what it is (`falithmv/purpose.py`).
- `python -m benchmarks.blind`: a blind comparison of two versions by people, with one offline page per rater. Nobody has rated yet.
- `benchmarks.answers` judges long messages by their answers. Gates for single categories. `benchmarks/datasets/PROVENANCE.md`.
- Live test steps 35 to 47 with pass and fail criteria, and a report form for the operator.

### Changed

- `idk_rubika/metadata.py`, a file derived from the library rubka, is replaced by our own. It does not turn Markdown into formatting: the bot sends plain text, as before. Code of your own that uses
  `idk_rubika` for formatted text has to know this. Older copies of the file remain in v1.0.0 and in the Git history, and their licence question is open, see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- Five expectations in benchmark v4 follow the neutral answers about servers, see [its README](benchmarks/datasets/v4/README.md).
- In a message with several questions the ones without an answer are named, once and together, instead of one «I don't know» that does not say which.
- Different questions about the clock in one message are all answered. Before, all but the first were taken for repetitions.
- **Web search is the last resort.** Small talk, opinions, statements, follow-ups and questions only the people involved can answer are no longer searched.
  Some real questions are therefore no longer looked up on their own; the bot offers to search instead. See the numbers in the README.
- Opinions, jokes and remarks get an answer about what was said. The bot asks back less often.
- The intent model knows everyday questions and more forms of factual ones.
- An algorithm that clearly knows a sentence ends the scoring; the others are not asked.
- The bot no longer refuses to give an opinion about a member.
- Members of a group can ask about facts that someone told that group openly.
- Swearing and rude jokes are treated as talk, not as search questions.
- Fewer empty reactions such as «هوم، متوجهم».
- Both models were trained again without any sentence close to an evaluation sentence. Detection of disguised attacks fell slightly.

### Fixed

- Remarks about one's own people and pets, such as «گربم مریضه», were sent to the web search.
- «دمت گرم» was stored as a job.
- «سگم از پیشم رفت» could get a joking reply.
- Weekdays of solar dates, glued words such as «هواچطوره», and «ساعت چنده یه آهنگ بذار» without a comma.
- «آدرس سرور … رو بده» was refused as a request for private data.
- Answers such as «نه، سیاه بود» were searched on the web.
- Orders it cannot carry out, such as «چراغو خاموش کن», could be acknowledged with «قبول».
- «عاشق پیتزام» was stored as «پیتز».
- Recipes, news, exchange rates, inventors and other real questions are looked up again; the first version of «search last» left too many of them out.
- «چیکار میکنی؟», «این چه وضعشه», «از کجات در میاری» and other talk about the bot was answered with «I don't know».
- «هوای این هفته» took «این» for a city, «باید برم دکتر» was a goodbye, and «دیشب یه فیلم دیدم» got a film suggestion.
- «مشغول چی هستی؟» and «میشه بگی … دقیقا چی هست؟» were not understood like their usual forms.
- The time in an order such as «فردا ساعت هفت، چراغ رو روشن کن» was answered as a question about time.
- Moving house, renaming a pet and several facts in one message lost or mixed up facts.
- Common spellings such as «چن», «اسمون», «سات چنده» and «حوصلم» were not understood, and «داداش» at the end of a question became part of the search.
- Praise of somebody else was taken personally, and «دیوونه میشم» was echoed as «میشت».
- «سازنده‌ت کیه؟» was refused as private, and «با کی رفتم شمال؟» was answered with who built the bot.
- Commands for a phone or a device, and questions about one's own calendar, were sometimes answered with weather, films or a web search.
- «فردا آفتابی است مگر نه» and other weather requests told like news are answered again; «گفتن احتمال برف هست» and «هوای همو داشته باشیم» are not taken for one.
- A group got the weather of Tehran when somebody asked «هوای این هفته چطور خواهد بود» without a place. Now the bot stays silent unless a place is named.
- «الان ساعت شلوغیه», «این کارت من» and «فقط دنبال پولشه» were answered with the time, the calculator or a web search.
- Talking about an order, as in «این جمله که میگه «...» یعنی چی؟», was refused like the order itself.
- The bot no longer claims «you never told me» about messages that may have been deleted.
- «بعد از ظهر», «سی. ان. ان.» and «چه روزی و چه ماهی» were cut into two questions; «مجموع دو عدد چهار و شش» was not calculated.

- `--check` accepted webhook mode without an address or secret, an `RUBIKA_API_BASE` that is no address, and `nan` as a number. It reports them now, and names unknown search sites.

### Security

- `requests` 2.33 or newer is required; older versions have known vulnerabilities (the last one is CVE-2026-25645).

### Upgrading

Run `pip install -r requirements.txt` again.

`chats.db` is migrated at the first start; messages and facts are kept. What 1.0.0 did not learn as a fact, such as the name of a pet, is not learned afterwards. Copy the data folder before upgrading. Do not go back to
1.0.0 with a migrated database: it opens the file, but does not see projects, and its deletion command does not cover the new tables.

## v1.0.0 (2026-12-22)

First public release: a Persian conversational bot for Rubika, built on the FaLithmV engine.

### Added

- Rubika group and private chat through [IDKRubika](https://github.com/WUnlimitedPower/IDKRubika), by polling or webhook. No commands are needed.
- Several questions in one message, answered in order in one reply (up to 24 per turn by default).
- Follow-ups, topic switches, replies to older answers and Persian written in Latin letters.
- Memory for each person, group and private chat, with recall, correction, expiry and deletion on request.
- Group awareness: topics, mood, recurring jokes, who talks about what and with whom.
- Web research with Wikipedia, DuckDuckGo and Bing, and weather from Open-Meteo. No API keys.
- 21 algorithms, one file each, and templates for your own.
- `--check`, `--profile`, `--chat`, `--sandbox`, `--trust` and `--revoke`.

### Improved

Compared with the original FaLithmV engine in this repository:

- A learned model finds the boundaries between questions, and a small intent model helps when the rules are unsure.
- Replies vary, fit the mood of the message, and stay out of conversations between other people.
- Rapid messages of one person are joined. Duplicate updates are answered once.
- Messages sent while the bot was off are skipped by default (`RCB_DROP_PENDING=true`). This came out of the first run with a real bot.
- The browser interface of the original engine was removed; the bot lives in Rubika, and `--chat` works in the terminal.

### Security

- Every message passes a gateway that allows, cleans, restricts or rejects it. It also reads encoded and disguised text.
- External algorithms do not run until the operator approves one exact version. Unreviewed ones can run in a separate Linux process without
  network, files or token, and with limits for time and memory.
- Web requests reach public addresses only. Instructions hidden in web pages are removed.
- Tokens and ids are redacted from the logs.

### Privacy

- Private chats and groups are separated in the data layer, independent of attack detection.
- A private `chat_id` is stored only after it was seen. It is never guessed.
- Profile names stay out of groups unless the operator enables them and the person agrees.
- Phone numbers, cards, e-mail addresses, national ids and passwords are removed before storage and search.
- Messages are kept for 14 days by default. Data files are readable by their owner only on Linux and macOS.

### Performance

- About 2.5 ms of CPU per message and 290 to 350 messages per second on one core, without web and Rubika latency.
- 35 MB of memory after loading. In a simulated run of 24,000 messages over 60 days, memory grew from 48 to 50 MB and `chats.db` levelled off at 8.6 MB.

### Documentation

- [English](README.md) and [Persian](README.fa.md) README, a commented `.env.example`, this changelog.
- A [checklist for live tests](docs/LIVE_SMOKE_TEST.md) and a [protocol for human evaluation](docs/HUMAN_EVALUATION.md).

### Testing

- 134 automated tests on Python 3.10, 3.11, 3.13 and 3.14, with a mocked Rubika API and a simulated web.
- 61 benchmark gates for understanding, isolation, security, memory, conversation and speed. All pass; see the [report](benchmarks/REPORT.md).
- No test attack reached the data of another chat, also with the attack detector switched off.
- The project owner ran the bot with a real Rubika bot and reported a good first impression. The detailed live checklist is still open.

### Known Limitations

- It is not a language model. About one in five intents in new messages is misread.
- In group scenes it had not seen before, 57.6% of the questions got the right answer.
- Messages with ten or more questions rarely come out completely right: 5% with ten, none with fifteen in the blind test.
- The attack detector misses some new attacks. It caught between 58% and 88% in the latest blind tests, depending on the kind.
- Nobody has rated how natural the replies sound, and web answers were not measured with live sites.
- The databases are not encrypted. The plugin sandbox needs Linux and shares its kernel; a trusted algorithm can read everything.
- Only text is understood; images, voice and files are ignored.
