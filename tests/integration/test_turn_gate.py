import json

from mitski.chat.gate import FEATURES, GateModel
from mitski.testing.fakes import settle


def thinking(world, answer):
    app = world.app
    app.cfg.INNER_THOUGHTS = True
    app.cfg.THOUGHT_EVERY = 3
    app.cfg.ACTIVE_COOLDOWN = 0
    asked = []

    async def ask_json(system, user, schema, max_tokens=400, think=False):
        if "motivation" not in schema.get("properties", {}):
            return None
        asked.append((user, schema))
        return answer

    app.helper.ask_json = ask_json
    app.thoughts.last_at.clear()
    return asked


def gate(world, bias):
    n = len(FEATURES)
    world.app.gate.model = GateModel(
        {"w": [0.0] * n, "b": bias, "mean": [0.0] * n, "std": [1.0] * n, "threshold": 0.5, "dims": 0}
    )


async def chat(world, lines):
    for name, text in lines:
        await world.send(world.people[name], text, to_her=False)
    await settle(world.app)


def logged(world):
    path = world.app.turnlog.path
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


QUIET = {"role": "bystander", "reason": "they're talking to each other", "thought": "lol", "target": 1, "motivation": 2}


async def test_she_first_works_out_where_she_stands(world):
    asked = thinking(world, QUIET)
    await chat(world, [("anna", "a"), ("bob", "b"), ("anna", "who won")])
    [(prompt, schema)] = asked
    assert list(schema["properties"])[:2] == ["role", "reason"]
    assert prompt.splitlines()[3].endswith("[3] anna: who won [NEWEST]")
    assert "Being talked about isn't being talked to" in prompt
    world.app.turnlog.close_all()
    assert logged(world)[0]["role"] == "bystander" and logged(world)[0]["reason"]


async def test_she_waits_out_an_unfinished_message(world):
    asked = thinking(world, QUIET)
    await chat(world, [("anna", "a"), ("bob", "b"), ("anna", "ok so")])
    assert asked == []
    await chat(world, [("anna", "who won the game")])
    assert len(asked) == 1


async def test_a_gate_that_says_no_saves_the_model_call(world):
    asked = thinking(world, QUIET)
    gate(world, -5.0)
    await chat(world, [("anna", "a"), ("bob", "b"), ("anna", "c"), ("bob", "d")])
    assert asked == []
    assert world.app.gate.checked >= 1 and world.app.gate.passed == 0
    assert "0% let through" in world.app.gate.report()


async def test_a_gate_that_says_yes_doesnt_wait_for_thought_every(world):
    asked = thinking(world, QUIET)
    gate(world, 5.0)
    await chat(world, [("anna", "a")])
    assert len(asked) == 1
    world.app.turnlog.close_all()
    assert logged(world)[0]["gate"] > 0.9


async def test_the_threshold_can_be_set_by_hand(world):
    asked = thinking(world, QUIET)
    gate(world, 0.0)
    world.app.cfg.TURN_GATE_THRESHOLD = 0.9
    await chat(world, [("anna", "a")])
    assert asked == []


async def test_without_a_trained_gate_its_the_old_rhythm(world):
    asked = thinking(world, QUIET)
    assert not world.app.gate.on and "not trained" in world.app.gate.report()
    await chat(world, [("anna", "a"), ("bob", "b")])
    assert asked == []
    await chat(world, [("anna", "c")])
    assert len(asked) == 1
