import asyncio
import time


def setup(world, text, extra):
    world.app.cfg.DEBOUNCE_SEC = 0
    world.app.cfg.DEBOUNCE_UNFINISHED_SEC = extra
    pipeline = world.app.pipeline
    key = (world.channel.id, world.people["anna"].id)
    said(world, key, text)
    return pipeline, key


def said(world, key, text):
    world.app.pipeline.state.waiting[key] = world.say(world.people["anna"], text)
    world.app.pipeline.state.last_msg_time[key] = time.monotonic()


async def waited(world, text, extra=1):
    pipeline, key = setup(world, text, extra)
    start = time.monotonic()
    await pipeline.wait_quiet(key, max_wait=3)
    return time.monotonic() - start


async def test_she_waits_longer_when_the_message_looks_unfinished(world):
    assert await waited(world, "ok so") >= 1


async def test_a_finished_message_gets_the_usual_wait(world):
    assert await waited(world, "ok so what do u think?") < 0.5


async def test_the_extra_wait_can_be_turned_off(world):
    assert await waited(world, "ok so", extra=0) < 0.5


async def test_a_message_that_finishes_the_thought_ends_the_extra_wait(world):
    pipeline, key = setup(world, "wait", 2)
    start = time.monotonic()
    task = asyncio.ensure_future(pipeline.wait_quiet(key, max_wait=5))
    while time.monotonic() - start < 0.3:
        await asyncio.sleep(0)
    said(world, key, "wait i found it")
    await task
    assert time.monotonic() - start < 1.5
