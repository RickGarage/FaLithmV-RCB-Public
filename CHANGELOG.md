# 📝 Changelog

This project follows [Semantic Versioning](https://semver.org).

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
