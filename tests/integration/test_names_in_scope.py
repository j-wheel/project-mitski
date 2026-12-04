import time
from datetime import UTC, datetime, timedelta

from mitski.testing.fakes import FakeChannel, FakeDM, FakeGuild, FakeMessage, FakeUser


def setting(world):
    app = world.app
    app.cfg.CHAT_HISTORY = app.cfg.MEMORY = True
    app.chatlog.open()
    anna, bob = world.people["anna"], world.people["bob"]
    cara = FakeUser("cara")
    other = FakeGuild("elsewhere")
    world.client.guilds.append(other)
    other_chat = FakeChannel(world.client, other, "general")
    other.members = [world.her, anna, cara]
    dm = FakeDM(world.client, anna)
    world.client.private_channels.append(dm)
    for who in (anna, bob, cara):
        app.memory.people[str(who.id)] = app.memory._migrate(
            {"name": who.name, "talks": 10, "first_seen": 0, "last_seen": time.time()}
        )
    app.memory.people[str(cara.id)]["facts"] = [
        {"id": 1, "text": "plays chess every weekend", "cat": "games", "src": "said", "t": time.time()}
    ]
    start = datetime.now(UTC) - timedelta(hours=3)
    said = [
        (0, other_chat, cara, "anyone want pizza tonight"),
        (1, other_chat, anna, "pizza sounds so good"),
        (60, dm, anna, "pizza secret only for you"),
        (120, world.channel, bob, "pizza time lets go"),
        (121, world.channel, anna, "pizza pizza pizza"),
    ]
    for minutes, channel, who, text in said:
        msg = FakeMessage(channel, who, text)
        msg.created_at = start + timedelta(minutes=minutes)
        app.chatlog.keep(msg)
    return anna, bob, cara, other_chat, dm


async def test_old_chats_only_come_from_the_server_shes_in(world):
    anna, *_ = setting(world)
    found = " | ".join(await world.app.chatlog.search(anna, "pizza", k=6, channel=world.channel))
    assert "bob: pizza time lets go" in found and "anna: pizza pizza pizza" in found
    assert "secret" not in found and "cara" not in found and "sounds so good" not in found


async def test_in_a_dm_old_chats_only_come_from_that_dm(world):
    anna, *_, dm = setting(world)
    found = " | ".join(await world.app.chatlog.search(anna, "pizza", k=6, channel=dm))
    assert "pizza secret only for you" in found
    assert "bob" not in found and "cara" not in found


async def test_looking_someone_up_only_finds_people_who_belong_here(world):
    anna, bob, cara, other_chat, dm = setting(world)
    tools = world.app.tools
    assert tools.recall("cara", skip_id=anna.id, channel=world.channel) == ""
    assert "plays chess every weekend" in tools.recall("cara", skip_id=anna.id, channel=other_chat)
    assert "plays chess every weekend" in tools.recall("cara", skip_id=anna.id, channel=dm)
    assert tools.recall("cara", skip_id=bob.id, channel=FakeDM(world.client, bob)) == ""
    uid, _ = world.app.memory.find_person("cara", among={cara.id})
    assert uid == str(cara.id)
    assert world.app.memory.find_person("cara", among={bob.id}) == (None, None)
    assert world.app.memory.find_person("ca", among={cara.id}) == (None, None)
    assert world.app.memory.find_person("ca")[0] == str(cara.id)
