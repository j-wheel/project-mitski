import json

from mitski.testing.fakes import settle


def thinking(world, answers):
    app = world.app
    app.cfg.INNER_THOUGHTS = True
    app.cfg.THOUGHT_EVERY = 3
    app.cfg.ACTIVE_COOLDOWN = 0

    async def ask_json(system, user, schema, max_tokens=400, think=False):
        if "motivation" not in schema.get("properties", {}):
            return None
        return answers.pop(0) if answers else None

    app.helper.ask_json = ask_json
    app.thoughts.last_at.clear()


async def chat(world, lines):
    for name, text in lines:
        await world.send(world.people[name], text, to_her=False)


def logged(world):
    path = world.app.turnlog.path
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


async def finish(world):
    await settle(world.app)
    world.app.turnlog.close_all()


async def test_joining_in_is_kept_with_what_happened_after(world):
    thinking(world, [{"thought": "laufey is SO good", "target": 2, "motivation": 5}])
    world.replies.append("LAUFEY IS SO GOOD")
    await chat(world, [("anna", "what are u guys listening to"), ("bob", "laufey lately"), ("anna", "who??")])
    await settle(world.app)
    hers = world.client.sent[-1]
    await world.send(world.people["bob"], "RIGHT", to_her=False, reference=hers)
    hers.reactions.append("😭")
    world.app.reacted.mine[hers.id]["by"][world.people["anna"].id] = ["😭"]
    await world.send(world.people["anna"], "ok fair", to_her=False)
    await finish(world)
    [row] = logged(world)
    assert row["decision"] == "join" and row["motivation"] == 5 and row["thought"] == "laufey is SO good"
    assert row["chat"][-1] == ["anna", "who??"]
    # she joined in, then answered bob's reply to her: both count
    assert world.sent_text() == ["LAUFEY IS SO GOOD", "ok"]
    assert row["after"]["she_said"] == 2 and row["after"]["replies_to_her"] == 1 and row["after"]["reactions"] == 1
    assert row["after"]["others"] == 2


async def test_staying_quiet_is_kept_and_so_is_someone_asking_for_her(world):
    thinking(world, [{"thought": "valorant again lol", "target": 1, "motivation": 2}])
    await chat(world, [("anna", "valorant?"), ("bob", "ya"), ("anna", "ok joining")])
    await settle(world.app)
    world.replies.append("im here")
    await world.send(world.people["bob"], "mitski u playing?")
    await finish(world)
    [row] = logged(world)
    assert row["decision"] == "skip" and row["needed"] == world.app.cfg.THOUGHT_MIN_MOTIVATION
    assert row["after"]["to_her"] == 1


async def test_nothing_is_kept_with_minors_in_the_chat(world):
    thinking(world, [{"thought": "lol", "target": 1, "motivation": 5}])
    anna = world.people["anna"]
    world.app.ages.is_minor = lambda user: user is anna
    await chat(world, [("anna", "a"), ("bob", "b"), ("anna", "c")])
    await finish(world)
    assert logged(world) == []


async def test_it_can_be_turned_off(world):
    thinking(world, [{"thought": "lol", "target": 1, "motivation": 5}])
    world.app.cfg.TURN_LOG = False
    await chat(world, [("anna", "a"), ("bob", "b"), ("anna", "c")])
    await finish(world)
    assert logged(world) == []
