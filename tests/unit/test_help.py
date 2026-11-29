import re

from mitski.admin.registry import GROUPS, help_text


def test_the_list_is_short_names_only():
    text = help_text(".")
    assert len(text.splitlines()) == len(GROUPS) + 1
    shown = set(re.findall(r"`([^`]+)`", text.split("\n", 1)[1]))
    assert shown == {c.name for _title, commands in GROUPS for c in commands}
    assert not any(c.about in text for _title, commands in GROUPS for c in commands)


def test_one_command_shows_how_to_use_it_and_its_aliases():
    for asked in ("pfp", "pf", ".pfp", "AVATAR"):
        text = help_text(".", asked)
        assert text.startswith("`.pfp [now") and "her profile picture" in text and "`.pf` `.avatar`" in text


def test_a_group_lists_its_commands_with_what_they_do():
    text = help_text("!", "memory")
    assert text.startswith("**memory**") and "`!forget <who|server id> <what>` forget a fact" in text


def test_an_unknown_command_says_so():
    assert "no command called `nope`" in help_text(".", "nope")
