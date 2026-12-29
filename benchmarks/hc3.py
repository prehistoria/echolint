"""Measure echolint on HC3, a public set of questions answered by people and by ChatGPT.

Download the .jsonl files you want from https://huggingface.co/datasets/Hello-SimpleAI/HC3 (CC BY-SA 4.0), then:

    python benchmarks/hc3.py reddit_eli5.jsonl finance.jsonl

Three questions for each file:

1. How much is reported for people and for ChatGPT, given the same questions and the same number of words?
2. How much is reported when the words are shuffled, so that nothing repeats except by chance?
3. How many made-up habits are found when they are hidden in the human answers at a known rate?
"""

from __future__ import annotations

import json
import random
import sys
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from echolint import Finding, Record, Report, scan

QUESTIONS = 5_000
RATES = (0.005, 0.01, 0.02, 0.05)

# None of these are in the data. "*" is filled with a different word each time.
HABITS = {
    "phrase, 3 words": ("quiet copper lantern", "gentle uphill struggle", "borrowed winter coat", "small brass key"),
    "phrase, 5 words": (
        "worth every bit of patience",
        "easier said over warm soup",
        "like a well kept garden",
        "one careful step after another",
    ),
    "word swapped": ("a * slice of comfort", "your * path to savings", "one * step toward calm", "a * dose of courage"),
    "opener": ("Picture a quiet harbor,", "Nobody tells you this,", "Ask any old sailor,", "Money loves a plan,"),
    "closer": ("and that settles it.", "like an old friend.", "before the kettle boils.", "until the music stops."),
    "sentence": (
        "Good habits grow in small gardens.",
        "Patience pays its own quiet interest.",
        "Every ledger tells a human story.",
        "Small leaks sink very big ships.",
    ),
}
FILLERS = ("warm", "solid", "proper", "honest", "modest", "daily", "simple", "bright", "generous", "humble")


def read_answers(path: Path) -> tuple[list[str], list[str]]:
    """One human and one ChatGPT answer to each question."""
    people, chatgpt = [], []
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            row = json.loads(line)
            pair = [next((a for a in row[key] if a.strip()), None) for key in ("human_answers", "chatgpt_answers")]
            if pair[0] and pair[1]:
                people.append(pair[0])
                chatgpt.append(pair[1])
            if len(people) == QUESTIONS:
                break
    return people, chatgpt


def count_words(texts: Sequence[str]) -> int:
    return sum(len(text.split()) for text in texts)


def cut(texts: Sequence[str], words: int) -> list[str]:
    """Whole answers, up to about this many words."""
    out, total = [], 0
    for text in texts:
        if total >= words:
            break
        out.append(text)
        total += len(text.split())
    return out


def shuffle(texts: Sequence[str], rng: random.Random) -> list[str]:
    """The same words and the same lengths, in random order."""
    words = [word for text in texts for word in text.split()]
    rng.shuffle(words)
    rest = iter(words)
    return [" ".join(next(rest) for _ in text.split()) for text in texts]


def hide(texts: Sequence[str], rate: float, rng: random.Random) -> list[str]:
    out = list(texts)
    for kind, habits in HABITS.items():
        for habit in habits:
            for index in rng.sample(range(len(out)), round(rate * len(out))):
                text, wording = out[index].strip(), habit.replace("*", rng.choice(FILLERS))
                if kind == "opener":
                    text = f"{wording} {text}"
                elif kind == "closer":
                    text = f"{text.rstrip('.!?')} {wording}"
                elif kind == "sentence":
                    text = f"{wording} {text}"
                else:
                    words = text.split(" ")
                    words.insert(rng.randint(1, len(words)), wording)
                    text = " ".join(words)
                out[index] = text
    return out


def is_found(habit: str, findings: Sequence[Finding]) -> bool:
    """Whether a finding shows at least three words of the habit in a row. An open slot matches any word."""
    wanted = habit.lower().strip(".,").split()
    for finding in findings:
        words = finding.text.split()
        for i in range(len(wanted) - 2):
            for j in range(len(words) - 2):
                pairs = list(zip(wanted[i : i + 3], words[j : j + 3], strict=True))
                if all(a == b or "*" in (a, b) for a, b in pairs) and sum(a == b != "*" for a, b in pairs) >= 2:
                    return True
    return False


def scan_texts(texts: Sequence[str]) -> Report:
    return scan(Record(str(number), text) for number, text in enumerate(texts))


def measure(path: Path) -> str:
    rng = random.Random(1)
    people, chatgpt = read_answers(path)
    pairs = list(zip(people, chatgpt, strict=True))
    rng.shuffle(pairs)
    people, chatgpt = [p for p, _ in pairs], [c for _, c in pairs]
    words = min(count_words(people), count_words(chatgpt))
    lines = [f"{path.stem}: {words:,} words a side"]
    for name, texts in (("people", cut(people, words)), ("ChatGPT", cut(chatgpt, words))):
        lines.append(f"  {name:<9} {len(texts):>5} answers  {len(scan_texts(texts).habits):>4} findings")
    lines.append(
        f"  {'shuffled':<9} {len(people):>5} answers  {len(scan_texts(shuffle(people, rng)).findings):>4} findings"
    )
    lines.append("  hidden habits found, by the share of answers that hold each one:")
    lines.append(f"    {'':<16}" + "".join(f"{rate:>8.1%}" for rate in RATES))
    results = [scan_texts(hide(people, rate, rng)).findings for rate in RATES]
    for kind, habits in HABITS.items():
        found = [sum(is_found(habit, findings) for habit in habits) for findings in results]
        lines.append(f"    {kind:<16}" + "".join(f"{f'{n}/{len(habits)}':>8}" for n in found))
    return "\n".join(lines)


def main() -> None:
    paths = [Path(argument) for argument in sys.argv[1:]]
    if not paths:
        sys.exit(__doc__)
    with ProcessPoolExecutor() as pool:
        for result in pool.map(measure, paths):
            print(result, end="\n\n")


if __name__ == "__main__":
    main()
