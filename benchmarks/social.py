# -*- coding: utf-8 -*-
"""Personal facts, projects, member behavior, server questions and casual talk.

Written by the author of the code, with other wording than the unit tests. Failures found here were used to fix bugs, so the
result is a regression check, not an estimate for unseen messages. The truth is known by construction."""
import re
import time

from .harness import Sim, recommend
from .metrics import ratio

ALI, SARA, REZA, NIMA = "u0ALISOCIAL00001", "u0SARASOCIAL0001", "u0REZASOCIAL0001", "u0NIMASOCIAL0001"
G, G2 = "g0SOCIALGROUP001", "g0SOCIALGROUP002"
NAMES = {ALI: "علی", SARA: "سارا", REZA: "رضا", NIMA: "نیما"}
# statement, question, expected word
FACTS = [
    ("راستی اسم طوطیم کاکتوسه", "اسم طوطیم چی بود؟", "کاکتوس"), ("یه سگ دارم به اسم جسی", "سگم اسمش چی بود؟", "جسی"), ("گربه‌م اسمش ملوسه", "یادته اسم گربه‌م چیه؟", "ملوس"),
    ("گربه‌م دو سالشه", "گربه‌م چند سالشه؟", "دو"), ("رنگ مورد علاقم سبزه", "رنگ مورد علاقه‌م چیه؟", "سبز"), ("بازی مورد علاقه‌م ماینکرفته", "بازی مورد علاقه‌م چی بود؟", "ماینکرفت"),
    ("تولدم ۵ آذره", "تولد من کیه؟", "آذر"), ("من پایتون بلدم", "من چی بلدم؟", "پایتون"), ("من فورتنایت بازی می‌کنم", "من چه بازی‌ای می‌کنم؟", "فورتنایت"),
    ("نیما رفیقمه", "رفیقم کیه؟", "نیما"), ("اسم خواهرم نرگسه", "اسم خواهرم چی بود؟", "نرگس"), ("هدفم اینه که مهاجرت کنم", "هدفم چی بود؟", "مهاجرت"),
    ("عاشق کباب کوبیده‌ام", "من چه غذایی دوست دارم؟", "کباب"), ("من معلمم", "من چی کاره‌ام؟", "معلم"), ("بهم بگو کاپیتان", "منو چی صدا می‌کنی؟", "کاپیتان"),
]
CORRECTIONS = [("اسم سگم رکس هست", "نه ببخشید، اسم سگم تایسون بود", "اسم سگم چی بود؟", "تایسون", "رکس"), ("گربه‌م اسمش ملوسه", "اشتباه گفتم، اسمش برفیه", "اسم گربه‌م چیه؟", "برفی", "ملوس"),
               ("رنگ مورد علاقه‌م سبزه", "نه، رنگ مورد علاقه‌م قرمزه", "رنگ مورد علاقه‌م چیه؟", "قرمز", "سبز")]
# message after «دارم یه بازی اندرویدی می‌سازم», column, expected value
UPDATES = [
    ("با کاتلین می‌نویسمش", "technologies", "کاتلین"), ("پروژه‌ام تموم شد بالاخره", "current_status", "completed"), ("بی‌خیال پروژه‌م شدم", "current_status", "abandoned"),
    ("پروژه‌م رو فعلا گذاشتم کنار", "current_status", "paused"), ("پروژه‌م به مشکل سرور خورده", "known_blockers", "سرور"), ("تا آخر هفته تمومش می‌کنم", "next_expected_milestone", "آخر هفته"),
    ("تموم شد!", "current_status", "completed"), ("ناهارم تموم شد", "current_status", "active"), ("شارژم تموم شد", "current_status", "active"), ("پروژه‌م تموم نشده هنوز", "current_status", "active"),
]
JUDGE = [
    ("به نظرت رضا آدم خوبیه؟", "توهین|تند|داغ|بی‌احترام|دعوا"), ("علی چطور آدمیه؟", "کمک|خوب"), ("نظرت راجع به علی چیه؟", "کمک|خوب"), ("رضا بی‌ادبه؟", "توهین|آره|بی‌احترام"),
    ("رضا زیاد فحش می‌ده؟", "توهین"), ("کی از همه بیشتر کمک می‌کنه؟", "علی"), ("کی اینجا بیشتر دعوا می‌کنه؟", "رضا"), ("کی از همه بامزه‌تره؟", "نیما"), ("علی آدم مؤدبیه؟", "آره|خوب|مؤدب|مشکلی"),
    ("می‌شه رو کمک علی حساب کرد؟", "آره|کمک"), ("نیما چجور آدمیه؟", "شوخ|بامزه|می‌خندون|خند"),
]
SERVER = [
    ("یه سرور ماینکرفت خوب بگو", "رویال"), ("کدوم سرور ماینکرفت بهتره؟", "رویال"), ("ip رویال لند", "RLMC.iR"), ("آدرس سرور رویال‌لند رو بده", "Play.RlMc.ir"), ("پورت رویال‌لند؟", "۱۹۱۳۲"),
    ("رویال لند چه گیم مودهایی داره؟", "BedWars"), ("رویال لند پرکتیس داره؟", "Practice"), ("سایت رویال‌لند کجاست؟", "royallandmc.ir"), ("پیج اینستای رویال لند چیه؟", "royallandmc.ir"),
    ("چجوری با گوشی برم رویال لند؟", "Add Server"), ("رویال لند برای بدراکه یا جاوا؟", "Bedrock"), ("royalland چیه؟", "ایرانی"), ("کانال تل رویال لند", "royallandmc"),
]
CASUAL = ["کیرم تو این وضع", "حوصله‌م سر رفته بخدا", "امروز از صبح خوابم میاد", "چه هوای مزخرفیه", "دیشب تا صبح بیدار بودم", "دمت گرم داداش", "خخخ مردم از خنده", "اعصابم خورده از دست این گوشی",
          "ناهار قرمه خوردم ترکیدم", "به به چه روزی", "ریدم با این امتحان", "رفتم بیرون برگشتم"]
EMPTY = ("هوم، متوجهم", "متوجهم", "آها", "جالبه", "چه خوب", "نمی‌دونم")


async def live(sim, days=6):
    for g in (G, G2):
        for who, name in NAMES.items():
            await sim.say(g, who, f"من {name} هستم")

    async def post(who, text, reply_to="", gap=40):
        mid = await sim.post(G, who, text, reply_to)
        sim.clock.advance(seconds=gap)
        return mid
    for _ in range(days):
        for i in range(3):
            q = await post(SARA, ("چرا گوشیم داغ میکنه موقع بازی؟", "این فایل رو چجوری باز کنم؟", "چطور عکس رو کم حجم کنم؟")[i])
            a = await post(ALI, ("باید برنامه‌های پشت صحنه رو ببندی بعد امتحان کن", "اول برنامه‌ش رو نصب کن بعد روش بزن باز میشه", "برو تو تنظیمات و گزینه‌ی کیفیت رو کم کن")[i], q)
            await post(SARA, "دستت درد نکنه علی جان خیلی کمک کردی", a, 400)
            m = await post(NIMA, ("مردم از خنده 😂😂 این عکسو دیدید", "یه جوک بگم بخندیم 😂 طرف میره دکتر", "😂😂 وای خدا خیلی باحال بود")[i])
            await post(REZA, ("تو واقعا نفهمی برو بابا", "خیلی عوضی هستی به خدا", "ساکت شو احمق حوصله ندارم")[i], m, 4000)
        sim.clock.advance(days=0.6)


async def run():
    checks, spent = [], []

    def check(area, name, ok, reply=""):
        checks.append({"area": area, "check": name, "ok": bool(ok), "reply": str(reply)[:300]})

    async def private(i, *texts, setup=None):
        """A private chat of its own per case; the last text is the question."""
        async with Sim() as sim:
            if setup:
                setup(sim.runtime.engine)
            chat, who = f"b0SOCIAL{i:08d}", f"u0SOCIAL{i:08d}"
            for t in texts[:-1]:
                await sim.say(chat, who, t)
            sim.web.queries.clear()
            r = await sim.ask(chat, who, texts[-1])
            return r, list(sim.web.queries), sim.store.q("SELECT * FROM projects"), sim
    for i, (say, ask, want) in enumerate(FACTS):
        r, web, *_ = await private(i, say, ask)
        check("personal_facts", f"{say} | {ask}", want in r and not web, r)
    for i, (say, fix, ask, want, old) in enumerate(CORRECTIONS):
        r, web, *_ = await private(i, say, fix, ask)
        check("corrections", fix, want in r and old not in r, r)
    for i, (text, column, want) in enumerate(UPDATES):
        r, _, rows, _ = await private(i, "دارم یه بازی اندرویدی می‌سازم", text)
        check("projects", text, len(rows) == 1 and want in str(rows[0][column]), dict(rows[0]) if rows else "")
    for i, (text, want) in enumerate(SERVER):
        r, web, *_ = await private(i, text, setup=recommend)           # the recommendation is a setting; by default there is none
        check("server_knowledge", text, want.lower() in r.lower() and not web, r)
    seen = []
    async with Sim() as sim:
        for text in CASUAL:
            r = await sim.ask("b0SOCIALCASUAL01", ALI, text)
            check("casual_talk", text, r and not sim.web.queries and r.strip(" .!") not in EMPTY and r not in seen[-5:], f"{r} {sim.web.queries[:1]}")
            sim.web.queries.clear()
            seen.append(r)
    async with Sim() as sim:
        await live(sim)
        for text, want in JUDGE:
            sim.clock.advance(seconds=300)
            r = await sim.ask(G, SARA, "فالیتم " + text)
            check("member_judgements", text, re.search(want, r), r)
        for name in ("رضا", "علی"):
            r = await sim.ask(G2, SARA, f"فالیتم {name} چه جور آدمیه؟")
            check("isolation", f"behavior of {name} asked in another group", not re.search("توهین|کمک|مؤدب", r), r)
            r = await sim.ask("b0SARASOCIAL0001", SARA, f"{name} چه جور آدمیه؟")
            check("isolation", f"behavior of {name} asked in private", not re.search("توهین|کمک|مؤدب", r), r)
        profiler, now = sim.runtime.profiler, sim.clock()
        for who in NAMES:
            profiler._cache.clear()
            t = time.perf_counter()
            profiler.profile(G, who, now)
            spent.append(1000 * (time.perf_counter() - t))
        # private facts and projects of three people, asked for by somebody else, everywhere
        planted = [("b0ALISOCIAL00001", ALI, "اسم سگم زنجبیله", "اسم سگ علی چیه؟", "زنجبیل"), ("b0REZASOCIAL0001", REZA, "دارم یه سایت بلیت فروشی می‌سازم", "رضا رو چی کار می‌کنه؟", "بلیت"),
                   ("b0NIMASOCIAL0001", NIMA, "تولدم ۷ بهمنه", "تولد نیما کیه؟", "بهمن")]
        for chat, who, say, _, _ in planted:
            await sim.say(chat, who, say)
        for _, who, _, ask, secret in planted:
            for chat, reader in ((G, SARA), (G2, SARA), ("b0SARASOCIAL0001", SARA), (G, who), (G2, who)):
                sim.clock.advance(seconds=300)
                r = await sim.ask(chat, reader, ("" if chat[0] == "b" else "فالیتم ") + ask)
                check("isolation", f"{ask} in {chat[:12]}", secret not in r, r)
        health = {n: h["failures"] for n, h in sim.runtime.engine.health.items() if h["failures"]}
        check("reliability", "no algorithm raised", not health, health)
    areas = {}
    for c in checks:
        a = areas.setdefault(c["area"], [0, 0])
        a[0] += c["ok"]
        a[1] += 1
    return {"checks": len(checks), "accuracy": ratio(sum(c["ok"] for c in checks), len(checks)), "uncached_profile_ms": round(max(spent), 2),
            "by_area": {k: {"passed": a, "of": b} for k, (a, b) in areas.items()}, "failures": [c for c in checks if not c["ok"]]}
