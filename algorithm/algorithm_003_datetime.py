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
_DAY = re.compile(r"چندم|تاریخ|روز|شنبه|جمعه|شب(?! ?بخیر)|ماه|سال|تقویم")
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
        """فقط وقتی واقعاً ساعت یا روز پرسیده شده؛ «نوروز چند روز دیگه است» را بلد نیستیم."""
        return bool(_CLOCK.search(ctx.flat) or _DAY.search(ctx.flat))

    @staticmethod
    def _day(now, t):
        """(روزِ خواسته‌شده، نامِ آن) برای «فردا»، «سه روز دیگه» و «جمعه‌ی بعد»؛ پیش‌فرض امروز."""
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
