import asyncio
import logging
import time

import pytest

from mitski.llm import client as client_module
from mitski.llm.client import LlamaClient, ModelUnavailable


def turn_lora_on(world):
    llm = world.app.llm
    world.app.cfg.TURN_GATE = True
    llm.info.turns = [1]
    llm.info.turn_tokens = ((101, "speak"), (102, "quiet"))
    return llm


async def test_a_turn_lora_that_gets_no_answer_falls_back_instead_of_failing(world, monkeypatch, caplog):
    llm = turn_lora_on(world)

    async def stuck(prompt):
        raise ModelUnavailable("TimeoutError")

    monkeypatch.setattr(llm, "turn_chance", stuck)
    window = [world.say(world.people["anna"], "anyone up", to_her=False)]
    with caplog.at_level(logging.WARNING):
        assert await world.app.gate.decide(window) == (None, None)
    assert any("got no answer from llama-server" in r.getMessage() and r.exc_info is None for r in caplog.records)


async def test_the_turn_lora_gets_a_short_timeout_of_its_own(world, monkeypatch):
    llm = turn_lora_on(world)
    seen = {}

    async def generate(prompt, *args, **kwargs):
        seen.update(kwargs)
        return {"completion_probabilities": []}

    monkeypatch.setattr(llm, "generate", generate)
    await llm.turn_chance("chat so far")
    assert seen["timeout"] == client_module.TURN_TIMEOUT_SEC < world.app.cfg.LLM_TIMEOUT_SEC


async def test_a_call_with_a_short_timeout_gives_up_quickly(world, monkeypatch):
    llm = world.app.llm
    world.app.cfg.LLM_TIMEOUT_SEC = 300

    async def hangs(payload):
        await asyncio.Event().wait()

    monkeypatch.setattr(llm, "_post", hangs)
    start = time.monotonic()
    with pytest.raises(ModelUnavailable):
        await LlamaClient.generate(llm, "hi", 0.0, 1, helper=True, timeout=0.2)
    assert time.monotonic() - start < 3
    assert not world.app.gpu.locked()
