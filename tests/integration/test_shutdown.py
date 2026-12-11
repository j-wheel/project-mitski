import asyncio

import mitski.app as app_module
from mitski.testing.fakes import FakeChannel, FakeMessage, settle


def closing(world):
    closed = []

    async def close():
        closed.append(True)

    world.client.close = close
    return closed


async def test_shutdown_finishes_the_reply_she_is_writing_saves_and_goes_offline(world):
    closed = closing(world)
    saved = []
    real_save = world.app.save

    async def save():
        saved.append(True)
        await real_save()

    world.app.save = save
    lock = world.app.state.channel_locks.setdefault(world.channel.id, asyncio.Lock())
    await lock.acquire()
    log = FakeChannel(world.client, world.guild, "her-log")
    await world.app.router.route(FakeMessage(log, world.owner, "!shutdown"))
    for _ in range(20):
        await asyncio.sleep(0)
    assert log.messages[-1].content == "finishing up, then off (1 reply)"
    assert world.app.stopping and not closed and not saved
    lock.release()
    for _ in range(50):
        await asyncio.sleep(0)
    assert saved and closed == [True]
    assert log.messages[-1].content.startswith("off (up ")


async def test_nothing_new_is_picked_up_once_shes_shutting_down(world):
    closing(world)
    world.app.stopping = True
    world.replies.append("hiii")
    await world.app.router.route(FakeMessage(world.channel, world.people["anna"], "mitski hey"))
    await settle(world.app)
    assert world.sent_text() == []
    log = FakeChannel(world.client, world.guild, "her-log")
    await world.app.router.route(FakeMessage(log, world.owner, "!off"))
    await settle(world.app)
    assert log.messages[-1].content == "already shutting down"


async def test_a_reload_finishes_her_reply_before_going_offline(world):
    closed = closing(world)
    lock = world.app.state.channel_locks.setdefault(world.channel.id, asyncio.Lock())
    await lock.acquire()
    world.app.reload_soon(0)
    for _ in range(20):
        await asyncio.sleep(0)
    assert world.app.reload_requested and world.app.stopping and not closed
    lock.release()
    for _ in range(50):
        await asyncio.sleep(0)
    assert closed == [True]


async def test_background_work_is_stopped_before_she_goes_offline(world, monkeypatch):
    closed = closing(world)
    monkeypatch.setattr(app_module, "FINISH_MAX_SEC", 0)
    seen = []

    async def slow():
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            seen.append(bool(closed))
            raise

    world.app.tasks.spawn(slow(), name="profile-1")
    await asyncio.sleep(0)
    await world.app.shut_down()
    assert seen == [False] and closed == [True]


async def test_errors_while_going_offline_are_not_logged_as_crashes(world, caplog):
    async def broken():
        raise RuntimeError("Session is closed")

    world.app.stopping = True
    with caplog.at_level("INFO"):
        task = world.app.tasks.spawn(broken(), name="profile-2")
        await asyncio.gather(task, return_exceptions=True)
        await asyncio.sleep(0)
    assert not [r for r in caplog.records if r.levelname == "ERROR"]
    assert any("went offline" in r.getMessage() for r in caplog.records)


async def test_a_reply_cut_short_by_going_offline_is_not_a_crash(world, caplog, monkeypatch):
    async def run(reply):
        world.app.stopping = True
        raise RuntimeError("Session is closed")

    monkeypatch.setattr(world.app.pipeline, "_run", run)
    with caplog.at_level("INFO"):
        await world.app.pipeline.respond(world.channel, "direct")
    assert not [r for r in caplog.records if r.levelname == "ERROR"]
    assert any("mid-reply" in r.getMessage() for r in caplog.records)


async def test_she_doesnt_wait_forever_and_runs_no_memory_maintenance(world, monkeypatch):
    closed = closing(world)
    monkeypatch.setattr(app_module, "FINISH_MAX_SEC", 0)
    ran = []

    async def job():
        ran.append(True)

    world.app.cfg.DOWNTIME = True
    world.app.downtime.later("reflect-1", job, "rethinking anna", {"kind": "reflect", "uid": 1})
    world.app.memory.running.add(123)
    await world.app.shut_down()
    assert closed == [True] and ran == []
    assert "reflect-1" in world.app.downtime.waiting
    await world.app.downtime.tick()
    assert ran == []
