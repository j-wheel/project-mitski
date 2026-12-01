import time

from mitski.testing.fakes import FakeMessage, settle


def known(world, user, hurt=0.0):
    world.app.cfg.FEELINGS = True
    memory = world.app.memory
    if memory.get(user.id) is None:
        now = time.time()
        memory.people[str(user.id)] = memory._migrate({"name": user.name, "first_seen": now, "last_seen": now})
    d = memory.get(user.id)
    r = world.app.feelings.regard(d)
    r["hurt"], r["hurt_t"], r["hurt_why"] = hurt, time.time(), "said something nasty"
    return d


async def test_being_hurt_past_the_limit_gets_them_blocked(world):
    bob = world.people["bob"]
    known(world, bob, hurt=85)
    world.app.feelings.heard(FakeMessage(world.channel, bob, "mitski kys"))
    await settle(world.app)
    assert getattr(bob, "blocked", False) and bob.id in world.app.cfg.ignored


async def test_a_little_hurt_doesnt(world):
    bob = world.people["bob"]
    known(world, bob, hurt=40)
    world.app.feelings.heard(FakeMessage(world.channel, bob, "mitski ur so annoying"))
    await settle(world.app)
    assert not getattr(bob, "blocked", False)


async def test_people_already_hurt_her_that_much_are_blocked_at_startup(world):
    anna, bob, owner = world.people["anna"], world.people["bob"], world.owner
    known(world, anna, hurt=97)
    known(world, bob, hurt=50)
    known(world, owner, hurt=99)
    blocking = world.app.blocking
    assert [uid for uid, _ in blocking.too_hurt()] == [anna.id]
    await blocking.sweep()
    assert getattr(anna, "blocked", False) and anna.id in blocking.blocked
    assert not getattr(bob, "blocked", False) and not getattr(owner, "blocked", False)


async def test_unblocking_lets_go_of_the_worst_so_a_restart_doesnt_block_them_again(world):
    anna = world.people["anna"]
    d = known(world, anna, hurt=97)
    blocking = world.app.blocking
    await blocking.sweep()
    assert anna.id in blocking.blocked
    assert "unblocked" in await blocking.unblock(anna.id)
    assert world.app.feelings.view(d)["hurt"] <= 60
    blocking.swept = False
    await blocking.sweep()
    assert anna.id not in blocking.blocked


async def test_it_can_be_turned_off(world):
    anna = world.people["anna"]
    known(world, anna, hurt=99)
    world.app.cfg.BLOCK_AT_HURT = 0
    await world.app.blocking.sweep()
    world.app.feelings.heard(FakeMessage(world.channel, anna, "mitski kys"))
    await settle(world.app)
    assert not getattr(anna, "blocked", False)
