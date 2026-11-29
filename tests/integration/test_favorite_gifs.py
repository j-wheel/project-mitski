import base64
from types import SimpleNamespace

from discord_protos import FrecencyUserSettings

from mitski.testing.fakes import settle

CAT = "https://tenor.com/view/cat-dance-gif-123"
DOG = "https://tenor.com/view/dog-crying-gif-456"


class FakeSettingsApi:
    def __init__(self, gifs=()):
        self.settings = FrecencyUserSettings()
        self.settings.versions.data_version = 7
        for i, url in enumerate(gifs, 1):
            g = self.settings.favorite_gifs.gifs[url]
            g.format, g.src, g.width, g.height, g.order = 2, url + ".mp4", 200, 150, i
        self.edits = []

    def _blob(self):
        return {"settings": base64.b64encode(self.settings.SerializeToString()).decode()}

    async def get_proto_settings(self, kind):
        assert kind == 2
        return self._blob()

    async def edit_proto_settings(self, kind, settings, required_data_version=None):
        assert kind == 2
        sent = FrecencyUserSettings.FromString(base64.b64decode(settings))
        self.edits.append((sent, required_data_version))
        self.settings.favorite_gifs.CopyFrom(sent.favorite_gifs)
        self.settings.versions.data_version += 1
        return self._blob()


def favorites(world, gifs=(), chance=1.0):
    world.app.cfg.GIF_FAVORITES = True
    world.app.cfg.GIF_SAVE_CHANCE = chance
    api = FakeSettingsApi(gifs)
    world.app.favorites.api = api
    return api


def gif_message(world, who="anna", url=CAT):
    msg = world.say(world.people[who], url, to_her=False)
    msg.embeds = [
        SimpleNamespace(
            type="gifv",
            url=url,
            video=SimpleNamespace(url="https://media.tenor.com/x/cat.mp4", width=220, height=200),
            thumbnail=None,
            image=None,
        )
    ]
    return msg


async def test_she_reads_the_gifs_already_on_her_account(world):
    favorites(world, [CAT, DOG])
    got = await world.app.favorites.refresh(force=True)
    assert set(got) == {CAT, DOG} and world.app.favorites.version == 7
    assert world.app.favorites.about(DOG) == "dog crying"
    assert "2 on her account" in world.app.favorites.report()


async def test_a_gif_she_enjoys_is_added_to_her_favourites_and_nothing_is_lost(world):
    api = favorites(world, [DOG])
    world.app.favorites.maybe_save(gif_message(world), "reacted 😂")
    await settle(world.app)
    [(sent, version)] = api.edits
    assert version == 7 and set(sent.favorite_gifs.gifs) == {DOG, CAT}
    cat = sent.favorite_gifs.gifs[CAT]
    assert cat.src == "https://media.tenor.com/x/cat.mp4" and cat.format == 2 and cat.width == 220
    assert cat.order == 2
    assert CAT in world.app.favorites.gifs and world.app.favorites.about(CAT) == "cat dance"


async def test_saving_stops_at_the_daily_limit_and_skips_ones_she_has(world):
    api = favorites(world, [CAT])
    world.app.cfg.GIF_SAVES_PER_DAY = 1
    world.app.favorites.maybe_save(gif_message(world), "reacted")
    await settle(world.app)
    assert api.edits == []
    world.app.favorites.maybe_save(gif_message(world, url=DOG), "reacted")
    await settle(world.app)
    world.app.favorites.maybe_save(gif_message(world, url="https://tenor.com/view/frog-gif-9"), "reacted")
    await settle(world.app)
    assert len(api.edits) == 1


async def test_nothing_is_saved_from_her_own_messages_nsfw_channels_or_by_chance(world):
    api = favorites(world, chance=1.0)
    mine = gif_message(world)
    mine.author = world.her
    world.app.favorites.maybe_save(mine, "x")
    world.channel.is_nsfw = lambda: True
    world.app.favorites.maybe_save(gif_message(world), "x")
    world.channel.is_nsfw = lambda: False
    world.app.cfg.GIF_SAVE_CHANCE = 0
    world.app.favorites.maybe_save(gif_message(world), "x")
    await settle(world.app)
    assert api.edits == []


async def test_laughing_at_a_gif_in_a_reply_can_save_it(world):
    api = favorites(world)
    msg = gif_message(world)
    msg.mentions = [world.her]
    world.replies.append("LMAO thats literally me")
    await world.app.router.route(msg)
    await settle(world.app)
    assert world.sent_text() == ["LMAO thats literally me"]
    assert len(api.edits) == 1


async def test_reacting_with_a_laugh_can_save_it_but_a_thumbs_up_doesnt(world):
    api = favorites(world)
    world.app.cfg.REACTIONS = True
    emojis = iter(["👍", "😂"])

    async def pick(msg, quick=False):
        return next(emojis)

    world.app.reactions.pick = pick
    await world.app.reactions.react(gif_message(world))
    await settle(world.app)
    assert api.edits == []
    await world.app.reactions.react(gif_message(world))
    await settle(world.app)
    assert len(api.edits) == 1


def picking(world, n):
    asked = []

    async def ask_json(system, user, schema, max_tokens=400, think=False):
        if "pick" not in schema.get("properties", {}):
            return None
        asked.append(user)
        return {"pick": n}

    world.app.helper.ask_json = ask_json
    return asked


async def test_she_picks_from_her_favourites_when_one_fits(world):
    favorites(world, [CAT, DOG])
    asked = picking(world, 1)
    gif = await world.app.favorites.pick(["nooo im so sad rn"])
    assert gif is not None and gif["link"] in (CAT, DOG)
    assert "dog crying" in asked[0] and "cat dance" in asked[0]


async def test_none_of_them_fitting_means_no_favourite(world):
    favorites(world, [CAT])
    picking(world, 0)
    assert await world.app.favorites.pick(["ok"]) is None


async def test_a_reply_can_end_with_one_of_her_favourites_even_without_giphy(world):
    favorites(world, [CAT])
    picking(world, 1)
    world.app.cfg.GIF_CHANCE = 1.0
    world.app.cfg.GIF_FAVORITE_SHARE = 1.0
    world.app.cfg.GIPHY_KEY = ""
    link, msg = await world.app.extras.maybe_gif(world.channel, ["LMAO"])
    assert link == CAT and msg.content == CAT
