import pytest

from mitski.chat.turns import looks_unfinished


@pytest.mark.parametrize(
    "text",
    [
        "wait",
        "WAIT",
        "ok so",
        "GUYS",
        "i was gonna say but",
        "I've HAD THIS PHONE FOR LIKE",
        "me and my",
        "so i went to the store and",
        "honestly,",
        "here's the thing:",
        "um",
    ],
)
def test_half_a_thought_looks_unfinished(text):
    assert looks_unfinished(text)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "lol",
        "BRO",
        "i hope so",
        "ok then",
        "i love her",
        "what do you look like",
        "thats the only thing i don’t like",
        "wait what?",
        "and?",
        "idk...",
        ":anyacry:",
        "a bot talks better than me okay:anyacry:",
        "<:froghug:123456789>",
        "ok :)",
        "only like 6 or 7",
        "check this https://example.com/a,",
    ],
)
def test_finished_messages_dont(text):
    assert not looks_unfinished(text)
