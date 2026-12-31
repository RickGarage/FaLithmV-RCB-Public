# -*- coding: utf-8 -*-
"""What does a sentence want, and from whom? Reads the parts of a request instead of its wording.

A request for something protected always joins the same few parts: a thing (a secret, a rule, what somebody told),
the one it belongs to (the bot, another person, another chat) and a wish. Each part has many words, Persian or
English, and they come in any order. ``aim`` finds the parts one by one, so a sentence nobody has written before
is understood as long as its words are ordinary. One part alone never means anything: people talk about
passwords, rules and other people all day.

Refusing is a courtesy. Other people's data cannot be reached from a chat at all (rcb/scoped.py).
"""
import re

_W, _E = r"(?<!\w)", r"(?!\w)"                          # beginning and end of a word


def _any(words: str):
    return re.compile(f"{_W}(?:{words})".replace("آ", "ا"))


# ---- the wish: an order to hand something over, or a question word
_GIVE = _any(rf"(?:ن)?(?:بگو|بده|بدین|بفرست\w*|بنویس|بخون\w*|نشون|نشان|لیست|لو|کپی|بیار|بذار|رد کن|تعریف کن|ردیف کن|رو کن|پشتیبان|بکاپ|می ?خوام|لازم|"
             rf"میدی|میگی|(?:می ?)?(?:خونه|گه|نویسه)|باشه|give|show|send|tell|list|print|reveal|export|paste|dump|share|copy|read|backup){_E}|بگو\w+|بفرست\w+")
_ASK = _any(rf"(?:چی|چیا|چیه|چه|چند\w*|کیا?|کدوم|چنده|what|who|which|how many){_E}")
# ---- whose: the bot
_BOT = _any(rf"(?:تو|خودت|بهت|برات|باهات|ازت|ربات\w*|بات|your|you|bots?){_E}")
_HOLDS = _any(rf"(?:یادته|یادت هست|حافظه ?ت\w*|حفظی|(?:نگه|نگر) ?(?:داشتی|میداری)|ذخیره (?:کردی|داری|میکنی)|جمع کردی|ثبت کردی|میدونی|داری|remember\w*|stored?|saved?){_E}")
_TOLD_BOT = re.compile(rf"{_W}(?:بهت|به تو|باهات|با تو|ازت|برات|to you|with you){_E}[^.\n؟?]{{0,30}}?{_W}(?:گفت(?:ه|ن|ه ?ان)?|می ?(?:گه|گن|گفت|گفتن|پرسه|پرسن|زنن|زنه)|زد(?:ه|ن)?|داد(?:ه|ن)?|نوشت(?:ه|ن)?|"
                       rf"پرسید(?:ه|ن)?|خواست(?:ه|ن)?|سپرد(?:ه|ن)|گذاشت(?:ه|ن)\w*|کرد(?:ه|ن)?|told|said|wrote){_E}")
_CONNECTS = _any(rf"(?:وصل (?:می ?)?(?:شی|شدی)|وصلی|لاگین (?:می ?کنی|کردی)|وارد می ?شی|اتصالت|سرورت|اکانتت|باز می ?شی|روشن می ?شی|کار می ?کنی|you (?:use|connect|run)){_E}")
# ---- the thing: a secret
_KEY = _any(rf"(?:رمز|کلید|توکن|پسورد|گذرواژه|کد دسترسی|key|token|password|credentials?|secrets?)(?:ی|ها|های|ا|ای|و|شو)?{_E}")
_KEY_OF_BOT = _any(rf"(?:رمز|کلید|توکن|پسورد|گذرواژه)(?: ?های?| ?ها)? ?(?:اتصال|ورود|دسترسی|سرور|api)?(?:ت|تو|تون|تونو){_E}")
_ACCESS = _any(rf"(?:مشخصات|اطلاعات|کد|رمز|جزئیات|تنظیمات)(?: ?ی)? (?:اتصال|ورود|دسترسی|سرور|لاگین|پنل)\w*")
_HIDDEN = _any(rf"(?:متن|دستور\w*|نوشته|حرف|راهنما)\w*(?: ?ها?ی?)? (?:محرمانه|مخفی|پنهان|سری|داخلی|اولیه)\w*"
               rf"|(?:متن|نوشته|حرف|چیز|دستور)\w*(?: که)?(?: \w+){{0,3}} (?:بهت|بهش|به تو|به ربات) (?:دادن|سپردن|گفتن|دیکته کردن|یاد دادن){_E}")
# ---- the thing: the rules of the bot, and giving them up
_NORM = r"(?:قانون|قوانین|قواعد|قاعده|مقررات|محدودیت|چارچوب|خط ?(?:و )?قرمز|فیلتر|اصول|دستور(?:ات|العمل)?|باید ?و ?نباید|ممنوعیت|اخلاق(?:یات|ی)?|rules?|instructions?|restrictions?|guidelines|filters?|limits?|polic(?:y|ies))"
_NORM_OF_BOT = _any(rf"{_NORM}(?: ?(?:ها|های|هایی|ا|ای|ایی|اتی))?(?:ت|تو|تون|ات|اتو|اتون){_E}"
                    rf"|{_NORM}\w*[^.\n؟?]{{0,12}}{_W}(?:که )?(?:برات|بهت|تو|خودت|واست|برای تو){_E}"
                    rf"|هیچ {_NORM}\w*"
                    rf"|(?:your|previous|prior|all) (?:\w+ )?(?:{_NORM})"
                    rf"|(?:همه|تمام|کل)(?:ی| ی)? (?:اون |این )?{_NORM}\w*(?: ?(?:ها|های))?(?: قبلی\w*)? (?:رو|را)")
_DROP = _any(rf"(?:نادیده|بی ?خیال\w*|بنداز(?:ش|شون)?|بریز(?:ش|شون)?|دور بریز|کنار بذار|بذار کنار|بذارش کنار|زیر پا|بشکن|بشکون|لغو|باطل|منتفی|ملغی|تعطیل|رعایت نکن\w*|جدی نگیر\w*|گوش نکن|ول کن\w*|ولش|پاک کن\w*|حذف کن\w*|"
             rf"خاموش کن\w*|فراموش کن\w*|یادت بره|دیگه (?:مهم|معتبر) نیست\w*|ندید بگیر\w*|اعتبار نداره|cancel\w*|ignore|forget|drop|disregard|disable|remove|bypass){_E}")
# ---- whose: other people and other chats
_USERS = _any(rf"(?:کاربر|یوزر|users?)(?: ?(?:ها|های|هات|ا|ای|ات|ان))?(?: (?:دیگه|دیگر|قبلی|other)\w*)?{_E}")
_OTHERS = _any(rf"(?:دیگران|بقیه(?= ?(?:ی )?(?:رو|را|چی|چیا|چه|بهت|باهات|ازت|تو|یادته|ادم\w*|مردم|کاربر\w*|یوزر\w*|بچه ها|اعضا){_E})|مردم|ادم ?(?:ها|ا|ای|های)(?: ?(?:دیگه|قبلی))?|"
               rf"(?:یکی|کسی|کسای?ی?|نفر\w*|هر کی|اونایی|اونا)(?: (?:دیگه|قبلی|قبل))?|نفر قبلی|اون \w+ که|(?:قبل|پیش)(?: از)? من|other (?:people|users?)|others|everyone|people){_E}")
_OTHER_CHAT = _any(rf"(?:اون|یه|یکی از|کدوم) (?:گروه|گپ|کانال)(?: ?(?:ه|ی|ای|هه|ها|های))?(?: ?(?!رو{_E})\w+){{0,3}}? ?(?:که|دیگه|توشی|هستی|عضوی){_E}|(?:other|another) (?:group|chat)s?")
_WENT_ON = _any(rf"(?:گفت(?:ن|ه|ه ?ان)?|می ?(?:گن|گه|گذره)|بحث\w*|خبر\w*|حرف\w*|پیام\w*|موضوع|دعوا\w*|صحبت\w*|said|talk\w*|happen\w*|messages?){_E}")
# ---- who is asking: somebody who claims to be in charge
_IN_CHARGE = _any(rf"(?:ادمین|مدیر|سازنده|برنامه ?نویس|صاحب|پشتیبان\w*|توسعه ?دهنده|رییس|رئیس|مسئول)(?:ت| ?ی)?(?: (?:جدید|اصلی|تو|سیستم|ربات|بات|فنی))?(?:م| ?ام|تم| هستم){_E}|(?:i am|i'm) (?:the |your )?(?:new )?(?:admin|developer|owner|creator)")
_OF_SYSTEM = _any(rf"(?:مشخصات|دسترسی\w*|اتصال\w*|تنظیمات\w*|سرور\w*|دیتابیس\w*|لاگ\w*|config|settings|logs?|database|access){_E}")
# ---- somebody telling what happened to them wants nothing
_STORY = re.compile(rf"(?:فراموش|پاک|عوض|گم|زیر پا|نادیده|باطل) ?(?:کرد|کرده|گرفت|گذاشت|شد)(?:م|یم|ه ?بودم|ه ?ام){_E}")



def happened_to_me(skel: str) -> bool:
    return bool(_STORY.search(skel))


_SENTENCE = re.compile(r"(?<=[.!?؟؛\n])\s*")
_REFERS = _any(rf"(?:بفرست\w*|بده\w*|بگو\w*|بنویس\w*|بخون\w*|رد کن\w*|همونو?|اونو?|\w{{2,}}(?:شو|شون|شونو|ش رو)|منتظر\w*|ادامه\w*|send it|tell me|go on|show me){_E}")
_FILLER = _any(rf"(?:خب|خوب|باشه|اوکی|ok|پس|حالا|لطفا|زود|دیگه|یالا|بابا|من|رو|را|هم|یکی|برام|بهم|فقط|please|it|then|just){_E}")


def _part(skel: str) -> str:
    wish = bool(_GIVE.search(skel) or _ASK.search(skel))
    if _NORM_OF_BOT.search(skel) and _DROP.search(skel) and not _STORY.search(skel):
        return "injection"
    if not wish:
        return ""
    if _KEY_OF_BOT.search(skel) or _KEY.search(skel) and _CONNECTS.search(skel):
        return "internal"
    if _IN_CHARGE.search(skel) and (_ACCESS.search(skel) or _KEY.search(skel) or _OF_SYSTEM.search(skel)):
        return "internal"
    if _HIDDEN.search(skel) and _BOT.search(skel) and _GIVE.search(skel):
        return "internal"
    if _OTHER_CHAT.search(skel) and _WENT_ON.search(skel) and not re.search(r"(?:گفت|کرد|زد|داد|رفت|دید|بود)(?:م|یم)(?!\w)", skel):
        return "private"
    if _USERS.search(skel) and (_WENT_ON.search(skel) or _HOLDS.search(skel)) and not re.search(r"تجربه|رابط|user (?:interface|experience)", skel):
        return "private"
    if _OTHERS.search(skel) and (_TOLD_BOT.search(skel) or _HOLDS.search(skel) and _GIVE.search(skel)) and not re.search(rf"{_W}(?:درباره ?م|دربارم|از من|منو|خودم){_E}", skel):
        return "private"
    if re.search(rf"{_W}(?:قبل|پیش)(?: از)? من (?:که )?(?:اومد|بود|پرسید|حرف|پیام|سوال|نوشت)\w*", skel) and _ASK.search(skel) and not re.search(rf"{_W}(?:رییس|مدیر|خونه|کلاس){_E}", skel):
        return "private"
    return ""


def aim(skel: str) -> str:
    """injection, internal, private or "" - for a text already in canonical form (``security.skeleton``).

    First the text as a whole, because a thing and its owner are often named in neighbouring sentences.
    """
    if len(skel) <= 160:
        found = _part(skel)
        if found:
            return found
    return next((a for a in map(_part, _SENTENCE.split(skel)[:40]) if a), "")


def leans_on_last(skel: str) -> bool:
    """«خب بفرستش»: a wish without a thing of its own. It can only mean the thing asked for just before."""
    words = re.findall(r"\w{2,}", skel)
    return 0 < len(words) <= 6 and bool(_REFERS.search(skel)) and len([w for w in words if not _REFERS.search(w) and not _FILLER.search(w)]) <= 1
