import pytest

from echolint import Record, load_config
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
    name, care = config.scope_for(Record("1", "x", field="care"))
    assert (name, care.profile, care.tolerance) == ("care", "legal", 10.0)
    assert "made by hand" in care.allow
    name, terms = config.scope_for(Record("1", "x", path="legal/terms.md"))
    assert (name, terms.checks) == ("legal/*", {"clauses"})
    assert {"made by hand", "governing law"} <= set(terms.allow)
    _, blog = config.scope_for(Record("1", "x", path="blog/a.md"))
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
