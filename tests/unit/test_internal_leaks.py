import pytest

from mitski.brain.planner import WORTH
from mitski.chat import guard


@pytest.mark.parametrize(
    "line",
    [
        "search for: hideyoshi umineko",
        "Search: hideyoshi umineko",
        "searching: beatrice fanart",
        "google: patch notes",
        "query: cute cat",
        "image search: drake meme",
        "picture: hideyoshi",
        "search(hideyoshi umineko)",
        'picture("beatrice fanart")',
        "weather(lisbon)",
        "remember(her birthday)",
        "wants: to find fanart",
        "going for: keep it light",
        "under it: she's testing me",
        "could ask: what game",
        "reply_type: answer_question",
        '{"search": true, "query": "hideyoshi"}',
        '"answer": "couldnt find any"',
        "(notes only you can see, for your next message)",
        "Use these notes only where they fit",
        "What to tell them: the patch is out",
        "<think>hmm</think>",
        "assistant: hey",
        "S519 [plans] promised to rest tomorrow",
        '↪ "check in with her tomorrow"',
        "ok one sec [search: hideyoshi umineko]",
        "[memory: she likes cats]",
    ],
)
def test_her_own_searches_notes_and_tools_are_caught(line):
    assert guard.internal(line)


@pytest.mark.parametrize(
    "line",
    [
        "lemme search for it",
        "i googled it and nothing came up",
        "weather: freezing lol",
        "situation: im broke",
        "my plan: sleep all day",
        "thoughts? lol",
        "answer: no",
        "mood: dead inside",
        "remember when we played valorant",
        "look it up urself",
        "history class was so boring",
        "picture this: me at 3am",
        "the search for my keys continues",
        "u wanted fanart (here)",
        "lol [insert joke here]",
    ],
)
def test_normal_chat_is_left_alone(line):
    assert not guard.internal(line)


@pytest.mark.parametrize(
    "said",
    ["can u look for the photo and post it pls", "find it", "look it up", "post that", "send one", "u got a pic"],
)
def test_asking_her_to_find_or_post_something_makes_her_think_first(said):
    assert WORTH.search(said)


def test_the_show_field_is_only_asked_for_where_she_can_post_pictures():
    from datetime import datetime
    from types import SimpleNamespace

    from mitski.brain import prompts

    q = SimpleNamespace(
        her="mitski",
        name="anna",
        recent="anna: hi",
        knows="",
        parts=["hi"],
        several=False,
        newest="hi",
        about="",
        to_her="her",
        remind=False,
    )
    with_pics = prompts.plan_request(q, prompts.available_tools(), datetime(2026, 1, 1))
    without = prompts.plan_request(q, prompts.available_tools(picture=False), datetime(2026, 1, 1))
    assert "show" in with_pics[2]["properties"] and "show:" in with_pics[1]
    assert "show" not in without[2]["properties"] and "show:" not in without[1]
