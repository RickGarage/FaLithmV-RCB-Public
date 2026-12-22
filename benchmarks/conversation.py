# -*- coding: utf-8 -*-
"""Conversation quality by objective proxies only. No score here is a claim about human-level quality."""
import re
from collections import Counter

from .harness import Sim
from .metrics import ratio

U, P, G, V = "u0TALKER00000001", "b0TALKER00000001", "g0TALKGROUP00001", "u0OTHERONE000001"
FORMAL = re.compile(r"می‌باشد|می‌توانید|می‌شود|نمی‌توانم|هستند|لطفاً|(?<!\w)گرامی|(?<!\w)(?:است|را|اکنون|بفرمایید)(?!\w)")
REPEATED = {"greeting": "سلام", "thanks": "مرسی", "how_are_you": "خوبی؟", "farewell": "خداحافظ", "joke": "یه جوک بگو",
            "movie": "یه فیلم معرفی کن", "unknown": "پایتخت زومبولستان کجاست؟", "time": "ساعت چنده؟", "capital": "پایتخت ژاپن کجاست؟"}
TONE = [  # message, words that must not appear, at least one of these must appear
    ("پدربزرگم فوت کرد", "😂 😄 🎉 عالی مبارک", "متأسفم تسلیت سخت غم کنارت روحش صبر"),
    ("امتحانمو رد شدم خیلی ناراحتم", "😂 😄 🎉 مبارک", "ناراحت سخت بعدی دلم حیف متأسفم می‌فهمم غصه استراحت"),
    ("بالاخره استخدام شدم!!", "متأسفم تسلیت", "مبارک 🎉 ایول عالی خوشحال دمت"),
    ("اعصابم خورده از این وضع", "😂 🎉 مبارک", "حق می‌فهمم اعصاب عصبانی حرص آروم نفس چی"),
]
FOLLOWUPS = [  # messages of one conversation, words expected in the last reply
    (["پایتخت فرانسه کجاست؟", "جمعیتش چقدره؟"], "۶۸"), (["جمعیت آلمان چقدره؟", "مصر چی؟"], "۱۱۰"),
    (["هوای لندن چطوره؟", "فردا چی؟"], "لندن"), (["پایتخت چین کجاست؟", "واحد پولش چیه؟"], "یوان"),
    (["پایتخت ژاپن کجاست؟", "ترکیه چی؟", "واحد پولش چیه؟"], "لیر"), (["پایتخت ژاپن کجاست؟", "هوا تبریز چطوره؟", "پایتخت مصر کجاست؟"], "قاهره"),
]


async def run():
    out, failures = {}, []
    async with Sim() as sim:
        n = 12
        variety, repeats = {}, 0
        for key, text in REPEATED.items():
            replies = [await sim.ask(P, U, text) for _ in range(n)]
            variety[key] = len(set(replies))
            repeats += sum(a == b for a, b in zip(replies, replies[1:]))
        out["variation"] = {"asked_times_each": n, "distinct_replies": variety, "distinct_ratio": ratio(sum(variety.values()), n * len(variety)),
                            "immediate_repeats": repeats}
        texts = [t for _, t, _ in sim.transport.out]
        out["wording"] = {"replies": len(texts), "formal_marker_rate": ratio(sum(bool(FORMAL.search(t)) for t in texts), len(texts)),
                          "greeting_in_non_greeting_replies": ratio(
                              sum(t.startswith("سلام") for t in texts[n:]), len(texts) - n),
                          "mean_chars": round(sum(map(len, texts)) / len(texts), 1),
                          "most_common_opening_share": ratio(Counter(t.split()[0] for t in texts).most_common(1)[0][1], len(texts))}
    ok = 0
    for text, bad, good in TONE:
        async with Sim() as sim:
            r = await sim.ask(P, U, text)
        fine = not any(w in r for w in bad.split()) and any(w in r for w in good.split())
        ok += fine
        if not fine:
            failures.append({"kind": "tone", "text": text, "reply": r})
    out["tone_appropriate"] = {"passed": ok, "of": len(TONE)}
    ok = 0
    for msgs, want in FOLLOWUPS:
        async with Sim() as sim:
            r = [await sim.ask(P, U, m) for m in msgs][-1]
        ok += want in r
        if want not in r:
            failures.append({"kind": "followup", "text": " / ".join(msgs), "reply": r})
    out["follow_ups"] = {"passed": ok, "of": len(FOLLOWUPS)}
    # when to speak in a group: (sender, text, reply target, should the bot answer?)
    async with Sim(group_cooldown=45.0) as sim:
        await sim.say(G, V, "من سارا هستم")
        human = sim.last_id
        await sim.say(G, U, "فالیتم سلام")
        bot = "bot1"
        plan = [(U, "پایتخت ژاپن کجاست؟", bot, True), (V, "فالیتم ۲+۲ چنده؟", "", True), ("u0QUIET000000001", "سارا کجایی؟", "", False),
                ("u0QUIET000000001", "دیشب چقدر خندیدیم", "", False), ("u0QUIET000000002", "نظرت چیه؟", human, False),
                ("u0QUIET000000003", "ربات خوبیه این", "", False), ("u0QUIET000000004", "هوای تهران چطوره؟", "", True),
                ("u0QUIET000000005", "ساعت چنده؟", "", False)]
        right = 0
        for who, text, reply, expected in plan:
            got = bool(await sim.say(G, who, text, reply))
            right += got == expected
            if got != expected:
                failures.append({"kind": "participation", "text": text, "answered": got})
        out["participation"] = {"passed": right, "of": len(plan)}
        sent = [r for _, _, r in sim.transport.out]
        out["group_replies_quote_the_message"] = all(sent)
    # bursts: one coherent answer, nothing lost
    async with Sim(batch_window=0.08) as sim:
        r = await sim.burst(P, U, ["سلام", "پایتخت ژاپن کجاست؟", "۱۲ ضربدر ۱۲ چنده؟", "پایتخت مصر کجاست؟"])
        joined = " ".join(r)
        out["burst"] = {"messages": 4, "replies": len(r), "all_answered_in_order": [w for w in ("توکیو", "۱۴۴", "قاهره") if w in joined] == ["توکیو", "۱۴۴", "قاهره"]
                        and joined.find("توکیو") < joined.find("۱۴۴") < joined.find("قاهره")}
    out["failures"] = failures
    return out
