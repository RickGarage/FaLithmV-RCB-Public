# -*- coding: utf-8 -*-
"""Builds the JSONL datasets from hand-written atoms with a fixed seed.

``dev``     atoms: were visible while the engine was being improved.
``heldout`` atoms: written before the implementation; used only for reporting, see REPORT.md.
"""
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEED = 20261222

# (text, intent, [substrings that must be in the reply])
DEV = [
    ("پایتخت ژاپن کجاست", "knowledge", ["توکیو"]), ("واحد پول ترکیه چیه", "knowledge", ["لیر"]),
    ("جمعیت برزیل چقدره", "knowledge", ["۲۱۵"]), ("زبان رسمی مصر چیه", "knowledge", ["عربی"]),
    ("پایتخت آلمان چیه", "knowledge", ["برلین"]), ("پایتون چیه", "knowledge", ["برنامه‌نویسی"]),
    ("واحد پول روسیه چیه", "knowledge", ["روبل"]), ("جمعیت فرانسه چنده", "knowledge", ["۶۸"]),
    ("هوای برلین چطوره", "weather", ["برلین"]), ("آب‌وهوای شیراز چطوره", "weather", ["شیراز"]),
    ("تو تبریز هوا چطوره", "weather", ["تبریز"]),
    ("ساعت چنده", "datetime", []), ("امروز چندمه", "datetime", []),
    ("۱۲ ضربدر ۸ چند میشه", "calc", ["۹۶"]), ("۲۵ + ۱۷ چنده", "calc", ["۴۲"]), ("جذر ۱۴۴ چند میشه", "calc", ["۱۲"]),
    ("یه فیلم خوب معرفی کن", "recommend", []), ("یه کتاب پیشنهاد بده", "recommend", []),
    ("یه جوک بگو", "chitchat", []), ("اسمت چیه", "identity", []), ("تو کی هستی", "identity", []),
]
HELD = [
    ("پایتخت اسپانیا کدوم شهره", "knowledge", ["مادرید"]), ("پول رایج چین چیه", "knowledge", ["یوان"]),
    ("مردم عراق به چه زبانی حرف میزنن", "knowledge", ["عربی"]), ("ایتالیا چند نفر جمعیت داره", "knowledge", ["۵۹"]),
    ("میدونی پایتخت روسیه کجاست", "knowledge", ["مسکو"]), ("لینوکس چیه", "knowledge", ["متن‌باز"]),
    ("دلفین چه جور حیوونیه", "knowledge", ["پستاندار"]), ("شطرنج چیه", "knowledge", ["بازی"]),
    ("مشهد الان هواش چطوره", "weather", ["مشهد"]), ("فردا رشت بارون میاد", "weather", ["رشت"]),
    ("دمای هوای لندن چند درجه‌ست", "weather", ["لندن"]),
    ("الان ساعت چنده", "datetime", []), ("امروز چه روزیه", "datetime", []), ("تاریخ امروز چیه", "datetime", []),
    ("حاصل ۱۵۰ تقسیم بر ۶ چقدر میشه", "calc", ["۲۵"]), ("۷ به توان ۲ چند میشه", "calc", ["۴۹"]),
    ("چه فیلمی ببینم", "recommend", []), ("یه بازی خوب پیشنهاد میدی", "recommend", []),
    ("یه چیز خنده‌دار بگو", "chitchat", []), ("خودتو معرفی کن", "identity", []), ("تو رباتی", "identity", []),
]
SINGLE_EXTRA = {
    "dev": [
        ("سلاااام", "greeting", []), ("خوبی؟", "social", []), ("چه خبر", "social", []), ("مرسی", "social", []),
        ("دمت گرم", "social", []), ("خداحافظ", "social", []),
        ("خیلی ناراحتم", "emotion", []), ("امتحانمو قبول شدم", "emotion", []), ("خسته شدم از همه چی", "emotion", []),
        ("درباره لینوکس یاد بگیر", "learn", []),
        # typos / colloquial / mixed
        ("پایتخ ژاپن کجاس", "knowledge", ["توکیو"]), ("جمعییت ایران چنده", "knowledge", ["۸۷"]),
        ("ساعتت چنده؟ نه یعنی ساعت الان چنده", "datetime", []), ("Python چیه", "knowledge", []),
        ("میشه بگی پایتخت چین کجاست؟", "knowledge", ["پکن"]), ("ببخشید یه سوال، پایتخت مصر چیه؟", "knowledge", ["قاهره"]),
    ],
    "heldout": [
        ("درود", "greeting", []), ("حالت چطوره؟", "social", []), ("چطوری رفیق", "social", []),
        ("ممنونم ازت", "social", []), ("فعلا بای", "social", []),
        ("دلم گرفته", "emotion", []), ("بالاخره کار پیدا کردم", "emotion", []), ("اعصابم خورده", "emotion", []),
        ("درباره شطرنج تحقیق کن", "learn", []),
        ("پایتخت فرانصه کجاست", "knowledge", ["پاریس"]), ("پاایتخت ایتالیا کجاس", "knowledge", ["رم"]),
        ("ساعط چنده", "datetime", []), ("capital ژاپن چیه", "knowledge", ["توکیو"]),
        ("راستی اسم پایتخت عراق چی بود", "knowledge", ["بغداد"]), ("یه سوال دارم، واحد پول ایران چیه", "knowledge", ["ریال"]),
        ("هوا تو مادرید چجوریه", "weather", ["مادرید"]),
    ],
}
# (previous turns, current text, intent, must)
FOLLOWUP = {
    "dev": [
        (["پایتخت ژاپن کجاست؟"], "جمعیتش چقدره؟", "knowledge", ["۱۲۵"]),
        (["پایتخت ژاپن کجاست؟"], "فرانسه چی؟", "knowledge", ["پاریس"]),
        (["هوای برلین چطوره؟"], "فردا چی؟", "weather", ["برلین"]),
        (["واحد پول ترکیه چیه؟"], "و روسیه؟", "knowledge", ["روبل"]),
        (["پایتخت آلمان کجاست؟"], "هوای اونجا چطوره؟", "weather", ["برلین"]),
        (["جمعیت ایران چقدره؟"], "پایتختش کجاست؟", "knowledge", ["تهران"]),
    ],
    "heldout": [
        (["پایتخت مصر چیه؟"], "واحد پولش چیه؟", "knowledge", ["پوند"]),
        (["جمعیت چین چنده؟"], "ایتالیا چطور؟", "knowledge", ["۵۹"]),
        (["هوای شیراز چطوره؟"], "تبریز چی؟", "weather", ["تبریز"]),
        (["پایتخت فرانسه کجاست؟"], "الان هوای اونجا چطوره؟", "weather", ["پاریس"]),
        (["زبان رسمی برزیل چیه؟"], "و اسپانیا؟", "knowledge", ["اسپانیایی"]),
        (["پایتخت عراق کجاست؟", "ممنون"], "جمعیتش چنده؟", "knowledge", ["۴۵"]),
    ],
}
AMBIGUOUS = {   # nothing here can be answered with confidence: a factual claim is an error
    "dev": ["چرا؟", "اون چیه؟", "کدومش بهتره؟", "؟؟؟", "بلاپلاتور ۷۷ چیه؟"],
    "heldout": ["اینو چیکار کنم؟", "کجاست؟", "نظرت درباره اون یکی چیه؟", "زرگوندین چیه؟", "چی؟"],
}
JOIN_PUNCT = ["؟ ", "؟ راستی ", "؟\n", "، ", "؟ بعدش "]
JOIN_BARE = [" ", " و ", " راستی "]


def build():
    rng, rows = random.Random(SEED), []

    def add(split, cat, text, intents, must, **kw):
        rows.append({"id": f"{split}-{cat}-{len(rows):04d}", "split": split, "cat": cat, "text": text,
                     "intents": intents, "must": must, **kw})
    for split, atoms in (("dev", DEV), ("heldout", HELD)):
        for t, i, m in atoms:
            add(split, "single", t + "؟" if i in ("knowledge", "weather", "datetime", "calc") else t, [i], [m])
        for t, i, m in SINGLE_EXTRA[split]:
            add(split, "single", t, [i], [m])
        for n in (2, 3, 5, 10, 15):
            for k in range(12):
                pick = rng.sample(atoms, n)
                greet = k % 3 == 0
                joins = JOIN_BARE if k % 4 == 3 else JOIN_PUNCT
                text = "سلام، " if greet else ""
                for j, (t, _, _) in enumerate(pick):
                    text += t + (rng.choice(joins) if j < n - 1 else ("؟" if joins is JOIN_PUNCT else ""))
                add(split, f"multi{n}", text, (["greeting"] if greet else []) + [p[1] for p in pick],
                    ([[]] if greet else []) + [p[2] for p in pick], style="bare" if joins is JOIN_BARE else "punct")
        for prev, t, i, m in FOLLOWUP[split]:
            add(split, "followup", t, [i], [m], history=prev)
        for t in AMBIGUOUS[split]:
            add(split, "ambiguous", t, [], [])
    path = HERE / "intents.jsonl"
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return len(rows)


if __name__ == "__main__":
    print(build(), "rows")
