import re
from datetime import datetime

from mitski.core.text import cut

PREMIUM = {1: "nitro classic", 2: "nitro", 3: "nitro basic"}
GAME_LISTS = {
    "favorite_games": "favourite games",
    "played_games": "games they've played",
    "want_to_play_games": "games they want to play",
    "current_games": "games they're playing now",
}
COLOURS = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "grey": (128, 128, 128),
    "dark grey": (60, 60, 60),
    "red": (220, 40, 40),
    "dark red": (120, 10, 20),
    "orange": (240, 140, 30),
    "yellow": (240, 220, 50),
    "green": (60, 180, 75),
    "dark green": (20, 90, 40),
    "teal": (0, 150, 150),
    "light blue": (130, 190, 240),
    "blue": (40, 90, 220),
    "navy": (20, 30, 90),
    "purple": (130, 60, 190),
    "lavender": (190, 160, 230),
    "pink": (240, 130, 190),
    "hot pink": (240, 50, 150),
    "light pink": (250, 200, 220),
    "brown": (120, 80, 40),
    "beige": (225, 205, 170),
}
KNOWN = {
    "user",
    "user_profile",
    "guild_member",
    "guild_member_profile",
    "connected_accounts",
    "badges",
    "guild_badges",
    "premium_since",
    "premium_type",
    "premium_guild_since",
    "mutual_guilds",
    "mutual_friends",
    "mutual_friends_count",
    "legacy_username",
    "application_role_connections",
    "widgets",
    "application",
    "profile_themes_experiment_bucket",
}
SKIP_KEYS = re.compile(
    r"(?:^|_)(?:id|ids|hash|asset|icon|avatar|banner|sku|token|flags|bucket|url|link|key|nonce|expires|experiment)s?$",
    re.I,
)
NOT_TEXT = re.compile(r"^(?:\d{6,}|[0-9a-f]{16,}|a_[0-9a-f]+|https?://\S+|[A-Z0-9_]{12,})$")


def colour_name(value):
    if not isinstance(value, int) or value < 0:
        return ""
    rgb = ((value >> 16) & 255, (value >> 8) & 255, value & 255)
    return min(COLOURS, key=lambda n: sum((a - b) ** 2 for a, b in zip(COLOURS[n], rgb, strict=True)))


def _month(text):
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")).strftime("%B %Y")
    except ValueError:
        return ""


def _games(widgets, app_names):
    out = {}
    for widget in widgets or []:
        data = widget.get("data") if isinstance(widget, dict) else None
        if not isinstance(data, dict):
            continue
        kind = str(data.get("type") or widget.get("type") or "")
        names = []
        for game in data.get("games") or []:
            if not isinstance(game, dict):
                continue
            app = str(game.get("application_id") or "")
            name = game.get("name") or (app_names or {}).get(app) or ""
            if name and name not in names:
                names.append(name)
        if names:
            out[GAME_LISTS.get(kind, kind.replace("_", " ") or "games")] = names
    return out


def game_ids(raw):
    ids = []
    for widget in raw.get("widgets") or []:
        data = widget.get("data") if isinstance(widget, dict) else None
        for game in (data or {}).get("games") or []:
            app = str(game.get("application_id") or "") if isinstance(game, dict) else ""
            if app.isdigit() and app not in ids:
                ids.append(app)
    return ids


def _readable(value, path, out, depth=0):
    if depth > 4 or len(out) >= 12:
        return
    if isinstance(value, dict):
        for k, v in value.items():
            if not SKIP_KEYS.search(str(k)):
                _readable(v, f"{path} {k}".strip(), out, depth + 1)
    elif isinstance(value, list):
        for v in value[:8]:
            _readable(v, path, out, depth + 1)
    elif isinstance(value, str):
        text = value.strip()
        if 1 < len(text) <= 200 and not NOT_TEXT.match(text):
            out.append(f"{path.replace('_', ' ')}: {cut(text, 120)}")


def read(raw, app_names=None, status=None, activities=()):
    raw = raw if isinstance(raw, dict) else {}
    user = raw.get("user") or {}
    profile = raw.get("user_profile") or {}
    server = raw.get("guild_member_profile") or {}
    member = raw.get("guild_member") or {}
    out = {
        "name": str(user.get("global_name") or user.get("username") or ""),
        "username": str(user.get("username") or ""),
        "bio": cut(str(profile.get("bio") or user.get("bio") or "").strip(), 400),
        "server_bio": cut(str(server.get("bio") or "").strip(), 400),
        "pronouns": cut(str(server.get("pronouns") or profile.get("pronouns") or "").strip(), 40),
    }
    if raw.get("legacy_username"):
        out["used_to_be"] = str(raw["legacy_username"])
    if member.get("nick"):
        out["nickname"] = str(member["nick"])
    if member.get("joined_at"):
        out["joined_server"] = _month(member["joined_at"])
    tag = user.get("primary_guild") or user.get("clan") or {}
    if isinstance(tag, dict) and tag.get("tag") and tag.get("identity_enabled", True):
        out["server_tag"] = str(tag["tag"])
    badges = [str(b.get("description") or "") for b in (raw.get("badges") or []) + (raw.get("guild_badges") or [])]
    if [b for b in badges if b]:
        out["badges"] = [b for b in badges if b][:12]
    premium = PREMIUM.get(raw.get("premium_type") or 0)
    if premium:
        since = _month(raw.get("premium_since")) if raw.get("premium_since") else ""
        out["nitro"] = premium + (f" since {since}" if since else "")
    if raw.get("premium_guild_since"):
        out["boosting_since"] = _month(raw["premium_guild_since"])
    accounts = []
    for c in raw.get("connected_accounts") or []:
        kind, name = str(c.get("type") or ""), str(c.get("name") or "")
        if kind:
            accounts.append(f"{kind} ({name})" if name else kind)
    if accounts:
        out["accounts"] = accounts[:12]
    games = _games(raw.get("widgets"), app_names)
    if games:
        out["games"] = games
    theme = [colour_name(c) for c in profile.get("theme_colors") or [] if isinstance(c, int)]
    accent = colour_name(profile.get("accent_color") or user.get("accent_color"))
    if theme or accent:
        out["colours"] = list(dict.fromkeys([*theme, accent] if accent and not theme else theme))
    look = []
    if profile.get("banner") or user.get("banner"):
        look.append("a banner")
    if user.get("avatar_decoration_data"):
        look.append("an avatar decoration")
    if profile.get("profile_effect"):
        look.append("a profile effect")
    plate = ((user.get("collectibles") or {}).get("nameplate") or {}).get("label")
    if plate:
        look.append(f"a nameplate ({str(plate).replace('COLLECTIBLES_NAMEPLATES_', '').replace('_', ' ').lower()})")
    if user.get("display_name_styles"):
        look.append("a styled display name")
    if look:
        out["look"] = look
    apps = []
    for c in raw.get("application_role_connections") or []:
        app = (c.get("application") or {}).get("name") if isinstance(c, dict) else None
        name = c.get("platform_username") or c.get("platform_name") if isinstance(c, dict) else None
        if app:
            apps.append(f"{app} ({name})" if name else str(app))
    if apps:
        out["linked_apps"] = apps[:8]
    if raw.get("mutual_guilds") is not None:
        out["mutual_servers"] = len(raw.get("mutual_guilds") or [])
    if raw.get("mutual_friends_count") is not None:
        out["mutual_friends"] = int(raw.get("mutual_friends_count") or 0)
    if status:
        out["status"] = str(status)
    shown = [a for a in (describe_activity(a) for a in activities or ()) if a]
    if shown:
        out["activity"] = shown[:4]
    extra = []
    for key, value in raw.items():
        if key not in KNOWN:
            _readable(value, key, extra)
    if extra:
        out["other"] = extra
    return {k: v for k, v in out.items() if v not in ("", None, [], {})}


def describe_activity(activity):
    kind = str(getattr(getattr(activity, "type", None), "name", "") or "")
    name = str(getattr(activity, "name", "") or "").strip()
    if kind == "custom":
        emoji = getattr(activity, "emoji", None)
        text = str(getattr(activity, "state", None) or name or "").strip()
        shown = f"{emoji} {text}".strip() if emoji and getattr(emoji, "is_unicode_emoji", lambda: False)() else text
        return f'custom status "{shown}"' if shown else ""
    if not name:
        return ""
    if kind == "listening":
        title, artist = getattr(activity, "title", None), getattr(activity, "artist", None)
        return f"listening to {title} by {artist}" if title and artist else f"listening to {name}"
    if kind == "watching":
        return f"watching {name}"
    if kind == "streaming":
        return f"streaming {name}"
    return f"playing {name}"


def describe(info, who="they"):
    i = info or {}
    you = who == "you"
    bits = []
    if i.get("name") or i.get("username"):
        bits.append(f"display name {i.get('name') or i.get('username')} (@{i.get('username', '?')})")
    if i.get("nickname"):
        bits.append(f"nickname here {i['nickname']}")
    if i.get("used_to_be"):
        bits.append(f"originally known as {i['used_to_be']}")
    if i.get("pronouns"):
        bits.append(f"pronouns {i['pronouns']}")
    if i.get("server_tag"):
        bits.append(f"server tag {i['server_tag']}")
    if i.get("status"):
        bits.append(f"status {i['status']}")
    for a in i.get("activity") or []:
        bits.append(a)
    if i.get("bio"):
        bits.append(f'bio "{i["bio"]}"')
    elif you:
        bits.append("no bio")
    if i.get("server_bio"):
        bits.append(f'server bio "{i["server_bio"]}"')
    for title, games in (i.get("games") or {}).items():
        label = title.replace("they've", "you've" if you else "they've").replace(
            "they're", "you're" if you else "they're"
        )
        bits.append(f"game collection, {label}: {', '.join(games)}")
    if i.get("accounts"):
        bits.append("connected accounts: " + ", ".join(i["accounts"]))
    if i.get("linked_apps"):
        bits.append("linked apps: " + ", ".join(i["linked_apps"]))
    if i.get("badges"):
        bits.append("badges: " + ", ".join(i["badges"]))
    if i.get("nitro"):
        bits.append(i["nitro"])
    if i.get("boosting_since"):
        bits.append(f"boosting a server since {i['boosting_since']}")
    if i.get("colours"):
        bits.append("profile colours " + " and ".join(i["colours"]))
    if i.get("look"):
        bits.append("has " + ", ".join(i["look"]))
    if i.get("joined_server"):
        bits.append(f"joined this server in {i['joined_server']}")
    if i.get("mutual_servers") is not None and not you:
        bits.append(f"{i['mutual_servers']} servers in common with you")
    if i.get("other"):
        bits.append("also on the profile: " + "; ".join(i["other"]))
    return "; ".join(bits)


def bio_texts(info):
    i = info or {}
    return [t for t in (i.get("bio"), i.get("server_bio"), i.get("pronouns")) if t]
