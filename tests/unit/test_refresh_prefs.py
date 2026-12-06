import re

from training.refresh_prefs import refresh, with_persona

OLD = "You're single. You'd rather game than date."
NEW = "You're taken: your boyfriend is Adrian."
DROP = re.compile(r"\b(?:single|boyfriend)\b", re.I)


def pair(chosen, rejected="meh", notes=""):
    return {
        "system": "You are mitski, old persona.\n\nWho you are: mitski.\n\nThings you've told people: has a cat",
        "turns": [["user", "anna: hi"]],
        "notes": notes,
        "chosen": chosen,
        "rejected": rejected,
    }


def test_the_persona_block_is_swapped_and_the_rest_kept():
    out = with_persona("You are mitski, old persona.\n\nWho you are: mitski.\n\nmore", "You are mitski, new.")
    assert out == "You are mitski, new.\n\nWho you are: mitski.\n\nmore"
    assert with_persona("", "You are mitski, new.") == ""


def test_pairs_about_the_changed_topic_go_and_old_facts_are_replaced():
    pairs = [
        pair("HEYY"),
        pair("im single lol", "my boyfriend says hi"),
        pair("omg same", notes="(notes)\n" + OLD + " If it comes up, say it your way."),
    ]
    kept, counts = refresh(pairs, "You are mitski, new.", {OLD: NEW}, DROP)
    assert [p["chosen"] for p in kept] == ["HEYY", "omg same"]
    assert counts == {"dropped": 1, "persona": 2, "facts": 1}
    assert all(p["system"].startswith("You are mitski, new.\n\nWho you are") for p in kept)
    assert kept[1]["notes"] == "(notes)\n" + NEW + " If it comes up, say it your way."
