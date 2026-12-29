"""Read ``echolint.toml`` (or ``[tool.echolint]`` in ``pyproject.toml``)."""

from __future__ import annotations

import difflib
import os
import re
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

from .records import Record
from .rules import RULE_PACKS
from .settings import CHECKS, LISTS, PROFILES, CustomRule, Settings, settings_for, with_changes

_TYPES: Mapping[str, type | tuple[type, ...]] = {
    "profile": str,
    "checks": list,
    "tolerance": (int, float),
    "phrase_rate": (int, float),
    "min_count": int,
    "min_records": int,
    "min_score": (int, float),
    "min_words": int,
    "max_words": int,
    "planned_share": (int, float),
    "ignore_names": bool,
    "defined_terms": bool,
    "subject_terms": bool,
    "clause_similarity": (int, float),
    "allow": list,
    "boilerplate": list,
    "rules": list,
    "custom_rules": list,
}


class ConfigError(ValueError):
    """The settings file has a problem the user can fix."""


@dataclass(frozen=True)
class Config:
    base: Mapping[str, Any] = field(default_factory=dict)
    fields: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    paths: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    root: Path | None = None
    """The folder that the patterns in ``paths`` are relative to."""

    def scope_of(self, record: Record) -> str:
        """The name of the group this record is counted with: a folder rule's pattern, or else its column."""
        if record.path and record.field not in self.fields:
            path = _relative_to(record.path, self.root)
            for pattern in self.paths:
                if fnmatch(path, pattern):
                    return pattern
        return record.field

    def settings_of(self, scope: str) -> Settings:
        changes = dict(self.fields.get(scope) or self.paths.get(scope) or {})
        base = dict(self.base)
        base_profile = base.pop("profile", "general")
        profile = changes.pop("profile", base_profile)
        if profile != base_profile:
            # A different profile brings its own limits, so only the shared lists carry over from the top level.
            base = {name: value for name, value in base.items() if name in LISTS}
        try:
            return with_changes(with_changes(settings_for(profile), base), changes)
        except ValueError as error:
            where = f' for "{scope}"' if scope else ""
            raise ConfigError(f"{error} in the settings{where}") from None

    def override(self, changes: Mapping[str, Any]) -> Config:
        """Command line options win over the top level of the file. Field and folder settings stay as written."""
        base = dict(self.base)
        for key, value in changes.items():
            base[key] = (*base.get(key, ()), *value) if key in LISTS else value
        return replace(self, base=base)


def _relative_to(path: str, root: Path | None) -> str:
    if root is None:
        return path
    try:
        return Path(os.path.relpath(path, root)).as_posix()
    except ValueError:  # another drive on Windows
        return path


def find_config(start: Path) -> Path | None:
    for folder in (start, *start.parents):
        candidate = folder / "echolint.toml"
        if candidate.is_file():
            return candidate
        project = folder / "pyproject.toml"
        if project.is_file():
            try:
                has_section = "echolint" in tomllib.loads(project.read_text("utf-8")).get("tool", {})
            except (tomllib.TOMLDecodeError, UnicodeDecodeError):
                has_section = False
            return project if has_section else None
    return None


def load_config(path: Path) -> Config:
    try:
        data = tomllib.loads(path.read_text("utf-8"))
    except OSError as error:
        raise ConfigError(f"cannot read {path}: {error.strerror}") from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise ConfigError(f"{path} is not valid TOML: {error}") from None
    if path.name == "pyproject.toml":
        data = data.get("tool", {}).get("echolint", {})
    return parse_config(data, root=path.parent)


def parse_config(data: Mapping[str, Any], root: Path | None = None) -> Config:
    data = dict(data)
    scopes: dict[str, dict[str, Mapping[str, Any]]] = {}
    for name in ("fields", "paths"):
        table = data.pop(name, {})
        if not isinstance(table, dict) or not all(isinstance(v, dict) for v in table.values()):
            raise ConfigError(f'[{name}] must hold tables, for example [{name}."name"]')
        scopes[name] = {key: _check(value, f'{name}."{key}"') for key, value in table.items()}
    config = Config(_check(data, "the top level"), scopes["fields"], scopes["paths"], root)
    for scope in ("", *config.fields, *config.paths):
        config.settings_of(scope)  # so that a bad value is reported even when nothing uses it
    return config


def _check(table: Mapping[str, Any], where: str) -> Mapping[str, Any]:
    out: dict[str, Any] = {}
    for key, value in table.items():
        if key not in _TYPES:
            close = difflib.get_close_matches(key, _TYPES, n=1)
            hint = f' Did you mean "{close[0]}"?' if close else ""
            raise ConfigError(f'unknown setting "{key}" in {where}.{hint}')
        expected = _TYPES[key]
        if not isinstance(value, expected) or (isinstance(value, bool) and expected is not bool):
            raise ConfigError(f'"{key}" in {where} has the wrong type')
        out[key] = value
    if "profile" in out and out["profile"] not in PROFILES:
        raise ConfigError(f'unknown profile "{out["profile"]}" in {where}. Choose from: {", ".join(PROFILES)}')
    if "checks" in out:
        out["checks"] = frozenset(_strings(out["checks"], "checks", where, allowed=CHECKS))
    for key in ("allow", "boilerplate"):
        if key in out:
            out[key] = _strings(out[key], key, where)
    for entry in out.get("boilerplate", ()):
        if entry.startswith("re:"):
            _compile(entry[3:], "boilerplate", where)
    if "rules" in out:
        out["rules"] = _strings(out["rules"], "rules", where, allowed=RULE_PACKS)
    if "custom_rules" in out:
        out["custom_rules"] = tuple(_custom_rule(r, where) for r in out["custom_rules"])
    return out


def _strings(value: Iterable[Any], key: str, where: str, allowed: Iterable[str] | None = None) -> tuple[str, ...]:
    items = tuple(value)
    if not all(isinstance(item, str) and item.strip() for item in items):
        raise ConfigError(f'"{key}" in {where} must be a list of text')
    if allowed is not None and (wrong := [item for item in items if item not in allowed]):
        raise ConfigError(
            f'"{wrong[0]}" is not a valid entry for "{key}" in {where}. Choose from: {", ".join(allowed)}'
        )
    return items


def _compile(pattern: str, name: str, where: str) -> None:
    try:
        re.compile(pattern)
    except re.error as error:
        raise ConfigError(f'the pattern for "{name}" in {where} does not work: {error}') from None


def _custom_rule(value: Any, where: str) -> CustomRule:
    if not isinstance(value, dict):
        raise ConfigError("write each of your own rules as a [[custom_rules]] table")
    if missing := {"name", "pattern", "why"} - value.keys():
        raise ConfigError(f"a custom rule in {where} is missing: {', '.join(sorted(missing))}")
    if unknown := value.keys() - {"name", "pattern", "why", "max_share", "min_count"}:
        raise ConfigError(f"a custom rule in {where} has an unknown entry: {sorted(unknown)[0]}")
    _compile(value["pattern"], value["name"], where)
    return CustomRule(
        str(value["name"]),
        str(value["pattern"]),
        str(value["why"]),
        float(value.get("max_share", 0.0)),
        int(value.get("min_count", 1)),
    )
