# Changelog

This project follows [Semantic Versioning](https://semver.org). Until 1.0, limits and scores may change between minor
versions, and a baseline may need to be written again.

## 0.1.0 (not released yet)

First version.

- Scans folders of text and Markdown, CSV, TSV and JSONL files, and SQLite or Postgres through a read-only query.
- Finds repeated sentences, openers, closers, phrases, phrases with one word swapped, and sentence shapes.
- Ranks findings by how surprising the count is for the size of the set, and says why each one was reported.
- Profiles for general text, marketing, product copy, support and legal text.
- The legal profile looks for clauses that nearly match.
- Names of things, such as "king size bed", are listed apart from habits under "Repeated, but probably fine".
- Allow list, boilerplate, and settings for each column or folder.
- Optional rules for habits common in AI-written copy, plus your own rules.
- A baseline file and exit codes for CI.
- Phrases that differ by one word are reported together.
- Output as text, JSON, or guidance for a prompt or style guide.
