import io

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
    assert "[image: a few search words]" not in world.prompts[0]


async def test_she_tells_herself_she_can_post_pictures_only_where_she_can(world, monkeypatch):
    pictures(world, monkeypatch)
    world.replies.append("ok")
    await world.send(world.people["anna"], "mitski hi")
    assert "[image: a few search words]" in world.prompts[0]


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


def planner(world, **plan):
    async def ask_json(system, user, schema, max_tokens=400, think=False):
        if "reply_type" not in schema.get("properties", {}):
            return None
        return {"to_her": "her", "wants": "", "reply_type": "help", "answer": "", "tools": [], **plan}

    world.app.cfg.THINKING = True
    world.app.helper.ask_json = ask_json


async def test_asked_for_a_picture_she_finds_one_and_sends_it_with_her_reply(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    planner(world, tools=[{"tool": "picture", "input": "beatrice umineko fanart"}])
    world.replies.append("found one hehe")
    await world.send(world.people["anna"], "mitski find me some beatrice fanart")
    sent = world.client.sent
    assert [m.content for m in sent] == ["found one hehe"]
    assert sent[0].file is not None and sent[0].file.filename == "beatrice-umineko-fanart.png"
    assert asked == [("beatrice umineko fanart", "strict")]
    assert "You found a picture of beatrice umineko fanart" in world.prompts[0]
    assert world.app.images.held == {}


async def test_her_own_picture_tag_uses_the_picture_she_already_found(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    planner(world, tools=[{"tool": "picture", "input": "cat in a box"}])
    world.replies.append("look\n[image: some cat]")
    await world.send(world.people["anna"], "mitski show me a cat")
    sent = world.client.sent
    assert [m.content for m in sent] == ["look"] and sent[0].file.filename == "cat-in-a-box.png"
    assert asked == [("cat in a box", "strict")]


async def test_the_picture_tool_is_only_offered_where_she_can_post(world, monkeypatch):
    pictures(world, monkeypatch)
    assert "picture" in world.app.brain._tools(world.channel)
    world.app.cfg.IMAGES = False
    assert "picture" not in world.app.brain._tools(world.channel)


async def test_no_picture_found_means_no_picture_is_held(world, monkeypatch):
    pictures(world, monkeypatch, urls=())
    planner(world, tools=[{"tool": "picture", "input": "something obscure"}])
    world.replies.append("couldnt find one sorry")
    await world.send(world.people["anna"], "mitski find me a pic of something obscure")
    assert world.client.sent[0].file is None and world.app.images.held == {}


def sharing(world, monkeypatch, plan, urls=("https://img.example/template.png",)):
    asked, _fetched = pictures(world, monkeypatch, urls=urls)
    world.app.cfg.IMAGE_CHANCE = 1
    original = world.app.helper.ask_json
    shared = []

    async def ask_json(system, user, schema, max_tokens=400, think=False):
        if "kind" in schema.get("properties", {}) and "post" in schema.get("properties", {}):
            shared.append(user)
            return plan
        return await original(system, user, schema, max_tokens, think)

    world.app.helper.ask_json = ask_json
    return asked, shared


def real_png():
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (300, 300), (10, 10, 10)).save(out, "PNG")
    return out.getvalue()


async def test_on_her_own_she_makes_a_meme_after_a_reply(world, monkeypatch):
    pytest.importorskip("PIL")
    plan = {"post": True, "kind": "meme", "search": "drake meme template", "top": "studying", "bottom": "discord"}
    asked, shared = sharing(world, monkeypatch, plan)

    async def get_image(url, limit=None):
        return real_png(), "image/png"

    monkeypatch.setattr(world.app.fetcher, "get_image", get_image)
    world.replies.append("lmao same")
    await world.send(world.people["anna"], "mitski i should be studying")
    sent = world.client.sent
    assert [m.content for m in sent] == ["lmao same", ""]
    assert sent[1].file.filename == "meme-drake-meme-template.png"
    assert asked == [("drake meme template", "strict")]
    assert "i should be studying" in shared[0] and "lmao same" in shared[0]


async def test_on_her_own_she_can_post_a_picture_as_it_is(world, monkeypatch):
    plan = {"post": True, "kind": "picture", "search": "cat sleeping on keyboard", "top": "", "bottom": ""}
    sharing(world, monkeypatch, plan)
    world.replies.append("thats my cat fr")
    await world.send(world.people["anna"], "mitski my cat keeps sitting on my laptop")
    sent = world.client.sent
    assert [m.content for m in sent] == ["thats my cat fr", ""]
    assert sent[1].file.filename == "cat-sleeping-on-keyboard.png"


async def test_most_of_the_time_she_decides_not_to(world, monkeypatch):
    asked, shared = sharing(
        world, monkeypatch, {"post": False, "kind": "picture", "search": "", "top": "", "bottom": ""}
    )
    world.replies.append("haha hiii")
    await world.send(world.people["anna"], "mitski hi")
    assert world.sent_text() == ["haha hiii"] and len(shared) == 1 and asked == []


async def test_a_meme_caption_that_breaks_the_rules_is_never_made(world, monkeypatch):
    plan = {"post": True, "kind": "meme", "search": "some template", "top": "badword", "bottom": ""}
    asked, _ = sharing(world, monkeypatch, plan)
    monkeypatch.setattr(
        world.app.blacklist, "clean", lambda lines, where="": [ln for ln in lines if "badword" not in ln.lower()]
    )
    world.replies.append("haha hiii")
    await world.send(world.people["anna"], "mitski hi")
    assert world.sent_text() == ["haha hiii"] and len(world.client.sent) == 1 and asked == []


async def test_without_pictures_allowed_she_never_thinks_about_sharing(world, monkeypatch):
    _, shared = sharing(
        world, monkeypatch, {"post": True, "kind": "picture", "search": "x y z", "top": "", "bottom": ""}
    )
    world.app.cfg.IMAGES = False
    world.replies.append("haha hiii")
    await world.send(world.people["anna"], "mitski hi")
    assert world.sent_text() == ["haha hiii"] and shared == []


async def test_her_made_up_media_tag_still_posts_the_picture(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    world.replies.append("[media: image: A screenshot of a young person with a surprised expression pointing]")
    await world.send(world.people["anna"], "mitski can u post a funny meme")
    sent = world.client.sent
    assert len(sent) == 1 and sent[0].content == "" and sent[0].file is not None
    assert asked == [("A screenshot of a young person with a surprised expression pointing", "strict")]


async def test_a_meme_tag_posts_a_picture(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    world.replies.append("this is u\n[meme: distracted boyfriend]")
    await world.send(world.people["anna"], "mitski send a meme")
    assert [m.content for m in world.client.sent] == ["this is u"] and asked == [("distracted boyfriend", "strict")]


async def test_no_bracket_tag_ever_goes_out_as_text(world, monkeypatch):
    pictures(world, monkeypatch)
    world.app.cfg.IMAGES = False
    world.replies.append("ok here\n[media: image: a cat]\n[sound: laughing]\n[meme: drake]")
    await world.send(world.people["anna"], "mitski send a meme")
    assert world.sent_text() == ["ok here"]


@pytest.mark.parametrize(
    "said",
    ["mitski post a meme to own jackie", "send me a pic of ur cat", "mitski show me", "drop some fanart", "find a gif"],
)
def test_asking_for_a_picture_makes_her_think_first(said):
    from mitski.brain.planner import WORTH

    assert WORTH.search(said)


def fetched_as(world, monkeypatch, data, kind):
    async def get_image(url, limit=None):
        return data, kind

    monkeypatch.setattr(world.app.fetcher, "get_image", get_image)


async def test_a_picture_discord_cant_show_is_posted_as_a_png(world, monkeypatch):
    image = pytest.importorskip("PIL.Image")
    pictures(world, monkeypatch)
    out = io.BytesIO()
    image.new("RGB", (40, 30), (200, 10, 10)).save(out, "BMP")
    fetched_as(world, monkeypatch, out.getvalue(), "image/bmp")
    found = await world.app.images.find("old windows screenshot", world.channel)
    assert found["file"].filename == "old-windows-screenshot.png"
    assert found["file"].fp.read().startswith(b"\x89PNG")


async def test_a_short_video_is_posted_like_a_gif(world, monkeypatch):
    pictures(world, monkeypatch)
    fetched_as(world, monkeypatch, b"\x00\x00\x00\x20ftypisom" + b"0" * 64, "video/mp4")
    found = await world.app.images.find("cat jumping gif", world.channel)
    assert found["file"].filename == "cat-jumping-gif.mp4"


async def test_a_picture_that_cant_be_converted_is_skipped(world, monkeypatch):
    pytest.importorskip("PIL.Image")
    pictures(world, monkeypatch)
    fetched_as(world, monkeypatch, b"BM" + b"\x00" * 40, "image/bmp")
    assert await world.app.images.find("broken bmp", world.channel) is None


async def test_a_meme_is_never_made_from_a_video(world, monkeypatch):
    plan = {"post": True, "kind": "meme", "search": "clip", "top": "hi", "bottom": ""}
    sharing(world, monkeypatch, plan)
    fetched_as(world, monkeypatch, b"\x00\x00\x00\x20ftypisom" + b"0" * 64, "video/mp4")
    world.replies.append("haha hiii")
    await world.send(world.people["anna"], "mitski hi")
    assert world.sent_text() == ["haha hiii"] and len(world.client.sent) == 1


async def test_a_picture_request_always_gets_a_picture_search_even_if_the_plan_forgot(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    planner(world)
    world.replies.append("omg here")
    await world.send(world.people["anna"], "mitski find me a cute photo of hideyoshi from umineko")
    assert asked == [("cute hideyoshi from umineko", "strict")]
    assert world.client.sent[0].file is not None


async def test_a_vague_follow_up_looks_back_for_what_they_wanted(world, monkeypatch):
    planner(world)
    asked, _ = pictures(world, monkeypatch, urls=())
    world.replies.extend(["omg my fav", "here u go"])
    await world.send(world.people["anna"], "mitski find me a cute photo of hideyoshi from umineko")
    asked.clear()

    async def images(query, n=40, level="strict"):
        asked.append((query, level))
        return [{"url": "https://img.example/hideyoshi.png"}]

    monkeypatch.setattr(world.app.search, "images", images)
    await world.send(world.people["anna"], "mitski can u look for the photo and post it pls")
    assert asked == [("cute hideyoshi from umineko", "strict")]
    assert world.client.sent[-1].file is not None


async def test_googling_for_a_picture_becomes_a_picture_search(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    planner(world, tools=[{"tool": "search", "input": "umineko beatrice lambdadelta fanart"}])
    world.replies.append("found some")
    await world.send(world.people["anna"], "mitski find beatrice and lambdadelta fanart")
    assert asked == [("umineko beatrice lambdadelta fanart", "strict")]


async def test_when_no_picture_is_found_she_is_told_so(world, monkeypatch):
    pictures(world, monkeypatch, urls=())
    planner(world)
    world.replies.append("couldnt find a good one sorry")
    await world.send(world.people["anna"], "mitski send me a pic of a frog in a hat")
    assert "couldn't find one that's okay to post" in world.prompts[0]


def test_picture_words_are_cleaned_out_of_the_request():
    from mitski.brain.planner import picture_query

    assert picture_query("mitski find me a cute photo of hideyoshi from umineko", ["mitski"]) == (
        "cute hideyoshi from umineko"
    )
    assert picture_query("can u look for the photo and post it pls") == ""
    assert picture_query("@mitski send a meme about mondays", ["mitski"]) == "meme about mondays"


async def test_sometimes_she_cant_be_bothered_to_find_one(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    world.app.cfg.PICTURE_SKIP_CHANCE = 1
    planner(world)
    world.replies.append("lol later")
    await world.send(world.people["anna"], "mitski find me a pic of a capybara")
    assert asked == [] and world.client.sent[0].file is None
    assert "can't be bothered right now" in world.prompts[0]


async def test_asked_again_she_gives_in(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    world.app.cfg.PICTURE_SKIP_CHANCE = 1
    planner(world)
    world.replies.extend(["lol later", "fine here"])
    await world.send(world.people["anna"], "mitski find me a pic of a capybara")
    await world.send(world.people["anna"], "mitski pls just post it")
    assert asked == [("capybara", "strict")] and world.client.sent[-1].file is not None


async def test_she_never_looks_for_a_picture_of_herself(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    planner(world, tools=[{"tool": "picture", "input": "selfie"}])
    world.replies.append("lol no")
    await world.send(world.people["anna"], "mitski send a pic of you")
    assert asked == [] and "You don't post pics of yourself" in world.prompts[0]


async def test_talking_about_a_meme_isnt_asking_for_one(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    planner(world)
    world.replies.append("ikr")
    await world.send(world.people["anna"], "mitski the meme wheel sent was so funny")
    assert asked == []


async def test_she_sometimes_shows_what_she_means(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    world.app.cfg.SHOW_CHANCE = 1
    planner(world, reply_type="describe", show="axolotl")
    world.replies.append("theyre like little pink dragons")
    await world.send(world.people["anna"], "mitski whats an axolotl")
    assert asked == [("axolotl", "strict")] and world.client.sent[0].file is not None


async def test_not_when_comforting_and_not_twice_in_a_row(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    world.app.cfg.SHOW_CHANCE = 1
    planner(world, reply_type="comfort", show="cute puppy")
    world.replies.append("im here for u")
    await world.send(world.people["anna"], "mitski i had such a bad day")
    assert asked == []
    planner(world, reply_type="describe", show="axolotl")
    world.replies.extend(["little pink dragons", "omg and those"])
    await world.send(world.people["anna"], "mitski whats an axolotl")
    planner(world, reply_type="describe", show="capybara")
    await world.send(world.people["anna"], "mitski and capybaras?")
    assert asked == [("axolotl", "strict")]


async def test_another_one_is_a_different_picture(world, monkeypatch):
    asked, fetched = pictures(world, monkeypatch, urls=("https://img.example/a.png", "https://img.example/b.png"))
    planner(world)
    world.replies.extend(["here", "and another"])
    await world.send(world.people["anna"], "mitski send me a pic of a capybara")
    await world.send(world.people["anna"], "mitski another one")
    assert asked == [("capybara", "strict"), ("capybara", "strict")]
    assert fetched[0] != fetched[-1]


async def test_she_doesnt_post_on_her_own_twice_in_a_row(world, monkeypatch):
    plan = {"post": True, "kind": "picture", "search": "cat on keyboard", "top": "", "bottom": ""}
    asked, shared = sharing(world, monkeypatch, plan)
    world.replies.extend(["haha hiii", "haha yes"])
    await world.send(world.people["anna"], "mitski hi")
    await world.send(world.people["anna"], "mitski hii again")
    assert asked == [("cat on keyboard", "strict")] and len(shared) == 1


async def test_a_chatty_request_becomes_short_search_words(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    original = world.app.helper.ask_json

    async def ask_json(system, user, schema, max_tokens=400, think=False):
        if "reply_type" in schema.get("properties", {}):
            return {"to_her": "her", "wants": "", "reply_type": "help", "answer": "", "tools": []}
        if list(schema.get("properties", {})) == ["search"]:
            assert "do u remember how the ibuypower katowice 2014 sticker looks like" in user
            return {"search": "ibuypower katowice 2014 sticker"}
        return await original(system, user, schema, max_tokens, think)

    world.app.cfg.THINKING = True
    world.app.helper.ask_json = ask_json
    world.replies.append("this one?")
    await world.send(
        world.people["anna"],
        "mitski do u remember how the ibuypower katowice 2014 sticker looks like? you know the red one, can u post a "
        "picture of it if u have it",
    )
    assert asked == [("ibuypower katowice 2014 sticker", "strict")]


async def test_without_the_helper_the_words_are_still_whole_and_short(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    planner(world)
    world.replies.append("this one?")
    await world.send(
        world.people["anna"],
        "mitski do u remember how the ibuypower katowice 2014 sticker looks like? you know the red one, can u post a "
        "picture of it if u have it",
    )
    query = asked[0][0]
    assert query == "ibuypower katowice 2014 sticker red"
    assert len(query) <= 60


async def test_a_second_plan_for_the_same_picture_reuses_it(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    await world.app.brain._picture("capybara", world.channel)
    await world.app.brain._picture("capybara", world.channel)
    assert asked == [("capybara", "strict")]
    await world.app.brain._picture("axolotl", world.channel)
    assert asked == [("capybara", "strict"), ("axolotl", "strict")]
