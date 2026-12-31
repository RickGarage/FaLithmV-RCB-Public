# -*- coding: utf-8 -*-
"""Algorithm(3): ساعت و تاریخ (شمسی + میلادی) به وقت تهران — بدون نیاز به اینترنت"""
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from falithmv.base import BaseAlgorithm, Result

TEHRAN = timezone(timedelta(hours=3, minutes=30))     # از ۱۴۰۱ ساعت تابستانی لغو شده
MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
          "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]
GMONTHS = ["ژانویه", "فوریه", "مارس", "آوریل", "مه", "ژوئن", "ژوئیه", "اوت",
           "سپتامبر", "اکتبر", "نوامبر", "دسامبر"]
WEEKDAYS = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]

_TIME = re.compile(r"ساعت(?:ت|ش)?\b.*\bچند\b|چه ساعتی|ساعت (الان|اکنون)")
_DATE = re.compile(r"تاریخ (شمسی |میلادی )?(امروز|الان|اکنون)|امروز (چندم|چه روزی|چه تاریخی|چند شنبه)|"
                   r"(چه روزی|چندم|چند شنبه) (است|هست)|(امروز|فردا|پس ?فردا|دیروز|پریروز|شنبه|جمعه) (چندم|چه روزی|چه تاریخی|چند ?شنبه)")
_CLOCK = re.compile(r"ساعت|زمان")
_DAY = re.compile(r"چندم|تاریخ|روز|شنبه|جمعه|شب(?! ?بخیر)|(?<![آ-ی])ماه(?!ی)|سال|تقویم")
_LASTS = re.compile(r"(?:\d+|یک|یه|دو|سه|چهار|پنج|شش|شیش|هفت|هشت|نه|ده|چند|نیم|کلی) ?(?:ساعته?|روزه?|ماهه?|ساله?|دقیقه|هفته)(?: \S+){0,2} (?:مونده|موند|طول|منتظر|معطل|گذشت|گذشته|خوابید|کار کرد|بیدار|بودم|هست|تموم)|(?:ساعته|روزه|ماهه|ساله|هفتهست)(?: |$)")
_BUSY_HOUR = re.compile(r"ساعت ?(?:های? ?)?(?:شلوغ|خلوت|بد|خوب|کار|ناهار|خواب|استراحت|پیک|اوج)\S*(?:یه|ه|ست|است)?$")
_SHIFT = [(re.compile(p), d) for p, d in ((r"پس ?فردا", 2), (r"فردا", 1), (r"پریروز", -2), (r"دیروز", -1))]
_IN_DAYS = re.compile(r"(\d{1,3}) روز (دیگر|بعد|پیش|قبل)")
_WEEKDAY = re.compile(r"(یک|دو|سه|چهار|پنج)? ?(شنبه|جمعه)")
_CITIES = {"لندن": "Europe/London", "پاریس": "Europe/Paris", "برلین": "Europe/Berlin", "استانبول": "Europe/Istanbul", "دبی": "Asia/Dubai",
           "نیویورک": "America/New_York", "توکیو": "Asia/Tokyo", "پکن": "Asia/Shanghai", "سیدنی": "Australia/Sydney", "مسکو": "Europe/Moscow",
           "تورنتو": "America/Toronto", "لس آنجلس": "America/Los_Angeles", "کابل": "Asia/Kabul", "بغداد": "Asia/Baghdad"}


def to_jalali(gy, gm, gd):
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    if gy > 1600:
        jy, gy = 979, gy - 1600
    else:
        jy, gy = 0, gy - 621
    gy2 = gy + 1 if gm > 2 else gy
    days = 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400 - 80 + gd + g_d_m[gm - 1]
    jy += 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm, jd = 1 + days // 31, 1 + days % 31
    else:
        jm, jd = 7 + (days - 186) // 30, 1 + (days - 186) % 30
    return jy, jm, jd


_ORDINAL = {"اول": 1, "یکم": 1, "دوم": 2, "سوم": 3, "چهارم": 4, "پنجم": 5, "ششم": 6, "شیشم": 6, "هفتم": 7, "هشتم": 8, "نهم": 9, "دهم": 10, "یازدهم": 11, "دوازدهم": 12, "سیزدهم": 13, "چهاردهم": 14, "پونزدهم": 15, "پانزدهم": 15,
            "شونزدهم": 16, "شانزدهم": 16, "هفدهم": 17, "هجدهم": 18, "نوزدهم": 19, "بیستم": 20, "سی ام": 30, "یک": 1, "دو": 2, "سه": 3, "چهار": 4, "پنج": 5, "شش": 6, "هفت": 7, "هشت": 8, "نه": 9, "ده": 10, "بیست": 20, "سی": 30}
_NAMED = re.compile(rf"(?<![آ-ی\d])(?:(?P<n>\d{{1,2}}) ?(?:ام|م)?|(?:(?P<t>بیست|سی) و )?(?P<o>{'|'.join(sorted(_ORDINAL, key=len, reverse=True))})) (?P<m>{'|'.join(MONTHS)})(?: ?ماه)?(?: (?:سال )?(?P<y>1[34]\d\d))?(?![آ-ی])")


def named_day(now, t):
    """The day «بیست و سوم خرداد» is, this year unless «سال بعد» or a year is said; None without such a date."""
    m = _NAMED.search(t)
    if not m:
        return None
    d = int(m.group("n")) if m.group("n") else {"بیست": 20, "سی": 30}.get(m.group("t"), 0) + _ORDINAL[m.group("o")]
    year = to_jalali(now.year, now.month, now.day)[0]
    year = int(m.group("y")) if m.group("y") else year + (1 if re.search(r"سال (?:بعد|دیگه|آینده)", t) else -1 if re.search(r"پارسال|سال (?:قبل|پیش|گذشته)", t) else 0)
    month = MONTHS.index(m.group("m")) + 1
    first = now.replace(year=year + 621, month=3, day=19)          # 1 Farvardin is one of the next days
    guess = first + timedelta(days=(month - 1) * 31 - max(0, month - 7) + d - 3)
    return next((x for x in (guess + timedelta(days=i) for i in range(8)) if tuple(to_jalali(x.year, x.month, x.day)) == (year, month, d)), None)


class DateTimeAlgo(BaseAlgorithm):
    number = 3
    name = "datetime"
    intent = "datetime"
    ceiling = 0.9
    description = "ساعت و تاریخ امروز"
    priority = 15

    def match(self, ctx):
        t = ctx.flat
        return 0.9 if (_TIME.search(t) or _DATE.search(t)) else 0.0

    def accepts(self, ctx):
        if ctx.kind == "statement" and (_LASTS.search(ctx.plain) or _BUSY_HOUR.search(ctx.plain)):
            return False                                             # «هنوز چهار ساعت مونده»: how long, not when
        """فقط وقتی واقعاً ساعت یا روز پرسیده شده؛ «نوروز چند روز دیگه است» را بلد نیستیم."""
        return bool(_CLOCK.search(ctx.flat) or _DAY.search(ctx.flat))

    @staticmethod
    def _day(now, t):
        """(روزِ خواسته‌شده، نامِ آن) برای «فردا»، «سه روز دیگه» و «جمعه‌ی بعد»؛ پیش‌فرض امروز."""
        day = named_day(now, t.replace("\u200c", " "))
        if day:
            return day, _NAMED.search(t.replace("\u200c", " ")).group().strip()
        for rx, d in _SHIFT:
            m = rx.search(t)
            if m:
                return now + timedelta(days=d), m.group()
        m = _IN_DAYS.search(t)
        if m:
            d = int(m.group(1))
            return now + timedelta(days=d if m.group(2) in ("دیگر", "بعد") else -d), m.group()
        m = _WEEKDAY.search(t)
        if m and not re.search(r"چند ?شنبه", t):
            name = "جمعه" if m.group(2) == "جمعه" else (m.group(1) or "") + "شنبه"
            target = [w.replace("\u200c", "") for w in WEEKDAYS].index(name)
            return now + timedelta(days=(target - now.weekday()) % 7 or 7), m.group().strip()
        return now, ""

    def _other_city(self, ctx, t):
        city = next((c for c in _CITIES if c in t), None)
        if not city:
            return None
        try:
            now = datetime.now(ZoneInfo(_CITIES[city]))
        except ZoneInfoNotFoundError:             # ویندوز بدون بسته‌ی tzdata
            return None
        return Result(ctx.say("time_city", f"ساعت {city} اکنون {now:%H:%M} است.", c=city, t=f"{now:%H:%M}"),
                      data={"key": f"clock:{city}", "iso": now.isoformat(timespec="seconds")})

    def run(self, ctx):
        now = datetime.now(TEHRAN)
        t = ctx.flat
        m = re.search(r"امروز (?:که )?((?:یک|دو|سه|چهار|پنج)?[\u200c ]?شنبه|جمعه)[\u200c ]?(?:است|هست|ه|س|ست|بود|نبود|نیست)?(?: ?(?:مگه|دیگه|یا نه|درسته))*[؟?!. ]*$", t)
        if m and not re.search(r"چند ?شنبه", t):                    # «مگه امروز جمعه نبود؟» asks for yes or no
            w = WEEKDAYS[now.weekday()]
            same = re.sub(r"[\u200c ]", "", m.group(1)) == re.sub(r"[\u200c ]", "", w)
            return Result(ctx.say("day_yes" if same else "day_no", f"{'بله' if same else 'نه'}، امروز {w} است.", w=w), data={"key": "clock:day", "iso": now.isoformat(timespec="seconds")})
        want_time, want_date = bool(_TIME.search(t)), bool(_DATE.search(t))
        if not (want_time or want_date):
            want_time = bool(_CLOCK.search(t)) and not re.search(r"روز|شنبه|جمعه", t)
            want_date = not want_time
        if want_time and not want_date:
            other = self._other_city(ctx, t)
            if other:
                return other
        day, label = self._day(now, t) if want_date else (now, "")
        jy, jm, jd = to_jalali(day.year, day.month, day.day)
        parts = []
        if want_date:
            w, j, g = WEEKDAYS[day.weekday()], f"{jd} {MONTHS[jm - 1]} {jy}", f"{day.day} {GMONTHS[day.month - 1]} {day.year}"
            if label:
                parts.append(ctx.say("date_other", f"{label} {w} {j} شمسی ({g} میلادی) است.", l=label, w=w, j=j, g=g))
            else:
                parts.append(ctx.say("date", f"امروز {w} {j} شمسی ({g} میلادی) است.", w=w, j=j, g=g))
        if want_time:
            parts.append(ctx.say("time", f"ساعت اکنون {now:%H:%M} به وقت تهران است.", t=f"{now:%H:%M}"))
        return Result(" ".join(parts), data={"key": f"clock:{want_time}:{want_date}:{label}", "iso": now.isoformat(timespec="seconds"),
                                              "jalali": [jy, jm, jd]})
