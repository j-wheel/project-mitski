from mitski.testing.fakes import settle


async def answered(world, ping, chance):
    world.app.cfg.REPLY_PING = ping
    world.app.cfg.REPLY_PING_CHANCE = chance
    world.replies.append("heyy")
    await world.app.router.route(world.say(world.people["anna"], "mitski hey"))
    await settle(world.app)
    [sent] = [m for m in world.client.sent if m.content == "heyy"]
    assert sent.reference is not None
    return sent


async def test_a_quiet_reply_pings_with_the_chance(world):
    assert (await answered(world, "auto", 1.0)).pinged


async def test_a_quiet_reply_doesnt_ping_at_zero(world):
    assert not (await answered(world, "auto", 0.0)).pinged


async def test_off_never_pings_whatever_the_chance(world):
    assert not (await answered(world, False, 1.0)).pinged


async def test_on_always_pings(world):
    assert (await answered(world, True, 0.0)).pinged
