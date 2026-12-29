"""Run the chosen rule packs and the user's own rules."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

from ..corpus import Spot
from ..findings import Finding, Kind
from ..matcher import Matcher, percent
from ..rules import Rule, rules_for


def find_habits(matcher: Matcher) -> Iterator[Finding]:
    corpus = matcher.corpus
    for rule in rules_for(matcher.settings.rules, matcher.settings.custom_rules):
        spots = list(_matches(matcher, rule))
        passages = {corpus.sentence_passage[index] for index, _, _ in spots}
        limit = rule.max_share * len(corpus.passage_sentences)
        if len(passages) < rule.min_count or len(passages) <= limit:
            continue
        why = f"{rule.why} Found in {percent(len(passages) / len(corpus.passage_sentences))} of passages."
        if rule.max_share:
            why += f" The limit is {percent(rule.max_share)}."
        finding = matcher.report(Kind.RULE, rule.name, passages, max(limit, 0.05), why, spots)
        yield replace(finding, advice=rule.why)


def _matches(matcher: Matcher, rule: Rule) -> Iterator[Spot]:
    """Every match that does not touch an allowed phrase."""
    corpus = matcher.corpus
    for index, (sentence, first) in enumerate(zip(corpus.sentences, corpus.sentence_start, strict=True)):
        for start, end in rule.find(sentence):
            touched = [p for p, t in enumerate(sentence.tokens, first) if t.start < end and t.end > start]
            if touched and all(corpus.ids[p] >= 0 for p in touched):
                yield index, start, end
