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
    you your yours you're you'll you've you'd what when where why how while whether because though although unless
    until not no never nothing none without only just even still yet again already always ever once more most much
    many less least few some any every each all both either neither other another such same own one two three first
    last next about after before over under between through during against around across along within up down out
    off back away get gets got go goes going make makes made take takes took come comes came see like want need let
    let's keep use used don't doesn't didn't won't can't isn't aren't wasn't weren't wouldn't shouldn't couldn't
    cannot now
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

# Words that praise, that could be about anything, that set a scene, or that are mostly figures of speech. A phrase with
# one of these in it is not treated as the name of a thing: "slow sunday morning", "peace of mind".
_PRAISE = """
    amazing appropriate attractive authentic beautiful best better big bold brilliant charming clean clear
    comfortable complete convenient cozy delicious delightful different easy effective elegant endless essential
    excellent exceptional exciting extraordinary fantastic fascinating favorite favourite fine fresh fun genuine
    gorgeous great happy helpful huge iconic ideal important impressive incredible inviting key lively lovely
    luxurious magical main major memorable modern nice notable outstanding peaceful perfect pleasant popular
    possible potential powerful real relaxing reliable rich right robust seamless serene significant simple
    smart smooth sophisticated special spectacular strong stunning stylish successful superb sure timeless
    ultimate unforgettable unique useful valuable various vibrant warm welcoming wide wonderful world worth
    """
_ABSTRACT = """
    amount array aspect aspects attention balance benefit benefits bit blend care case cases cause causes chance
    choice choices contribution contributions course definition detail details ease everyone everything
    everywhere example examples experience experiences fact factor factors feature features feel feeling form
    forms idea ideas impact issue issues item items kind kinds level levels lot lots matter moment moments nature need
    needs number numbers option options pair piece pieces place places plenty point points process purpose
    purposes quality range reason reasons result results role sense series situation situations solution sort
    sorts source sources specific steps style success testament thanks type types value variety ways years
    """
_SCENE = """
    afternoon afternoons ancient bright calm corner corners crisp dark deep evening evenings faint familiar
    forgotten gentle golden hidden hour hours humble lazy light long lush moody morning mornings night nights
    old quaint quiet rare rustic sleepy slow soft stillness sunny sunset tiny tucked unhurried vast weekend
    weekends wild
    """
_FIGURE = """
    adventure army breath charm dream dreams escape essence feast flavor gem gems haven heart home journey knife
    love magic memories mind oasis paradise passion peace secret secrets slice soul spirit stories story
    tapestry taste touch treasure treasures vibe vibes wonder
    """
VAGUE = CALENDAR.union(*(words.split() for words in (_PRAISE, _ABSTRACT, _SCENE, _FIGURE)))


def weight(word: str) -> float:
    if word in GLUE or word[0].isdigit():
        return 0.0
    return 0.5 if word in LIGHT else 1.0


def is_function_word(word: str) -> bool:
    """Words that stay visible in a sentence shape. Everything else becomes a slot."""
    return word in GLUE or word in _LIGHT_GLUE
