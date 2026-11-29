import json

from mitski.chat.gate import FEATURES, GateModel
from mitski.testing.fakes import settle


def with_turns_lora(world, speak_chance):
    app = world.app
    app.cfg.INNER_THOUGHTS = True
    app.cfg.ACTIVE_COOLDOWN = 0
    app.llm.info.turns = [1]
    app.llm.info.turn_tokens = ((101, "speak"), (202, "quiet"))
    asked = []

    async def turn_chance(prompt):
        asked.append(prompt)
        return speak_chance

    app.llm.turn_chance = turn_chance
    app.thoughts.last_at.clear()
    return asked


def thoughts_answer(world):
    calls = []

    async def ask_json(system, user, schema, max_tokens=400, think=False):
        if "motivation" not in schema.get("properties", {}):
            return None
        calls.append(user)
        return {"role": "bystander", "reason": "x", "thought": "lol", "target": 1, "motivation": 1}

    world.app.helper.ask_json = ask_json
    return calls


def numpy_gate(world, bias):
    n = len(FEATURES)
    world.app.gate.model = GateModel(
        {"w": [0.0] * n, "b": bias, "mean": [0.0] * n, "std": [1.0] * n, "threshold": 0.5, "dims": 0}
    )


async def test_the_turn_lora_decides_and_sees_the_chat_as_you_and_them(world):
    asked = with_turns_lora(world, 0.9)
    calls = thoughts_answer(world)
    await world.send(world.people["anna"], "who won", to_her=False)
    await settle(world.app)
    assert len(asked) == 1 and "them: who won" in asked[0] and "speak or quiet" in asked[0].lower()
    assert len(calls) == 1
    assert "the turn lora decided 1" in world.app.gate.report()


async def test_a_quiet_answer_from_the_turn_lora_saves_her_thoughts(world):
    with_turns_lora(world, 0.1)
    calls = thoughts_answer(world)
    await world.send(world.people["anna"], "who won", to_her=False)
    await settle(world.app)
    assert calls == []


async def test_the_cheap_gate_rules_out_the_obvious_without_asking_the_lora(world):
    asked = with_turns_lora(world, 0.9)
    numpy_gate(world, -5.0)
    thoughts_answer(world)
    await world.send(world.people["anna"], "who won", to_her=False)
    await settle(world.app)
    assert asked == []


async def test_the_lora_uses_the_threshold_it_was_trained_with(world):
    path = world.app.cfg.paths.data_file("mitski-turns-lora-f16.gguf")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.with_name(path.name + ".json").write_text(json.dumps({"threshold": 0.8}), encoding="utf-8")
    world.app.cfg.paths.places["llm_turns_lora"] = str(path)
    world.app.gate.load()
    with_turns_lora(world, 0.7)
    calls = thoughts_answer(world)
    assert world.app.gate.threshold == 0.8
    await world.send(world.people["anna"], "who won", to_her=False)
    await settle(world.app)
    assert calls == []


async def test_without_a_turn_lora_nothing_changes(world):
    world.app.cfg.INNER_THOUGHTS = True
    assert not world.app.gate.lora_on and not world.app.gate.on
