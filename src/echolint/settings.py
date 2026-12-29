"""Settings, and the starting profiles that say how much repetition is normal for a kind of text."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from types import MappingProxyType

CHECKS = ("sentences", "openers", "closers", "phrases", "shapes", "clauses")
_EVERYDAY = frozenset({"sentences", "openers", "closers", "phrases", "shapes"})


@dataclass(frozen=True, slots=True)
class CustomRule:
    """A user's own pattern. It is reported once it shows up in more than ``max_share`` of the passages."""

    name: str
    pattern: str
    why: str
    max_share: float = 0.0
    min_count: int = 1


@dataclass(frozen=True, slots=True)
class Settings:
    profile: str = "general"
    checks: frozenset[str] = _EVERYDAY
    tolerance: float = 1.0
    """Multiplies every allowance. 2 means "twice as much repetition is normal here"."""
    phrase_rate: float = 1.0
    """How often ordinary writing repeats one particular three-word phrase, per 10,000 words."""
    min_count: int = 4
    min_records: int = 3
    min_score: float = 3.0
    min_words: int = 3
    max_words: int = 12
    planned_share: float = 0.5
    """A whole sentence found in this share of the records is treated as boilerplate and set aside."""
    ignore_names: bool = True
    defined_terms: bool = False
    clause_similarity: float = 0.85
    allow: tuple[str, ...] = ()
    boilerplate: tuple[str, ...] = ()
    rules: tuple[str, ...] = ()
    custom_rules: tuple[CustomRule, ...] = ()


@dataclass(frozen=True, slots=True)
class Profile:
    description: str
    settings: Settings


PROFILES: Mapping[str, Profile] = MappingProxyType(
    {
        "general": Profile("Any prose. The default.", Settings()),
        "marketing": Profile(
            "Landing pages, emails and ads. Same limits as general, with sign-up and legal lines allowed.",
            Settings(
                profile="marketing",
                allow=(
                    "terms and conditions apply",
                    "sign up for free",
                    "start your free trial",
                    "no credit card required",
                ),
            ),
        ),
        "product-copy": Profile(
            "Many short descriptions of similar things. Allows a bit more repetition, plus care and shipping lines.",
            Settings(
                profile="product-copy",
                tolerance=1.5,
                planned_share=0.3,
                allow=(
                    "machine wash cold",
                    "tumble dry low",
                    "hand wash only",
                    "dishwasher safe",
                    "one size fits most",
                    "batteries not included",
                    "sold separately",
                    "free shipping",
                ),
            ),
        ),
        "support": Profile(
            "Help articles and replies. Steps and courtesies repeat on purpose, so the limits are looser.",
            Settings(
                profile="support",
                tolerance=3.0,
                planned_share=0.3,
                allow=(
                    "thank you for contacting us",
                    "thanks for reaching out",
                    "please let us know",
                    "if you have any questions",
                    "if you still need help",
                    "contact our support team",
                    "click the save button",
                ),
            ),
        ),
        "legal": Profile(
            "Contracts and policies. Repeated wording is expected, so it looks for clauses that nearly match instead.",
            Settings(
                profile="legal",
                checks=frozenset({"clauses"}),
                tolerance=10.0,
                planned_share=2.0,  # never set shared wording aside: it is what the odd one out is compared with
                defined_terms=True,
            ),
        ),
    }
)

SETTING_NAMES = tuple(f.name for f in fields(Settings))


def settings_for(profile: str) -> Settings:
    try:
        return PROFILES[profile].settings
    except KeyError:
        raise ValueError(f"unknown profile {profile!r}. Choose from: {', '.join(PROFILES)}") from None


def with_changes(settings: Settings, changes: Mapping[str, object]) -> Settings:
    """Apply changes. Lists of allowed phrases, boilerplate and rules are added to, not replaced."""
    merged = dict(changes)
    for name in ("allow", "boilerplate", "rules", "custom_rules"):
        if name in merged:
            extra = merged[name]
            assert isinstance(extra, tuple)
            merged[name] = tuple(dict.fromkeys((*getattr(settings, name), *extra)))
    return replace(settings, **merged)  # type: ignore[arg-type]
