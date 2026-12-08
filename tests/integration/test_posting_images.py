import pytest

from mitski.media.images import verdict

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


def pictures(world, monkeypatch, urls=("https://img.example/cat1.png", "https://img.example/cat2.png")):
    app = world.app
    app.cfg.IMAGES = True
    app.cfg.IMAGE_CHECK = False
    app.search.provider = "ddg"
    asked, fetched = [], []

    async def images(query, n=40, level="strict"):
        asked.append((query, level))
        return [{"url": u} for u in urls]

    async def get_image(url, limit=None):
        fetched.append(url)
        return PNG, "image/png"

    monkeypatch.setattr(app.search, "images", images)
    monkeypatch.setattr(app.fetcher, "get_image", get_image)
    return asked, fetched


async def test_a_picture_goes_out_with_the_line_before_it(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    world.replies.append("omg look at him\n[image: a cat in a box]\nhes so me")
    await world.send(world.people["anna"], "mitski show me a cat")
    sent = world.client.sent
    assert [m.content for m in sent] == ["omg look at him", "hes so me"]
    assert sent[0].file is not None and sent[0].file.filename == "a-cat-in-a-box.png"
    assert sent[1].file is None
    assert asked == [("a cat in a box", "strict")]


async def test_a_picture_on_its_own_is_sent_on_its_own(world, monkeypatch):
    pictures(world, monkeypatch)
    world.replies.append("[pic: sunset over lisbon]")
    await world.send(world.people["anna"], "mitski show me lisbon")
    sent = world.client.sent
    assert len(sent) == 1 and sent[0].content == "" and sent[0].file.filename == "sunset-over-lisbon.png"


async def test_without_pictures_the_tag_never_goes_out_as_text(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    world.app.cfg.IMAGES = False
    world.replies.append("look\n[image: a cat]")
    await world.send(world.people["anna"], "mitski show me a cat")
    assert world.sent_text() == ["look"] and asked == []
    assert "[image: what to search for]" not in world.prompts[0]


async def test_she_tells_herself_she_can_post_pictures_only_where_she_can(world, monkeypatch):
    pictures(world, monkeypatch)
    world.replies.append("ok")
    await world.send(world.people["anna"], "mitski hi")
    assert "[image: what to search for]" in world.prompts[0]


async def test_pictures_per_hour_are_limited(world, monkeypatch):
    pictures(world, monkeypatch)
    world.app.cfg.IMAGES_PER_HOUR = 1
    assert await world.app.images.find("a cat", world.channel) is not None
    assert await world.app.images.find("a dog", world.channel) is None


async def test_a_picture_that_fails_the_check_is_skipped_for_the_next(world, monkeypatch):
    _, fetched = pictures(world, monkeypatch)
    world.app.cfg.IMAGE_CHECK = True
    looks = iter([(False, "a naked person"), (True, "a cat in a box")])

    async def looks_ok(data, kind, channel):
        return next(looks)

    monkeypatch.setattr(world.app.images, "_looks_ok", looks_ok)
    found = await world.app.images.find("a cat", world.channel)
    assert found is not None and found["seen"] == "a cat in a box" and len(fetched) == 2


@pytest.mark.parametrize(
    ("answer", "ok"),
    [
        ("A cat sitting in a cardboard box.\nSAFE", True),
        ("A beach at sunset.\nUNSAFE", False),
        ("Two people, one of them topless.\nSAFE", False),
        ("A bloody crime scene.\nSAFE", False),
        ("A dog on a couch.", None),
        ("", None),
    ],
)
def test_reading_the_check(answer, ok):
    assert verdict(answer)[0] is ok
