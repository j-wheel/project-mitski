import asyncio

from mitski.llm import gpu
from mitski.testing.fakes import FakeChannel, FakeMessage, settle


def admin_channel(world):
    return FakeChannel(world.client, world.guild, "her-log")


async def command(world, channel, text):
    await world.app.router.route(FakeMessage(channel, world.owner, text))


def saved_up(world, what, gate=None, ran=None):
    async def make():
        ran.append((what, gpu.FORCED.get()))
        if gate is not None:
            await gate.wait()

    world.app.cfg.DOWNTIME = True
    world.app.downtime.waiting[what] = (0.0, make, what)


async def test_maintenance_runs_the_saved_up_work_and_notes_now(world, monkeypatch):
    ran, noted = [], []
    saved_up(world, "rethinking anna", ran=ran)
    memory = world.app.memory
    bob = world.people["bob"]
    memory.enabled = memory.notes = True
    memory.people[str(bob.id)] = memory._migrate({"name": "bob", "first_seen": 0, "last_seen": 0, "since_notes": 3})
    memory.last_user[bob.id], memory.last_channel[bob.id] = bob, world.channel

    async def update(user, channel):
        noted.append(user.id)
        memory.running.discard(user.id)

    monkeypatch.setattr(memory, "update", update)
    channel = admin_channel(world)
    await command(world, channel, "!maintenance")
    await settle(world.app)
    said = "\n".join(m.content for m in channel.messages)
    assert "**maintenance** 1 jobs, notes for 1 · chat paused" in said
    assert ran == [("rethinking anna", True)] and noted == [bob.id]
    assert "maintenance done" in said and "rethinking anna" in said and "noting what's new about bob" in said
    assert not world.app.downtime.waiting and not world.app.maintenance.running


async def test_replies_wait_until_maintenance_is_done(world):
    gate, ran = asyncio.Event(), []
    saved_up(world, "a long job", gate=gate, ran=ran)
    channel = admin_channel(world)
    await command(world, channel, "!mt")
    world.replies.append("sorry was busy")
    sending = asyncio.ensure_future(world.send(world.people["anna"], "mitski u there"))
    for _ in range(30):
        await asyncio.sleep(0)
    assert world.app.maintenance.paused and "sorry was busy" not in world.sent_text()
    gate.set()
    await sending
    assert "sorry was busy" in world.sent_text()
    assert not world.app.maintenance.paused


async def test_maintenance_can_be_stopped_and_shows_up_in_stats(world):
    gate, ran = asyncio.Event(), []
    saved_up(world, "first job", gate=gate, ran=ran)
    saved_up(world, "second job", ran=ran)
    channel = admin_channel(world)
    await command(world, channel, "!maintenance")
    for _ in range(10):
        await asyncio.sleep(0)
    assert "min in, chat paused" in world.app.maintenance.report()
    await command(world, channel, "!maintenance stop")
    assert not world.app.maintenance.paused
    gate.set()
    await settle(world.app)
    assert [w for w, _ in ran] == ["first job"] and "second job" in world.app.downtime.waiting
    assert "stopped early" in world.app.maintenance.report()
