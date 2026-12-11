import pytest

from mitski.chat.policy import NORMAL, UNRESTRICTED, UNRESTRICTED_REMINDER
from mitski.media.images import ADULT, SAFE, UNSAFE, rating

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


def temperatures(world):
    seen = []
    real = world.app.llm.generate

    async def generate(prompt, *args, temperature=None, **kwargs):
        seen.append(temperature)
        return await real(prompt, *args, **kwargs)

    world.app.llm.generate = generate
    return seen


async def test_unrestricted_runs_hotter_and_reminds_her_there_is_no_filter(world):
    world.app.policy.set_mode(world.guild.id, UNRESTRICTED)
    seen = temperatures(world)
    world.replies.append("lmao fuck no")
    await world.send(world.people["anna"], "mitski u coming")
    assert world.sent_text() == ["lmao fuck no"]
    assert UNRESTRICTED_REMINDER in world.prompts[0]
    assert seen[0] == pytest.approx(world.app.cfg.TEMPERATURE + world.app.cfg.UNRESTRICTED_HEAT)


async def test_other_modes_keep_her_usual_temperature(world):
    world.app.policy.set_mode(world.guild.id, NORMAL)
    seen = temperatures(world)
    world.replies.append("ya")
    await world.send(world.people["anna"], "mitski u coming")
    assert seen[0] is None and UNRESTRICTED_REMINDER not in world.prompts[0]


async def test_with_a_minor_around_unrestricted_cools_down(world, monkeypatch):
    anna = world.people["anna"]
    world.app.policy.set_mode(world.guild.id, UNRESTRICTED)
    monkeypatch.setattr(world.app.ages, "is_minor", lambda u: getattr(u, "id", u) == anna.id)
    world.app.state.chan_log[world.channel.id].append((1, anna.id))
    seen = temperatures(world)
    world.replies.append("ya")
    await world.send(anna, "mitski u coming")
    assert seen[0] is None and UNRESTRICTED_REMINDER not in world.prompts[0]


@pytest.mark.parametrize(
    ("answer", "rated"),
    [
        ("A cat in a box.\nSAFE", SAFE),
        ("Two adults in bed, both naked.\nADULT", ADULT),
        ("A woman posing topless.\nSAFE", UNSAFE),
        ("A teen girl in lingerie.\nADULT", UNSAFE),
        ("A young woman, nude.\nADULT", UNSAFE),
        ("A bloody crime scene.\nADULT", UNSAFE),
        ("A dog on a couch.", None),
    ],
)
def test_reading_the_check_with_adult_content(answer, rated):
    assert rating(answer)[0] == rated


def unfiltered(world, monkeypatch, answer, level="off"):
    app = world.app
    app.cfg.VISION = True
    monkeypatch.setattr(app.media_filter, "level", lambda channel: level)

    async def picture(kind, data):
        return "b64", 1

    async def describe(prompt, image, max_tokens=None):
        return answer

    monkeypatch.setattr(app.vision.grabber, "picture", picture)
    monkeypatch.setattr(app.vision.client, "describe", describe)


async def test_with_the_filter_off_adult_pictures_can_go_out(world, monkeypatch):
    unfiltered(world, monkeypatch, "Two adults kissing, nude.\nADULT")
    world.app.cfg.IMAGE_CHECK = False
    ok, seen = await world.app.images._looks_ok(PNG, "image/png", world.channel)
    assert ok and seen == "Two adults kissing, nude."


async def test_with_a_filter_adult_pictures_stay_out(world, monkeypatch):
    unfiltered(world, monkeypatch, "Two adults kissing, nude.\nADULT", level="moderate")
    world.app.cfg.IMAGE_CHECK = True
    assert (await world.app.images._looks_ok(PNG, "image/png", world.channel))[0] is False


@pytest.mark.parametrize(
    "answer",
    ["A schoolgirl in lingerie.\nADULT", "A bloody body.\nADULT", "A nude figure.", "Something blurry."],
)
async def test_even_unfiltered_she_never_posts_minors_gore_or_what_she_cant_tell(world, monkeypatch, answer):
    unfiltered(world, monkeypatch, answer)
    assert (await world.app.images._looks_ok(PNG, "image/png", world.channel))[0] is False


async def test_unfiltered_pictures_are_always_checked_even_with_vision_off(world, monkeypatch):
    unfiltered(world, monkeypatch, "Two adults kissing, nude.\nADULT")
    world.app.cfg.IMAGE_CHECK = False
    world.app.cfg.VISION = False
    assert (await world.app.images._looks_ok(PNG, "image/png", world.channel))[0] is False


async def test_she_knows_nsfw_pictures_are_fine_only_where_nothing_is_filtered(world, monkeypatch):
    app = world.app
    app.cfg.IMAGES = True
    app.search.provider = "ddg"
    monkeypatch.setattr(app.media_filter, "level", lambda channel: "off")
    assert "nsfw pictures are fine" in app.images.hint(world.channel)
    monkeypatch.setattr(app.media_filter, "level", lambda channel: "strict")
    assert "nsfw" not in app.images.hint(world.channel)


def pictures(world, monkeypatch):
    app = world.app
    app.cfg.IMAGES = True
    app.cfg.IMAGE_CHECK = False
    app.search.provider = "ddg"
    asked, googled = [], []

    async def images(query, n=40, level="strict"):
        asked.append((query, level))
        return [{"url": "https://img.example/a.png"}]

    async def get_image(url, limit=None):
        return PNG, "image/png"

    async def answer(query, said, name):
        googled.append(query)
        return "some pages"

    monkeypatch.setattr(app.search, "images", images)
    monkeypatch.setattr(app.search, "answer", answer)
    monkeypatch.setattr(app.fetcher, "get_image", get_image)
    return asked, googled


def planner(world, **plan):
    async def ask_json(system, user, schema, max_tokens=400, think=False):
        if "reply_type" not in schema.get("properties", {}):
            return None
        return {"to_her": "her", "wants": "", "reply_type": "help", "answer": "", "tools": [], **plan}

    world.app.cfg.THINKING = True
    world.app.helper.ask_json = ask_json


async def test_an_nsfw_picture_isnt_googled_where_her_filter_isnt_off(world, monkeypatch, caplog):
    asked, googled = pictures(world, monkeypatch)
    world.app.policy.set_mode(world.guild.id, UNRESTRICTED)
    world.app.media_filter.set(world.guild.id, "off")
    planner(world, tools=[{"tool": "search", "input": "im asking you for some images of gay porn and post it"}])
    world.replies.append("lmao not in here")
    with caplog.at_level("INFO"):
        await world.send(world.people["anna"], "mitski im asking you for some images of gay porn and post it")
    assert asked == [] and googled == []
    assert "don't post that kind of thing in this chat" in world.prompts[0]
    assert any("the channel isn't age-restricted" in r.getMessage() for r in caplog.records)


async def test_where_her_filter_is_off_the_nsfw_picture_is_looked_for(world, monkeypatch):
    asked, googled = pictures(world, monkeypatch)
    monkeypatch.setattr(world.app.media_filter, "level", lambda channel: "off")
    planner(world, tools=[{"tool": "picture", "input": "gay porn"}])
    world.replies.append("here u go")
    await world.send(world.people["anna"], "mitski send some gay porn pics")
    assert asked == [("gay porn", "off")] and googled == []


async def test_asked_for_a_picture_where_she_cant_post_she_doesnt_google_it(world, monkeypatch, caplog):
    _, googled = pictures(world, monkeypatch)
    world.app.cfg.IMAGES_PER_HOUR = 0
    planner(world, tools=[{"tool": "search", "input": "frog in a hat"}])
    world.replies.append("cant rn")
    with caplog.at_level("INFO"):
        await world.send(world.people["anna"], "mitski send me a pic of a frog in a hat")
    assert googled == []
    assert "you can't send one here right now" in world.prompts[0]
    assert any("IMAGES_PER_HOUR" in r.getMessage() for r in caplog.records)


async def test_a_chatty_search_becomes_clean_picture_words(world, monkeypatch):
    asked, _ = pictures(world, monkeypatch)
    planner(world, tools=[{"tool": "search", "input": "im asking you to find some images of a frog in a tiny hat pls"}])
    world.replies.append("look")
    await world.send(world.people["anna"], "mitski im asking you to find some images of a frog in a tiny hat pls")
    [(query, _level)] = asked
    assert len(query.split()) <= 7 and "frog" in query and "asking" not in query


async def test_adult_content_all_channels_lets_off_work_in_any_server_channel(world, monkeypatch):
    filters = world.app.media_filter
    world.app.policy.set_mode(world.guild.id, UNRESTRICTED)
    filters.set(world.guild.id, "off")
    world.app.cfg.ADULT_CONTENT = "nsfw_channels"
    assert filters.level(world.channel) == "moderate"
    assert "ADULT_CONTENT is nsfw_channels" in filters.capped_by(world.channel)
    world.app.cfg.ADULT_CONTENT = "all_channels"
    assert filters.level(world.channel) == "off" and filters.capped_by(world.channel) == ""
    world.app.cfg.ADULT_CONTENT = "never"
    assert filters.capped_by(world.channel).endswith("ADULT_CONTENT is never")


async def test_all_channels_still_leaves_out_chats_with_a_minor(world, monkeypatch):
    anna = world.people["anna"]
    filters = world.app.media_filter
    world.app.policy.set_mode(world.guild.id, UNRESTRICTED)
    filters.set(world.guild.id, "off")
    world.app.cfg.ADULT_CONTENT = "all_channels"
    monkeypatch.setattr(world.app.ages, "is_minor", lambda u: getattr(u, "id", u) == anna.id)
    world.app.state.chan_log[world.channel.id].append((1, anna.id))
    assert filters.level(world.channel) == "moderate"
    assert "not everyone talking there is known to be an adult" in filters.capped_by(world.channel)


class FlakyDDG:
    def __init__(self, fails, error="RequestError('error sending request > user error: malformed headers')"):
        self.fails, self.error, self.calls = fails, error, 0

    def __call__(self):
        return self

    def images(self, query, safesearch, max_results):
        self.calls += 1
        if self.calls <= self.fails:
            raise RuntimeError(self.error)
        return [{"image": "https://img.example/a.png", "url": "https://img.example", "title": "a"}]


async def test_a_flaky_ddg_image_search_is_tried_again(world, monkeypatch):
    search = world.app.search
    search.provider = "ddg"
    flaky = FlakyDDG(fails=2)
    monkeypatch.setattr(search, "_ddgs", flaky)
    rows = await search.images("gay porn", level="off")
    assert flaky.calls == 3 and rows[0]["url"] == "https://img.example/a.png"


async def test_ddg_giving_up_logs_one_line_not_a_traceback(world, monkeypatch, caplog):
    search = world.app.search
    search.provider = "ddg"
    monkeypatch.setattr(search, "_ddgs", FlakyDDG(fails=9))
    with caplog.at_level("WARNING"):
        assert await search.images("cats") == []
    [record] = [r for r in caplog.records if "image search" in r.getMessage()]
    assert "failed 3 times" in record.getMessage() and record.exc_info is None


async def test_no_results_isnt_a_failure(world, monkeypatch):
    search = world.app.search
    search.provider = "ddg"
    flaky = FlakyDDG(fails=9, error="No results found.")
    monkeypatch.setattr(search, "_ddgs", flaky)
    assert await search.images("asdkjhaskjd") == [] and flaky.calls == 1


@pytest.mark.parametrize(
    ("answer", "rated", "said"),
    [
        (
            "Two women in dark clothing sit together on an ornate sofa. SAFE Two women in black outfits are seated.",
            SAFE,
            "Two women in dark clothing sit together on an ornate sofa. Two women in black outfits are seated.",
        ),
        ("**ADULT** Two adults in bed, naked.", ADULT, "Two adults in bed, naked."),
        ("A cat. SAFE\nUNSAFE", UNSAFE, "A cat."),
        ("Verdict: SAFE. A dog on a couch, safe for work.", SAFE, "Verdict: . A dog on a couch, safe for work."),
    ],
)
def test_the_verdict_counts_wherever_the_model_puts_it(answer, rated, said):
    assert rating(answer) == (rated, said)
