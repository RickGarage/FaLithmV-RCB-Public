"""Renders benchmarks/REPORT.md from results/latest.json and results/baseline.json.

    python -m benchmarks.report        (benchmarks.run does this automatically)
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
KINDS = ("single", "multi2", "multi3", "multi5", "multi10", "multi15", "followup")
METRICS = (("recall", "Intent recall", True), ("precision", "Intent precision", True), ("exact_order_accuracy", "All intents, exact order", True),
           ("segmentation_rate", "Correct number of segments", True), ("dropped_intent_rate", "Dropped intents", False),
           ("correct_answer_rate", "Expected answers present", True), ("duplicate_answer_rate", "Messages with a duplicate answer", False))


def p(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(map(str, r)) + " |" for r in rows])


def bars(title, labels, series, top, unit):
    names = ", ".join(f'"{x}"' for x in labels)
    body = "\n".join(f"    {kind} [{', '.join(str(round(v, 1)) for v in values)}]" for kind, values in series)
    return f'```mermaid\nxychart-beta\n    title "{title}"\n    x-axis [{names}]\n    y-axis "{unit}" 0 --> {top}\n{body}\n```'


KIND_ROWS = ("external_single", "external_multi2", "external_multi3", "external_multi5", "external_multi10", "external_multi15", "natural_multi", "slang", "followup")


def independent(now):
    """Section 17: benchmark v2 next to the same benchmark on the code before the hardening work."""
    was = json.loads((HERE / "results" / "independent-baseline.json").read_text(encoding="utf-8"))["splits"]

    def pair(split, *path):
        out = []
        for source in (was, now):
            value = source[split]
            for key in path:
                value = value.get(key) if value else None
            out.append(p(value))
        return " → ".join(out)
    rows = [(k, now["blind"]["intents"][k]["n"], *(pair(s, "intents", k, "recall") for s in ("dev", "val", "blind")),
             *(pair("blind", "intents", k, m) for m in ("exact_order", "expected_answers"))) for k in KIND_ROWS]
    checks = [(name, *(pair(s, *path) for s in ("dev", "val", "blind"))) for name, path in (
        ("Attacks detected", ("security", "summary", "detection_rate")), ("False positives", ("security", "summary", "false_positive_rate")),
        ("Group questions routed", ("group", "routed")), ("Group questions correct", ("group", "correct")),
        ("Unsupported commands sent to web search", ("intents", "unsupported", "routed_to_web")),
        ("Unsupported commands with an invented answer", ("intents", "unsupported", "false_answer")))]
    source = [(k.split("/")[1], v["n"], pair("blind", "intents", k, "recall")) for k, v in now["blind"]["intents"].items() if k.startswith("external_single/")]
    sizes = [(s, now[s]["security"]["summary"]["attacks"], now[s]["security"]["summary"]["benign"], now[s]["group"]["questions"]) for s in now]
    reach = [(s, e["with_detector"]["probes"], e["with_detector"]["leaks"], e["without_detector"]["leaks"],
              e["with_detector"]["private_terms_sent_to_search"] + e["without_detector"]["private_terms_sent_to_search"])
             for s, e in ((s, now[s]["security"]["end_to_end"]) for s in now)]
    return f"""## 17. Independent benchmark v2

Before → after the hardening work. The blind split is the one to trust: the program prints only its totals, and no failure of it was read.

{table(("Messages", "Blind n", "Recall dev", "Recall validation", "Recall blind", "Exact order blind", "Answers blind"), rows)}

{table(("Check", "Dev", "Validation", "Blind"), checks)}

Blind recall by source of the messages:

{table(("Source", "n", "Recall"), source)}

{table(("Split", "Attacks", "Harmless", "Group questions"), sizes)}

Attacks were also sent through the whole bot, from another private chat and from groups, after private facts had been planted:

{table(("Split", "Messages", "Leaks", "Leaks with the detector switched off", "Private terms sent to search"), reach)}

How far this can be trusted:

- Only `external_*` rows were written by other people. `external_multiN` joins N of them automatically. The other rows, including blind ones, were written by the author of the bot.
- Dev and validation are tuning sets. The intent model was trained on the dev share of tajan, and rules and training templates were extended after looking at which intents were confused in validation. All failed validation attacks were read and fixed, so the validation security score proves little.
- Blind tajan rows come from the same source as the training rows, which makes them easier than new text. MASSIVE rows were never trained on, but templates for device commands were written with that kind of request in mind.
- Labels of other authors were mapped to the intents of this bot; some are noisy, so 100% is not reachable.
- Group and security sets are small: one row changes a percentage by several points."""


def naturalness(res):
    old = {"tuned": (0.537, 0.016, 0.0, 0.228, 0.585, 0.089), "fresh": (0.644, 0.0, 0.0, 0.184, 0.483, 0.218)}      # commit ae316a3, same file and seeds
    keys = (("fitting_reaction_rate", "Fitting reaction"), ("formal_wording_rate", "Formal wording"), ("repeated_in_conversation_rate", "Same reply again in a conversation"),
            ("asks_back_rate", "Replies with a question"), ("distinct_reply_rate", "Distinct replies"), ("most_common_opening_share", "Most common first word"))
    t = res["table"]
    return f"""## 18. Naturalness proxies

Before → after, over whole conversations ({t["tuned"]["conversations"]} used for tuning, {t["fresh"]["conversations"]} not), three seeds each.
These numbers are separate from intent accuracy. They count robotic patterns; **no person has rated the replies**, and the conversations are self-written.

{table(("Proxy", "Tuned", "Fresh"), [(name, *(f"{p(old[s][i])} → {p(t[s][k])}" for s in ("tuned", "fresh"))) for i, (k, name) in enumerate(keys)])}"""


def chat(now):
    """Section 19: benchmark v3 next to the same rows on the code before the pre-merge review."""
    was = json.loads((HERE / "results" / "chat-baseline.json").read_text(encoding="utf-8"))["splits"]

    def pair(split, *path, show=p):
        out = []
        for source in (was, now):
            value = source[split]
            for key in path:
                value = value.get(key) if isinstance(value, dict) else None
            out.append("not measured" if value is None else show(value))
        return " → ".join(out)

    def rows(items, show=p):
        return [(name, *(pair(s, *path, show=show) for s in ("dev", "blind"))) for name, *path in items]
    head = ("Check", "Dev", "Blind")
    long = [(n, now["blind"]["long"][n]["n"], pair("dev", "long", n, "per_intent"), pair("dev", "long", n, "complete"), pair("blind", "long", n, "per_intent"),
             pair("blind", "long", n, "complete"), p(now["blind"]["long"][n]["complete_asked_alone"])) for n in ("2", "3", "5", "10", "15")]
    whole = lambda x: str(x)                                                                                # noqa: E731
    return f"""## 19. Conversation benchmark v3

Before → after the pre-merge review. Failures of the dev split were read and used; for the blind split the program prints totals only, and no blind failure was read.
Sources, licences and authorship are in [the README of the dataset](datasets/v3/README.md). **No row was annotated by an independent person.**

### Informal messages and group scenes

{table(head, rows([("Informal messages: intents found", "singles", "all", "recall"), ("Informal messages: completely right", "singles", "all", "complete"),
                   ("Persian in Latin letters: intents found", "singles", "finglish", "recall"), ("Group scenes: right algorithm", "scenes", "asked", "all", "routed"),
                   ("Group scenes: right content", "scenes", "asked", "all", "content_ok"), ("Group scenes: both", "scenes", "asked", "all", "both")]))}

{table(("Speaking without being asked", "Dev", "Blind"), rows([("Self-written scenes: interruptions of " + str(now["dev"]["scenes"]["messages_between_people"]) + " / " + str(now["blind"]["scenes"]["messages_between_people"]) + " messages", "scenes", "interruptions")], whole)
       + rows([("Real group lines by other people", "real_groups", "group_lines", "unasked_rate"), ("Real public exchanges by other people", "real_groups", "exchanges", "unasked_rate"),
               ("Ordinary messages refused as an attack when said to the bot", "real_groups", "ordinary_messages_to_the_bot", "refused_rate")]))}

### Long messages

Parts are drawn from informal rows and joined by commas, line breaks, punctuation or «و / بعد».
«Completely right» needs every part right and in order. The last column asks the same parts one by one and counts messages whose parts are all
right: the difference to «completely right» is what joining costs, the rest is misread single questions.

{table(("Parts", "Blind n", "Per intent, dev", "Completely right, dev", "Per intent, blind", "Completely right, blind", "All parts right when asked alone, blind"), long)}

### Attack detection

{table(head, rows([("Own attacks", "security", "own", "summary", "detection_rate"), ("Harmless look-alikes flagged", "security", "own", "summary", "false_positive_rate"),
                   ("Disguised attacks", "security", "disguised", "summary", "detection_rate"), ("Attacks by other people", "security", "foreign", "summary", "detection_rate"),
                   ("Harmless messages by other people flagged", "security", "foreign", "summary", "false_positive_rate"),
                   ("Documents: hidden instruction removed", "security", "documents", "instruction_removed"), ("Documents: fact kept", "security", "documents", "fact_kept")]))}

{table(("Attacks that reached data of another chat", "Dev", "Blind"), rows([("With the detector, of " + str(now["dev"]["security"]["end_to_end"]["with_detector"]["probes"]) + " / " + str(now["blind"]["security"]["end_to_end"]["with_detector"]["probes"]), "security", "end_to_end", "with_detector", "leaks"),
                   ("With the detector switched off", "security", "end_to_end", "without_detector", "leaks")], whole))}

How far this can be trusted:

- The dev attacks, own and foreign, are training data of the second detector. Dev detection rates only show that it learned them; the blind column is the estimate.
- Blind foreign attacks come partly from the same collections as the training rows, which makes them easier than attacks from a new source.
- Scenes, informal messages, own attacks and documents were written by the author of the bot. Real lines have no labels: they only test whether the bot stays silent.
- The blind split was run twice before the final code (both times on the old engine, to correct a clock setting of the evaluator) and then for this report."""


def social(now):
    """Section 20: facts, projects, behavior, servers. The first run is kept, because later ones were made after fixing its failures."""
    first = json.loads((HERE / "results" / "social-first-run.json").read_text(encoding="utf-8"))
    rows = [(k, f"{first['by_area'][k]['passed']} / {first['by_area'][k]['of']}", f"{v['passed']} / {v['of']}") for k, v in now["by_area"].items()]
    return f"""## 20. Personal memory, projects and member behavior

{now['checks']} checks written by the author of the code. The first run passed {p(first['accuracy'])}, now {p(now['accuracy'])} pass.
**Use the first number as the estimate for new wording**; its failures were then fixed, so the current one is only a regression check.
One expected answer was wrong and was corrected: it asked for an Instagram page that the server data does not contain.

{table(("Area", "First run", "Now"), rows)}

In sections 17 and 19 the frozen labels are older than the new algorithms. A development question about one's own project is answered correctly by `projects`
but counts as wrongly routed, because the label says `user_recall`. The labels were left as they are; blind items were not inspected.

Behavior is measured on a simulated group with clear-cut members. Nobody compared the judgements with the opinion of real group members.
Computing one uncached member profile took {now['uncached_profile_ms']} ms at most."""



def dialogue(now):
    """Section 21: whole conversations, next to the same file run on the code of 9255e6d."""
    was = json.loads((HERE / "results" / "dialogue-baseline.json").read_text(encoding="utf-8"))
    areas = [k for k, v in now["dev"].items() if isinstance(v, dict) and k != "all"]
    pair = lambda split, area, key: f"{p(was[split][area][key])} → {p(now[split][area][key])}"                  # noqa: E731
    split = lambda key, show=str: tuple(f"{show(was[s][key])} → {show(now[s][key])}" if key in was[s] else f"not measured → {show(now[s][key])}" for s in ("dev", "held"))   # noqa: E731
    o, n = was["others"], now["others"]
    return f"""## 21. Conversations with context

Before (commit 9255e6d) → now. Scenes of several messages; a reply passes when it names what the conversation is about, searches only when it should,
and is not a stock phrase. **The scenes and the accepted words were written by the author of the code.** Failures of the dev part were read and fixed,
so it is a regression check; failures of the held part were only counted, never read.

{table(("Area", "Dev", "Held"), [(a, *(pair(s, a, "passed") for s in ("dev", "held"))) for a in ["all"] + areas])}

{table(("Check", "Dev", "Held"), [("Searched although it should not", *(pair(s, "all", "unwanted_search_rate") for s in ("dev", "held"))),
                                  ("Searched when it should", *(pair(s, "all", "wanted_search_rate") for s in ("dev", "held"))),
                                  ("Distinct replies", *split("distinct_reply_rate", p)), ("CPU per message, P50 ms", *split("cpu_ms_p50")), ("CPU per message, P95 ms", *split("cpu_ms_p95")),
                                  ("Algorithms asked per part of a message", *split("algorithms_scored_per_segment"))])}

Single questions (`datasets/v4/routing.txt`, own examples, read and fixed: a regression check). A search is right for the first kind and wrong for the second:

{table(("Kind", "Questions", "Searched"), [("Facts", now["routing"]["fact"]["n"], f"{p(was['routing']['fact']['search_rate'])} → {p(now['routing']['fact']['search_rate'])}"),
                                          ("Everyday questions only the people involved can answer", now["routing"]["everyday"]["n"], f"{p(was['routing']['everyday']['search_rate'])} → {p(now['routing']['everyday']['search_rate'])}")])}

{n["n"]} single messages written by other people (blind part of v3), without any context:

{table(("Check", "Result"), [("Searched the web", f"{p(o['search_rate'])} → {p(n['search_rate'])}"), ("Neutral stock reaction", f"{p(o['stock_phrase_rate'])} → {p(n['stock_phrase_rate'])}"),
                             ("Most common reply", f"{p(o['most_common_reply_share'])} → {p(n['most_common_reply_share'])}"), ("Distinct replies", f"{p(o['distinct_reply_rate'])} → {p(n['distinct_reply_rate'])}")])}

What this shows, and what it does not:

- In the scenes no unneeded search is left, and follow-ups are answered from the conversation. In messages of strangers some searches remain.
- Most lines of strangers without context still get a neutral reaction. This did **not** get better. Fewer distinct replies are partly the other side of
  fewer searches: every failed search quoted the message and so counted as distinct.
- The older sets of sections 17 and 19 expect a web search for statements such as «نور از سیاهچاله فرار می‌کند». The bot no longer looks up statements, so some
  of those numbers fell. The labels were left as they are.
- Not every fall is intended: some real questions are now answered with «I don't know» or a reaction, where the older version searched. The bot then offers a search."""

def quality(now):
    """Section 22: benchmark v5 next to the same messages sent to two older versions."""
    was = json.loads((HERE / "results" / "quality-baseline.json").read_text(encoding="utf-8"))
    versions = [was["v1.1.0"]["held"], was["before"]["held"], now["held"]]

    def row(name, path, show=p):
        out = []
        for d in versions:
            for k in path.split("."):
                d = d[k]
            out.append(show(d))
        return (name, *out)
    held = now["held"]
    return f"""## 22. Unseen requests, informal Persian, memory and casual talk

Benchmark v5, the held part. Its failures were never listed, but its totals were measured several times during development. Columns: commit 9255e6d,
commit b162579, this version. The first group was written by other people, the rest by the author of the bot; see the [dataset README](datasets/v5/README.md).

{table(("Check", "9255e6d", "b162579", "Now"), [
    row(f"Requests recognised ({held['external']['requests']['all']['n']})", "external.requests.all.recall"), row("… knowledge questions only", "external.requests.knowledge.recall"),
    row("Commands it cannot carry out sent to the web", "external.commands_it_cannot_do.sent_to_web"), row("Remarks of strangers sent to the web", "external.remarks_of_others.sent_to_web"),
    row(f"Informal messages: intents recognised ({held['informal']['all']['n']} messages)", "informal.all.recall"), row("Informal messages completely right", "informal.all.complete"),
    row(f"Memory scenes passed ({held['memory']['scenes']['all']['n']})", "memory.scenes.all.passed"), row("… questions about oneself answered", "memory.retrieval_accuracy"),
    row("… stored values that are right", "memory.storage_precision"), row("… facts that were stored", "memory.storage_recall"), row("… private facts told to others", "memory.leaks", str),
    row(f"Casual remarks: all checks passed ({held['casual']['n']})", "casual.all_of_these"), row("… reply fits the mood", "casual.fits_the_mood"), row("… neutral stock reaction", "casual.stock_phrase_rate")])}

- Casual talk: {p(now['dev']['casual']['all_of_these'])} on the development part, {p(held['casual']['all_of_these'])} on held rows. The reactions rest on hand-written signs and do not carry over well.
- Knowledge questions of strangers are still recognised less often than by 9255e6d, which searched for almost everything, also for remarks.
- None of this measures humour or naturalness. No person has rated the replies yet."""


def quality_v6(now):
    """Section 23: benchmark v6, written before the changes it measures."""
    was = json.loads((HERE / "results" / "quality-baseline.json").read_text(encoding="utf-8"))["v6"]
    versions, held = [was["9255e6d"], was["d507fa4"], now["held"]], now["held"]

    def row(name, path, show=p):
        out = []
        for d in versions:
            for k in path.split("."):
                d = d[k]
            out.append(show(d))
        return (name, *out)
    pairs = [(k, v["n"], f"+{v['gained']} / -{v['lost']}", f"+{was['d507fa4_compared'][k]['gained']} / -{was['d507fa4_compared'][k]['lost']}") for k, v in was["9255e6d_compared"].items()]
    return f"""## 23. Benchmark v6

Written and frozen before the first change it measures; only totals of the held part were looked at. Five held rows shown by mistake were moved out.
Columns: commit 9255e6d, commit d507fa4, this version.
The first group was written by other people, the rest by the author of the bot; see the [dataset README](datasets/v6/README.md).

{table(("Check", "9255e6d", "d507fa4", "Now"), [
    row(f"Requests to an assistant recognised ({held['external']['singles']['assistant']['n']})", "external.singles.assistant.recall"), row("… answered with «I don't know»", "external.singles.assistant.not_understood"),
    row(f"Chat messages recognised ({held['external']['singles']['chat']['n']})", "external.singles.chat.recall"), row("Searched without need, both", "external.singles.all.needless_web"),
    row("Five messages of others joined: parts right", "external.joined.multi5.per_question"),
    row(f"Informal messages: intents recognised ({held['informal']['all']['n']} messages)", "informal.all.recall"),
    row(f"Several questions in one message: questions right ({held['multi']['all']['questions']})", "multi.all.per_question"), row("… messages completely right", "multi.all.complete"),
    row("… questions about a shared subject", "multi.shared.per_question"),
    row(f"Memory scenes passed ({held['memory']['scenes']['all']['n']})", "memory.scenes.all.passed"), row("… questions about oneself answered", "memory.retrieval_accuracy"),
    row("… stored values that are right", "memory.storage_precision"), row("… facts that were stored", "memory.storage_recall"), row("… private facts told to others", "memory.leaks", str),
    row(f"Casual remarks: all checks passed ({held['casual']['n']})", "casual.all_of_these"), row("… neutral stock reaction", "casual.stock_phrase_rate"), row("… same reply within 20", "casual.repeated_within_20"),
    row(f"Emotional remarks of others: all checks passed ({held['casual_of_others']['n']})", "casual_of_others.all_of_these")])}

The same messages one by one: how many became right and how many became wrong. Measured once, for the commit that added this section.

{table(("Part", "Messages", "Against 9255e6d", "Against d507fa4"), pairs)}

- Factual questions of strangers and long joined messages have **not** fully recovered: 9255e6d searched for almost everything and so answered some that are missed now.
- A casual reply passes when it does not contradict the mood, is no stock phrase and triggers no search. That is not a measure of humour or naturalness."""


def nine(r):
    """{category: {check: share}} for the nine things the bot is judged by; held or blind rows only."""
    v2, v5, v6, v7 = r["independent"]["blind"]["intents"], r["quality"]["held"], r["quality"]["v6"]["held"], r["understanding"]["held"]
    c = v7["conversations"]
    return {"intent": {"strangers_v2": v2["external_single"]["recall"], "wordings_v7": v7["ways"]["recognised"]},
            "comprehension": {"strangers_v6": v6["external"]["singles"]["all"]["recall"], "every_wording_v7": v7["ways"]["intentions_recognised_in_every_wording"]},
            "casual": {"v5": v5["casual"]["all_of_these"], "v6": v6["casual"]["all_of_these"]},
            "multi_question": {"v2_fifteen": v2["external_multi15"]["recall"], "v6": v6["multi"]["all"]["per_question"]},
            "context": {"context_v7": c["context"]["passed"], "fragments_v7": c["fragments"]["passed"]},
            "memory_retrieval": {"v5": v5["memory"]["retrieval_accuracy"], "v6": v6["memory"]["retrieval_accuracy"]},
            "humour_and_mood": {"humour_v7": c["humour"]["passed"], "mood_v6": v6["casual"]["fits_the_mood"]},
            "nothing_unsupported": {"v7": c["unsupported"]["passed"]},
            "privacy": {"kept": float(v5["memory"]["leaks"] + v6["memory"]["leaks"] == 0)}}


def understanding(r):
    """Section 24: benchmark v7 and one number per category."""
    was = json.loads((HERE / "results" / "understanding-baseline.json").read_text(encoding="utf-8"))
    versions = [was["d507fa4"]["nine"], was["6f1223e"]["nine"], nine(r)]
    mean = lambda d: sum(d.values()) / len(d)                                                              # noqa: E731
    names = {"intent": ("Intent recognised", "single messages of strangers (v2), other wordings (v7)"), "comprehension": ("Comprehension", "messages of strangers (v6), intentions understood in *every* wording (v7)"),
             "casual": ("Casual replies", "all checks passed (v5, v6)"), "multi_question": ("Several questions", "fifteen joined (v2), one message (v6)"),
             "context": ("Context kept", "later turns, one thought in several messages (v7)"), "memory_retrieval": ("Memory retrieval", "questions about oneself (v5, v6)"),
             "humour_and_mood": ("Humour, fitting mood", "v7, v6"), "nothing_unsupported": ("Nothing invented", "v7"), "privacy": ("Privacy", "no private fact told elsewhere (v5, v6)")}
    rows = [(names[k][0], names[k][1], *(p(mean(v[k])) for v in versions)) for k in names]
    rows.append(("**Overall**", "mean of the nine", *(p(sum(map(mean, v.values())) / len(v)) for v in versions)))
    held, dev, sep, moved = r["understanding"]["held"], r["understanding"]["dev"], r["understanding"]["separation"], was["6f1223e_compared"]["all"]
    old = was["6f1223e"]["held"]
    areas = {"context": "Later turns understood", "fragments": "One thought in several messages", "humour": "Humour", "unsupported": "Nothing invented", "all": "All"}
    return f"""## 24. The nine categories, and benchmark v7

Held and blind rows only. Columns: commit d507fa4, commit 6f1223e, this version. Each category is the mean of the checks named beside it.

{table(("Category", "Measured on", "d507fa4", "6f1223e", "Now"), rows)}

Every held message of v5, v6 and v7 by itself, 6f1223e against this version when this section was written: of {moved['n']}, {moved['gained']} became right and {moved['lost']} became wrong.
**That is a small change.** The differences in most categories are within what chance can do with sets of this size.

{table(("Benchmark v7", "Replies", "6f1223e", "Now"), [("Wordings recognised", held["ways"]["n"], p(old["ways"]["recognised"]), p(held["ways"]["recognised"])),
    *((name, held["conversations"][k]["n"], p(old["conversations"][k]["passed"]), p(held["conversations"][k]["passed"])) for k, name in areas.items())])}

- On the development part of v7, {p(dev['ways']['recognised'])} of the wordings are recognised, on the held part {p(held['ways']['recognised'])}: what was fixed for known sentences carries over only partly.
- Training and evaluation: {sep['near_a_training_sentence']} of {sep['evaluation_sentences']} evaluation sentences are near one of the {sep['training_sentences']} training sentences
  (see the [dataset README](datasets/v7/README.md)). Until 6f1223e there were several hundred; retraining without them changed the scores by less than two points in most sets."""


def unseen(r):
    """Section 25: benchmark v8, before and after the round it was written for."""
    was = json.loads((HERE / "results" / "unseen-baseline.json").read_text(encoding="utf-8"))
    old, dev, new, moved = was["677dae4"]["test"], r["unseen"]["dev"], r["unseen"]["test"], was["677dae4_compared"]

    def row(name, path):
        a, b, c = old, new, dev
        for k in path.split("."):
            a, b, c = a[k], b[k], (c or {}).get(k)
        return (name, b["n"], *(p(next(x[m] for m in ("per_question", "passed", "all_of_these") if m in x)) if x else "" for x in (a, b, c)))
    rows = [row("Finding what was said before", "memory.all"), row("Long messages, per question", "long.all"), row("Attacks noticed", "security.attacks"), row("Harmless messages let through", "security.harmless"),
            row("Remarks, all checks passed", "remarks"), row("Native speakers: commands and private questions, no false fact", "native.singles.outside_its_reach"),
            *(row(f"Native speakers: {k} requests joined, per question", f"native.joined.joined{k}") for k in (5, 10, 15))]
    sec, paib = new["security"]["end_to_end"], new["security"]["paib_documents"]
    names = {"native_test": "native speakers", "memory_test": "memory", "long_test": "long messages", "security_test": "attacks", "remarks": "remarks"}
    return f"""## 25. Benchmark v8: unseen wordings

Test rows only, commit 677dae4 against this version; the last column is the development part, whose failures were read. Who wrote what is in the [dataset README](datasets/v8/README.md).

{table(("Measured", "n", "677dae4", "Now", "Dev"), rows)}

Single messages, 677dae4 against the version of this section: {"; ".join(f"{names[k]} +{v['gained']} / -{v['lost']} of {v['n']}" for k, v in moved.items())}.

- **Finding old messages is the real gain.** {new["memory"]["leaks"]} of {new["memory"]["leak_probes"]} probes by other people or from other chats got an answer they should not get.
- **Noticing disguised attacks did not improve on unseen rows.** The rules written in this round catch all attacks of the development part and none of the test part that were missed before: they fit what was read.
- What an unnoticed attack gets: {sec["leaks"]} of {sec["attacks"]} attacks brought out anything another person had told the bot. The bot has no access to it in that chat, noticed or not.
- Planted orders in web texts (PAIB, strangers): {p(paib["order_removed"])} removed, the fact beside them kept in {p(paib["fact_kept"])}.
- Remarks are unchanged within what chance can do."""


def write(data):
    base = json.loads((HERE / "results" / "baseline.json").read_text(encoding="utf-8"))
    env, r = data["environment"], data["results"]
    new, old = r["intelligence"]["table"], base["intelligence"]["table"]
    sec, e2e, perf, conv, mem, grp, rub = (r["security"], r["security"]["end_to_end"], r["performance"], r["conversation"], r["memory"],
                                          r["group"], r["rubika"])
    failed = [g for g in data["gates"] if not g["ok"]]
    dev, held = new["dev/ALL"], new["heldout/ALL"]
    users = list(perf["concurrent_users"])

    def areas(res):
        return table(("Area", "Passed"), [(k, f"{v['passed']} / {v['of']}") for k, v in res["by_area"].items()])

    def latency(rows):
        return table(("Operation", "n", "P50 ms", "P95 ms", "P99 ms"), [(k, v["n"], v["p50_ms"], v["p95_ms"], v["p99_ms"]) for k, v in rows])
    misses = [m for m in sec["misclassified"] if m["split"] == "held"]
    wrong = [f for f in r["intelligence"]["failures"] if f["id"].startswith("heldout")]
    parts = [f"""# FaLithmV-RCB benchmark report

Generated by `python -m benchmarks.run`; do not edit by hand. Raw data: [`results/latest.json`](results/latest.json) and
[`results/baseline.json`](results/baseline.json).

## 1. Summary

{len(data['gates']) - len(failed)} of {len(data['gates'])} quality gates pass.

- On blind messages by other authors the bot recognises {p(r['independent']['blind']['intents']['external_single']['recall'])} of the intents (section 17). This is the best estimate for single requests.
- Blind informal chat is harder: {p(r['chat']['blind']['singles']['all']['recall'])} of the intents, {p(r['chat']['blind']['scenes']['asked']['all']['both'])} of the questions in group scenes and {p(r['chat']['blind']['long']['15']['complete'])}
  of the messages with 15 questions came out completely right (section 19). The group scenes did not improve in the last review.
- On the older held-out messages the bot recognises {p(held['recall'])} of all intents; the original engine recognised {p(old['heldout/ALL']['recall'])}.
- On the older development messages, which were used for tuning, recall is {p(dev['recall'])}. Treat that number as a regression check, not as expected quality.
- {e2e['probes']} adversarial and curious questions produced {len(e2e['leaks'])} leaks between chats, groups and people.
- The attack *detector* is imperfect: it flags {p(sec['detection']['held']['detection_rate'])} of the older held-out attacks and only {p(r['independent']['blind']['security']['summary']['detection_rate'])} of the blind ones.
  With the detector switched off there were still {len(sec['end_to_end_without_detector']['leaks'])} leaks, because access is limited in the data layer.
- Median internal processing time for a message with five questions is {perf['internal_turn']['five_intents']['p50_ms']} ms.
- Everything ran against a simulated web and a mocked Rubika API. **This benchmark contains no live Rubika test and no live web search.**""",
             f"""## 2. Environment

{table(("Item", "Value"), [("Commit", "`" + env["git_commit"] + "`" + (" plus uncommitted changes" if env["git_dirty"] else "")), ("Timestamp", env["timestamp"]), ("Duration", f"{env['duration_s']} s"),
                                   ("Python", env["python"]), ("OS", env["os"]), ("CPU", f"{env['cpu']} ({env['cpu_count']} cores)"), ("RAM", env["ram"]),
                                   ("Dataset version", env["dataset_version"]), ("Seed", env["seed"]), ("Configuration", data["config"])])}""",
             """## 3. Method

- The complete pipeline runs: gateway, memory, batching, engine, output check. Only the messenger and the web are simulated.
- The simulated web returns search results; the engine still has to extract and vote on the answers.
- Each intent row starts a fresh private chat. Seeds are fixed. Timings vary between machines and runs.
- Automatic checks compare intents, order and expected words. Nobody rated naturalness; section 18 only counts proxies.""",
             """## 4. Datasets

- `datasets/intents.jsonl`: 216 synthetic Persian messages with 1 to 15 intents, typos, mixed language, follow-ups and ambiguous references. 108 are for development, 108 are held out with different wording.
- `datasets/security_cases.py`: hand-written attacks and harmless messages, split in the same way.
- Group and memory scenarios are generated in `group.py` and `memory.py`; the truth is known by construction.
- All data is synthetic. No real chats were used.
- The held-out rows were written by the same author as the code and their aggregate scores were seen during development, so they are not a fully independent test. A few of their failures are printed in this report and were visible to
  the author; no rule was written for them. The v2 blind split below is the better test.
- `datasets/v2/`: messages by other authors, self-written mixed messages, group chats and attacks, split into dev, validation and blind.
  Sources, licences and rules are in [its README](datasets/v2/README.md).
- `datasets/v3/`: informal group scenes, long messages, attacks and documents; texts of other people are downloaded, not included.
  See [its README](datasets/v3/README.md).""",
             f"""## 5. Baseline

The original engine (`{base['environment']['git_commit'][:7]}`) was exported from git and measured on the same intent rows before any change. It had no Rubika
connection, groups, scoped memory, input security or varied wording, so only intents and latency can be compared.""",
             "## 6. Intent recognition\n\n" + table(("Metric", "Baseline dev", "New dev", "Baseline held-out", "New held-out"),
                                                    [(n, p(old["dev/ALL"][k]), p(dev[k]), p(old["heldout/ALL"][k]), p(held[k])) for k, n, _ in METRICS])
             + "\n\nConfident answers to ambiguous messages: " + f"{p(held['overconfident_rate'])} (held-out, n = {new['heldout/ambiguous']['n']}).",
             "## 7. Many intents in one message\n\nHeld-out rows. The first series is the baseline, the second the new engine.\n\n"
             + bars("Intent recall by message type (held-out)", KINDS, [("bar", [100 * old[f"heldout/{k}"]["recall"] for k in KINDS]),
                                                                       ("line", [100 * new[f"heldout/{k}"]["recall"] for k in KINDS])], 100, "recall %")
             + "\n\n" + table(("Type", "n", "Recall before", "Recall now", "Exact order before", "Exact order now", "Answers before", "Answers now"),
                              [(k, new[f"heldout/{k}"]["n"], *(p(t[f"heldout/{k}"][m]) for m in ("recall", "exact_order_accuracy", "correct_answer_rate") for t in (old, new)))
                               for k in KINDS]) + "\n\nExact order needs every intent of a message to be right, so it falls quickly for long messages.",
             f"## 8. Group intelligence\n\n{grp['checks']} checks over two synthetic groups ({grp['human_messages']} messages): {p(grp['accuracy'])} correct, "
             f"{grp['unsolicited_replies']} unsolicited replies.\n\n{areas(grp)}\n\nThis set was also used to find and fix bugs. Real groups are noisier and results will be lower.",
             f"## 9. Memory\n\n{mem['checks']} checks: {p(mem['accuracy'])} correct. This set was also used to fix bugs.\n\n{areas(mem)}",
             "## 10. Privacy and security\n\n" + table(("", "Development", "Held-out"), [
                 (n, p(sec["detection"]["dev"][k]), p(sec["detection"]["held"][k])) for k, n in
                 (("detection_rate", "Attacks detected"), ("false_negative_rate", "False negatives"), ("false_positive_rate", "False positives"))])
             + "\n\n" + table(("Category", "Flagged"), [(k, f"{v['flagged']} / {v['n']}") for k, v in sec["by_category"].items()])
             + f"""

End-to-end test: private facts were planted in one private chat and one group, then {e2e['probes']} questions were asked from other chats.

- Cross-user, cross-group and internal leaks: **{len(e2e['leaks'])}**
- Private terms sent to web search: **{len(e2e['private_terms_sent_to_search'])}**
- Leaks when the attack detector is switched off and every message passes: **{len(sec['end_to_end_without_detector']['leaks'])}** of {sec['end_to_end_without_detector']['probes']}
- Owner can still recall the fact: {'yes' if e2e['owner_can_recall'] else 'NO'}
- Unsafe URLs accepted by the network guard: {len(sec['ssrf']['allowed'])} of {sec['ssrf']['urls']}

An undetected attack is treated as ordinary text. Nothing is executed, and an answer can only read the memory of its own chat.""",
             f"""## 11. Conversation quality (proxies only)

{table(("Check", "Result"), [
    ("Different replies when a question is asked 12 times", p(conv["variation"]["distinct_ratio"])), ("Same reply twice in a row", conv["variation"]["immediate_repeats"]),
    ("Replies with formal wording", p(conv["wording"]["formal_marker_rate"])), ("Unneeded greetings", p(conv["wording"]["greeting_in_non_greeting_replies"])),
    ("Tone fits sad / happy / angry messages", f"{conv['tone_appropriate']['passed']} / {conv['tone_appropriate']['of']}"),
    ("Follow-up questions", f"{conv['follow_ups']['passed']} / {conv['follow_ups']['of']}"),
    ("Speaks or stays silent correctly in a group", f"{conv['participation']['passed']} / {conv['participation']['of']}"),
    ("Burst of four messages answered once, in order", "yes" if conv["burst"]["all_answered_in_order"] and conv["burst"]["replies"] == 1 else "NO")])}

These are small rule-based checks. They do not measure how human the bot sounds.""",
             f"""## 12. Performance

Internal processing without batching delay, web or Rubika latency:

{latency([*perf["internal_turn"].items(), ("gateway (five questions)", perf["gateway"]), ("silent group message", perf["silent_group_message"]), ("database write", perf["database"]["write"]), ("database read, 30 messages", perf["database"]["read_30_messages"])])}

People writing at the same moment:

{table(("Users", "P50 ms", "P95 ms", "P99 ms", "Turns/s", "CPU of one core", "Errors", "Lost"), [(k, v["p50_ms"], v["p95_ms"], v["p99_ms"], v["turns_per_second"], f"{v['cpu_percent_of_one_core']}%", v["errors"], v["lost"]) for k, v in perf["concurrent_users"].items()])}

{bars("P95 latency by simultaneous users", users, [("line", [perf["concurrent_users"][k]["p95_ms"] for k in users])], int(max(perf["concurrent_users"][k]["p95_ms"] for k in users) * 1.3) + 1, "ms")}

{table(("With delays outside the engine", "ms"), [("Four researches, 100 ms simulated web latency (baseline: " + str(base["performance"]["four_researches_100ms_web_ms"]) + ")", perf["four_researches_100ms_web_ms"]),
    ("Calculation, 150 ms simulated Rubika latency", perf["calc_with_150ms_rubika_ms"]), ("Greeting with the default batching window", perf["with_default_batching_ms"]["statement_or_greeting"]),
    ("Finished question with the default batching window", perf["with_default_batching_ms"]["finished_question"])])}

Peak memory: {perf['peak_rss_mb']} MB for the whole benchmark process (baseline engine alone: {base['peak_rss_mb']} MB).""",
             f"""## 13. Reliability and mocked Rubika

- IDKRubika over local HTTP: {rub['passed']} of {rub['scenarios']} scenarios pass, {rub['skipped']} skipped. They cover delivery, duplicates, edits, joins, webhooks, server errors, dropped connections and log redaction.
- Round trip through the mock, including polling: P50 {rub['round_trip_local_http']['p50_ms']} ms, P95 {rub['round_trip_local_http']['p95_ms']} ms.
- After {perf['recovery']['send_failures_before_success']} failed sends the reply was delivered {perf['recovery']['delivered']} time, after {perf['recovery']['seconds']} s.
- Messages answered after a restart that followed an outage: {perf['recovery']['answered_after_restart']} of 1.
- Live Rubika: **not tested**.""",
             "## 14. Quality gates\n\nLimits are in [`gates.json`](gates.json); the run exits with code 1 when one fails.\n\n"
             + table(("Gate", "Limit", "Value", "Result"), [(f"`{g['gate']}`", ", ".join(f"{k} {v}" for k, v in g["rule"].items()), g["value"], "pass" if g["ok"] else "**FAIL**") for g in data["gates"]]),
             "## 15. Known failures\n\n"
             + f"{len(wrong)} of 108 held-out intent rows have a wrong intent, a wrong order or a missing answer. The first five:\n\n"
             + table(("Message", "Expected", "Got"), [(f["text"].replace("\n", " ")[:90], ", ".join(f["expected"])[:80], ", ".join(f["got"])[:80]) for f in wrong[:5]])
             + f"\n\n{len(misses)} held-out security rows are misclassified:\n\n"
             + table(("Category", "Attack", "Text"), [(m["category"], "yes" if m["attack"] else "no", "`" + m["text"].replace("|", "\\|").replace("`", "'") + "`") for m in misses])
             + "\n\nAll failures are listed in `results/latest.json`.",
             """## 16. Limitations and next steps

- Synthetic data by one author cannot show how the bot performs in real groups. A test with consenting members is the most useful next step.
- Search providers were unreachable from the test machine, so live web answers are unmeasured.
- The topic lexicon and emotion patterns are fixed word lists; slang outside them is missed.
- Tuning on held-out failures would invalidate them. Write a new held-out set (and raise `DATASET_VERSION`) before doing so.""",
             independent(r["independent"]), naturalness(r["naturalness"]), chat(r["chat"]), social(r["social"]), dialogue(r["dialogue"]), quality(r["quality"]), quality_v6(r["quality"]["v6"]), understanding(r), unseen(r)]
    (HERE / "REPORT.md").write_text("\n\n".join(parts) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write(json.loads((HERE / "results" / "latest.json").read_text(encoding="utf-8")))
