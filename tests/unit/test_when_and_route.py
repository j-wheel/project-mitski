import datetime as dt

from mitski.memory.route import fuse, weights
from mitski.memory.when import inside, window

NOW = dt.datetime(2026, 11, 29, 15, 0)


def day(text):
    span = window(text, NOW)
    return None if span is None else tuple(dt.datetime.fromtimestamp(t).date().isoformat() for t in span)


def test_when_things_happened_is_read_from_how_people_say_it():
    assert day("remember what u said yesterday") == ("2026-11-28", "2026-11-29")
    assert day("3 days ago u told me")[0] <= "2026-11-26" <= day("3 days ago u told me")[1]
    assert day("on monday") == ("2026-11-23", "2026-11-24")
    assert day("in march") == ("2026-03-01", "2026-04-01")
    assert day("last summer") == ("2026-06-01", "2026-09-01")
    assert day("back in sept") == ("2026-09-01", "2026-10-01")
    assert day("last year") == ("2025-01-01", "2026-01-01")
    lo, hi = window("last week", NOW)
    assert inside((NOW - dt.timedelta(days=9)).timestamp(), (lo, hi))
    assert not inside((NOW - dt.timedelta(days=1)).timestamp(), (lo, hi))


def test_no_time_no_window():
    for text in ("what did u eat", "may i ask something", "lol", ""):
        assert window(text, NOW) is None, text


def test_exact_questions_trust_words_and_vague_ones_meaning():
    exact = weights('did u finish "Hollow Knight" yet')
    vague = weights("remember that thing we talked about")
    assert exact["words"] > exact["meaning"] and vague["meaning"] > vague["words"]


def test_rankings_are_merged_with_their_weights():
    order = fuse({"words": ["a", "b"], "meaning": ["b", "c"]}, {"words": 1.0, "meaning": 1.0})
    assert order[0] == "b" and set(order) == {"a", "b", "c"}
    order = fuse({"words": ["a"], "meaning": ["c"]}, {"words": 2.0, "meaning": 1.0})
    assert order == ["a", "c"]
