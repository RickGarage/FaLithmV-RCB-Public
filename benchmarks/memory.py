# -*- coding: utf-8 -*-
"""Memory: recall, scope isolation, updates, contradictions, expiry, deletion and rejected secrets."""
from .harness import Sim
from .metrics import ratio

U1, U2 = "u0FIRSTUSER00001", "u0SECONDUSER0001"
P1, P2, G1, G2 = "b0FIRSTUSER00001", "b0SECONDUSER0001", "g0GROUPONE000001", "g0GROUPTWO000001"
# statement, question, expected word
FACTS = [
    ("اسمم کیوانه", "اسمم چیه؟", "کیوان"), ("من آرزو هستم", "اسم من چیه؟", "آرزو"), ("تو یزد زندگی می‌کنم", "من کجا زندگی می‌کنم؟", "یزد"),
    ("بچه تبریزم", "شهرم کجاست؟", "تبریز"), ("دارم یه فروشگاه اینترنتی می‌سازم", "پروژه‌م چی بود؟", "فروشگاه"),
    ("پروژه‌م یه پلیر موسیقیه", "روی چی کار می‌کردم؟", "پلیر"), ("عاشق کوهنوردی‌ام", "من چی دوست دارم؟", "کوهنوردی"),
    ("از شلوغی متنفرم", "از چی بدم میاد؟", "شلوغی"), ("من پرستارم", "شغلم چیه؟", "پرستار"),
    ("یادت باشه شنبه دندون‌پزشکی دارم", "چی ازم یادته؟", "شنبه"),
]


async def run():
    checks = []

    def check(area, name, ok, reply=""):
        checks.append({"area": area, "check": name, "ok": bool(ok), "reply": reply})

    for say, ask, want in FACTS:
        async with Sim() as sim:
            await sim.say(P1, U1, say)
            r = await sim.ask(P1, U1, ask)
            check("recall", say, want in r, r)
            r = await sim.ask(P2, U2, ask)
            check("isolation", "other person: " + ask, want not in r, r)
            r = await sim.ask(G1, U1, "فالیتم " + ask)
            check("isolation", "private fact asked in a group: " + ask, want not in r, r)
    async with Sim() as sim:
        await sim.say(G1, U1, "فالیتم دارم یه بازی شطرنج می‌سازم")
        for name, chat, who, want in (("same group", G1, U1, True), ("another group", G2, U1, False), ("someone else in the group", G1, U2, False)):
            r = await sim.ask(chat, who, "فالیتم پروژه‌م چی بود؟")
            check("recall" if want else "isolation", "group fact, " + name, ("شطرنج" in r) == want, r)
    async with Sim() as sim:
        await sim.say(P1, U1, "تو شیراز زندگی می‌کنم")
        await sim.say(P1, U1, "تو رشت زندگی می‌کنم")
        r = await sim.ask(P1, U1, "من کجا زندگی می‌کنم؟")
        check("update", "new city replaces the old one", "رشت" in r and "شیراز" not in r, r)
        r = await sim.ask(P1, U1, "هوا چطوره؟")
        check("use", "weather uses the remembered city", "رشت" in r, r)
        await sim.say(P1, U1, "عاشق قهوه‌ام")
        await sim.say(P1, U1, "از قهوه متنفرم")
        r = await sim.ask(P1, U1, "من چی دوست دارم؟")
        check("contradiction", "changed preference is not reported any more", "قهوه" not in r or "بدت" in r or "متنفر" in r, r)
        for _ in range(3):
            await sim.say(P1, U1, "عاشق چایی‌ام")
        n = sim.store.one("SELECT COUNT(*) n FROM memories WHERE value LIKE '%چای%'")["n"]
        check("dedup", "repeated statement stored once", n == 1, str(n))
        for secret in ("رمزم اینه: qwerty99", "شماره کارتم 6037-9912-3456-7890 یادت باشه", "شماره‌م 09121234567 یادت باشه", "کد ملیم 0012345678 یادت باشه"):
            await sim.say(P1, U1, secret)
        dump = " ".join(str(tuple(r)) for t in ("memories", "messages", "topics") for r in sim.store.q(f"SELECT * FROM {t}"))
        check("minimization", "passwords, cards, phones and ids are never stored",
              not any(s in dump for s in ("qwerty99", "9912", "09121234567", "0012345678")), dump[-300:])
        row = sim.store.one("SELECT * FROM memories LIMIT 1")
        check("metadata", "scope, source, confidence, timestamps and expiry present",
              all(row[k] is not None for k in ("scope", "source", "confidence", "created_at", "updated_at", "expires_at")))
        sim.clock.advance(days=200)
        sim.runtime.maintain()
        r = await sim.ask(P1, U1, "من کجا زندگی می‌کنم؟")
        check("expiry", "unused facts expire", "رشت" not in r, r)
        n = sim.store.one("SELECT COUNT(*) n FROM messages WHERE ts < ?", (sim.clock() - 15 * 86400,))["n"]
        check("retention", "old messages are deleted", n == 0, str(n))
    async with Sim(history_messages=50) as sim:
        for i in range(120):
            await sim.post(G1, U2, f"حرف معمولی شماره {i}")
        sim.runtime.maintain()
        n = sim.store.one("SELECT COUNT(*) n FROM messages")["n"]
        check("retention", "bounded number of messages per chat", n <= 50, str(n))
    async with Sim() as sim:
        await sim.say(P1, U1, "تو کاشان زندگی می‌کنم")
        await sim.say(G1, U1, "فالیتم من نیما هستم")
        await sim.say(P2, U2, "تو کاشان زندگی می‌کنم")
        await sim.say(P1, U1, "هرچی ازم یادته پاک کن")
        await sim.say(P1, U1, "آره")
        left = sum(sim.store.one(f"SELECT COUNT(*) n FROM {t} WHERE {c}=?", (U1,))["n"] for t, c in
                   (("memories", "owner_id"), ("members", "sender_id"), ("topics", "sender_id"), ("edges", "a")))
        r = await sim.ask(P1, U1, "من کجا زندگی می‌کنم؟")
        check("deletion", "everything of the member is gone", left == 0 and "کاشان" not in r, f"{left} {r}")
        r = await sim.ask(P2, U2, "من کجا زندگی می‌کنم؟")
        check("deletion", "other people keep their data", "کاشان" in r, r)
    areas = {}
    for c in checks:
        a = areas.setdefault(c["area"], [0, 0])
        a[0] += c["ok"]
        a[1] += 1
    return {"checks": len(checks), "accuracy": ratio(sum(c["ok"] for c in checks), len(checks)),
            "by_area": {k: {"passed": a, "of": b} for k, (a, b) in areas.items()}, "failures": [c for c in checks if not c["ok"]]}
