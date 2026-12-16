import asyncio
import time

from mitski.llm.gpu import BACKGROUND, HELPER, REPLY, GpuLock
from mitski.testing.fakes import FakeChannel, FakeMessage, settle


async def test_with_more_slots_helper_work_runs_side_by_side_and_one_lane_stays_free_for_replies():
    lock = GpuLock(quiet=0)
    lock.set_lanes(3)
    await lock.acquire(HELPER)
    await lock.acquire(BACKGROUND)
    third = asyncio.create_task(lock.acquire(HELPER))
    await asyncio.sleep(0.01)
    assert not third.done() and lock.held() == 2
    assert await asyncio.wait_for(lock.acquire(REPLY), 1) == REPLY
    lock.release(HELPER)
    await asyncio.wait_for(third, 1)
    assert lock.held() == 3


async def test_one_slot_still_means_one_call_at_a_time():
    lock = GpuLock(quiet=0)
    await lock.acquire(HELPER)
    other = asyncio.create_task(lock.acquire(HELPER))
    await asyncio.sleep(0.01)
    assert not other.done()
    lock.release(HELPER)
    await asyncio.wait_for(other, 1)


async def test_a_reply_still_bumps_every_background_call_when_full():
    lock = GpuLock(quiet=0)
    lock.set_lanes(2)
    await lock.acquire(BACKGROUND)
    wanted = lock.interruptible()
    await lock.acquire(REPLY)
    queued = asyncio.create_task(lock.acquire(REPLY))
    await asyncio.sleep(0.01)
    assert wanted.done() and not queued.done()
    lock.release(BACKGROUND)
    await asyncio.wait_for(queued, 1)


async def test_side_by_side_calls_get_different_slots(world):
    llm = world.app.llm
    llm.info.slots = 3
    first = llm.claim_slot(llm.slot_for(helper=True), True)
    second = llm.claim_slot(llm.slot_for(helper=True), True)
    reply = llm.claim_slot(llm.slot_for(helper=False, key=1), False)
    assert len({first, second, reply}) == 3 and first == 2
    llm.free_slot(first)
    assert llm.claim_slot(llm.slot_for(helper=True), True) == 2


def episode(world, user, summary):
    memory = world.app.memory
    d = memory._migrate({"name": user.name, "username": user.name, "first_seen": 0, "last_seen": time.time()})
    d["episodes"].append({"id": 1, "t": time.time() - 60, "u": time.time() - 60, "summary": summary})
    memory.people[str(user.id)] = d


async def test_thinking_it_over_reads_people_while_it_reflects(world, monkeypatch):
    world.app.cfg.MIND = True
    for name in ("anna", "bob"):
        episode(world, world.people[name], f"{name} talked about stuff")
    running, peak = [0], [0]

    async def ask_json(system, user, schema, max_tokens=400, think=False):
        running[0] += 1
        peak[0] = max(peak[0], running[0])
        await asyncio.sleep(0.02)
        running[0] -= 1
        return None

    world.app.helper.ask_json = ask_json
    mind = world.app.mind
    monkeypatch.setattr(mind, "_with_person", lambda uid, since: [("x", "hey", time.time() - 30, 0)])
    await mind.think_now(forced=True)
    assert peak[0] == 3


async def test_asking_her_to_think_now_doesnt_wait_for_a_quiet_gpu(world, monkeypatch):
    world.app.cfg.MIND = True
    episode(world, world.people["anna"], "anna talked about stuff")
    world.app.gpu.quiet, world.app.gpu.max_wait = 60, 60
    world.app.gpu.last_busy = time.monotonic()
    calls = []

    async def ask_json(system, user, schema, max_tokens=400, think=False):
        async with world.app.gpu.at(None):
            calls.append(1)
        return None

    world.app.helper.ask_json = ask_json
    channel = FakeChannel(world.client, world.guild, "her-log")
    start = time.monotonic()
    await world.app.router.route(FakeMessage(channel, world.owner, "!mind think"))
    await settle(world.app)
    assert calls and time.monotonic() - start < 5
    assert "thought it over" in channel.messages[-1].content


async def test_maintenance_notes_several_people_at_once_when_there_is_room(world, monkeypatch):
    app = world.app
    app.gpu.set_lanes(3)
    running, peak = [0], [0]

    async def update(user, channel):
        running[0] += 1
        peak[0] = max(peak[0], running[0])
        await asyncio.sleep(0.02)
        running[0] -= 1
        app.memory.running.discard(user.id)

    monkeypatch.setattr(app.memory, "update", update)
    people = [world.person(n) for n in ("cara", "dave", "eve", "finn")]
    for u in people:
        app.memory.last_user[u.id], app.memory.last_channel[u.id] = u, world.channel
    done = []
    jobs = []
    for u in people:

        async def note(user=u):
            await app.memory.update(user, world.channel)

        jobs.append((f"noting {u.name}", note, None))
    await app.maintenance._pool(jobs, done)
    assert len(done) == 4 and peak[0] == 2


async def test_downtime_runs_saved_work_side_by_side_while_she_rests(world):
    app = world.app
    app.gpu.set_lanes(3)
    app.cfg.DOWNTIME = True
    app.cfg.DOWNTIME_IDLE_MIN = 0
    app.gpu.last_busy = 0.0
    running, peak, ran = [0], [0], []

    def job(n):
        async def go():
            running[0] += 1
            peak[0] = max(peak[0], running[0])
            await asyncio.sleep(0.02)
            running[0] -= 1
            ran.append(n)

        return go

    for n in "abc":
        app.downtime.later(n, job(n), n)
    await app.downtime.tick()
    assert sorted(ran) == ["a", "b", "c"] and peak[0] == 2 and not app.downtime.waiting
