import asyncio
import time

from mitski.llm import gpu
from mitski.testing.fakes import FakeMessage, settle


def paused(world, minutes):
    m = world.app.maintenance
    world.app.cfg.MAINTENANCE_MAX_MIN = minutes
    m.running = m.paused = True
    m.started = time.monotonic()
    m.finished.clear()
    return m


async def test_with_no_limit_chat_stays_paused_until_its_done(world):
    m = paused(world, 0)
    assert m.until() == float("inf")
    waiting = asyncio.ensure_future(m.wait_out())
    for _ in range(20):
        await asyncio.sleep(0)
    assert not waiting.done() and m.paused
    m._resume("maintenance done")
    assert await waiting >= 0


async def test_past_the_limit_chat_comes_back_and_the_rest_steps_aside(world):
    m = paused(world, 60)
    m.started = time.monotonic() - 61 * 60
    ran = []

    async def job():
        ran.append((m.paused, gpu.FORCED.get()))

    token = gpu.FORCED.set(True)
    try:
        await m._job("noting what's new about anna", job, [])
    finally:
        gpu.FORCED.reset(token)
    assert ran == [(False, False)]


async def test_while_paused_she_does_nothing_of_her_own(world):
    paused(world, 60)
    anna = world.people["anna"]
    reacted = []

    async def react(msg, quick=False, delay=None):
        reacted.append(msg)

    world.app.reactions.react = react
    await world.app.reactions.ambient(FakeMessage(world.channel, anna, "lol"))
    assert reacted == []
    assert not world.app.twitter.due()
    memory = world.app.memory
    memory.enabled = memory.notes = True
    memory.people[str(anna.id)] = memory._migrate({"name": "anna", "first_seen": 0, "last_seen": 0})
    memory.people[str(anna.id)]["since_notes"] = 99
    started = []
    world.app.tasks.spawn = lambda coro, name="": (started.append(name), coro.close())
    memory.maybe_update(anna, world.channel)
    assert started == []
    world.app.maintenance._resume("maintenance done")
    memory.maybe_update(anna, world.channel)
    assert started, "with the pause over, the same update goes ahead"
    await settle(world.app)
