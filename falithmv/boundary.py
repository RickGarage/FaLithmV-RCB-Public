# -*- coding: utf-8 -*-
"""Where does one wish end and the next begin, when no «؟», full stop or new line says so?

A small linear model looks at the words on both sides of a gap, at what joins them (a comma, «و», «بعد», nothing)
and at what the intent model reads on each side. It is trained by ``training.train_intent`` on joined training
sentences, so it learns general signs (a finished question, a verb at the end) instead of a list of phrases.
"""
import re
import zlib

from .fa_text import plain
from .intent import evidence, model

BUCKETS = 1 << 13
WINDOW = 6                             # words of the right side that are looked at
CUT = 1.4                              # log-odds needed to cut at a comma, «و», «بعد» (0 when the two sides are clearly different wishes)
CUT_BARE = 3.5                         # the same where nothing but a space joins the words: a cut inside a phrase is worse than a missed one
SURE = 0.5                             # both sides of a bare cut must be a clear wish of their own
CUT_APART = 1.0                        # ... unless the two sides are clearly two different wishes: «خیلی خستم یه آهنگ بده»
CLEAR = 0.75
HINT = -3.0                            # below this the words alone rule a cut out and the intents are not computed
_GAP = re.compile(r"\s*[،,]\s*(?:(?:و|بعدش?|راستی)\s+)?|\s+(?:و|بعدش?|راستی|و بعدش?)\s+|\s+")
_NUM = re.compile(r"\d+")
_NUMBER = re.compile(r"(?:\d+|یک|دو|سه|چهار|پنج|شش|شیش|هفت|هشت|نه|ده|یازده|دوازده|سیزده|چهارده|پانزده|پونزده|شانزده|شونزده|هفده|هیفده|هجده|هیجده|نوزده|"
                     r"بیست|سی|چهل|پنجاه|شصت|هفتاد|هشتاد|نود|[آ-ی]*صد|هزار|میلیون|میلیارد|[آ-ی]+وم|سوم)$")
_CONDITION = re.compile(r"^(?:اگه|اگر|وقتی|چون|هر وقت|تا وقتی)(?!\S)")


def _joint(gap: str) -> str:
    g = gap.strip()
    return "," if g[:1] in ("،", ",") else g[:3] or "_"


def _hash(names) -> list:
    return sorted({zlib.crc32(n.encode("utf-8")) % BUCKETS for n in names})


def words_around(left: list, joint: str, right: list) -> list:
    a, a2, b, b2 = left[-1], " ".join(left[-2:]), right[0], " ".join(right[:2])
    out = [f"j:{joint}", f"a:{a}", f"a2:{a2}", f"b:{b}", f"b2:{b2}", f"ab:{a}|{b}", f"ja:{joint}{a}", f"jb:{joint}{b}",
           f"n:{min(len(left), 5)}", f"m:{min(len(right), 5)}", f"jn:{joint}{min(len(left), 3)}/{min(len(right), 3)}"]
    out += [f"e{n}:{a[-n:]}" for n in (1, 2, 3, 4)] + [f"s{n}:{b[:n]}" for n in (2, 3, 4)]
    out += [f"l:{w}" for w in left[-5:]] + [f"r:{w}" for w in right[:4]]
    return _hash(out)


def wishes(left: list, joint: str, right: list) -> list:
    x, y, z = evidence(" ".join(left)), evidence(" ".join(right)), evidence(" ".join(left + right))
    level = lambda e: "high" if e.p > 0.8 else "mid" if e.p > 0.5 else "low"                            # noqa: E731
    same = "same" if x.best == y.best else "other"
    drop = min(x.p, y.p) - z.p                               # two different wishes read together confuse the model
    return _hash([f"x:{x.best}/{level(x)}", f"y:{y.best}/{level(y)}", f"xy:{same}/{level(x)}/{level(y)}", f"jxy:{joint}/{same}/{level(x)}/{level(y)}",
                  f"d:{round(drop * 4)}/{same}", f"pair:{x.best}/{y.best}", f"z:{z.best == x.best}/{z.best == y.best}/{level(z)}"])


def _words(text: str) -> list:
    return _NUM.sub("0", plain(text)).replace("؟", " ").replace("،", " ").replace(",", " ").split()


def gaps(piece: str) -> list:
    """[(start, end, joint)] of every place where the piece could be cut."""
    return [(m.start(), m.end(), _joint(m.group())) for m in _GAP.finditer(piece) if 0 < m.start() and m.end() < len(piece)]


def split(piece: str, weights=None) -> list:
    w = weights or model().boundary
    start, out = 0, []
    for a, b, joint in gaps(piece):
        left, right = _words(piece[start:a]), _words(piece[b:])[:WINDOW]
        if not left or not right or right[0] == "که" or _CONDITION.match(" ".join(left)):
            continue
        if joint == "و" and _NUMBER.match(left[-1]) and _NUMBER.match(right[0]):
            continue                                                       # «صد و نود و شش» is one number
        s = sum(w[i] for i in words_around(left, joint, right))
        if s <= HINT:
            continue
        s += sum(w[i] for i in wishes(left, joint, right))
        x, y = evidence(" ".join(left)), evidence(" ".join(right))
        sure = min(x.p, y.p)
        apart = x.best != y.best and sure >= CLEAR
        if s <= ((CUT_APART if apart else CUT_BARE) if joint == "_" else 0.0 if apart else CUT):
            continue
        if joint != "_" or sure >= SURE:
            out.append(piece[start:a])
            start = b
    return out + [piece[start:]]
