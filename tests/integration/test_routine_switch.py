import yaml

from mitski.testing.fakes import FakeChannel, FakeMessage, settle


async def command(world, text):
    channel = FakeChannel(world.client, world.guild, "her-log")
    await world.app.router.route(FakeMessage(channel, world.owner, text))
    await settle(world.app)
    return channel.messages[-1].content


def saved(world):
    return yaml.safe_load(world.app.cfg.paths.config.read_text(encoding="utf-8")).get("ROUTINE")


async def test_routine_off_and_on_takes_effect_live_and_is_saved(world):
    routine = world.app.routine
    routine.on = world.app.cfg.ROUTINE = True
    routine.set_busy(60, "at the dentist")
    out = await command(world, "!routine off")
    assert out == "routine off"
    assert not routine.on and not world.app.cfg.ROUTINE and saved(world) is False
    assert routine.spell() is None and routine.forced is None
    assert (await command(world, "!rt off")) == "routine already off"
    out = await command(world, "!routine on")
    assert out == "routine on" and routine.on and saved(world) is True


async def test_toggle_flips_it(world):
    routine = world.app.routine
    routine.on = world.app.cfg.ROUTINE = False
    await command(world, "!routine toggle")
    assert routine.on and saved(world) is True
    await command(world, "!routine toggle")
    assert not routine.on and saved(world) is False
