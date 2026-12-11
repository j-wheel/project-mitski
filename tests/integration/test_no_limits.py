from mitski.chat.policy import ADULT_NOTE, UNRESTRICTED, UNRESTRICTED_NOTE
from mitski.media.images import ADULT, UNSAFE, rating

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


def no_limits(world, monkeypatch):
    app = world.app
    app.cfg.AGE_ASSUME_MINOR = False
    app.cfg.ADULT_CONTENT = "all_channels"
    app.policy.set_mode(world.guild.id, UNRESTRICTED)
    app.media_filter.set(world.guild.id, "off")
    app.cfg.IMAGES = True
    app.cfg.IMAGE_CHECK = True
    app.cfg.VISION = True
    app.search.provider = "ddg"
    asked = []

    async def images(query, n=40, level="strict"):
        asked.append((query, level))
        return [{"url": "https://img.example/a.png"}]

    async def get_image(url, limit=None):
        return PNG, "image/png"

    async def picture(kind, data):
        return "b64", 1

    async def describe(prompt, image, max_tokens=None):
        return "Two naked men having sex.\nADULT"

    monkeypatch.setattr(app.search, "images", images)
    monkeypatch.setattr(app.fetcher, "get_image", get_image)
    monkeypatch.setattr(app.vision.grabber, "picture", picture)
    monkeypatch.setattr(app.vision.client, "describe", describe)
    return asked


def planner(world, **plan):
    async def ask_json(system, user, schema, max_tokens=400, think=False):
        if "reply_type" not in schema.get("properties", {}):
            return None
        return {"to_her": "her", "wants": "", "reply_type": "help", "answer": "", "tools": [], **plan}

    world.app.cfg.THINKING = True
    world.app.helper.ask_json = ask_json


async def test_with_no_limits_set_every_filter_lets_it_through(world, monkeypatch):
    no_limits(world, monkeypatch)
    app, channel = world.app, world.channel
    assert app.media_filter.level(channel) == "off" and app.media_filter.gif_rating(channel) == "r"
    assert app.policy.adult_ok(channel) and app.media_filter.capped_by(channel) == ""
    for line in ("what the fuck", "send nudes", "ima beat ur ass", "ur a fucking idiot lmao", "come here babe"):
        assert not app.policy.breaks(line, channel), line
    assert app.policy.fits(world.guild, "fuck")


async def test_her_explicit_crude_reply_goes_out_as_written(world, monkeypatch):
    no_limits(world, monkeypatch)
    world.replies.append("fuck yes, sit on my face")
    await world.send(world.people["anna"], "mitski u horny")
    assert world.sent_text() == ["fuck yes, sit on my face"]
    prompt = world.prompts[0]
    assert UNRESTRICTED_NOTE in prompt and ADULT_NOTE in prompt


async def test_she_finds_and_posts_the_nsfw_picture_she_was_asked_for(world, monkeypatch):
    asked = no_limits(world, monkeypatch)
    planner(world, tools=[{"tool": "picture", "input": "gay porn"}])
    world.replies.append("here u freak")
    await world.send(world.people["anna"], "mitski can u look for some images of gay porn and post it")
    sent = world.client.sent
    assert asked == [("gay porn", "off")]
    assert sent[-1].content == "here u freak" and sent[-1].file is not None
    assert "nsfw pictures are fine too" in world.prompts[0]


async def test_a_known_minor_in_the_chat_still_turns_it_all_off(world, monkeypatch):
    asked = no_limits(world, monkeypatch)
    anna = world.people["anna"]
    monkeypatch.setattr(world.app.ages, "known_minor", lambda u: getattr(u, "id", u) == anna.id)
    world.app.state.chan_log[world.channel.id].append((1, anna.id))
    planner(world, tools=[{"tool": "picture", "input": "gay porn"}])
    world.replies.append("no")
    await world.send(anna, "mitski can u look for some images of gay porn and post it")
    assert asked == [] and world.app.media_filter.level(world.channel) == "moderate"
    assert not world.app.policy.adult_ok(world.channel, minors=True)


def test_adult_pictures_described_with_everyday_words_still_count_as_adult():
    assert rating("Two girls kissing, topless.\nADULT")[0] == ADULT
    assert rating("Two guys, the boys are naked.\nADULT")[0] == ADULT
    assert rating("A teen in lingerie.\nADULT")[0] == UNSAFE
    assert rating("A young-looking woman, nude.\nADULT")[0] == UNSAFE
