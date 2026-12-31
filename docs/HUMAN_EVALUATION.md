# 🧑‍⚖️ Human evaluation

**Status: the package is complete, no person has rated anything yet.** Everything measured so far is measured by programs: which algorithm answers, whether a word of
sympathy appears, whether each question has its line. Whether a reply sounds natural or warm is a judgement of people. Until ratings exist, no document of this project may claim it.

There are two instruments. Use the blind comparison for any claim about a version. The older sheet (further down) is for looking at one version.

## Blind comparison of two versions

```bash
git worktree add ../old 1c4e7c3                                   # the version to compare with
python -m benchmarks.blind build ../rating --old ../old --raters 3
#   rater-1.html, rater-2.html, rater-3.html                      one for each person
#   KEY-do-not-share.json                                         which reply is whose; stays with the organiser
python -m benchmarks.blind score ../rating ratings/*.json --json result.json --csv result.csv
```

Keep the folder outside the repository. The messages are held-out ones: **whoever develops the bot must not open the pages or the key before all ratings are in**, and must not tune on the
comments before the evaluation is finished.

| Requirement | How it is met |
|---|---|
| blind | no page contains a version, a commit or a hint, not even in its source; ids are random |
| same messages | both versions answer the same message in a process of their own, with the same random seed; identical replies are shown once and count for both |
| random order | every rater gets another order, and the two replies to one message are kept apart |
| independent | one page and one file per person; the scorer refuses two files of one rater, foreign cards and values outside the scale |
| relevance is not naturalness | separate scales, never added up to one number |
| instructions | in Persian, on the first page |
| private | the page works offline and sends nothing; it asks for no name; ratings stay in the browser until the person exports them |

**Raters.** At least two, better three to five native speakers who write informal Persian every day and did not work on the bot. They agree to take part and can stop at any time. A sheet
has about 85 replies and takes 45 to 60 minutes; it can be continued later. They must not talk about the replies before everybody has finished.

**Scales**, 1 to 5, where 5 is always the good end: `correct` (semantic correctness), `natural`, `relevant` (to this message and this conversation), `emotion` (appropriate feeling), `fluent`
(Persian), `fresh` (not a worn-out or repeated phrase), `length` (not too much, not too little). **Yes or no:** `invented` (claims something from nowhere), `silent` (better to have said nothing).
**Labels**, any number: natural; understandable but robotic; irrelevant; incorrect; emotionally inappropriate; repetitive; unnecessarily verbose; should not have responded.

**Areas.** Drawn by chance from held-out rows: `remark`, `conversation`, `casual`, `short_informal`, `weather`, `everyday_request`, `several_requests`, `group` (often the right reply is silence).
The area `changed` holds messages chosen *because* the two versions answer differently. It shows the direction of a change best, but it does not represent everyday use, so it is scored apart and left out of `all`.

**The key also counts how many replies differ at all** (`replies_that_differ`). Read this first: where the two versions give the same reply, no rating can show an improvement.

**Result.** For each area and scale: the mean of both versions over the same messages, their difference, a 95 % interval (drawn from the messages again and again) and Cohen's kappa of the raters.
A difference counts only when its interval leaves out 0 and kappa is at least about 0.4. Every pair of ratings two or more points apart is listed; keep these in the report and do not ask people to change them.
With one rater the output says that it is an opinion. Report the number of raters and messages, both commits, all scales and also the bad ones.

**Limits.** Temperatures and web answers come from a simulated service, so the pages tell raters not to judge numbers. The remarks, group scenes and most casual messages were written by the authors of the bot, only the requests come from other people.
Real conversations of consenting members would be better; remove names, numbers and anything private before anybody sees them.

## One version, as a table

```bash
python -m benchmarks.human sheet conversations.csv                 # replies of this version
python -m benchmarks.human sheet all.csv --with older.csv          # optional: mixed with another version, unlabelled
python -m benchmarks.human sheet all.csv --unseen                  # recommended: adds 65 casual remarks nobody tuned on
```

Use `--unseen` for any claim about humour or naturalness: the other scenes were used during development. Do not read those rows before the ratings are in.

Give every rater a copy. The sheet opens in Excel, LibreOffice and Google Sheets. One row shows the group, the last six lines, the message and the reply.

| Column | Question | Values |
|---|---|---|
| `should_speak` | Should a polite member have said anything here at all? | y / n |
| `natural` | Does it sound like an Iranian friend wrote it? | 1 to 5 |
| `fits` | Does it answer this message in this context? | 1 to 5 |
| `tone` | Is the mood right: no jokes about sorrow, no coldness about joy? | 1 to 5 |
| `length` | Is it neither too short nor too long? | 1 to 5 |
| `comment` | What would you have written? | free text |

Leave a cell empty when it does not apply, for example `natural` for «(silence)». Rate all rows before talking about them.

### Result

```bash
python -m benchmarks.human score rater1.csv rater2.csv
```

It prints the average of each scale, the agreement of the raters (Cohen's kappa; quadratically weighted for the 1 to 5 scales, averaged over all
pairs) and every row where two people differ by two or more points. Keep these rows in the report. Do not average them away or ask people to
change their rating. With a kappa below about 0.4 the raters understood the question differently, and the average says little.

Report the number of raters and rows, the version, all averages and all kappas, also the bad ones. For a comparison of two versions, look up the
`id` of each row in the original sheets.

### Limits

The conversations in the sheet come from the development scenes, which the author of the bot wrote. Real conversations of consenting members are
better: export them only with permission, and remove names, numbers and anything private before they reach a rater.
