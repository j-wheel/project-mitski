import asyncio
import logging
import time

from mitski.vision.items import Item, find_items, gif_title

KLIPY = "https://klipy.com/gifs/hugo-weaving-agent-smith"


def seeing(world, monkeypatch, item):
    vision = world.app.vision
    world.app.cfg.VISION = True
    vision.broken = None
    monkeypatch.setattr(vision, "items", lambda m: [item])
    return vision


async def test_a_slow_picture_doesnt_hold_up_her_reply(world, monkeypatch):
    item = Item("gif", "uhttps://cdn.discordapp.com/cat.gif", ("url", "https://cdn.discordapp.com/cat.gif"))
    vision = seeing(world, monkeypatch, item)
    release = asyncio.Event()

    async def slow_look(it, m, background=False, open_=False):
        await release.wait()
        vision.cache[it.key] = {"tag": "a cat spinning", "t": time.time(), "v": 2}

    monkeypatch.setattr(vision, "_look", slow_look)
    msg = world.say(world.people["anna"], "look at this")
    start = time.monotonic()
    await vision.prefetch([msg], wait=0.05)
    assert time.monotonic() - start < 1
    assert vision.tags(msg) == ["[gif]"]
    task = vision.inflight[item.key]
    release.set()
    await task
    assert vision.tags(msg) == ["[gif: a cat spinning]"]


async def test_a_vision_timeout_is_one_line_with_the_real_link(world, monkeypatch, caplog):
    url = "https://cdn.discordapp.com/attachments/1/2/togif.gif"
    item = Item("gif", "u" + url, ("url", url))
    vision = seeing(world, monkeypatch, item)

    async def download(it):
        return b"gif"

    async def picture(kind, data):
        return "b64", 1

    async def describe(prompt, image):
        raise TimeoutError

    monkeypatch.setattr(vision, "_download", download)
    monkeypatch.setattr(vision.grabber, "picture", picture)
    monkeypatch.setattr(vision.client, "describe", describe)
    with caplog.at_level(logging.WARNING):
        await vision._look(item, None)
    [record] = [r for r in caplog.records if "couldn't look at" in r.getMessage()]
    assert record.getMessage() == f"couldn't look at gif {url}: the vision model didn't answer within 45s"
    assert record.exc_info is None
    assert "fail" in vision.cache[item.key]


async def test_klipy_gifs_are_gifs_not_pages_to_read(world):
    assert gif_title(KLIPY) == "hugo weaving agent smith"
    assert not world.app.links.mine(KLIPY)
    msg = world.say(world.people["anna"], KLIPY)
    [item] = find_items(msg, 3, False)
    assert item.kind == "gif" and item.hint == "hugo weaving agent smith"
    assert world.app.messages.text(msg) == "[gif: hugo weaving agent smith]"
