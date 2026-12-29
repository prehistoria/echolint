# Contributing

## Reporting a wrong finding

The most useful report is a short text that echolint gets wrong. Please make up an example or take the private parts out,
and say which profile you used.

## Setup

```
python -m venv .venv
. .venv/bin/activate
pip install -e ".[postgres]" --group dev
pytest
```

`--group` needs pip 25.1 or newer. The Postgres test is skipped unless `ECHOLINT_TEST_POSTGRES` holds the address of a
scratch database.

Before you open a pull request, run what CI runs:

```
ruff check . && ruff format --check . && mypy && pytest
```

CI runs the tests on Linux and Windows for every push. The macOS run is weekly, and you can start one from the Actions tab.

The tests also run every `console` block in the README and compare the output. If you changed the output on purpose, run
`python tests/test_readme.py` to update the README.

## How it works

A scan goes through these modules in order:

1. `sources.py` reads files and databases into records.
2. `config.py` and `settings.py` decide which records are counted together, and with which limits.
3. `wanted.py` sets aside boilerplate, allowed phrases and defined terms, and keeps the reasons.
4. `corpus.py` lays the words out as one list of numbers, using `text.py` to split them up.
5. `checks/` holds one module for each kind of repetition. Each proposes candidates.
6. `matcher.py` compares each candidate with its allowance, takes the most surprising first, and skips what an earlier
   finding already explains.
7. `subjects.py` tells names of things from ways of speaking.
8. `output.py` and `baseline.py` write the result.

To add a check, write a function that takes a `Matcher` and yields findings, and add it to `checks/__init__.py`. Its
allowance should come with a test on text that repeats for a good reason.

If you change a limit, run `benchmarks/hc3.py` before and after, and update the tables in the README.

## Ground rules

- The core stays free of runtime dependencies, network calls and AI models.
- Nothing writes to the text or database being scanned.
- Every finding says why it was reported.
