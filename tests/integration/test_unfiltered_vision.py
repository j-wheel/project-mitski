from mitski.vision.items import Item

URL = "https://cdn.discordapp.com/attachments/1/2/pic.png"


def seeing(world, monkeypatch, answers):
    vision = world.app.vision
    world.app.cfg.VISION = True
    vision.broken = None
    item = Item("image", "u" + URL, ("url", URL))
    monkeypatch.setattr(vision, "items", lambda m: [item])
    prompts = []

    async def download(it):
        return b"png"

    async def picture(kind, data):
        return "b64", 1

    async def describe(prompt, image, max_tokens=None):
        prompts.append(prompt)
        return answers.pop(0)

    monkeypatch.setattr(vision, "_download", download)
    monkeypatch.setattr(vision.grabber, "picture", picture)
    monkeypatch.setattr(vision.client, "describe", describe)
    return vision, prompts


async def test_where_nothing_is_filtered_she_sees_nsfw_pictures_for_what_they_are(world, monkeypatch):
    vision, prompts = seeing(world, monkeypatch, ["two adults having sex on a bed", "a nsfw picture"])
    monkeypatch.setattr(world.app.media_filter, "level", lambda channel: "off")
    msg = world.say(world.people["anna"], "look")
    await vision.prefetch([msg])
    assert "describe what's going on plainly" in prompts[0]
    assert vision.tags(msg) == ["[image: two adults having sex on a bed]"]


async def test_the_open_description_never_shows_up_where_things_are_filtered(world, monkeypatch):
    vision, prompts = seeing(world, monkeypatch, ["two adults having sex on a bed", "a nsfw picture"])
    level = {"v": "off"}
    monkeypatch.setattr(world.app.media_filter, "level", lambda channel: level["v"])
    msg = world.say(world.people["anna"], "look")
    await vision.prefetch([msg])
    level["v"] = "moderate"
    assert vision.tags(msg) == ["[image]"]
    await vision.prefetch([msg])
    assert "only say that it's nsfw or gore" in prompts[1]
    assert vision.tags(msg) == ["[image: a nsfw picture]"]


async def test_filtered_places_keep_the_old_rules(world, monkeypatch):
    vision, prompts = seeing(world, monkeypatch, ["a nsfw picture"])
    msg = world.say(world.people["anna"], "look")
    await vision.prefetch([msg])
    assert "only say that it's nsfw or gore" in prompts[0] and "describe what's going on plainly" not in prompts[0]
