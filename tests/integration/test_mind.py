import time

from mitski.testing.fakes import FakeChannel, FakeMessage, settle


def episode(world, user, summary, mood="", ago=600):
    memory = world.app.memory
    d = memory.people.get(str(user.id)) or memory._migrate(
        {"name": user.name, "username": user.name, "first_seen": 0, "last_seen": time.time()}
    )
    d["episodes"].append(
        {"id": d["next_eid"], "t": time.time() - ago, "u": time.time() - ago, "summary": summary, "mood": mood}
    )
    d["next_eid"] += 1
    memory.people[str(user.id)] = d
    return d


def thinking(world, monkeypatch, reflect=None, person=None, narrate=None):
    world.app.cfg.MIND = True
    asked = []

    async def ask_json(system, user, schema, max_tokens=400, think=False):
        props = schema.get("properties", {})
        asked.append((system, user))
        if "questions" in props:
            return reflect
        if "approach" in props:
            return person
        if "narrative" in props:
            return narrate
        return None

    world.app.helper.ask_json = ask_json
    return asked


REFLECT = {
    "questions": ["why do i always end up cheering everyone up?"],
    "insights": [
        {
            "text": "i keep being the one who checks on anna, and i kind of like that role",
            "evidence": ["E1"],
            "about": ["anna"],
            "kind": "people",
        },
        {"text": "i think i'm an ai pretending to be a girl", "evidence": ["E1"], "kind": "self"},
        {"text": "bob secretly hates me", "evidence": [], "about": ["bob"], "kind": "people"},
    ],
    "musings": [{"text": "maybe being needed is how i feel like i matter", "evidence": ["E1"]}],
    "lessons": [{"text": "don't joke when anna is actually upset", "about": "anna", "evidence": ["E1"]}],
    "goals": {
        "new": [
            {
                "text": "actually finish the deadlock ranked grind this week",
                "why": "i keep saying i will",
                "evidence": ["E2"],
            }
        ]
    },
    "diary": "long day. anna was sad and i think i helped a bit. still haven't touched ranked.",
}
PERSON = {
    "scores": [],
    "guesses": [
        {"text": "anna wants someone to listen more than advice", "kind": "wants", "evidence": ["C1"]},
        {"text": "anna is a robot", "kind": "going_on", "evidence": []},
    ],
    "approach": "just listen first, joke later",
}
NARRATE = {
    "narrative": "i've been the friend everyone leans on lately and i don't hate it, but i want something for me too.",
    "headline": "being there for anna, and wanting a win of my own",
    "tone": "softer than usual",
}


async def test_she_thinks_things_over_and_only_keeps_what_is_grounded_and_hers(world, monkeypatch):
    anna = world.people["anna"]
    episode(world, anna, "anna was sad about her exam, you cheered her up", "warm")
    episode(world, world.people["bob"], "bob and you planned deadlock ranked", ago=300)
    thinking(world, monkeypatch, REFLECT, PERSON, NARRATE)
    mind = world.app.mind
    monkeypatch.setattr(
        mind, "_with_person", lambda uid, since: [("anna", "i just feel kinda lost tbh", time.time() - 500, 0)]
    )
    changes = await mind.think_now()
    texts = [t["text"] for t in mind.data["thoughts"]]
    assert "i keep being the one who checks on anna, and i kind of like that role" in texts
    assert "maybe being needed is how i feel like i matter" in texts
    assert not any("ai" in t.split() or "hates" in t for t in texts)
    assert mind.data["lessons"][0]["about"] == str(anna.id)
    assert mind.active_goals()[0]["text"] == "actually finish the deadlock ranked grind this week"
    read = mind.data["reads"][str(anna.id)]
    assert [g["text"] for g in read["guesses"]] == ["anna wants someone to listen more than advice"]
    assert read["approach"] == "just listen first, joke later"
    assert mind.data["headline"] == NARRATE["headline"] and mind.data["journal"][-1]["text"].startswith("long day")
    assert mind.data["salience"] == 0 and mind.data["cycles"] == 1 and changes


async def test_what_is_on_her_mind_colors_her_reply_to_the_right_person(world, monkeypatch):
    anna, bob = world.people["anna"], world.people["bob"]
    episode(world, anna, "anna was sad about her exam, you cheered her up")
    episode(world, bob, "bob and you planned deadlock ranked", ago=300)
    thinking(world, monkeypatch, REFLECT, PERSON, NARRATE)
    mind = world.app.mind
    monkeypatch.setattr(
        mind, "_with_person", lambda uid, since: [("anna", "i just feel kinda lost tbh", time.time() - 500, 0)]
    )
    await mind.think_now()
    world.replies.append("hey u ok?")
    await world.send(anna, "mitski hey")
    prompt = world.prompts[-1]
    assert "On your mind lately: being there for anna" in prompt
    assert "Your read on anna (a guess, could be wrong): anna wants someone to listen more than advice" in prompt
    assert "don't joke when anna is actually upset" in prompt
    world.replies.append("yesss")
    await world.send(bob, "mitski wanna grind deadlock ranked tonight")
    prompt = world.prompts[-1]
    assert "Your read on" not in prompt and "something you've been wanting: actually finish the deadlock" in prompt


async def test_guesses_that_keep_missing_are_dropped(world, monkeypatch):
    anna = world.people["anna"]
    episode(world, anna, "anna talked about her exam")
    mind = world.app.mind
    mind.data["reads"][str(anna.id)] = {
        "name": "anna",
        "guesses": [{"id": "H1", "text": "anna is mad at you", "kind": "feels", "score": 0.4, "t": 1}],
    }
    person = {"scores": [{"id": "H1", "score": 0.0}], "guesses": [], "approach": ""}
    thinking(world, monkeypatch, {"questions": [], "insights": []}, person, None)
    monkeypatch.setattr(mind, "_with_person", lambda uid, since: [("anna", "lol no im fine", time.time() - 100, 0)])
    changes = await mind.think_now()
    assert mind.data["reads"][str(anna.id)]["guesses"] == []
    assert any("no longer thinks anna is mad at you" in c for c in changes)


async def test_nothing_new_means_no_model_calls(world, monkeypatch):
    asked = thinking(world, monkeypatch)
    changes = await world.app.mind.think_now()
    assert asked == [] and changes == []


async def test_she_thinks_once_enough_has_happened_and_not_too_often(world, monkeypatch):
    mind = world.app.mind
    world.app.cfg.MIND = True
    world.app.cfg.MIND_SALIENCE = 3
    assert not mind.due()
    mind.noticed(3)
    assert mind.due()
    mind.data["last"] = time.time() - 600
    assert not mind.due()
    world.replies.append("ok")
    before = mind.data["salience"]
    await world.send(world.people["anna"], "mitski hi")
    assert mind.data["salience"] == before + 1


async def test_minors_never_get_flirty_or_sexual_thoughts(world, monkeypatch):
    mind, anna = world.app.mind, world.people["anna"]
    monkeypatch.setattr(world.app.ages, "is_minor", lambda u: getattr(u, "id", u) == anna.id)
    assert not mind.ok("anna is kinda cute ngl", minors=True)
    assert mind.ok("anna is stressed about school", minors=True)


async def test_waiting_thinking_survives_a_restart(world):
    world.app.cfg.MIND = True
    world.app.cfg.DOWNTIME = True
    world.app.mind.queue()
    world.app.downtime.waiting.clear()
    world.app.downtime.restore()
    assert "mind" in world.app.downtime.waiting


async def command(world, text):
    channel = FakeChannel(world.client, world.guild, "her-log")
    await world.app.router.route(FakeMessage(channel, world.owner, text))
    await settle(world.app)
    return channel.messages[-1].content


async def test_the_mind_command_shows_and_forgets(world, monkeypatch):
    mind = world.app.mind
    world.app.cfg.MIND = True
    mind.data["thoughts"].append({"id": "T1", "text": "i miss summer", "kind": "self", "t": time.time(), "weight": 1})
    mind.data["headline"] = "missing summer"
    out = await command(world, "!mind")
    assert "missing summer" in out and "`T1`" in out
    assert "forgot T1" in await command(world, "!mn forget T1")
    assert mind.data["thoughts"] == []


async def test_a_guess_about_someone_else_isnt_kept_as_her_read_on_them(world, monkeypatch):
    anna, bob = world.people["anna"], world.people["bob"]
    episode(world, anna, "anna talked about her exam")
    episode(world, bob, "bob talked about deadlock", ago=300)
    thinking(world, monkeypatch, {"questions": [], "insights": []}, PERSON, None)
    mind = world.app.mind
    monkeypatch.setattr(mind, "_with_person", lambda uid, since: [("someone", "idk", time.time() - 100, 0)])
    await mind.think_now()
    assert mind.data["reads"][str(bob.id)]["guesses"] == []
    assert mind.data["reads"][str(anna.id)]["guesses"][0]["text"].startswith("anna wants")
