import time
from datetime import UTC, datetime, timedelta

from mitski.memory.when import window
from mitski.testing.fakes import FakeMessage


def person(world, user):
    memory = world.app.memory
    memory.enabled = memory.notes = True
    world.app.cfg.MEMORY = True
    d = memory._migrate({"name": user.name, "first_seen": 0, "last_seen": time.time(), "talks": 20})
    memory.people[str(user.id)] = d
    return d


def facts(d):
    return [f["text"] for f in d["facts"]]


async def test_a_change_keeps_what_used_to_be_true_but_a_correction_doesnt(world):
    memory, anna = world.app.memory, world.people["anna"]
    d = person(world, anna)
    memory._add_fact(d, "plays valorant", "games", "said", None, [], "F")
    memory._add_fact(d, "has a cat named miso", "life", "said", None, [], "F")
    lines = [("them", "i quit valorant its so bad now"), ("them", "my cat's name is mochi not miso lol")]
    data = {
        "changed_facts": [
            {
                "id": 1,
                "fact": "quit valorant, plays deadlock now",
                "evidence": "i quit valorant",
                "used_to_be_true": True,
            },
            {"id": 2, "fact": "has a cat named mochi", "evidence": "my cat's name is mochi", "used_to_be_true": False},
        ]
    }
    memory.apply_json(d, data, ["anna"], "mitski", lines)
    valorant, cat = d["facts"]
    assert valorant["was"][0]["text"] == "plays valorant" and "was" not in cat
    assert "(was: plays valorant)" in memory.describe(d)
    assert "quit valorant, plays deadlock now (used to: plays valorant)" in memory.blurb(anna, "what u playing")


async def test_outdated_facts_become_past_and_forgotten_ones_are_gone(world):
    memory, anna = world.app.memory, world.people["anna"]
    d = person(world, anna)
    for text in ("dates a guy named leo", "lives in porto", "works at a bakery"):
        memory._add_fact(d, text, "life", "said", None, [], "F")
    lines = [
        ("them", "leo and i broke up"),
        ("them", "forget that i said porto"),
        ("them", "i never worked at a bakery"),
    ]
    data = {
        "wrong_facts": [
            {"id": 1, "evidence": "leo and i broke up", "why": "outdated"},
            {"id": 2, "evidence": "forget that i said porto", "why": "forget"},
            {"id": 3, "evidence": "i never worked at a bakery", "why": "false"},
        ]
    }
    memory.apply_json(d, data, ["anna"], "mitski", lines)
    assert d["facts"] == [] and [p["text"] for p in d["past"]] == ["dates a guy named leo"]
    hits = await memory.search(d, "is anna still with leo")
    assert hits and hits[0][0] == "past"
    assert "anna used to: dates a guy named leo (not anymore" in await memory.remember(anna, "leo")


async def test_a_question_about_when_finds_the_talk_from_then(world):
    memory, anna = world.app.memory, world.people["anna"]
    d = person(world, anna)
    now = time.time()

    def middle(words):
        start, end = window(words, world.app.clock.now())
        return (start + end) / 2

    d["episodes"] = [
        {"id": 1, "t": middle("last week"), "summary": "anna told you about her concert", "sid": 1},
        {"id": 2, "t": middle("yesterday"), "summary": "anna showed you her new pasta recipe", "sid": 2},
        {"id": 3, "t": now - 30 * 86400, "summary": "anna ranted about her exams", "sid": 3},
    ]
    assert (await memory.search(d, "what did we talk about yesterday", 3))[0][1]["id"] == 2
    assert (await memory.search(d, "the thing from last week", 3))[0][1]["id"] == 1
    assert (await memory.search(d, "exams", 3))[0][1]["id"] == 3


async def test_the_chat_log_looks_at_the_right_time_first(world):
    app = world.app
    app.cfg.CHAT_HISTORY = app.cfg.MEMORY = True
    app.chatlog.open()
    anna = world.people["anna"]
    for days, text in ((10, "the beach was so fun"), (2, "going to the beach again lol")):
        msg = FakeMessage(world.channel, anna, text)
        msg.created_at = datetime.now(UTC) - timedelta(days=days)
        app.chatlog.keep(msg)
    found = await app.chatlog.search(anna, "the beach last week", k=1)
    assert found and "so fun" in found[0]
    found = await app.chatlog.search(anna, "the beach 2 days ago", k=1)
    assert found and "again" in found[0]
