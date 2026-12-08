from types import SimpleNamespace as NS

from mitski.social import profile_read

RAW = {
    "user": {
        "username": "qhwj.",
        "global_name": "mitski",
        "primary_guild": {"identity_guild_id": "1", "identity_enabled": True, "tag": "やばい", "badge": "abc"},
        "avatar_decoration_data": {"asset": "a_123", "sku_id": "99"},
        "collectibles": {"nameplate": {"label": "COLLECTIBLES_NAMEPLATES_SAKURA", "sku_id": "1"}},
    },
    "user_profile": {
        "bio": "im 20!! 🩷\ni have autism & ADHD, i apologize",
        "pronouns": "she/her",
        "theme_colors": [0xF48FB1, 0x000000],
        "profile_effect": {"id": "5"},
    },
    "badges": [{"id": "quest", "description": "Completed a Quest"}, {"id": "nitro", "description": "Subscriber"}],
    "premium_type": 2,
    "premium_since": "2025-03-01T10:00:00+00:00",
    "connected_accounts": [{"type": "steam", "name": "mitskisteam", "id": "7656119"}],
    "widgets": [
        {"id": "1", "data": {"type": "favorite_games", "games": [{"application_id": "11"}, {"application_id": "22"}]}},
        {"id": "2", "data": {"type": "played_games", "games": [{"application_id": "33"}]}},
    ],
    "mutual_guilds": [{"id": "1"}, {"id": "2"}],
    "brand_new_thing": {"title": "pink", "hash": "deadbeefdeadbeefdeadbeef"},
}
NAMES = {"11": "League of Legends", "22": "Minecraft", "33": "VALORANT"}


def test_everything_people_can_see_on_a_profile_is_read():
    info = profile_read.read(RAW, NAMES)
    assert info["name"] == "mitski" and info["username"] == "qhwj." and info["pronouns"] == "she/her"
    assert info["server_tag"] == "やばい" and "im 20!!" in info["bio"]
    assert info["badges"] == ["Completed a Quest", "Subscriber"]
    assert info["nitro"] == "nitro since March 2025"
    assert info["accounts"] == ["steam (mitskisteam)"]
    assert info["games"] == {
        "favourite games": ["League of Legends", "Minecraft"],
        "games they've played": ["VALORANT"],
    }
    assert info["colours"] == ["pink", "black"]
    assert "an avatar decoration" in info["look"] and "a nameplate (sakura)" in info["look"]
    assert info["mutual_servers"] == 2
    assert info["other"] == ["brand new thing title: pink"]


def test_her_own_profile_is_described_to_her_as_hers():
    text = profile_read.describe(profile_read.read(RAW, NAMES), who="you")
    assert "display name mitski (@qhwj.)" in text and "server tag やばい" in text
    assert "game collection, favourite games: League of Legends, Minecraft" in text
    assert "games you've played: VALORANT" in text and "connected accounts: steam (mitskisteam)" in text
    assert "servers in common" not in text


def test_an_empty_or_missing_profile_reads_as_nothing():
    assert profile_read.read({}) == {}
    assert profile_read.read(None) == {}
    assert profile_read.describe({}) == ""


def test_statuses_and_activities_read_like_people_say_them():
    custom = NS(type=NS(name="custom"), name="Custom Status", state="i can't draw to save my life", emoji=None)
    song = NS(type=NS(name="listening"), name="Spotify", title="Washing Machine Heart", artist="Mitski")
    info = profile_read.read({"user": {"username": "anna"}}, status="idle", activities=[custom, song])
    assert info["status"] == "idle"
    assert info["activity"] == [
        'custom status "i can\'t draw to save my life"',
        "listening to Washing Machine Heart by Mitski",
    ]
