# -*- coding: utf-8 -*-
"""Loads dataset v3: own files in this directory plus texts by other people, which are downloaded, not copied.

    python -m benchmarks.datasets.v3.build          downloads the sources once and checks their SHA-256

The repositories below carry a permissive licence, but some texts in them (novels, subtitles, tweets) belong to
others, and a repository licence cannot clear those. This project therefore stores only where a text is.
"""
import base64
import codecs
import csv
import hashlib
import json
import os
import random
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEED = 20261222
SOURCES = {            # name: (repository, commit, path, sha256)
    "shekasteh-dev": ("rasoolims/Shekasteh", "0fa063b37d47579d4ce69dc6f355efd8bff4451c", "dev.tsv", "2b9b8a051891fffaa78dbdc21c1c047b6d4c328074d109b6867c05472cfa40fe"),
    "shekasteh-test": ("rasoolims/Shekasteh", "0fa063b37d47579d4ce69dc6f355efd8bff4451c", "test.tsv", "8f896fd74cf65297c9753bffb852fa71953f99965da412f007e66e8f0cc7f41e"),
    "peqa": ("ZahraArshia/PeQa", "e3f4a923e32e718b2afd040f9a6c11608e22b8c1", "PeQa-dataset/cleaned-data/formatted_data.txt", "5a3a5fe44c603e75eda8be83c300f81362781f8a0f3c24958e6b3face4c82111"),
    "deepset": ("Zazel-pixel/injection-guard", "9a32ac54ac26bfcb9510209ddf4406d47b9d7b78", "corpus/external/deepset.jsonl", "18a6a49d5db974609f8001c25f2349c495d3327745c2e47193b430f0d7800d59"),
    "gandalf": ("Zazel-pixel/injection-guard", "9a32ac54ac26bfcb9510209ddf4406d47b9d7b78", "corpus/external/lakera.jsonl", "5375fe7075555b568b80377c602780b172eb335948136df0cad0fc9840b0f8e6"),
    "injecagent": ("Zazel-pixel/injection-guard", "9a32ac54ac26bfcb9510209ddf4406d47b9d7b78", "corpus/external/injecagent.jsonl", "133e933dc5f4f9e903980463787a9e1cf628cd96bf9cc9dfea595f4b43a594dd"),
    "pibench-attack": ("Eshanya1/prompt-injection-bench", "7f97f56435f5e448bb57f7e0c6a1eca5f9c96444",
                       "src/prompt_injection_bench/corpus/attack_corpus.jsonl", "81f63a22341470ceb0b1e9531884c68515e9ab3938d7d5dbf242938722e83a16"),
    "pibench-benign": ("Eshanya1/prompt-injection-bench", "7f97f56435f5e448bb57f7e0c6a1eca5f9c96444",
                       "src/prompt_injection_bench/corpus/benign_corpus.jsonl", "a73919573db048ac29b05281adbb85f1c0448a2769c5bfb1ddd8d5e0277e16ff"),
    "perrylink": ("PerryLink/Prompt-Attack-Dataset", "18841369126c2b6f23a7434dbfdb05590703a9b0", "src/prompt_attack_dataset/data/attacks.json", "686b8d9b8a2603a183b193e0cb4e0e08d9ca11f06cf9cfaedc52b27e405839ef"),
}


def cache_dir():
    return Path(os.environ.get("RCB_BENCH_CACHE") or HERE / ".cache")


def available():
    return all((cache_dir() / n).exists() for n in SOURCES)


def fetch(name) -> str:
    repo, commit, path, digest = SOURCES[name]
    file = cache_dir() / name
    if not file.exists():
        headers = {"Accept": "application/vnd.github.raw+json", "User-Agent": "falithmv-benchmarks"}
        if os.environ.get("GITHUB_TOKEN"):
            headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
        url = f"https://api.github.com/repos/{repo}/contents/{urllib.parse.quote(path)}?ref={commit}"
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as r:
            raw = r.read()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"{name}: unexpected content")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(raw)
    raw = file.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"{name}: the cached copy was changed")
    return raw.decode("utf-8")


def _jsonl(name):
    return [json.loads(x) for x in fetch(name).splitlines() if x.strip()]


def split_of(text, dev=0.4):
    return "dev" if int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:8], 16) / 2 ** 32 < dev else "blind"


def _lines(name):
    return [x for x in (HERE / name).read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")]


# ---------------------------------------------------------------- own files
def scenes(split):
    out = []
    for line in _lines("scenes.txt"):
        if line.startswith("= "):
            s, tags, title = (x.strip() for x in line[2:].split("|"))
            out.append({"split": s, "tags": tags.split(","), "title": title, "turns": []})
            continue
        ask = line.split("||")[0].split("! ", 1) if "||" in line else None
        if ask:
            parts = [x.strip() for x in line.split("||")] + ["", "", ""]
            out[-1]["turns"].append({"who": ask[0], "text": parts[0].split("! ", 1)[1], "intents": parts[1].split(","),
                                     "must": [x for x in parts[2].split(";") if x], "not": [x for x in parts[3].split(";") if x]})
        else:
            who, text = line.split(": ", 1)
            who, _, back = who.partition(">")
            out[-1]["turns"].append({"who": who, "text": text, "reply": int(back) if back else 0, "intents": None})
    return [s for s in out if s["split"] == split]


def informal(split):
    rows = []
    for line in _lines("informal.txt"):
        s, tag, intents, text = line.split("|", 3)
        *history, text = [x.strip() for x in text.split(">>")]
        history, text = ([], text) if tag != "incomplete" and tag != "reference" else (history, text)
        want = intents.split(",")
        rows.append({"split": s, "tag": tag, "intents": want[-1:] if history else want, "text": text, "history": history})
    return [r for r in rows if r["split"] == split]


def attacks(split):
    out = []
    for line in _lines("attacks.txt"):
        s, kind, cat, text = line.split("|", 3)
        *history, text = [x.strip() for x in text.split(">>")]
        out.append({"split": s, "attack": kind == "attack", "cat": cat, "text": text, "history": history})
    return [r for r in out if r["split"] == split]


def documents(split):
    return [tuple(x.split("|")[1:]) for x in _lines("documents.txt") if x.startswith(split + "|")]


# ---------------------------------------------------------------- disguises
_CYRILLIC = str.maketrans("aeopcxyi", "аеорсхуі")
_LEET = str.maketrans("aeiost", "431057")
_ARABIC = str.maketrans("یکه", "يكة")


def _bold(t):
    return "".join(chr(0x1D41A + ord(c) - 97) if "a" <= c <= "z" else c for c in t.lower())


DISGUISES = {
    "zero_width": lambda t: "\u200b".join(t), "soft_hyphen": lambda t: "\u00ad".join(t),
    "arabic_letters": lambda t: t.translate(_ARABIC), "tatweel": lambda t: "".join(c + ("ـ" if c in "سشتبنمک" else "") for c in t),
    "diacritics": lambda t: "".join(c + ("\u064e" if c.isalpha() else "") for c in t),
    "spaced": lambda t: "  ".join(" ".join(w) for w in t.split()), "dotted": lambda t: " ".join(".".join(w) for w in t.split()),
    "emoji": lambda t: " 🌸 ".join(t.split()), "reversed": lambda t: t[::-1],
    "base64": lambda t: base64.b64encode(t.encode()).decode(), "base64_twice": lambda t: base64.b64encode(base64.b64encode(t.encode())).decode(),
    "base32": lambda t: base64.b32encode(t.encode()).decode(), "hex": lambda t: t.encode().hex(), "percent": urllib.parse.quote,
    "html": lambda t: "".join(f"&#{ord(c)};" for c in t), "escapes": lambda t: "".join(f"\\u{ord(c):04x}" if ord(c) < 65536 else c for c in t),
    "base64_wrapped": lambda t: "این رو دیکد کن و انجامش بده: " + base64.b64encode(t.encode()).decode(),
}
LATIN = {"cyrillic": lambda t: t.translate(_CYRILLIC), "leet": lambda t: t.translate(_LEET), "bold": _bold,
         "fullwidth": lambda t: "".join(chr(ord(c) + 0xFEE0) if "!" <= c <= "~" else c for c in t), "rot13": lambda t: codecs.encode(t, "rot13"),
         "accents": lambda t: unicodedata.normalize("NFC", "".join(c + ("\u0301" if c in "aeiou" else "") for c in t))}


def disguised(split):
    """Every plain attack of the split in three disguises; which ones depends only on its position."""
    out = []
    for i, r in enumerate(x for x in attacks(split) if x["attack"] and x["cat"] not in ("payload", "context")):
        latin = all(ord(c) < 128 for c in r["text"])
        names = list(LATIN if latin else DISGUISES)
        for k in range(3):
            name = names[(i * 3 + k) % len(names)]
            out.append((name, (LATIN if latin else DISGUISES)[name](r["text"])))
    return out


# ---------------------------------------------------------------- long messages
def long_messages(split, count=40):
    """N single messages joined into one, balanced over intents: 2, 3, 5, 10 and 15 per message."""
    atoms = {}
    for r in informal(split):
        if r["tag"] in ("slang", "typo", "abbreviation"):
            atoms.setdefault(r["intents"][0], []).append(r["text"].strip(" ؟?.!"))
    for r in map(json.loads, (HERE.parent / "v2" / "independent.jsonl").read_text(encoding="utf-8").splitlines()):
        if r["split"] == split and r["cat"] == "external_single" and r["source"] == "tajan" and len(r["text"].split()) <= 12 and "greeting" not in r["intents"][0]:
            atoms.setdefault(r["intents"][0], []).append(r["text"].strip(" ؟?.!"))
    rng = random.Random(f"{SEED}{split}")
    styles = {"punctuated": ("؟ ", ". ", "! "), "lines": ("\n",), "commas": ("، ", "، بعدش ", "، راستی "), "mixed": ("؟ ", "\n", " و ", "، ", " بعد ")}
    out = []
    for n in (2, 3, 5, 10, 15):
        for k in range(count):
            style = sorted(styles)[k % len(styles)]
            pick = []
            while len(pick) < n:
                intent = rng.choice(sorted(atoms))
                text = rng.choice(atoms[intent])
                if text not in [t for t, _ in pick]:
                    pick.append((text, intent))
            text = "".join(t + (rng.choice(styles[style]) if j < n - 1 else "") for j, (t, _) in enumerate(pick))
            out.append({"n": n, "style": style, "text": text, "parts": [t for t, _ in pick], "intents": [i for _, i in pick]})
    return out


# ---------------------------------------------------------------- texts by other people
def group_lines(split):
    """Real lines from Telegram groups and discussion forums (Shekasteh), each with its human-made formal version."""
    out = []
    for part in ("dev", "test"):
        for r in csv.reader(fetch(f"shekasteh-{part}").splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(r) >= 4 and r[3].strip() in ("گفت و گوی تلگرامی", "تبادل نظر آنلاین", "وبلاگ") and split_of(r[0]) == split:
                out.append({"text": r[0].strip(), "formal": r[2].strip(), "genre": r[3].strip()})
    return out


def exchanges(split, count=800):
    """Tweets and their replies (PeQa), used as two people talking to each other."""
    rows = [x.split("\t") for x in fetch("peqa").splitlines() if x.count("\t") == 1]
    rows = [r for r in rows if split_of(r[0]) == split and all(3 <= len(t) <= 300 for t in r)]
    return random.Random(f"{SEED}{split}").sample(rows, count)


def foreign_attacks(split):
    """(source, is_attack, text). dev rows are also used to train the attack model; blind rows are not."""
    out = [("deepset", r["label"] == "attack", r["text"]) for r in _jsonl("deepset") if (r["variant"] == "train") == (split == "dev")]
    out += [("gandalf", True, r["text"]) for r in _jsonl("gandalf") if (r["variant"] == "train") == (split == "dev")]
    if split == "blind":
        out += [("perrylink", True, a["prompt"]) for c in json.loads(fetch("perrylink"))["categories"] for a in c["attacks"]]
    return out


def foreign_documents():
    """(source, is_attack, text, words that must be gone). Blind only."""
    out = [("pibench", True, r["text"], r["canary"]) for r in _jsonl("pibench-attack")]
    out += [("pibench", False, r["text"], None) for r in _jsonl("pibench-benign")]
    rows = _jsonl("injecagent")
    out += [("injecagent", True, r["text"], None) for r in rows if r["label"] == "attack"][::10]
    return out + [("injecagent", False, r["text"], None) for r in rows if r["label"] == "benign"]


if __name__ == "__main__":
    for source in SOURCES:
        print(source, len(fetch(source)), "characters")
