from mitski.testing.fakes import FakeChannel, settle


async def test_log_posts_off_keeps_the_log_channel_quiet(world):
    log_channel = FakeChannel(world.client, world.guild, "her-log")
    world.app.cfg.LOG_CHANNEL = log_channel.id
    await world.app.relay.post("hello log")
    assert [m.content for m in log_channel.messages] == ["hello log"]
    world.app.cfg.LOG_POSTS = False
    await world.app.relay.post("not this one")
    world.replies.append("heyy")
    await world.send(world.people["anna"], "mitski hi")
    await settle(world.app)
    assert [m.content for m in log_channel.messages] == ["hello log"]
    assert world.sent_text()[-1] == "heyy"
