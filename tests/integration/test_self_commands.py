import discord.utils

from mitski.testing.fakes import FakeChannel, FakeMessage, settle


async def from_her(world, channel, text, nonce=None):
    msg = FakeMessage(channel, world.her, text)
    msg.nonce = nonce
    await world.app.router.route(msg)
    await settle(world.app)
    return msg


def new_channel(world):
    return FakeChannel(world.client, world.guild, "memes")


async def test_commands_from_her_own_account_are_off_by_default(world):
    new = new_channel(world)
    await from_her(world, world.channel, f"!addchannel {new.id}")
    assert new.id not in world.app.cfg.channels
    assert world.sent_text() == []


async def test_with_self_commands_on_she_can_run_them_like_the_owner(world):
    world.app.cfg.MITSKI_SELF_COMMANDS = True
    new = new_channel(world)
    await from_her(world, world.channel, f"!addchannel {new.id}", nonce="1234")
    assert new.id in world.app.cfg.channels
    assert f"+ #memes `{new.id}`" in world.channel.messages[-1].content


async def test_what_the_bot_itself_sent_never_runs_as_a_command(world):
    world.app.cfg.MITSKI_SELF_COMMANDS = True
    new = new_channel(world)
    await from_her(world, world.channel, f"!addchannel {new.id}", nonce=discord.utils._generate_nonce())
    assert new.id not in world.app.cfg.channels
    reply = FakeMessage(world.channel, world.her, f"!addchannel {new.id}")
    reply.nonce = "99"
    world.app.state.command_replies.add(reply.id)
    await world.app.router.route(reply)
    await settle(world.app)
    assert new.id not in world.app.cfg.channels


async def test_her_commands_follow_command_channel_and_plain_messages_stay_ignored(world):
    world.app.cfg.MITSKI_SELF_COMMANDS = True
    admin = FakeChannel(world.client, world.guild, "admin")
    world.app.cfg.COMMAND_CHANNEL = admin.id
    new = new_channel(world)
    await from_her(world, world.channel, f"!addchannel {new.id}", nonce="5")
    assert new.id not in world.app.cfg.channels
    await from_her(world, admin, f"!addchannel {new.id}", nonce="6")
    assert new.id in world.app.cfg.channels
    sent = len(world.client.sent)
    await from_her(world, world.channel, "lol same", nonce="7")
    assert len(world.client.sent) == sent
