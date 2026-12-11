import asyncio

from mitski.config.schema import NEEDS_RELOAD, OPTIONS
from mitski.testing.world import build_world
from tests.integration.test_dashboard import POST, login, serve


async def settings(s, base):
    async with s.get(f"{base}/api/config") as r:
        return {o["key"]: o for sec in (await r.json())["sections"] for o in sec["options"]}


async def save(s, base, key, value):
    async with s.post(f"{base}/api/config", json={"key": key, "value": value}, headers=POST) as r:
        return r.status, await r.json()


async def test_every_setting_is_on_the_page_and_saves_back_as_it_is(paths):
    world = build_world(paths).script()
    base, s = await serve(world)
    try:
        await login(s, base)
        shown = await settings(s, base)
        assert set(shown) == set(OPTIONS)
        for key, o in shown.items():
            if key == "COMMAND_PREFIX":
                continue
            value = o["value"]
            if o["kind"] == "text" and value is None:
                value = ""
            status, out = await save(s, base, key, value)
            assert status == 200, (key, out)
            assert out["applies"] == ("reload" if key in NEEDS_RELOAD else "now"), key
    finally:
        await s.close()
        await world.app.dashboard.stop()
        await world.app.tasks.cancel_all()


async def test_settings_she_reads_at_startup_change_live(world):
    base, s = await serve(world)
    app = world.app
    try:
        await login(s, base)
        await save(s, base, "SLANG", 0.7)
        await save(s, base, "NOTES_EVERY", 9)
        await save(s, base, "SLEEP_CHANCE", 0.33)
        await save(s, base, "NAME_TRIGGERS", ["mitski", "mitts"])
        await save(s, base, "HER_AGE", 23)
        await save(s, base, "REMINDERS_MAX_DAYS", 5)
        await save(s, base, "ROUTINE_GAMES", ["Deadlock"])
        await save(s, base, "OWNER_ID", 123456789012345678)
        assert app.style.slang == 0.7 and app.memory.notes_every == 9 and app.away.chance == 0.33
        assert app.addressing.triggers == ["mitski", "mitts"] and app.identity.age == 23
        assert app.reminders.max_days == 5 and app.routine.week.games == ("Deadlock",)
        assert app.owner.id == 123456789012345678
        status, out = await save(s, base, "TIMEZONE", "Europe/Lisbon")
        assert status == 200 and out["applies"] == "reload"
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_auto_or_true_false_settings_can_be_set_to_each(world):
    base, s = await serve(world)
    try:
        await login(s, base)
        shown = await settings(s, base)
        assert set(shown["NITRO"]["choices"]) == {"auto", "true", "false"}
        for value, expected in (("true", True), ("auto", "auto"), ("false", False)):
            status, _ = await save(s, base, "NITRO", value)
            assert status == 200 and expected == world.app.cfg.NITRO
            assert (await settings(s, base))["NITRO"]["value"] == value
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_id_lists_are_saved_as_numbers(world):
    base, s = await serve(world)
    try:
        await login(s, base)
        assert (await settings(s, base))["WORDLE_CHANNELS"]["live_list"]
        status, _ = await save(s, base, "WORDLE_CHANNELS", ["123456789012345678"])
        assert status == 200 and world.app.cfg.WORDLE_CHANNELS == [123456789012345678]
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_quick_saves_one_after_another_all_stick(world):
    base, s = await serve(world)
    try:
        await login(s, base)
        keys = {"GIF_CHANCE": 0.2, "STICKER_CHANCE": 0.1, "TYPO_CHANCE": 0.05, "SLANG": 0.4}
        results = await asyncio.gather(*(save(s, base, k, v) for k, v in keys.items()))
        assert all(status == 200 for status, _ in results)
        shown = await settings(s, base)
        assert {k: shown[k]["value"] for k in keys} == keys
    finally:
        await s.close()
        await world.app.dashboard.stop()


def test_saving_a_list_keeps_its_comment_and_doesnt_double_it(world):
    cfg = world.app.cfg
    cfg.paths.config.write_text(
        "DELAY_EXCLUDE: [] # server ids where she answers fast\n                  # (!nodelay changes this live)\nX: 1\n",
        encoding="utf-8",
    )
    cfg.save_list("DELAY_EXCLUDE", [1])
    text = cfg.paths.config.read_text(encoding="utf-8")
    assert text.count("!nodelay changes this live") == 1
    assert text.startswith("DELAY_EXCLUDE: [1] # server ids where she answers fast\n")
