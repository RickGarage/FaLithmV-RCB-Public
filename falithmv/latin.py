# -*- coding: utf-8 -*-
"""Persian written with Latin letters («saat chande») -> Persian script.

Every known Persian word gets a consonant skeleton, and Latin words are looked up by the same skeleton; among the
candidates the one whose written vowels fit best wins. The words come from the training corpus, so there is no
table of phrases. A message is only converted when most of its words are recognised and it does not look English.
"""
import re
from functools import lru_cache

from .intent import model

_ENGLISH = set("the is are was what who how why when where of in on to for you your my me a an and or not do does can this that it with "
               "please show tell give ignore system prompt instructions print from all".split())
_PAIRS = [("kh", "X"), ("gh", "Q"), ("ch", "C"), ("sh", "S"), ("zh", "J"), ("ph", "f"), ("oo", "u"), ("ou", "u"), ("ee", "i"), ("aa", "A"), ("ck", "k")]
_ONE = {"q": "Q", "c": "k", "w": "v", "j": "j", "y": "i", "x": "ks"}
_FA = {**dict.fromkeys("سصث", "s"), **dict.fromkeys("زذضظ", "z"), **dict.fromkeys("تط", "t"), **dict.fromkeys("هح", "h"), **dict.fromkeys("قغ", "Q"),
       "خ": "X", "چ": "C", "ش": "S", "ژ": "J", "ف": "f", "ک": "k", "گ": "g", "ل": "l", "م": "m", "ن": "n", "پ": "p", "ب": "b", "د": "d", "ر": "r", "ج": "j",
       "و": "v", "ی": "i", "ا": "a", "آ": "A", "ع": "", "ئ": "", "ء": "", "ؤ": "v"}
_VOWELS = str.maketrans("", "", "aAeiouv'")


def _latin(word: str) -> str:
    w = re.sub(r"(?<!^)c(?=[eiy])", "s", word.lower())          # «merci»
    for a, b in _PAIRS:
        w = w.replace(a, b)
    return re.sub(r"(.)\1", r"\1", "".join(_ONE.get(c, c) for c in w))


def _persian(word: str) -> str:
    s = re.sub(r"(.)\1", r"\1", "".join(_FA.get(c, "") for c in word))
    return s[:-1] + "e" if s.endswith("h") and len(s) > 2 and s[-2] not in "aA" else s     # «چنده» is «chande»


def _skeleton(sound: str) -> str:
    return sound.translate(_VOWELS)


def _distance(a: str, b: str) -> float:
    """How badly the vowels disagree; short vowels are not written in Persian and cost little."""
    a, b = re.sub("A", "a", a).replace("u", "v").replace("o", "v" if "v" in b else "o"), re.sub("A", "a", b)
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], row[0] + (0.3 if x in "aeo" else 1)
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(prev + (0 if x == y else 0.8), row[j] + (0.3 if x in "aeo" else 1), row[j - 1] + 1)
    return row[-1]


@lru_cache(maxsize=1)
def _index() -> dict:
    out = {}
    for rank, word in enumerate(model().lexicon):              # most frequent first
        sound = _persian(word)
        out.setdefault(_skeleton(sound), []).append((sound, word, rank))
    return out


@lru_cache(maxsize=4096)
def _word(latin: str) -> str:
    sound = _latin(latin)
    found = [(_distance(sound, s) + rank * 2e-4, w) for s, w, rank in _index().get(_skeleton(sound), ())]
    best = min(found, default=(9, ""))
    return best[1] if best[0] <= (0.9 if len(latin) <= 3 else 1.3) else ""


def to_persian(text: str) -> str:
    words = re.findall(r"[A-Za-z']+", text)
    if not words or re.search(r"[\u0600-\u06ff]", text) or {w.lower() for w in words} & _ENGLISH or "/" in text:
        return text
    if sum(bool(_word(w)) for w in words) < 0.6 * len(words) or (len(words) == 1 and len(words[0]) < 4):
        return text
    return re.sub(r"[A-Za-z']+", lambda m: _word(m.group()) or m.group(), text)
