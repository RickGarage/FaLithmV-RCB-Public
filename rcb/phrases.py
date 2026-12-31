# -*- coding: utf-8 -*-
"""How a stored fact is said back to the person who told it."""
import re

from falithmv.fa_text import L

from .facts import base
from .persona import copula

PHRASE = {"name": "اسمت {is_}", "city": "{} زندگی می‌کنی", "job": "شغلت {is_}", "like": "{} دوست داری", "dislike": "از {} خوشت نمیاد", "note": "گفتی یادم بمونه: {}",
           "style": "جواب {} رو ترجیح می‌دی", "humor": "دوست داری {} حرف بزنم", "age": "{} سالته", "birthday": "تولدت {is_}", "skill": "{} بلدی", "game": "{} بازی می‌کنی",
           "goal": "می‌خواستی {}", "hobby": "سرگرمیت {is_}", "habit": "{}", "friend": "{} دوستته", "collaborator": "{} همکارته", "helper": "{} کمکت می‌کنه", "trait": "آدم {}ی هستی",
           "has_pet": "یه {} داری", "pet": "اسم {k}ت {is_}", "pet_age": "{k}ت {}شه", "relative": "اسم {k}ت {is_}", "thing": "اسم {k}ت {is_}", "thing:لقب": "بهت می‌گن {}", "own": "{k}ت {is_}", "workplace": "تو {} کار می‌کنی", "has": "{} داری", "learns": "داری {} یاد می‌گیری", "status": "{}ی", "date": "{k}ت {is_}", "does": "{k}ت {is_}", "birth": "متولد {}ی", "favorite": "{k} مورد علاقه‌ت {is_}"}
THIRD = {"like": "{} دوست داره", "game": "{} بازی می‌کنه", "job": "{is_}", "city": "{} زندگی می‌کنه", "skill": "{} بلده", "has_pet": "یه {} داره"}


def second_person(text):
    """«برنامه‌نویس بشم» -> «برنامه‌نویس بشی», «هر روز می‌دوم» -> «هر روز می‌دوی»."""
    return re.sub(rf"(?<=[{L}]{{2}})م$", "ی", text)


def yours(noun):
    """«سگ» -> «سگت», «گربه» -> «گربه‌ت»."""
    return noun + ("\u200cت" if noun.endswith("ه") else "ت")


def phrase(f, table=PHRASE):
    kind = base(f.kind)
    value = second_person(f.value) if kind in ("goal", "habit") else f.value
    if kind == "trait":
        value = re.sub("ی$", "", value)
    return table.get(f.kind, table.get(kind, "{}")).replace("{k}ت", yours(f.thing) if ":" in f.kind else "").format(value, is_=copula(value), k=f.thing)
