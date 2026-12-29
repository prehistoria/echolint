import pytest

from echolint import Record, Settings, load_config
from echolint.config import ConfigError, find_config, parse_config


def test_column_and_folder_settings(tmp_path):
    path = tmp_path / "echolint.toml"
    path.write_text(
        """
profile = "marketing"
tolerance = 1.2
allow = ["made by hand"]

[fields.care]
profile = "legal"

[paths."legal/*"]
profile = "legal"
allow = ["governing law"]

[paths."blog/*"]
min_count = 6

[[custom_rules]]
name = "no guarantees"
pattern = "guarantee"
why = "We cannot promise this."
"""
    )
    config = load_config(path)

    def look_up(record):
        scope = config.scope_of(record)
        return scope, config.settings_of(scope)

    name, care = look_up(Record("1", "x", field="care"))
    assert (name, care.profile, care.tolerance) == ("care", "legal", 10.0)
    assert "made by hand" in care.allow
    name, terms = look_up(Record("1", "x", path=str(tmp_path / "legal" / "terms.md")))
    assert (name, terms.checks) == ("legal/*", {"clauses"})
    assert {"made by hand", "governing law"} <= set(terms.allow)
    _, blog = look_up(Record("1", "x", path=str(tmp_path / "blog" / "a.md")))
    assert (blog.profile, blog.tolerance, blog.min_count) == ("marketing", 1.2, 6)
    assert "sign up for free" in blog.allow
    assert blog.custom_rules[0].name == "no guarantees"


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"tolerence": 2}, 'Did you mean "tolerance"'),
        ({"profile": "poetry"}, "Choose from: general"),
        ({"allow": "one phrase"}, "wrong type"),
        ({"min_count": 0}, "above zero"),
        ({"planned_share": 1.5}, "at most 1"),
        ({"min_words": 1}, "at least 2"),
        ({"fields": {"body": {"tolerance": -1}}}, 'in the settings for "body"'),
        ({"custom_rules": ["x"]}, "wrong type|as a"),
        ({"custom_rules": [{"name": "x", "pattern": "y", "why": "z", "level": 1}]}, "unknown entry: level"),
        ({"allow": [3]}, "must be a list of text"),
        ({"checks": ["vibes"]}, "not a valid entry"),
        ({"rules": ["none"]}, "not a valid entry"),
        ({"boilerplate": ["re:("]}, "does not work"),
        ({"custom_rules": [{"name": "x"}]}, "missing: pattern, why"),
        ({"fields": {"body": 3}}, "must hold tables"),
    ],
)
def test_mistakes_are_explained(data, message):
    with pytest.raises(ConfigError, match=message.replace("(", r"\(")):
        parse_config(data)


def test_the_nearest_settings_file_is_found(tmp_path):
    inner = tmp_path / "a" / "b"
    inner.mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text('[tool.echolint]\nprofile = "support"\n')
    found = find_config(inner)
    assert found == tmp_path / "pyproject.toml"
    assert load_config(found).base["profile"] == "support"


def test_a_project_without_settings_stops_the_search(tmp_path):
    (tmp_path / "echolint.toml").write_text('profile = "support"\n')
    project = tmp_path / "project"
    project.mkdir()
    (project / "pyproject.toml").write_text("[project]\n")
    assert find_config(project) is None


def test_a_broken_file_is_explained(tmp_path):
    path = tmp_path / "echolint.toml"
    path.write_text("profile = \n")
    with pytest.raises(ConfigError, match="not valid TOML"):
        load_config(path)


@pytest.mark.parametrize("wrong", [{"tolerance": 0}, {"max_words": 2}, {"checks": frozenset({"vibes"})}])
def test_settings_are_checked_from_python_too(wrong):
    with pytest.raises(ValueError):
        Settings(**wrong)
