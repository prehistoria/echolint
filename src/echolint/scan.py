"""Scan a set of records."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import replace

from .checks import REPETITION_CHECKS
from .checks.clauses import find_near_matches
from .checks.habits import find_habits
from .config import Config
from .findings import Finding, Kind, Report, Section
from .matcher import Matcher
from .records import Record
from .settings import Settings
from .wanted import prepare


def scan(records: Iterable[Record], config: Config | Settings | None = None) -> Report:
    """Find repetition across the records.

    Records are counted in groups, one for each column or folder rule, because an opener that is normal in a title may
    be a habit in a description. Pass ``Settings`` to use the same settings everywhere, or a ``Config`` for more.
    """
    groups: dict[str, list[Record]] = {}
    for record in records:
        scope = config.scope_of(record) if isinstance(config, Config) else record.field
        groups.setdefault(scope, []).append(record)

    def settings_of(scope: str) -> Settings:
        return config.settings_of(scope) if isinstance(config, Config) else config or Settings()

    return Report(tuple(_scan_group(scope, settings_of(scope), group) for scope, group in groups.items()))


def _scan_group(name: str, settings: Settings, records: Sequence[Record]) -> Section:
    compares_clauses = "clauses" in settings.checks
    chosen = [check for check_name, check in REPETITION_CHECKS.items() if check_name in settings.checks]
    prepared = prepare(records, settings, keep_shared=compares_clauses and not chosen)
    matcher = Matcher(prepared.corpus, settings)
    findings: list[Finding] = []
    for check in (*chosen, find_habits):
        findings += check(matcher)
    phrases = {finding.text for finding in findings if finding.kind == Kind.PHRASE}
    findings = [f for f in findings if f.kind != Kind.SENTENCE or f.text not in phrases]  # the phrase counts them all
    if compares_clauses:
        # The odd one out is compared with the usual wording, which the other checks leave out when it is widely shared.
        whole = prepare(records, settings, keep_shared=True) if chosen else prepared
        findings += find_near_matches(whole.corpus, settings.clause_similarity, whole.defined_terms)
    findings.sort(key=lambda f: (-f.score, -f.count, f.kind, f.text))
    return Section(
        name=name,
        profile=settings.profile,
        records=len(records),
        words=prepared.word_total,
        findings=tuple(replace(finding, section=name) for finding in findings),
        set_aside=prepared.set_aside,
    )
