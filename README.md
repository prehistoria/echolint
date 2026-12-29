# echolint

[![CI](https://github.com/prehistoria/echolint/actions/workflows/ci.yml/badge.svg)](https://github.com/prehistoria/echolint/actions/workflows/ci.yml)

Find wording that repeats across a whole set of texts when nobody meant it to.

Say you have 3,000 product descriptions. Two hundred of them mention "a slow Sunday morning". Each one reads fine on its
own, so nobody notices until a customer does. echolint reads the whole set at once (a database column, a folder, a CSV
or JSONL export) and lists the phrases, openers, closers and sentence patterns that turn up far more than they should.

It was made with AI-generated copy in mind, because a model asked for the same thing a thousand times falls into habits.
It works just as well on text written by people.

**It can't tell whether text was written by AI, and it doesn't try to.** A finding means "this repeats a lot", nothing
more. Please don't use it to accuse anyone.

- Runs on your machine. It uses no AI, sends nothing anywhere, and has nothing else to install.
- Never writes to your files or your database.
- Knows that some repetition is fine, and lists what it left out and why.

## Install

You need Python 3.11 or newer. echolint isn't on PyPI yet, so install it from GitHub:

```
pip install "git+https://github.com/prehistoria/echolint"
```

To read from Postgres, add the extra:

```
pip install "echolint[postgres] @ git+https://github.com/prehistoria/echolint"
```

## Try it

The [examples](examples) folder has 48 made-up product descriptions. From a copy of this repository:

```console
$ echolint scan examples/shop.csv --field description --profile product-copy
description: 48 records, 1,007 words, profile product-copy

  1. VARIATIONS  "slow * morning"
     7 records (15%), score 8
     Why: One phrase with a word swapped. In this much text, a phrase like this could be expected
     less than once.
     Words used: sunday (1), winter (1), weekend (1), spring (1), saturday (1), holiday (1)
     HG-001: Made for a [slow Sunday morning] at home.
     HG-005: A good pick for a [slow winter morning] with the radio on.
     HG-010: It suits a [slow weekend morning] and two large cups.

  2. CLOSER  "with no fuss at all"
     5 records (10%), score 7
     Why: 10% of passages end this way. In a set this size that could be expected less than once.
     HG-006: ...long spout reaches the back of a deep shelf, [with no fuss at all].
     HG-013: ...adjusts from fine to coarse with one turn, [with no fuss at all].
     HG-023: The lid doubles as a tray, [with no fuss at all].

  3. OPENER  "whether you're"
     7 records (15%), score 3
     Why: 15% of passages start this way. In a set this size that could be expected about once.
     HG-003: [Whether you're] baking bread or cleaning fish, the deep pocket...
     HG-008: [Whether you're] reaching a top cupboard or changing a bulb, it...
     HG-014: [Whether you're] drying glasses or wrapping a loaf, the waffle...

3 findings.

Repeated, but probably fine:
  "Ships within two working days." in 48 records: the same sentence is in 100% of records, so it
    looks like boilerplate
```

Findings are sorted by score, which says how surprising the count is for a set this size. A score of 3 is about a one in
a thousand chance if the text were ordinary, and 6 is about one in a million. Use it to decide what to read first.

## What it looks for

| Label | What it means |
| --- | --- |
| SENTENCE | The same whole sentence, word for word |
| OPENER | Many passages start the same way |
| CLOSER | Many passages end the same way |
| PHRASE | The same three or more words, anywhere |
| VARIATIONS | A phrase with one word swapped: "slow winter morning", "slow spring morning" |
| SHAPE | Sentences built the same way around different words: "come for the …, stay for the …" |
| NEAR MATCH | Clauses that are almost the same but not quite (legal profile) |
| RULE | A writing habit from a rule pack, or one of your own rules |

A passage is a paragraph, a list item, or a whole short record. Each habit is reported once, in its longest useful form.

## Wanted and unwanted repetition

Plenty of repetition is there on purpose. echolint handles that in five ways:

1. **Profiles** set how much repetition is normal for a kind of text.
2. **Boilerplate** is left out. A sentence found in half of all records (30% for product copy and support) is assumed to
   be a footer or a notice. It's listed under "Repeated, but probably fine" so you can check.
3. **An allow list** holds phrases that may repeat.
4. **Columns and folders** can each have their own settings.
5. **Names** of people, places and brands are ignored, going by their capital letters.
6. **Things your texts are about**, such as "king size bed" or "off street parking", are told apart from ways of speaking,
   such as "everything you need".

The report ends with a list called "Repeated, but probably fine". It holds the things from point 6 and whatever was left
out because of points 2 and 3, each with the reason. On a set of Airbnb listings it starts like this:

```
Repeated, but probably fine:
  "fully/well equipped kitchen" in 301 records: names a thing
  "free on street parking" in 127 records: names a thing
```

Nothing on that list fails a CI check or ends up in the guidance. Point 6 goes by the form of the phrase, so it can be
wrong. I labeled 42 phrases from job ads and wine reviews by hand before seeing what echolint made of them: it set apart
18 of the 22 that named a thing, and 1 of the 20 that were habits. Set `subject_terms = false` to turn it off.

```console
$ echolint profiles
general       Any prose. The default.
marketing     Landing pages, emails and ads. Same limits as general, with sign-up and legal lines allowed.
product-copy  Many short descriptions of similar things. Allows a bit more repetition, plus care and shipping lines.
support       Help articles and replies. Steps and courtesies repeat on purpose, so the limits are looser.
legal         Contracts and policies. Repeated wording is expected, so it looks for clauses that nearly match instead.
```

To skip part of a Markdown or text file, put `<!-- echolint: off -->` before it and `<!-- echolint: on -->` after it.

### Legal text

Contracts repeat themselves on purpose, so the legal profile doesn't report repeated wording at all. It looks for the
opposite problem: a clause that matches the others except for one detail.

```console
$ echolint scan examples/contracts --profile legal
all text: 4 records, 336 words, profile legal

  1. NEAR MATCH  "either party may end this agreement by giving the other party at least sixty 60 days ..."
     1 record (25%), score 12
     Why: 89% the same as wording used 3 times elsewhere: "thirty (30)" became "sixty (60)". Check
     that the difference is meant.
     examples/contracts/calder.md:9: ...agreement by giving the other party at least [thirty (30)]
       days written notice.
     examples/contracts/whitby.md:9: ...agreement by giving the other party at least [sixty (60)]
       days written notice.

1 finding.

Repeated, but probably fine:
  "customer" in 4 records: a defined term
  "goods" in 4 records: a defined term
  "supplier" in 4 records: a defined term
```

Defined terms, such as "Supplier" above, are picked up from the text. If two clauses differ only in who is named, that's
not reported. That also means it won't notice a change of country in a governing law clause.

## Settings

Put an `echolint.toml` next to your text, or a `[tool.echolint]` section in `pyproject.toml`.

```toml
profile = "product-copy"

# Phrases that may repeat. * stands for any one word.
allow = ["holds * standard jars", "two working days"]

# Whole sentences to leave out. Start with re: for a pattern.
boilerplate = ["Ships within two working days.", "re:^Batch no\\. \\d+"]

# Give a column its own settings. Columns are always counted apart.
[fields.care_notes]
profile = "support"

# Give a folder its own settings. Paths are relative to this file.
[paths."contracts/*"]
profile = "legal"

# Your own rule. It is reported once it is in more than max_share of the passages.
[[custom_rules]]
name = "no guarantees"
pattern = "\\bguaranteed?\\b"
why = "We don't promise results."
max_share = 0.0
```

Other settings, with the general profile's values: `tolerance = 1.0` (2 allows twice as much repetition), `min_count = 4`,
`min_records = 3`, `min_score = 3.0`, `min_words = 3` (2 also reports two-word phrases, which is noisier) and `checks`,
a list of any of `sentences`, `openers`, `closers`, `phrases`, `shapes` and `clauses`.

## Databases

You write the query. The first column named `id`, `sku`, `slug`, `key`, `uuid` or `name` is used to label each record,
or choose one with `--id`. Every text column is scanned.

```console
$ python examples/make_db.py shop.db
Wrote 48 products to shop.db

$ echolint scan --sqlite shop.db --query "SELECT sku, description FROM products" --profile product-copy --top 1
description: 48 records, 1,007 words, profile product-copy

  1. VARIATIONS  "slow * morning"
     7 records (15%), score 8
     Why: One phrase with a word swapped. In this much text, a phrase like this could be expected
     less than once.
     Words used: sunday (1), winter (1), weekend (1), spring (1), saturday (1), holiday (1)
     HG-001: Made for a [slow Sunday morning] at home.
     HG-005: A good pick for a [slow winter morning] with the radio on.
     HG-010: It suits a [slow weekend morning] and two large cups.

... and 2 more. Use --top 0 to see them all.

3 findings.

Repeated, but probably fine:
  "Ships within two working days." in 48 records: the same sentence is in 100% of records, so it
    looks like boilerplate
```

For Postgres, put the address in an environment variable and give echolint the variable's name, not the address itself.
That way you never have to type a password into a command, and echolint never prints it.

```
echolint scan --postgres-env DATABASE_URL --query "SELECT id, body FROM posts"
```

Only a single `SELECT` is accepted. SQLite files are opened read-only, and Postgres queries run in a read-only
transaction that is always rolled back. A database account with read-only access is still the safest choice. If a SQLite
database uses write-ahead logging, SQLite itself may leave its empty `-wal` and `-shm` helper files next to it.

## Checking in CI

Save what's there today, then fail only when something new shows up or a known habit grows by a quarter.

```console
$ echolint scan examples/shop.csv --field description --write-baseline known.json
Saved 3 findings to known.json

$ echolint scan examples/shop.csv --field description --baseline known.json --ci
description: 48 records, 1,007 words, profile general

0 new findings, 3 already in the baseline.

Repeated, but probably fine:
  "Ships within two working days." in 48 records: the same sentence is in 100% of records, so it
    looks like boilerplate
```

Commit the baseline file. It holds the repeated wording and its counts, but no record ids. Exit codes are 0 for fine,
1 for repetition found with `--ci`, and 2 for a problem with the input or settings.

## Turning findings into guidance

`--format guidance` writes the findings as instructions you can paste into a prompt or a style guide.

```console
$ echolint scan examples/shop.csv --field description --format guidance
Wording that is already used too often. Do not use it, and do not swap one word to get around it:
- "slow * morning", where * has been "sunday", "winter", "weekend", "spring" and others

Ways of starting that are used too often. Start with something specific to the subject:
- "whether you're" (in 15% of records)

Ways of ending that are used too often. Stop after the last fact:
- "with no fuss at all" (in 10% of records)
```

`--format json` gives you everything for your own scripts.

## Habits common in AI-written copy

`--rules ai-habits` turns on a small set of rules: tacked-on closers (", with no fuss at all"), "not just X but Y"
contrasts, hype words, "Whether you're..." openers and scene-setting openers. They're off by default. Each is reported
only when it's in more than 1% to 3% of passages, because people write this way too.

## From Python

```python
from echolint import Record, scan, settings_for

report = scan(
    (Record(id=str(n), text=text) for n, text in enumerate(texts)),
    settings_for("product-copy"),
)
for finding in report.findings:
    print(finding.kind, finding.text, finding.records, finding.why)
```

## How the limits were chosen

For each finding, echolint works out how often ordinary writing of the same size might repeat something like it, then
how unlikely the real count is. The first number is a judgment, not a law. For example, one particular three-word phrase
is allowed about 0.7 times per 10,000 words, and each further word halves that. A finding needs at least twice its
allowance.

To set those numbers I scanned text written by people and adjusted until what was left was real repetition:

| Text | Size | Findings |
| --- | --- | --- |
| Answers to finance questions | 3,933 answers, 696,356 words | 1 |
| Perl documentation | 68 documents, 322,457 words | 12 |
| macOS manual pages | 104 documents, 143,503 words | 29 |
| Homebrew package descriptions | 13,548 short records, 86,324 words | 23 |

The findings there were things like "The following options are available" and "command line tool". Those texts aren't in
this repository, but the tests include public domain prose that has to come back clean. Your text may need a different
`tolerance`.

### Does it work?

I tested it on [HC3](https://huggingface.co/datasets/Hello-SimpleAI/HC3), a public set of questions answered by people and
by ChatGPT. The limits weren't adjusted on the Reddit questions, so that row is the fairest test. Each row compares the
same number of words.

| Questions | Words a side | Findings, people | Findings, ChatGPT | Findings, people's words shuffled |
| --- | --- | --- | --- | --- |
| Reddit | 802,974 | 1 | 25 | 0 |
| Finance | 690,771 | 1 | 199 | 0 |
| Computer science | 156,054 | 3 | 32 | 0 |
| Medicine | 102,466 | 112 | 132 | 0 |
| General knowledge | 37,270 | 1 | 3 | 0 |

The medicine row shows why this can't tell you who wrote something. The doctors on that site paste the same lines into
their answers ("Let me know if I can assist you further"), and echolint reports them.

I also hid made-up habits in the Reddit answers to see how many it finds, four of each kind:

| Share of answers that hold it | 0.5% | 1% | 2% | 5% |
| --- | --- | --- | --- | --- |
| Phrase, 3 words | 0 | 0 | 2 | 4 |
| Phrase, 5 words | 4 | 4 | 4 | 4 |
| Phrase with a word swapped | 1 | 1 | 4 | 4 |
| Opener | 0 | 3 | 4 | 4 |
| Closer | 0 | 4 | 4 | 4 |
| Whole sentence | 4 | 4 | 4 | 4 |

So a habit in 5% of your records will be found, and a short phrase in 1% of long records may not be. Phrases are measured
against the number of words, so the longer your records are, the more of them have to share one.
[benchmarks/hc3.py](benchmarks/hc3.py) reproduces both tables.

### Speed

On an M1 Pro laptop, 3,000 records (99,000 words) take about 0.6 seconds and 10,000 records (330,000 words) about 2.5.

## Limits

- The word lists are English. Other languages with spaces between words work, but with more noise. For German, set
  `ignore_names = false`, because every noun has a capital letter. Chinese, Japanese and Thai aren't supported.
- It matches words, not meaning. Two lines that say the same thing in different words won't be matched.
- It can't know what you meant. A name for a thing can still show up as a habit, or the other way around, so read both
  lists. Add what's fine to the allow list.
- Very small sets don't say much. Below about 30 records, expect few findings.

## Other tools

- [Vale](https://vale.sh) and [proselint](https://github.com/amperser/proselint) check each document against style rules.
- [unslopify](https://pypi.org/project/unslopify/), [defluff](https://github.com/ahmedak/defluff) and
  [unsloppify](https://github.com/petems/unsloppify) look for AI writing patterns in each document. unslopify can also
  remember finished documents and flag exact eight-word phrases that come back.
- [text-dedup](https://github.com/ChenghaoMou/text-dedup) and [datasketch](https://github.com/ekzhu/datasketch) find
  records that are near copies of each other.
- [AntConc](https://www.laurenceanthony.net/software/antconc/) is a desktop app for studying a body of text by hand.
- [diversity](https://github.com/cshaib/diversity) and [slop-forensics](https://github.com/sam-paech/slop-forensics)
  measure repetition in model output for research.

Use those for those jobs. echolint is for the case where every text passes on its own and the set doesn't.

## Contributing

Bug reports and wrong findings are both welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains the setup and how the code is
laid out, and [ROADMAP.md](ROADMAP.md) says what's next.

## License

[MIT](LICENSE)
