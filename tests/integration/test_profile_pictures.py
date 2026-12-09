import pytest

from mitski.testing.fakes import FakeMessage
from mitski.vision.avatars import asked_about


class FakeAsset:
    def __init__(self, key):
        self.key = key
        self.reads = 0

    def with_size(self, size):
        return self

    def is_animated(self):
        return False

    async def read(self):
        self.reads += 1
        return b"png"


def seeing(world, monkeypatch, saw="anime girl with pink hair and headphones"):
    app = world.app
    app.cfg.VISION = True
    monkeypatch.setattr(type(app.vision), "active", property(lambda self: True))
    looked = []

    async def picture(kind, data):
        return "b64", 1

    async def describe(prompt, image, max_tokens=None):
        looked.append(prompt)
        return saw

    monkeypatch.setattr(app.vision.grabber, "picture", picture)
    monkeypatch.setattr(app.vision.client, "describe", describe)
    return looked


@pytest.mark.parametrize(
    ("text", "yes"),
    [
        ("mits rate my pfp", True),
        ("what do u think of his profile picture", True),
        ("nice banner", True),
        ("hi", False),
    ],
)
def test_what_counts_as_asking_about_a_picture(text, yes):
    assert asked_about(text) is yes


async def test_whose_picture_she_looks_at(world):
    avatars, anna, bob = world.app.avatars, world.people["anna"], world.people["bob"]
    assert avatars.whose(FakeMessage(world.channel, anna, "mits rate my pfp")) == ([anna], False)
    assert avatars.whose(FakeMessage(world.channel, anna, "rate your pfp")) == ([], True)
    tagged = FakeMessage(world.channel, anna, "rate his pfp", mentions=[world.her, bob])
    assert avatars.whose(tagged) == ([bob], False)
    assert avatars.whose(FakeMessage(world.channel, anna, "what do u think of bob's pfp")) == ([bob], False)
    both = FakeMessage(world.channel, anna, "is my pfp better than bob's pfp")
    assert avatars.whose(both)[0] == [anna, bob]


async def test_she_really_looks_and_rates_whats_there(world, monkeypatch):
    looked = seeing(world, monkeypatch)
    anna = world.people["anna"]
    anna.display_avatar = FakeAsset("abc")
    world.replies.append("8/10 the headphones go hard")
    await world.send(anna, "mitski rate my pfp")
    assert "You just looked at anna's profile picture: anime girl with pink hair and headphones" in world.prompts[-1]
    assert len(looked) == 1 and "profile picture" in looked[0]
    world.replies.append("still 8/10")
    await world.send(anna, "mitski rate my pfp again")
    assert len(looked) == 1 and anna.display_avatar.reads == 1


async def test_a_new_pfp_gets_a_new_look_and_no_pfp_is_the_default(world, monkeypatch):
    looked = seeing(world, monkeypatch)
    anna = world.people["anna"]
    anna.display_avatar = FakeAsset("abc")
    await world.app.avatars.describe(anna)
    anna.display_avatar = FakeAsset("def")
    await world.app.avatars.describe(anna)
    assert len(looked) == 2
    anna.display_avatar = None
    anna.avatar = None
    assert "default profile picture" in await world.app.avatars.describe(anna)


async def test_nothing_is_looked_at_when_nobody_asks(world, monkeypatch):
    looked = seeing(world, monkeypatch)
    world.people["anna"].display_avatar = FakeAsset("abc")
    world.replies.append("hey")
    await world.send(world.people["anna"], "mitski hi")
    assert looked == []
