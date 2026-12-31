# -*- coding: utf-8 -*-
"""When does the bot speak in a group? Direct address always; everything else is an exception."""
import re
from dataclasses import dataclass

from falithmv.fa_text import L, plain
from falithmv.places import city_in
from falithmv.segmenter import classify

# intents that can be answered from facts without sending the group's words to a search engine
SAFE_UNSOLICITED = {"weather", "calc", "datetime", "group_info", "group_insight", "servers"}
ANSWERABLE = SAFE_UNSOLICITED | {"recommend", "user_recall", "conversation", "member_profile", "projects"}      # a wish even without a question word: «ضربدر ۲»
ABOUT_MEMBERS = {"group_insight", "member_profile"}         # «علی چه جور آدمیه؟» is about Ali, not to him
_GENERIC = r"ربات|بات|روبات"


_PLACE = re.compile(r"(?:هوای|دمای)\s+(?!(?:این|امروز|فردا|امشب|بیرون|اینجا|اونجا|آخر|هفته|الان|خوب|بد|تو|پس)(?![آ-ی]))[آ-ی]{2,}")


def _names_a_place(text: str) -> bool:
    return bool(city_in(plain(text)) or _PLACE.search(plain(text)))


@dataclass(frozen=True)
class Decision:
    respond: bool
    reason: str
    addressed: bool = False


class Participation:
    def __init__(self, names, mode="balanced", cooldown=45.0, followup_window=90.0):
        self.mode, self.cooldown, self.window = mode, cooldown, followup_window
        self._last_unsolicited, self._active = {}, {}       # chat -> t ; (chat, sender) -> t
        self._hushed = {}                                   # chat -> silent until
        self.set_names(names)

    def set_names(self, names):
        alt = "|".join(sorted({re.escape(plain(n)) for n in names if n}, key=len, reverse=True))
        self._name = re.compile(rf"(?<![{L}\w])@?(?:{alt})(?:و|ه|م)?(?![{L}\w])", re.I)
        self._lead = re.compile(rf"^(?:هی |آقا |ای )?@?(?:{alt}|{_GENERIC})(?: ?(?:جان|جون|خان|عزیز|عزیزم))?(?=[\s،,:!؟]|$)[\s،,:!]*", re.I)
        self._tail = re.compile(rf"[\s،,]+@?(?:{alt}|{_GENERIC})(?: ?(?:جان|جون|خان))?(?P<p>[\s؟!.]*)$", re.I)

    def strip_name(self, text: str) -> str:
        """«فالیتم جان، پایتخت ژاپن کجاست» -> «پایتخت ژاپن کجاست». Questions about the bot itself stay intact."""
        flat = text.replace("\u200c", "") if "\u200c" in text[:14] else text
        m = self._lead.match(flat)
        if m and not re.match(r"^(?:چیه|کیه|چیست|کیست|چی هست)", flat[m.end():]):
            text = flat[m.end():]
        m = self._tail.search(text)
        return (text[:m.start()] + m.group("p")).strip() if m and m.start() > 0 else text.strip()

    def names_bot(self, text: str) -> bool:
        p = plain(text)
        if self._name.search(p):
            return True
        m = self._lead.match(p)                     # the common noun: «ربات، ساعت چنده» but not «ربات خوبیه این»
        rest = p[m.end():] if m else ""
        return bool(m) and (not rest or "،" in m.group() or "جان" in m.group() or classify(rest) in ("question", "request"))

    def touched(self, chat_id, sender_id, now):
        """The bot just answered this member; they may continue without repeating its name."""
        self._active[(chat_id, sender_id)] = now
        if len(self._active) > 5000:
            self._active = {k: t for k, t in self._active.items() if now - t <= self.window}

    def hush(self, chat_id, now, seconds=1800.0):
        """Somebody asked for silence: for half an hour the bot only answers when it is named or replied to."""
        self._active = {k: t for k, t in self._active.items() if k[0] != chat_id}
        self._hushed[chat_id] = now + seconds

    def decide(self, chat_id, sender_id, texts, now, reply_to_bot, reply_to_other, vocative_other, route) -> Decision:
        """``route()`` lazily returns [(kind, intent, structured)] for the message segments."""
        joined = "\n".join(texts)
        if reply_to_bot:
            return Decision(True, "reply_to_bot", True)
        if self.names_bot(joined):
            return Decision(True, "named", True)
        if reply_to_other or vocative_other:
            return Decision(False, "talking_to_someone_else")
        if now < self._hushed.get(chat_id, 0):
            return Decision(False, "asked_to_be_quiet")
        active = now - self._active.get((chat_id, sender_id), -1e9) <= self.window
        if self.mode == "quiet" and not active:
            return Decision(False, "quiet_mode")
        segs = route()
        if active and any(i and (k in ("question", "request", "thanks") or i in ANSWERABLE) for k, i, _ in segs) and len(segs) <= 6:
            return Decision(True, "followup", True)
        if self.mode == "quiet":
            return Decision(False, "quiet_mode")
        if now - self._last_unsolicited.get(chat_id, -1e9) < self.cooldown:
            return Decision(False, "cooldown")
        asks = [s for s in segs if s[0] in ("question", "request")]
        if any(i == "weather" for _, i, _p in segs) and not _names_a_place(joined):
            return Decision(False, "place_unknown")          # asked among people who know where they are; Tehran would be a guess
        if asks and len(asks) == len(segs) and all(i in SAFE_UNSOLICITED or (i == "knowledge" and pat) for _, i, pat in asks):
            self._last_unsolicited[chat_id] = now
            return Decision(True, "open_question")
        if self.mode == "active" and re.match(r"^(?:سلام|درود|صبح بخیر)\s*(?:به همه|بچه ?ها|دوستان|همگی)", plain(joined)):
            self._last_unsolicited[chat_id] = now
            return Decision(True, "group_greeting")
        return Decision(False, "human_conversation")
