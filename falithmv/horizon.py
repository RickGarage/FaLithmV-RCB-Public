# -*- coding: utf-8 -*-
"""Which days a question about the weather is about: «شنبه», «آخر هفته», «هفته‌ی آینده», «سه روز دیگه», «ماه بعد», «دیروز».

    meant(text, today) -> Span(first, last, name) or None when no day is said

Days are counted from today; the Persian week starts on Saturday and its weekend is Thursday and Friday. A span can lie beyond what a forecast
covers or in the past. That is for the caller to say: a present temperature is no answer to a question about next month.
"""
import re
from collections import namedtuple

from .fa_text import L, plain

Span = namedtuple("Span", "first last name")
FURTHEST = 15                                                  # Open-Meteo gives 16 days, today included
_B, _E = rf"(?<![{L}])", rf"(?![{L}])"
_NEXT = r"(?:آینده|بعد|بعدی|دیگه|دیگر|بعدش)"
_WEEK = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]          # as date.weekday() counts
_FROM_SATURDAY = 5
_NUMBERS = {"یک": 1, "یه": 1, "دو": 2, "سه": 3, "چهار": 4, "پنج": 5, "شش": 6, "شیش": 6, "هفت": 7, "هشت": 8, "نه": 9, "ده": 10}
_IN_DAYS = re.compile(rf"{_B}(?P<n>\d+|{'|'.join(_NUMBERS)}) (?P<u>روز|هفته) {_NEXT}{_E}")
_FOR_DAYS = re.compile(rf"{_B}(?P<n>\d+|{'|'.join(_NUMBERS)}|چند) روز {_NEXT}{_E}.*{_B}(?:روزهای|این){_E}|{_B}(?:این|روزهای) (?:چند روز|{_NEXT}){_E}|{_B}چند روز (?:آینده|بعد){_E}")
_DAY = re.compile(rf"{_B}(?P<d>(?:یک|دو|سه|چهار|پنج) ?شنبه|شنبه|جمعه)(?:ها)?(?: ?(?P<n>هفته (?:آینده|بعد|بعدی|دیگه)))?(?![{L}])")


def day_name(day):
    return _WEEK[day.weekday()]


def meant(text, today):
    t = plain(text).replace("\u200c", " ")
    of_week = (today.weekday() - _FROM_SATURDAY) % 7                                 # Saturday 0 … Friday 6
    left = 6 - of_week

    def found(rx):
        return re.search(rf"{_B}(?:{rx}){_E}", t)

    if found(r"دیروز|دیشب|پریروز|پریشب|هفته ?ی? (?:پیش|قبل|گذشته)|ماه (?:پیش|قبل|گذشته)|پارسال|\S+ روز (?:پیش|قبل)"):
        return Span(-1, -1, "")
    if found(rf"ماه (?:ی )?{_NEXT}|\S+ ماه {_NEXT}|سال {_NEXT}|(?:فصل|بهار|تابستون|تابستان|پاییز|زمستون|زمستان) {_NEXT}|این ماه|ماهانه|ماه (?:فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|دی|بهمن|اسفند)"):
        return Span(0 if found("این ماه|ماهانه") else 30, 30, "")
    if found(r"پس ?فردا"):
        return Span(2, 2, "پس‌فردا")
    if found(r"فردا\S*"):
        return Span(1, 1, "فردا")
    m = _DAY.search(t)
    if m and not re.search(r"چند ?شنبه", t):
        ahead = [w.replace("\u200c", "") for w in _WEEK].index(m.group("d").replace(" ", "")) - today.weekday()
        ahead %= 7
        if m.group("n"):
            ahead = left + 1 + (today.weekday() + ahead - _FROM_SATURDAY) % 7
        elif found("امروز"):
            return None                                        # «امروز که جمعه‌ست»
        return Span(ahead, ahead, _WEEK[(today.weekday() + ahead) % 7] + ("ِ هفته‌ی بعد" if m.group("n") else ""))
    if found(rf"آخر (?:این )?هفته(?: ?ی)? (?:آینده|بعد|بعدی)"):
        return Span(left + 6, left + 7, "آخر هفته‌ی بعد")
    if found(r"آخر (?:این )?هفته|تعطیلات"):
        return Span(max(0, left - 1), left, "آخر هفته")
    if _FOR_DAYS.search(t):
        return Span(0, 3, "این چند روز")
    m = _IN_DAYS.search(t)
    if m:
        n = int(m.group("n")) if m.group("n").isdigit() else _NUMBERS[m.group("n")]
        n *= 7 if m.group("u") == "هفته" else 1
        return Span(n, n, f"{m.group('n')} {m.group('u')} دیگه")
    if found(rf"هفته(?: ?ی)? {_NEXT}"):
        return Span(left + 1, left + 7, "هفته‌ی بعد")
    if found(r"(?:این|طول|کل) هفته|هفتگی|هفته"):
        return Span(0, max(left, 1), "این هفته")
    return None
