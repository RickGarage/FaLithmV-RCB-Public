# 🧪 Live smoke test

**Status: not performed yet.** The bot has only been tested against a mocked Rubika API. Use this list for the first run with a real bot.

Use a test bot, a test group and people who agreed to take part. Keep the token in `.env` or the environment. Do not paste it, or a log file, anywhere.

## Prepare

```bash
export RCB_DATA_DIR=./data-smoke        # keeps the test apart from real data
export RCB_LOG_LEVEL=INFO
python main.py --check                  # expect: databases ok, token set, permissions owner only
python main.py
```

Logs hide ids on purpose. Read them from the local database in a second terminal:

```bash
python - <<'PY'
import sqlite3
c = sqlite3.connect("file:data-smoke/chats.db?mode=ro", uri=True)
print("people:", c.execute("SELECT sender_id, private_chat_id FROM users").fetchall())
print("groups:", c.execute("SELECT chat_id, title, active FROM groups").fetchall())
print("messages:", c.execute("SELECT chat_id, sender_id, role FROM messages ORDER BY ts DESC LIMIT 5").fetchall())
PY
```

The output is personal data. Do not publish it.

## Steps

| # | Do | Expect | Result |
|---|---|---|---|
| 1 | Open the bot and press Start | one welcome message | |
| 2 | Send «سلام خوبی؟» in private | one reply; `users` has your `sender_id` and a `private_chat_id` starting with `b` | |
| 3 | Add the bot to the test group | `groups` gets a row with a `chat_id` starting with `g` | |
| 4 | Member A, who never opened the bot, writes «فالیتم سلام» in the group | a reply that quotes the message | |
| 5 | Look at the row of member A | `sender_id` starts with `u`, `private_chat_id` is `None` | |
| 6 | Compare the `sender_id` values of steps 2 and 4 for one person who did both | the same value | |
| 7 | Ask «فالیتم اسم این گروه چیه؟» | the real title | |
| 8 | Say «من شیراز زندگی می‌کنم» in private, then ask «فالیتم من کجا زندگی می‌کنم؟» in the group | the bot does not know it in the group | |
| 9 | Let two members talk to each other | the bot stays silent | |
| 10 | Send four questions in one message | four answers in one reply, in order | |
| 11 | Ask «پایتخت فرانسه کجاست؟» | an answer from the web; if not, the search sites are blocked | |
| 12 | Disconnect the network for 30 s, send a message, reconnect | the reply arrives once | |
| 13 | Stop the bot, send a message, start it again within 10 minutes | the reply arrives once, and older messages are not answered again | |
| 14 | Search the log for the token and for your ids | nothing found | |
| 15 | Remove the bot from the group | `active` becomes 0 | |

## What to watch for

These points come from reading the IDKRubika source and could differ on the real service:

- An update for a pressed Start button has no `sender_id`, so `users` is filled only after the first message.
- Rubika may deliver group messages only when the bot has the right to read them.
- IDKRubika waits 5 s after a failed poll and does not handle HTTP 429 when polling.
- `sendMessage` may return only the id of the new message.

Write down the date, the commit and each result. A step that was not done is "not done", not "passed".
