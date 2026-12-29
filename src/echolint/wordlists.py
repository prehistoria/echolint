"""Small English word lists that tell ordinary glue words from words that carry meaning.

A phrase made only of glue ("one of the", "at the same") is part of the language, and nobody is surprised to see it
twice. Each word gets a weight, and a phrase needs enough weight before it can be reported.
"""

from __future__ import annotations

# Weight 0: these say nothing about a writer's habits.
GLUE = frozenset(
    """
    a an the of and or to in on at by for from with as into onto is are was were be been being am it its that this these
    those there here he she they them him her his hers their theirs i me my mine we us our ours who whom whose which
    has have had do does did will would shall should can could may might must s t d ll re ve m
    it's that's there's here's what's who's where's how's he's she's they're i'm i've we're we've i'd he'd she'd they'd
    we'd they've i'll we'll than then so if but nor also very too
    """.split()
)

# Weight 0.5: common words that still shape a habit ("whether you're", "no need to", "one last").
_LIGHT_GLUE = frozenset(
    """
    you your yours you're you'll you've you'd what when where why how while whether because though although unless until
    not no never nothing none without only just even still yet again already always ever once more most much many
    less least few some any every each all both either neither other another such same own one two three first
    last next about after before over under between through during against around across along up down out off back away
    get gets got go goes going make makes made take takes took come comes came see like want need let let's keep use
    used don't doesn't didn't won't can't isn't aren't wasn't weren't wouldn't shouldn't couldn't cannot now
    """.split()
)
_LIGHT_CONTENT = frozenset(
    "said say says know think thing things way well good new time day long part set put little".split()
)
LIGHT = _LIGHT_GLUE | _LIGHT_CONTENT

# Always capitalized, but not names: "a lazy Sunday afternoon" is a habit, not a place.
CALENDAR = frozenset(
    """
    monday tuesday wednesday thursday friday saturday sunday mondays tuesdays wednesdays thursdays fridays saturdays
    sundays january february march april may june july august september october november december christmas easter
    """.split()
)


def weight(word: str) -> float:
    if word in GLUE or word[0].isdigit():
        return 0.0
    return 0.5 if word in LIGHT else 1.0


def is_function_word(word: str) -> bool:
    """Words that stay visible in a sentence shape. Everything else becomes a slot."""
    return word in GLUE or word in _LIGHT_GLUE
