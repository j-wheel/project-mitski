import pytest

from mitski.social.ages import read_adult


@pytest.mark.parametrize(
    ("text", "age"),
    [
        ("im 20!! 🩷", 20),
        ("she/her | 19", 19),
        ("24 y/o", 24),
        ("born in 2001", 25),
        ("18+ only", 18),
        ("adult, dms open", None),
    ],
)
def test_adult_signals(text, age):
    found = read_adult(text, "their bio", 2026)
    assert found is not None and found.age == age


@pytest.mark.parametrize("text", ["16 | she/her", "15 y/o", "minor", "i love 2000s music", "level 25 in league", ""])
def test_no_adult_signal(text):
    assert read_adult(text, "their bio", 2026) is None


async def test_someone_whose_age_is_unknown_counts_as_a_minor(world):
    world.app.cfg.AGE_ASSUME_MINOR = True
    ages, anna = world.app.ages, world.people["anna"]
    assert ages.is_minor(anna) and not ages.known_minor(anna)
    assert not ages.is_minor(world.her)
    world.app.cfg.AGE_ASSUME_MINOR = False
    assert not ages.is_minor(anna)


async def test_an_adult_bio_lifts_it_and_a_minor_one_never_does(world):
    world.app.cfg.AGE_ASSUME_MINOR = True
    world.app.cfg.CHAT_HISTORY = world.app.cfg.MEMORY = True
    ages, bob = world.app.ages, world.people["bob"]
    world.app.memory.touch(bob, "hi")
    bob.raw_profile = {"user": {"username": "bob"}, "user_profile": {"bio": "im 22 | cs2"}}
    bob.profile = lambda: None
    await ages.check_profile(bob)
    assert ages.known_adult(bob) and not ages.is_minor(bob)
    ages.profile_seen.clear()
    bob.raw_profile = {"user": {"username": "bob"}, "user_profile": {"bio": "16 | cs2"}}
    await ages.check_profile(bob)
    assert ages.known_minor(bob) and ages.is_minor(bob) and not ages.known_adult(bob)


async def test_her_prompt_only_calls_someone_a_minor_when_it_is_known(world):
    world.app.cfg.AGE_ASSUME_MINOR = True
    world.app.policy.set_mode(world.guild.id, "normal")
    world.replies.append("hiii")
    await world.send(world.people["anna"], "mitski hi")
    assert "anna is under 18" not in world.prompts[0] and "a minor: keep" not in world.prompts[0]
    assert "Not everyone in this chat is known to be an adult" in world.prompts[0]
