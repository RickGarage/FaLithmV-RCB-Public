# 🧑‍⚖️ Human evaluation

**Status: not performed yet.** Nobody has rated the replies. The program measures whether the right algorithm answers (routing). Whether a reply
sounds natural, warm or funny is a judgement of people, and the two results are reported separately.

## Who rates

- At least two, better three to five native speakers who write informal Persian every day and did not work on the bot.
- They rate alone. They are told that the replies come from a program, but not which version wrote which reply.
- They agree to take part and can stop at any time. Do not store their names; `rater1.csv` is enough.

## How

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

## Result

```bash
python -m benchmarks.human score rater1.csv rater2.csv
```

It prints the average of each scale, the agreement of the raters (Cohen's kappa; quadratically weighted for the 1 to 5 scales, averaged over all
pairs) and every row where two people differ by two or more points. Keep these rows in the report. Do not average them away or ask people to
change their rating. With a kappa below about 0.4 the raters understood the question differently, and the average says little.

Report the number of raters and rows, the version, all averages and all kappas, also the bad ones. For a comparison of two versions, look up the
`id` of each row in the original sheets.

## Limits

The conversations in the sheet come from the development scenes, which the author of the bot wrote. Real conversations of consenting members are
better: export them only with permission, and remove names, numbers and anything private before they reach a rater.
