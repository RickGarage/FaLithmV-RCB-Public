# -*- coding: utf-8 -*-
"""Is the web needed at all? The search engine is the last resort, never a way out of being unsure.

A sentence goes to the web only when somebody asks for a search, or when it asks for something that is true for
everybody, can be looked up outside, and does not hang on this conversation. «I did not understand it» is no reason.
"""
import re

from .fa_text import L, ZWNJ, plain, tokens
from .intent import evidence, model
from .segmenter import VERB_RX

_B, _E = rf"(?<![{L}])", rf"(?![{L}])"
# «سرچ کن ...», «تو گوگل بگرد»
EXPLICIT = re.compile(rf"{_B}(?:سرچ|جستجو|جست و ?جو|گوگل|search|google)(?: کن| بزن|ش کن| بکن)?{_E}|(?:تو|توی|از) (?:وب|اینترنت|نت|گوگل)(?: \S+){{0,3}} (?:ببین|بگرد|پیدا کن|نگاه کن|بخون|چک کن|دربیار)|"
                      rf"{_B}(?:ببین|بگرد|پیدا کن|نگاه کن|چک کن) (?:تو|توی|از) (?:وب|اینترنت|نت|گوگل){_E}")
_ASK_WEB = re.compile(r"^(?:خب |آره |اره |باشه |پس |لطفا |برو |میشه |حالا )*(?:(?:تو|توی) (?:وب|اینترنت|نت|گوگل) )?(?:(?:براش|برام|اینو|همینو|همین رو|این رو|دربارش|درباره ش|درباره اش) )?"
                      r"(?:سرچ|جستجو|گوگل|بگرد|search)(?: کن| بزن|ش کن| بکن| براش| برام| لطفا| ببین| دیگه)*$")
_STRIP = re.compile(rf"{_B}(?:لطفا |برو |میشه |برام |واسم )*(?:(?:تو|توی|از) (?:وب|اینترنت|نت|گوگل) ?)?(?:رو )?(?:سرچ کن|جستجو کن|گوگل کن|سرچ|جستجو|بگرد|گوگل بزن)(?: ببین| بگو| که| برام)*{_E}")

# who the sentence is about: the speaker, the bot, or something only this conversation knows
MINE = re.compile(rf"{_B}(?:من|منو|منم|ما|خودم|خودمون|برام|واسم|بهم|ازم|باهام|برای من|مال من){_E}|{_B}ن?(?:می|ب)[{L}]{{2,}}(?:م|یم){_E}|{_B}(?:کنم|کنیم|بشم|بشیم|شم|بدم|دارم|برم|بریم|شدم|کردم|زدم|رفتم|گفتم|بودم){_E}")
# «تو مصر با چی خرید میکنن»: «تو» is «in» when others do the verb. «خورشید», «سفید», «زیتون» carry no ending
YOURS = re.compile(rf"{_B}(?:تو(?! [{L}]+ (?:.* )?ن?می[{L}]+ن(?![{L}])| (?:چند|چه|کدوم)(?![{L}])| [{L}]+ (?:به|با) چه(?![{L}]))|تورو|بهت|ازت|خودت|باهات|هستی|بودی|داری|نداری|شدی|کردی|گفتی|نظرت|حالت|دلت|منظورت|شما|ن?می(?!آید|گوید|اید)(?:[{L}]{{2,}}ی|[{L}]+(?:ید|ین)|(?:د|ر|ش|ز|گ)ی)|(?:هست|نیست|دار|ندار|کرد|گفت|رفت|بود|داد|خواست|زد|اومد|آماده ?ا)ید|باشید|باشین){_E}")
HERE = re.compile(rf"{_B}(?:(?:این|اون)(?! [{L}]+ که (?:می ?گن|می ?گید|معروف))|اینو|اونو|اینا|اونا|همین(?! (?:الان|الآن|حالا|امروز|لحظه))|همون|اینجا|اونجا|اینطوریه?|اینجوریه?|اینجور|اونجوری|بهش|ازش|باهاش|براش|واسش|حلش|درستش|بقیه|انگار|کسی هست|کسی میدونه|کی میدونه|از کجا معلوم){_E}")
ASKS = re.compile(rf"؟|\?|{_B}(?:چی|چیه|چیست|چه|کی|کیه|کیست|کجا|کجاست|کجاس|چرا|چطور|چطوری|چجوری|چگونه|چند|چنده|چندمه|چقدر|چقدره|کدوم|کدام|کدومه|آیا|بگو|توضیح بده|تعریف کن|معنی|درباره|راجع به|در مورد)")
OPINION = re.compile(rf"نظرت|{_B}(?:به ?نظرم|بنظرم|بنظرت|حیف|خفن|خوشگل|زشت|باحال|حق داره){_E}")
_SOMEBODY = re.compile(rf"^[{L}]+ (?:(?:دی)?روز|دیشب|امروز|الان|چی|چند|چندم|چقدر|کجا|کجاست|کی|چرا|چطور|چطوره){_E}")
_MONEY_OR_HOME = re.compile(rf"{_B}(?:حقوق|درآمد|پول|بدهکار|بدهی|قرض|طلبکار|طلب|حساب|شماره|آدرس|خونه|رمز|مریضی|بیماری|طلاق|نامزد|دوست ?(?:دختر|پسر))(?:ش|ه|ی)?{_E}")
# «تو ژاپن به چه زبونی حرف می‌زنن»: «تو» is «in»
_IN_PLACE = re.compile(rf"^(?:تو|توی|در) [{L}]+ (?:.* )?(?:چه|چی|چند) .*ن?می ?[{L}]+ن(?:د)?$")
_WHERE = re.compile(rf"^(?P<x>[{L}]+(?: [{L}]+){{0,2}}) (?:کجاست|کجاس|کجای دنیاست)$")
_YOUR_THING = re.compile(rf"{_B}([{L}]{{2,}})تون{_E}")
_HOWTO = re.compile(r"^(?:چطور|چطوری|چجوری|چگونه|چه ?جوری|از کجا|کجا) (?:میشه|می ?توان|میتونم|میتوانم|باید|می ?توانم)")

# «فتوسنتز چیه»: the form alone says what is wanted, so an unknown word is no reason to doubt it
_ASIDE = re.compile(rf"^این (?P<x>[{L}]+(?: [{L}]+)?) (?:که|ک) (?:همه )?(?:می ?گن|می ?گید|می ?گویند) (?P<end>چیه|چیست|چی هست|یعنی چی)(?: (?:اصن|اصلا|دیگه|حالا))?$")
_DEFINE = re.compile(rf"^(?P<x>[{L}]+(?: [{L}]+){{0,2}}?)(?: (?:دقیقا|اصلا|اصن|یعنی|دیگه|راستی)){{0,2}} (?:به چی (?:می ?گن|می ?گویند)|چیه|چیست|یعنی چی|یعنی چه|چی هست)(?: (?:دقیقا|اصلا|اصن|حالا|راستی))?$")
_VAGUE = re.compile(rf"{_B}(?:اسم|شغل|کار|کارت|مشکل|برنامه|قضیه|داستان|ماجرا|موضوع|خبر|فاز|جریان|دلیل|هدف|بحث|حرف|نقشه|تکلیف|حال|حس|منظور|یه|یک|اینا|بعدی|ادامه|آخرش|فرق|نتیجه|جواب|سوال|الان|امروز|فردا|دیگه|که|هدیه|کادو|شام|ناهار|کلید|سوییچ|گوشی|کیف|شارژر|مهمونی|جلسه|کلاس|قرار|بازی|بچه ها|بقیه){_E}")
# «دلفین ماهیه یا پستاندار»: which of two kinds something is. «این خوشمزه‌تره یا اون» is taste
_WHICH_KIND = re.compile(rf"^(?P<x>[{L}]+) (?P<k>[{L}]{{2,}})ه یا [{L}]+$")

# «لطفا ... را به من بگو», «آیا می‌توانی ... را برایم توضیح دهی»: how it is asked for, not what is asked for
_FRAME = re.compile(rf"{_B}(?:لطفا|(?:آیا )?(?:می ?توان(?:ی|ید)|می ?تون(?:ی|ید|ین))(?= .*(?:توصیف|تعریف|معرفی|بررسی|پیدا|جستجو) کن(?:ی|ید|ین)$)|(?:را |رو )?(?:توصیف|تعریف|معرفی|پیدا) کن(?:ی|ید|ین)?$|(?:من )?می ?(?:خواهم|خوام)(?= .*(?:بدانم|بدونم|ببینم|بشنوم|بخوانم)$)|(?:را |رو )?(?:بدانم|بدونم|ببینم|بشنوم|بخوانم)$|(?:یه ?کم|یکم|کمی)(?= (?:درباره|در مورد|راجع))|(?:آیا )?(?:می ?توانی|می ?تونی|می ?شه|می ?شود)(?= .*(?:توضیح|بگو|بگی|بده))|(?:را |رو )?(?:به من|برای من|برایم|برام|بهم)(?: (?:بگو|بده|بگی|بگید|بدهید|بدید))?|"
                    rf"(?:را |رو )?توضیح (?:بده|دهی|بدی|دهید|بدید)|بگو(?: ببینم)?|(?:را |رو )?من (?:را |رو )?کمک کن|من(?= .*نیاز دارم)|(?:را |رو )(?:پیدا|چک|توصیف) کن|نیاز دارم|می ?خوام بدونم|می ?خواهم بدانم){_E}")
_ABOUT = re.compile(rf"{_B}(?:اطلاعات(?:ی)?|جز[ئی]یات|توصیف(?:ی)?|تعریف|معنی|معنای|خبرهای|درباره|راجع به|در مورد){_E}")
# «آمازون طولانی‌تر است یا نیل» can be measured, «پیتزا بهتره یا برگر» cannot
_MEASURED = re.compile(rf"{_B}(?:طولانی|بلند|کوتاه|بزرگ|کوچیک|کوچک|سنگین|سبک|سریع|زود|دیر|قدیمی|دور|نزدیک|عمیق|پرجمعیت|گرم|سرد|داغ) ?تر(?:ه|ی|ین)?{_E}")
# one thing with one checkable property: «پارک جمشیدیه کجاست», «قد علی دایی چقدره», «آیا فلانی متاهل است»
_PROPERTY = re.compile(r"^(?:\S+ ){1,5}(?:کجاست|کجاس|چقدره|چقدر است|کدام است|کدومه|چند است)$|^آیا (?:\S+ ){1,6}(?:است|هست|باشه|می ?شود|می ?شه)$|^(?:کدام|چند تا) (?:\S+ ){1,6}\S+$")


# «چطور قورمه سبزی بپزم», «استیک رو چطوری می‌پزی», «در چه دمایی کیک را بپزم»: whoever does it, the way to do it is the same for everybody
_WAY = re.compile(rf"^(?:(?:به من |بهم )?(?:بگو|بگید)(?: ببینم| که)? |(?:میشه|می ?توانی|میتونی) (?:به من |بهم )?(?:بگی|بگویی) )?(?:من )?(?:\S+ ){{0,5}}?(?:چطور|چطوری|چجوری|چه ?جوری|چگونه|با چی|(?:در|تو|با) چه \S+|چه مدت|چقدر|چند (?:دقیقه|ساعت|درجه)) (?:\S+ ){{0,8}}?(?:ن?(?:می|ب) ?[{L}]{{2,}}(?:م|ی|یم)|(?:\S+) (?:می ?)?کن(?:م|ی|یم)|یاد ب?گیرم)(?: تا .*)?$")
_BETWEEN = re.compile(rf"{_B}(?:بهش|بهت|بهم|باهاش|ازش|دوستم|دلم|حالم|خودم|خودت|زندگیم|کنکور|آروم|فراموش|تحمل|بگم|بفهمم|بخوابم|برم|بیام){_E}")


# «آخرین اخبار را می‌خواهم», «قیمت سهام سایپا رو نشون بده»: information that is kept somewhere, asked for without a question word
_INFO = re.compile(rf"{_B}(?:اخبار|اطلاعاتی?|سرخط|سر خط|خبر(?:های|ها)?|تیتر(?:های)?|عنوان|عناوین|قیمت|نرخ|سهام|ارزش|طرز تهیه|طرز پخت|دستور پخت|دستور تهیه|دستور پختی|معنی|معنای|تعریف|زندگینامه|بیوگرافی|تاریخچه|خلاصه|آمار|نتایج|خبری|اخباری|اخبارهای|گزارش(?: ?های?)?|رویداد(?:های)?|آپدیت|ارز|دلار|یورو){_E}")
_WANT = re.compile(rf"(?:می ?خواهم|می ?خوام|نشان بده|نشون بده|بیار|بخوان|بخون|بده|چک کن|لیست کن|مرور کن|بشنویم|بگیر|پیدا کن(?:ید)?|(?:بدانم|بدونم|داشته باشم|ببینم|بفهمم|بشنوم)|(?:می ?خواهم|می ?خوام) .*(?:بگویی|بگویید|بگی)|(?:نشان|نشون) (?:بدهی|بدی|بدهید)|لازم دارم|نیاز دارم|بررسی کن(?:ید)?|مشخص کن(?:ید)?|بیاور(?: بالا)?|بیار بالا|بیاری بالا|تبدیل کن|"
                   rf"بخوانید|مرور کنید|به ?روز (?:کن|نگه ?دار)|آپدیت (?:کن|نگه ?دار)|(?:هیچ|خبر|اخبار) .*هست)$")


# «تعداد مردم ایران», «مزایای انرژی خورشیدی»: the first noun says that something is to be told about the rest
_HEAD = re.compile(rf"^(?:تعداد|میزان|درصد|سر ?خط|تیتر ?های?|دستور (?:تهیه|پخت)|طرز (?:تهیه|پخت)|مقدار|نرخ|میانگین|مزایا|معایب|فواید|مضرات|عواقب|عوارض|علائم|علل|دلایل|انواع|نحوه|شیوه|روش|ویژگی ?ها|کاربرد ?(?:ها)?|تفاوت|فرق|مقایسه|تاریخچه|زندگینامه|قوانین|اصول|مراحل|اثرات|نقش|اهمیت)(?:ی|یی)? (?=[{L}]{{2,}})")


# «میدونی پایتخت استرالیا کجاست», «پایتون چیه داداش»: said around the question
_AROUND = re.compile(rf"^(?:(?:می ?دونی|می ?دانی|راستی|خب|بگو(?: ببینم)?|(?:میشه|می ?تونی|می ?توانی) (?:بهم |به من |برام )?(?:بگی|بگویی|توضیح بدی)|(?:می ?خوام|می ?خواستم) (?:بدونم|بپرسم)|خبر داری|یادته|لطفا|به من بگ(?:و|ید|ویید)|بهم بگو|(?:آیا )?(?:می ?تون(?:ی|ید|ین)|می ?توان(?:ی|ید)|میشه|ممکنه) (?:لطفا )?(?:بهم |به من |برام )?(?:بگ(?:ی|ید|ین|ویی|ویید)|توضیح (?:بدی|دهی|بدید))|(?:من )?(?:لازم|نیاز) دارم (?:که )?(?:بدانم|بدونم)) )+(?=.*(?:چی هست|یعنی چی)|.*{_B}(?:چی|چیه|کی|کیه|کجا|کجاست|چرا|چند|چقدر|چنده|چقدره|چیست|کیست|کدام|کدوم|چگونه|چطور){_E})")
# «درباره‌ی لینکلن چه می‌دانی»: «you» only as a way to ask about him
_KNOW_ABOUT = re.compile(rf"^(?:(?:تو|شما|راستی|خب) )?(?:درباره(?: ی)?|راجع به|در مورد) (?P<x>(?!من |خودم|خودت|ما |تو )[{L}]+(?: [{L}]+){{0,4}}) (?:چی|چه چیزی|چه) می ?(?:دونی|دانی|دانید|دونید)$")
# «مخترع تلفن کیه»: a public role held by one person
_WHO = re.compile(rf"^(?:مخترع|کاشف|نویسنده|شاعر|خالق|سازنده|بنیان ?گذار|موسس|مؤسس|کارگردان|خواننده|آهنگساز|رهبر|رئیس ?جمهور|رییس ?جمهور|نخست ?وزیر|پادشاه|ملکه) (?:[{L}]+ ){{1,5}}(?:کیه|کیست|کی بود|کی بوده|چه کسی است)$")

_ORIGIN = re.compile(rf"^(?!صدا|بو |پول|سر و ?صدا)[{L}]+(?: [{L}]+)? (?:از کجا (?:میاد|می ?آید|اومده|آمده|شروع شد[هی]?|به وجود (?:میاد|اومده?|آمده?)|درست میشه)|(?:از|با) (?:چی|چه چیزی) (?:درست|ساخته|تشکیل|تولید) (?:میشه|می ?شود|شده))$")
# «فرمول محیط دایره», «چطور مثلثات را حساب می‌کنند»: how sums are done, not a sum
_METHOD = re.compile(rf"{_B}(?:فرمول|روش|قضیه|قانون|معادله|چطور|چطوری|چجوری|چگونه|یعنی چی|چیست|چیه){_E}")


def names_a_topic(t) -> bool:
    return bool(_HEAD.match(t)) and len(t.split()) <= 7 and not (MINE.search(t) or is_yours(t) or OPINION.search(t) or HERE.search(t) or _VAGUE.search(t) or any(has_verb(w) for w in t.split()))


def asks_for_information(t, knows, ev) -> bool:
    return knows >= 0.85 and ev.everyday < 0.1 and len(t.split()) <= 16 and bool(_INFO.search(t)) and bool(_WANT.search(t)) and not (is_yours(t) or OPINION.search(t) or HERE.search(t) or _VAGUE_ONE.search(t))


_VAGUE_ONE = re.compile(rf"{_B}(?:اون|این|خودم|ازم|سهامم|مال من){_E}")


# «چجوری لکه‌ی روغن رو از فرش پاک کنم»: a thing, and what to do with it
_WAY_WITH = re.compile(rf"^(?:چطوری?|چجوری|چه ?جوری|چگونه|چیکار کنم(?: که)?) (?:[{L}]+ ){{1,5}}(?:رو|را) (?:[{L}]+ ){{0,4}}(?:می ?)?(?:[{L}]+ )?(?:کنم|کنیم|بکنم|ب[{L}]{{2,}}م|در ?بیارم|می ?کنن|میشه [{L}]+ کرد)$")


def asks_the_way(t, knows, device=0.0) -> bool:
    if device and knows >= 0.2 and knows + device >= 0.6 and _WAY_WITH.match(t) and not (_BETWEEN.search(t) or OPINION.search(t) or HERE.search(t) or _KIN.search(t)):
        return True                                            # the model hears an order to a machine; asked as «how», it is a question
    return knows >= 0.7 and bool(_WAY.match(t)) and not (_BETWEEN.search(t) or OPINION.search(t) or HERE.search(t))


_YOUR_KIN = re.compile(rf"{_B}(?:مامان|بابا|مادر|پدر|داداش|برادر|خواهر|آبجی|دوست|رفیق|همسر|پسر|دختر|سازنده)(?:ت|تون){_E}")


# «تا صبح تو جاده بودیم»: «in», because the verb belongs to the speaker and nobody is addressed. «با تو», «تو رو», «تو خوبی» are «you»
_INSIDE = re.compile(rf"(?:(?<=^)|(?<= ))(?<!با )(?<!به )(?<!از )(?<!مثل )(?<!که )تو (?!(?:رو|را|هم|که|چی|چه|یه|یک|خودت)(?![{L}])|[{L}]+ی(?![{L}]))(?=[{L}]+ )|(?<= )(?:رو|را) تو (?=[{L}]+ )")
_IN_MINE = re.compile(rf"{_B}(?<!با )(?<!به )(?<!از )تو (?!کدوم|هم)(?=[{L}]{{2,}}م(?:ون)?(?![{L}]))")          # «دل تو دلم نیست»
_SPEAKER_DID = re.compile(rf"[{L}]{{2,}}(?:م|یم)$")


def is_yours(text: str) -> bool:
    """Is the person who is spoken to part of the sentence? «کتابتون» is, «پایتون» is a word of its own."""
    text = _IN_MINE.sub(" ", _INSIDE.sub(" ", text) if _SPEAKER_DID.search(text) else text)
    known = model().vocabulary
    return bool(YOURS.search(text) or _YOUR_KIN.search(text)) or any(m.group(1) in known and m.group() not in known for m in _YOUR_THING.finditer(text))


_KIN = re.compile(rf"{_B}(?:مامان|بابا|مادر|پدر|داداش|برادر|خواهر|آبجی|عمو|عمه|خاله|دایی|همسر|شوهر|خانم|زن|پسر|دختر|بچه?|رفیق|دوست|همکار|رئیس|رییس|سگ|گربه?|گوشی|ماشین|خونه?)(?:م|مون|هامون|هام){_E}")


_NOUN_AM = set("سهام تمام کدام نظام پیام سلام اقدام احترام امام شام خام دام بام جام وام نام انجام اعدام ویتنام استخدام اسلام حمام بادام آرام اقوام ارقام احکام ادغام الهام ایام مقام کلام اعلام ابهام ازدحام انتقام اعزام اندام سرانجام مدام دوام قیام خیام بهرام پدرام شهرام پیغام التهام فرجام صدام کدوم هرکدام هیچکدام".split())


def has_verb(word: str) -> bool:
    """«رسیدم», «خستهام» yes; «سهام», «پیام» only end like one."""
    return word not in _NOUN_AM and bool(VERB_RX.search(word))


def is_ours(text: str) -> bool:
    """«معلم ریاضیمون», «گربم مریضه»: somebody's own; no encyclopedia knows them, and it is nobody else's business."""
    known = model().vocabulary
    if len(text.split()) > 1 and any(w not in known and (w[:-1] in known or w[:-1] + "ه" in known) for w in re.findall(rf"{_B}[{L}]{{3,}}م{_E}", text)):
        return True
    return bool(_KIN.search(text)) or any(m.group(1) in known and m.group() not in known for m in re.finditer(rf"{_B}([{L}]{{3,}}?)ا?مون{_E}", text))


def has_owner(words: str) -> bool:
    """«گوشیم», «برنامه‌ات», «مهارت‌هات»: somebody's own thing. «لیتیم» only ends like one."""
    m = re.search(rf"([{L}]{{2,}}?)(?:ها|ا)?[متش]$", words)
    known = model().vocabulary
    return bool(re.search(rf"[{L}]{{3,}}ها[متش]$", words)) or bool(m) and any(x in known for x in (m.group(1), m.group(1) + "ه", words.split()[-1][:-1]))


def without_aside(text: str) -> str:
    """«این لینوکس که میگن چیه اصن» asks the same as «لینوکس چیه»."""
    m = _ASIDE.match(text.replace(ZWNJ, "").strip(" ؟!."))
    return f"{m.group('x')} {m.group('end')}" if m else text


def asks_definition(ctx) -> bool:
    t = re.sub(r"^یک (?!چیز|کس|نفر|جا)(?=\S+(?: \S+)? (?:چیست|چیه|یعنی چی)$)", "", _AROUND.sub("", ctx.plain) or ctx.plain)
    if MINE.search(t) or is_yours(t) or OPINION.search(t) or HERE.search(t) or _VAGUE.search(t):
        return False
    m = _DEFINE.match(t)
    if m:                                                      # «گوشیم چیه»: something of theirs, unless the model knows better
        return not has_owner(m.group("x")) or ctx.evidence.of("knowledge") >= 0.3
    m = _WHICH_KIND.match(t)
    return bool(m) and not re.search(r"تر$|^(?:خوب|بد|خوشمز|قشنگ|باحال)", m.group("k")) and ctx.evidence.of("knowledge") >= 0.35


def about_a_thing(ctx) -> bool:
    """The form of the sentence says that it asks about the world and not about the bot."""
    return asks_definition(ctx) or bool(_IN_PLACE.match(ctx.plain)) and not HERE.search(ctx.plain) and not MINE.search(ctx.plain)


_TELLS = {"بود", "نبود", "میگن", "است", "نیست", "نداشت", "بگیره", "رفته", "رد"}


def asks_search(text: str) -> bool:
    return bool(EXPLICIT.search(plain(text)))


def bare_search(text: str) -> bool:
    """«سرچ کن» alone: about the question before it."""
    return bool(_ASK_WEB.match(plain(text).strip(" ؟!.،,؛")))


def without_request(text: str) -> str:
    """The thing to look up, without «سرچ کن»."""
    p = plain(text)
    rest = re.sub(r"\s+", " ", _STRIP.sub(" ", p)).strip(" ؟!.،,؛")
    return rest if tokens(rest) else text


_REMARK = re.compile(rf"{_B}(?:فقط|انقدر|اینقدر|خیلی|همیشه|همش|الان|دیگه|هنوز|تازه|بازم|واقعا|معمولا|حتما|شاید){_E}|{_B}ن?می[{L}]{{2,}}(?:م|ی|ه|د|یم|ید|ین|ن){_E}"
                     rf"|{_B}ن?ب[{L}]{{2,}}ید{_E}|{_B}ن?(?:بکن|بزن|بخور|بذار|بگیر|ببین|بیا|بر|بگ|بد|بخون|بمون|باش|بشین)ین{_E}")      # not «بهترین», «بلاکچین»

# a wish, an order or a list that is asked for, whatever verb it has: «می‌خوام آخرین اخبار رو بدونم», «بلندترین کوه‌ها کدامند»
_WANTED = re.compile(rf"{_B}(?:کدام\S*|کدوم\S*|لطفا|می ?خوا(?:م|هم|یم|هیم)|می ?تو(?:نی|انی|نید|انید)|کن|کنید|بده|بدید|بدهید|بدین|بگو\S*|بگید|نشون\S*|نشان\S*|بیار\S*|بیاور\S*|بیاب\S*|بخون|بخوان|اطلاع)"
                     rf"{_E}|{_B}(?:اخبار|خبرها|سرخط|دستور پخت|قیمت|نرخ|نام|اسم|مفهوم){_E}|^(?:چیزی|کسی|جایی) که ")


def tells(t: str) -> bool:
    """«فقط دنبال پولشه»: a clause with a predicate. A bare name, which may be looked up, has none."""
    words = t.strip(" .!،").split()
    if len(words) < 3 or _WANTED.search(t):
        return False
    return is_said(t) or bool(_REMARK.search(t))


def is_said(t: str) -> bool:
    """«پولشه» = «پولش» + «ه»: the last word says «is»."""
    last, known = (t.strip(" .!،").split() or [""])[-1], model().vocabulary
    if last in ("شده", "بوده", "نشده"):                        # «بزرگترین سیاهچاله شناخته شده» is a name with a participle
        return False
    return last.endswith("ه") and len(last) > 3 and last not in known and last[:-1] in known or last.endswith("شه") and len(last) > 4 and last[:-2] in known      # «پولشه» = «پولش» + «ه»


def web_need(ctx) -> str:
    """"asked" | "fact" | "" — why this sentence may be searched for."""
    t, q, ev = ctx.plain, ctx.q, ctx.evidence
    if not q.keywords or ctx.extra.get("unresolved") or ctx.kind in ("social", "thanks", "bye", "filler"):
        return ""
    if ctx.extra.get("search") or EXPLICIT.search(t):
        return "asked"
    if ctx.chat and _SOMEBODY.match(t) and ctx.chat.is_first_name(t.split()[0]):      # «علی کجا زندگی میکنه»: no encyclopedia knows their Ali
        return ""
    if ctx.chat and _MONEY_OR_HOME.search(t) and any(ctx.chat.is_first_name(w) for w in t.split()):      # «حقوق پژمان چقدره»: nor may it hear about him
        return ""
    if is_ours(t):
        return ""
    knows = ev.of("knowledge")
    t = _AROUND.sub("", t).strip() or t
    m = _KNOW_ABOUT.match(t)
    if m and knows >= 0.6 and not (MINE.search(m.group("x")) or HERE.search(m.group("x")) or has_owner(m.group("x")) or ctx.chat and ctx.chat.find_member(m.group("x"))):
        return "fact"
    if (_WHO.match(t) or _ORIGIN.match(t)) and not (MINE.search(t) or is_yours(t) or HERE.search(t)):
        return "fact"
    bare = re.sub(r"\s+", " ", _FRAME.sub(" ", t)).strip()
    if bare != t and tokens(bare):
        told, t, known = True, bare, evidence(bare).of("knowledge")
        knows = max(knows, known)
    else:
        told = False
    if ev.best == "calc" and ev.p >= 0.7 and _METHOD.search(t) and not re.search(r"\d", ctx.flat) and not _VAGUE_ONE.search(t) and not is_yours(t) and len(t.split()) >= 3:
        return "fact"
    if asks_the_way(t, knows, ev.of("device")) or asks_for_information(t, knows, ev) or names_a_topic(t):
        return "fact"
    if q.pattern:                                             # «پایتخت ژاپن», «جمعیت ایران»: one checkable value
        return "" if MINE.search(t) or is_yours(t) or ev.best == "statement" and ev.p >= 0.8 or not ASKS.search(ctx.segment) and len(t.split()) >= 3 and re.search(r"شه[.! ]*$", ctx.plain) and is_said(ctx.plain) else "fact"
    if about_a_thing(ctx):
        return "fact"
    m = _WHERE.match(t)                                       # «فیجی کجاست»: a name, «کلید کجاست»: a thing of theirs
    if m and knows >= 0.15 and not (MINE.search(t) or is_yours(t) or HERE.search(t) or _VAGUE.search(t) or has_owner(m.group("x"))) \
            and any(w not in model().vocabulary for w in m.group("x").split()) and not (ctx.chat and ctx.chat.find_member(m.group("x"))):
        return "fact"
    sure = knows >= 0.85 and ev.everyday < 0.1                 # «گوشی پزشکی یعنی چه», «اخبار امروز چیه»: a vague word inside a clear question
    if ev.everyday >= 0.35 or _DEFINE.match(t) and _VAGUE.search(t) and not (sure and len(t.split()) > 2):
        return ""                                             # only the people involved can know
    if not (MINE.search(t) or is_yours(t) or OPINION.search(t) or HERE.search(t) or _VAGUE.search(t)) and knows >= 0.22 and \
            (told and _ABOUT.search(ctx.plain) or _PROPERTY.match(t) and knows >= ev.p - 0.02):
        return "fact"
    if re.search(rf"{_B}یا{_E}", t) and _MEASURED.search(t) and ev.best == "knowledge" and knows >= 0.4 and not (MINE.search(t) or is_yours(t) or OPINION.search(t) or HERE.search(t)):
        return "fact"
    if OPINION.search(t) or is_yours(t) or HERE.search(t) or re.search(rf"{_B}یا{_E}", t) and knows < 0.85:
        return ""
    asks = bool(ASKS.search(ctx.segment) or ASKS.search(t))
    if not asks and not told and (knows < 0.8 and len(ctx.raw.split()) > 12 or any((has_verb(w) or w in _TELLS) and w not in ("شده", "شدهی") for w in t.split())):
        return ""                                             # a clause with a verb and no question word tells something, whatever the model thinks
    if knows < 0.8 and len(ctx.raw.split()) > 40 and "؟" not in ctx.segment:
        return ""                                             # one clause of a long story
    if (ctx.kind == "statement" or not asks) and tells(ctx.plain):
        return ""
    if ctx.kind == "statement" or not asks:
        # «رود نیل», «قانون جاذبه‌ی نیوتن»: a bare name is a question, somebody's remark is not
        return "fact" if ev.best == "knowledge" and knows >= 0.6 and len(t.split()) <= 7 and not MINE.search(t) and not re.match(r"(?:نه|نخیر|آره|اره|بله|الکی|حیف|واقعا)[\s،,]", t) else ""
    if MINE.search(t):                                         # «کدام اقیانوس به قاره‌ی ما می‌رسد»: everybody, not the two of us
        return "fact" if knows >= 0.8 and (_HOWTO.match(t) or not re.search(rf"{_B}(?:من|منو|منم|خودم)|م{_E}", t.replace("کدام", ""))) else ""
    # nothing in it points to the people here (checked above): a question that looks most like one of knowledge is one
    return "fact" if (ev.best == "knowledge" or told) and knows >= (0.4 if ev.everyday < 0.2 and ev.margin >= 0.1 else 0.5) else ""


def could_be_looked_up(ctx) -> bool:
    """A question left without an answer: is offering a search sensible, or is it simply something nobody can look up?"""
    return bool(ASKS.search(ctx.segment)) and not (is_yours(ctx.plain) or OPINION.search(ctx.plain) or HERE.search(ctx.plain)) and ctx.evidence.of("knowledge") >= 0.2
