import asyncio
import json
import sys

from mitski.__main__ import save_on_close
from mitski.memory.database import PeopleDB


def pending(world):
    return json.loads(world.app.downtime.file.path.read_text(encoding="utf-8"))


async def test_saved_up_jobs_and_owed_notes_are_written_down_and_come_back(world, monkeypatch):
    app, downtime, memory = world.app, world.app.downtime, world.app.memory
    app.cfg.DOWNTIME = True
    anna, bob = world.people["anna"], world.people["bob"]
    for user in (anna, bob):
        memory.people[str(user.id)] = memory._migrate({"name": user.name, "first_seen": 0, "last_seen": 0})
    memory.people[str(bob.id)]["since_notes"] = 2
    memory.last_channel[bob.id], memory.last_user[bob.id] = world.channel, bob

    downtime.later(f"reflect-{anna.id}", lambda: None, "rethinking anna", {"kind": "reflect", "uid": anna.id})
    downtime.later(
        f"server-study-{world.guild.id}",
        lambda: None,
        "looking around",
        {"kind": "server-study", "guild": world.guild.id},
    )
    downtime.later(
        "look-up-laufey", lambda: None, "looking up laufey", {"kind": "look-up", "topic": "laufey", "key": "laufey"}
    )
    downtime.later("no-spec", lambda: None, "something that can't be made again")
    downtime.persist()
    saved = pending(world)
    assert set(saved["jobs"]) == {f"reflect-{anna.id}", f"server-study-{world.guild.id}", "look-up-laufey"}
    assert saved["notes"] == {str(bob.id): world.channel.id}

    downtime.waiting.clear()
    downtime.specs.clear()
    memory.last_channel.clear()
    memory.last_user.clear()
    ran, updated = [], []

    async def reflect_now(uid):
        ran.append(("reflect", uid))

    async def study(guild):
        ran.append(("study", guild.id))

    async def learn(topic, name=""):
        ran.append(("learn", topic))

    monkeypatch.setattr(memory, "reflect_now", reflect_now)
    monkeypatch.setattr(app.servers, "study", study)
    monkeypatch.setattr(app.knowledge, "learn", learn)
    monkeypatch.setattr(
        memory, "maybe_update", lambda user, channel, force=False: updated.append((user.id, channel.id))
    )

    downtime.restore()
    assert "picked up 3 unfinished jobs and 1 people's unwritten notes" in downtime.report()
    assert updated == [(bob.id, world.channel.id)] and memory.last_channel[bob.id] is world.channel
    for key in list(downtime.waiting):
        _since, make, _what = downtime.take(key)
        await make()
    assert sorted(ran) == sorted([("reflect", anna.id), ("study", world.guild.id), ("learn", "laufey")])
    assert pending(world)["jobs"] == {}


async def test_a_job_for_a_server_she_left_is_dropped_on_restore(world):
    downtime = world.app.downtime
    world.app.cfg.DOWNTIME = True
    downtime.later("server-study-1", lambda: None, "gone", {"kind": "server-study", "guild": 1})
    downtime.waiting.clear()
    downtime.specs.clear()
    downtime.restore()
    assert not downtime.waiting and pending(world)["jobs"] == {}


async def test_the_last_save_runs_from_another_thread(world):
    app, memory = world.app, world.app.memory
    app.loop, app.started = asyncio.get_running_loop(), True
    memory.people["7"] = memory._migrate({"name": "zed", "first_seen": 0, "last_seen": 0})
    memory.dirty = True
    assert await asyncio.to_thread(app.save_from_thread, 5)
    people, _own = PeopleDB(memory.db.path).load()
    assert "7" in people


def test_closing_the_window_triggers_the_last_save(monkeypatch):
    class App:
        saves = 0

        def save_from_thread(self):
            self.saves += 1

    app = App()
    keep = save_on_close(app)
    if sys.platform != "win32":
        assert keep is None
        return
    import ctypes

    try:
        keep(0)
        assert app.saves == 0
        keep(2)
        assert app.saves == 1
    finally:
        ctypes.windll.kernel32.SetConsoleCtrlHandler(keep, False)
