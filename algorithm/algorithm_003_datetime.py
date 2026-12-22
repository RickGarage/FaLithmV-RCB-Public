# -*- coding: utf-8 -*-
"""Algorithm(3): ساعت و تاریخ (شمسی + میلادی) به وقت تهران — بدون نیاز به اینترنت"""
import re
from datetime import datetime, timedelta, timezone
from falithmv.base import BaseAlgorithm, Result

TEHRAN = timezone(timedelta(hours=3, minutes=30))     # از ۱۴۰۱ ساعت تابستانی لغو شده
MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
          "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]
GMONTHS = ["ژانویه", "فوریه", "مارس", "آوریل", "مه", "ژوئن", "ژوئیه", "اوت",
           "سپتامبر", "اکتبر", "نوامبر", "دسامبر"]
WEEKDAYS = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]

_TIME = re.compile(r"ساعت(?:ت|ش)?\b.*\bچند\b|چه ساعتی|ساعت (الان|اکنون)")
_DATE = re.compile(r"تاریخ (شمسی |میلادی )?(امروز|الان|اکنون)|امروز (چندم|چه روزی|چه تاریخی|چند شنبه)|"
                   r"(چه روزی|چندم|چند شنبه) (است|هست)")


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
    description = "ساعت و تاریخ امروز"
    priority = 15

    def match(self, ctx):
        t = ctx.flat
        return 0.9 if (_TIME.search(t) or _DATE.search(t)) else 0.0

    def run(self, ctx):
        now = datetime.now(TEHRAN)
        jy, jm, jd = to_jalali(now.year, now.month, now.day)
        t = ctx.flat
        want_time, want_date = bool(_TIME.search(t)), bool(_DATE.search(t))
        parts = []
        if want_date:
            parts.append(ctx.say("date", w=WEEKDAYS[now.weekday()], j=f"{jd} {MONTHS[jm - 1]} {jy}",
                                 g=f"{now.day} {GMONTHS[now.month - 1]} {now.year}", default=f"امروز {WEEKDAYS[now.weekday()]} {jd} {MONTHS[jm - 1]} {jy} شمسی "
                         f"({now.day} {GMONTHS[now.month - 1]} {now.year} میلادی) است."))
        if want_time:
            parts.append(ctx.say("time", f"ساعت اکنون {now:%H:%M} به وقت تهران است.", t=f"{now:%H:%M}"))
        return Result(" ".join(parts), data={"key": f"clock:{want_time}:{want_date}", "iso": now.isoformat(timespec="seconds"),
                                              "jalali": [jy, jm, jd]})
