import re
import time
from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta

from mitski.chat import pace
from mitski.core.text import cut
from mitski.social.feelings import EMOTIONS

WORD = re.compile(r"[a-z0-9']+|[\U0001F300-\U0001FAFF☀-➿]")
STOP_WORDS = (
    "the a an and or but if so to of in on at for with from by as is are was were be been am im i'm i me my mine "
    "you your u ur you're youre we us our they them their he him his she her hers it its it's this that these "
    "those there here what who whom which when where why how do does did done dont don't doesnt doesn't didnt "
    "didn't not no yes yeah ya have has had having can cant can't could would should will wont won't just "
    "like really very too also then than all any some one two get got go going gonna wanna about up out "
    "into over more most much many even still only own same other such well oh ok okay now"
)
STOP = frozenset(STOP_WORDS.split())
TEXT_KEYS = ("portrait", "bond", "talk_style", "history")
LIST_KEYS = ("jokes", "shared", "avoid")
GRAPH_PEOPLE = 150
TALK_GAP_SEC = 120
TALK_BACK = 5
CHAT_ROWS = 60000
TREE_DEPTH = 4
TREE_BRANCH = 7
CLOUD_WORDS = 140
SEARCH_MAX = 200


def words_of(text):
    return WORD.findall(str(text or "").lower())


def person_memory(app, uid):
    memory = app.memory
    d = memory.get(uid)
    if d is None:
        return None
    feelings = app.feelings
    view = feelings.view(d) if feelings.people_on else {}
    regard = d.get("regard") or {}
    return {
        "id": str(uid),
        "name": d.get("name") or "",
        "username": d.get("username") or "",
        "call": memory.call_name(d) or "",
        "talks": d.get("talks", 0),
        "first_seen": d.get("first_seen"),
        "last_seen": d.get("last_seen"),
        "slots": {k: v for k, v in (d.get("slots") or {}).items() if isinstance(v, dict)},
        "facts": [
            {k: f.get(k) for k in ("id", "text", "cat", "src", "t", "u", "n", "was")}
            for f in sorted(d.get("facts") or [], key=lambda f: -(f.get("u") or f.get("t") or 0))
        ],
        "past": d.get("past") or [],
        "episodes": sorted(d.get("episodes") or [], key=lambda e: -(e.get("t") or 0)),
        "threads": d.get("threads") or [],
        **{k: d.get(k) or "" for k in TEXT_KEYS},
        **{k: d.get(k) or [] for k in LIST_KEYS},
        "feelings": {
            "like": round(view.get("like", 0), 1),
            "trust": round(view.get("trust", 0), 1),
            "chemistry": round(view.get("spark", 0), 1),
            "hurt": round(view.get("hurt", 0), 1),
            "hurt_why": regard.get("hurt_why") or "",
            "events": sorted(regard.get("events") or [], key=lambda e: -(e.get("t") or 0)),
        }
        if view
        else None,
        "blocked": int(uid) in app.blocking.blocked,
        "ignored": int(uid) in app.cfg.ignored,
        "frozen": memory.frozen(d),
    }


def her_memory(app):
    own = app.memory.own or {}
    return {"facts": sorted(own.get("facts") or [], key=lambda f: -(f.get("u") or f.get("t") or 0))}


def _names(d):
    out = set()
    for n in (d.get("name"), d.get("username")):
        n = str(n or "").lower().strip()
        if len(n) >= 3 and n not in STOP:
            out.add(n)
    return out


def _texts(d):
    parts = [f.get("text", "") for f in d.get("facts") or []]
    parts += [e.get("summary", "") for e in d.get("episodes") or []]
    parts += [str(d.get(k) or "") for k in TEXT_KEYS]
    for key in LIST_KEYS:
        parts += [j.get("text", "") if isinstance(j, dict) else str(j) for j in d.get(key) or []]
    return " \n ".join(parts).lower()


def _talked_with(app, ids, days=30):
    db = getattr(app.chatlog, "db", None)
    pairs = Counter()
    if db is None:
        return pairs
    since = time.time() - days * 86400
    rows = db.execute(
        "SELECT channel, author, t FROM messages WHERE t > ? AND mine = 0 ORDER BY channel, t LIMIT ?",
        (since, CHAT_ROWS),
    ).fetchall()
    recent = deque(maxlen=TALK_BACK)
    last_channel = None
    for channel, author, t in rows:
        if channel != last_channel:
            recent.clear()
            last_channel = channel
        if author in ids:
            for other, when in recent:
                if other != author and other in ids and t - when <= TALK_GAP_SEC:
                    pairs[tuple(sorted((author, other)))] += 1
        recent.append((author, t))
    return pairs


def graph(app):
    memory, feelings = app.memory, app.feelings
    people = sorted(memory.people.items(), key=lambda kv: -(kv[1].get("talks") or 0))[:GRAPH_PEOPLE]
    me = getattr(app.client, "user", None)
    nodes = [{"id": "her", "name": getattr(me, "display_name", None) or "her", "her": True, "talks": 0}]
    ids = {}
    for uid, d in people:
        view = feelings.view(d) if feelings.people_on else {}
        nodes.append(
            {
                "id": uid,
                "name": d.get("name") or uid,
                "talks": d.get("talks", 0),
                "facts": len(d.get("facts") or []),
                "like": round(view.get("like", 0)),
                "trust": round(view.get("trust", 0)),
                "hurt": round(view.get("hurt", 0)),
                "last_seen": d.get("last_seen") or 0,
                "blocked": int(uid) in app.blocking.blocked,
            }
        )
        ids[int(uid)] = uid
    edges = [{"a": "her", "b": n["id"], "kind": "her", "w": n["talks"]} for n in nodes[1:]]
    names = {uid: _names(d) for uid, d in people}
    for uid, d in people:
        text = _texts(d)
        said = Counter(words_of(text))
        for other, found in names.items():
            if other == uid:
                continue
            hits = 0
            for n in found:
                hits += said.get(n, 0) if " " not in n else len(re.findall(rf"(?<!\w){re.escape(n)}(?!\w)", text))
            if hits:
                edges.append({"a": uid, "b": other, "kind": "mentions", "w": hits})
    for (a, b), n in _talked_with(app, set(ids)).items():
        if n >= 2:
            edges.append({"a": ids[a], "b": ids[b], "kind": "talks", "w": n})
    return {"nodes": nodes, "edges": edges}


def _messages(app, who, days):
    db = getattr(app.chatlog, "db", None)
    if db is None:
        return []
    since = time.time() - days * 86400
    if who == "her":
        query, args = "SELECT text FROM messages WHERE mine = 1 AND t > ?", (since,)
    elif who == "all":
        query, args = "SELECT text FROM messages WHERE mine = 0 AND t > ?", (since,)
    else:
        query, args = "SELECT text FROM messages WHERE author = ? AND t > ?", (int(who), since)
    return [r[0] for r in db.execute(query + " ORDER BY t DESC LIMIT ?", (*args, CHAT_ROWS)).fetchall()]


def word_cloud(app, who="her", days=30):
    counts = Counter()
    texts = _messages(app, who, days)
    for text in texts:
        counts.update(w for w in words_of(text) if w not in STOP and len(w) > 1 and not w.isdigit())
    return {"messages": len(texts), "words": [{"w": w, "n": n} for w, n in counts.most_common(CLOUD_WORDS)]}


def word_tree(app, root, who="her", days=30, after=True):
    root = str(root or "").lower().strip()
    tree = {"w": root, "n": 0, "kids": {}}
    if not root:
        return {"w": "", "n": 0, "kids": []}
    for text in _messages(app, who, days):
        words = words_of(text)
        if not after:
            words = words[::-1]
        for i, w in enumerate(words):
            if w != root:
                continue
            tree["n"] += 1
            node = tree
            for nxt in words[i + 1 : i + 1 + TREE_DEPTH]:
                node = node["kids"].setdefault(nxt, {"w": nxt, "n": 0, "kids": {}})
                node["n"] += 1

    def prune(node, depth=0):
        kids = sorted(node["kids"].values(), key=lambda k: -k["n"])
        kids = [k for k in kids if k["n"] >= (1 if depth == 0 else 2)][:TREE_BRANCH]
        return {"w": node["w"], "n": node["n"], "kids": [prune(k, depth + 1) for k in kids]}

    return prune(tree)


def search_chats(app, q="", who="", days=90, limit=SEARCH_MAX):
    db = getattr(app.chatlog, "db", None)
    if db is None:
        return []
    where, args = ["t > ?"], [time.time() - days * 86400]
    if q:
        where.append("text LIKE ? ESCAPE '\\'")
        args.append("%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
    if who == "her":
        where.append("mine = 1")
    elif who:
        where.append("author = ?")
        args.append(int(who))
    rows = db.execute(
        f"SELECT id, channel, guild, author, name, text, t, mine FROM messages WHERE {' AND '.join(where)} "
        "ORDER BY t DESC LIMIT ?",
        (*args, min(int(limit), SEARCH_MAX)),
    ).fetchall()
    out = []
    for mid, channel, guild, author, name, text, t, mine in rows:
        ch = app.get_channel(channel)
        g = app.messages.guild(guild) if guild else None
        out.append(
            {
                "id": str(mid),
                "channel": getattr(ch, "name", None) or ("dm" if not guild else str(channel)),
                "guild": getattr(g, "name", "") if g else "",
                "author": str(author),
                "name": name,
                "text": text,
                "t": t,
                "mine": bool(mine),
            }
        )
    return out


def heatmap(app, who="", days=30):
    db = getattr(app.chatlog, "db", None)
    grid = [[0] * 24 for _ in range(7)]
    if db is None:
        return {"grid": grid, "total": 0}
    tz = app.clock.now().tzinfo
    since = time.time() - days * 86400
    if who == "her":
        rows = db.execute("SELECT t FROM messages WHERE mine = 1 AND t > ?", (since,))
    elif who:
        rows = db.execute("SELECT t FROM messages WHERE author = ? AND t > ?", (int(who), since))
    else:
        rows = db.execute("SELECT t FROM messages WHERE mine = 0 AND t > ?", (since,))
    total = 0
    for (t,) in rows:
        when = datetime.fromtimestamp(t, tz)
        grid[when.weekday()][when.hour] += 1
        total += 1
    return {"grid": grid, "total": total}


MOOD_KEPT = 24 * 6


class MoodLog:
    def __init__(self):
        self.samples = deque(maxlen=MOOD_KEPT)

    def sample(self, app, now=None):
        now = now or time.time()
        if not app.feelings.mood_on:
            return
        self.samples.append({"t": now, **{e: round(app.feelings.mood.level(e, now), 3) for e in EMOTIONS}})


def her_day(app, moodlog):
    routine, now = app.routine, app.clock.now()
    spells = []
    if routine.on:
        for offset in (0, 1):
            for s in routine._day(now.date() + timedelta(days=offset), now.tzinfo):
                if s.end > now - timedelta(hours=3) and s.start < now + timedelta(hours=24):
                    spells.append(
                        {
                            "start": s.start.timestamp(),
                            "end": s.end.timestamp(),
                            "level": s.level,
                            "what": s.what,
                            "game": s.game,
                        }
                    )
    feelings = app.feelings
    mood = []
    if feelings.mood_on:
        for name, (_half, reads_as) in EMOTIONS.items():
            felt = feelings.mood.felt.get(name) or {}
            mood.append(
                {
                    "name": name,
                    "reads_as": reads_as,
                    "v": round(feelings.mood.level(name), 3),
                    "why": felt.get("why", ""),
                }
            )
    body = app.body
    bday = body.day() if body.on else None
    spell = routine.spell() if routine.on else None
    return {
        "now": now.timestamp(),
        "doing": spell.what if spell else ("free" if routine.on else "routine off"),
        "level": getattr(spell, "level", None) or "free",
        "plan": routine.planner.describe(now.date()) if routine.on and routine.planner.on else "",
        "spells": sorted(spells, key=lambda s: s["start"]),
        "mood": mood,
        "mood_history": list(moodlog.samples),
        "body": {
            "on": body.on,
            "cycles": body.cycles,
            "day": bday.cycle_day if bday else 0,
            "length": bday.cycle_len if bday else 0,
            "phase": bday.phase if bday else "",
            "symptoms": bday.symptoms if bday else {},
            "hunger": body.hunger() if body.on else 0,
            "feeling": body.feeling(private=True) if body.on else "",
        },
        "drift": (app.drift.data.get("checks") or [])[-30:] if app.drift.on else [],
        "tweets": (app.twitter.data.get("recent") or [])[-10:],
        "practice": app.practice.report(),
        "mind": app.mind.view(),
    }


def channels(app):
    out = []
    for g in sorted(app.guilds, key=lambda g: g.name.lower()):
        rows = []
        for c in getattr(g, "text_channels", []) or []:
            rows.append(
                {
                    "id": str(c.id),
                    "name": c.name,
                    "category": getattr(getattr(c, "category", None), "name", "") or "",
                    "hers": c.id in app.cfg.channels,
                    "muted": c.id in app.cfg.muted,
                    "nsfw": bool(getattr(c, "nsfw", False)),
                }
            )
        out.append({"id": str(g.id), "name": g.name, "channels": rows})
    return out


CUSTOM_EMOJI = re.compile(r"<a?:(\w{2,32}):(\d{15,25})>")
NAMED_EMOJI = re.compile(r"(?<![\w:]):(\w{2,32}):(?![\w:])")
UNICODE_EMOJI = re.compile(r"[\U0001F300-\U0001FAFF☀-➿⭐❤]️?")


def _emoji_url(eid):
    return f"https://cdn.discordapp.com/emojis/{eid}.png?size=64"


def emoji_counts(app, who="her", days=30, top=60):
    known = {e.name: _emoji_url(e.id) for e in getattr(app.client, "emojis", None) or []}
    counts, custom = Counter(), {}
    for text in _messages(app, who, days):
        for name, eid in CUSTOM_EMOJI.findall(text):
            counts[f":{name}:"] += 1
            custom[f":{name}:"] = _emoji_url(eid)
        text = CUSTOM_EMOJI.sub(" ", text)
        for name in NAMED_EMOJI.findall(text):
            counts[f":{name}:"] += 1
        counts.update(UNICODE_EMOJI.findall(NAMED_EMOJI.sub(" ", text)))
    return [{"e": e, "n": n, "img": custom.get(e) or known.get(e.strip(":"), "")} for e, n in counts.most_common(top)]


BACKUPS_KEPT = 5


async def _ping(http, url, path):
    if not url:
        return {"state": "off", "ms": None, "detail": "not set"}
    start = time.monotonic()
    try:
        async with http.get(url.rstrip("/") + path, timeout=aiohttp_timeout()) as r:
            ms = round((time.monotonic() - start) * 1000)
            return {"state": "ok" if r.status < 500 else "down", "ms": ms, "detail": f"{r.status}"}
    except Exception as e:
        return {"state": "down", "ms": None, "detail": type(e).__name__}


def aiohttp_timeout():
    import aiohttp

    return aiohttp.ClientTimeout(total=4)


async def health(app):
    import asyncio

    cfg, http = app.cfg, app.http
    openai = app.llm.openai
    services = {
        "her model": (cfg.llm_url, "/v1/models" if openai else "/health"),
        "helper model": (cfg.NOTES_URL, "/v1/models"),
        "vision": (cfg.VISION_URL, "/v1/models"),
        "embeddings": (cfg.MEMORY_EMBED_URL, "/health"),
        "reranker": (cfg.RERANK_URL, "/health"),
        "voice server": (cfg.VOICE_SERVER_URL if cfg.VOICE_MODE == "voice" else "", "/health"),
    }
    results = await asyncio.gather(*(_ping(http, url, path) for url, path in services.values())) if http else []
    client = app.client
    latency = getattr(client, "latency", None)
    rows = [
        {"name": name, "url": url or "", **res}
        for (name, (url, _)), res in zip(services.items(), results, strict=False)
    ]
    rows.insert(
        0,
        {
            "name": "discord",
            "url": "gateway",
            "state": "ok" if getattr(client, "user", None) else "down",
            "ms": round(latency * 1000) if isinstance(latency, float) and latency == latency else None,
            "detail": f"{len(app.guilds)} servers",
        },
    )
    return {"services": rows, "files": data_files(app), "backups": backups(app)}


def data_files(app):
    folder = app.cfg.paths.data_file("x").parent
    out = []
    if folder.exists():
        for f in sorted(folder.iterdir()):
            if f.is_file():
                out.append({"name": f.name, "size": f.stat().st_size, "t": f.stat().st_mtime})
    return out


def _backup_dir(app):
    return app.cfg.paths.data_file("backups")


def backups(app):
    folder = _backup_dir(app)
    if not folder.exists():
        return []
    return [
        {"name": f.name, "size": f.stat().st_size, "t": f.stat().st_mtime}
        for f in sorted(folder.glob("mitski-*.zip"), reverse=True)
    ]


def backup(app):
    import sqlite3
    import tempfile
    import zipfile
    from pathlib import Path

    data = app.cfg.paths.data_file("x").parent
    folder = _backup_dir(app)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"mitski-{time.strftime('%Y%m%d-%H%M%S')}.zip"
    skip = {"train.jsonl", "val.jsonl", "messages.jsonl", "memory_vectors.json"}
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(data.iterdir()):
            if not f.is_file() or f.name in skip or f.suffix in (".tmp", ".zip") or f.name.endswith(("-wal", "-shm")):
                continue
            if f.suffix == ".db":
                copy = Path(tmp) / f.name
                src, dst = sqlite3.connect(f), sqlite3.connect(copy)
                try:
                    src.backup(dst)
                finally:
                    src.close()
                    dst.close()
                zf.write(copy, f.name)
            elif f.suffix in (".json", ".jsonl"):
                zf.write(f, f.name)
    for old in sorted(folder.glob("mitski-*.zip"), reverse=True)[BACKUPS_KEPT:]:
        old.unlink(missing_ok=True)
    return {"name": target.name, "size": target.stat().st_size}


def people_options(app):
    rows = sorted(app.memory.people.items(), key=lambda kv: -(kv[1].get("talks") or 0))
    return [{"id": uid, "name": d.get("name") or uid} for uid, d in rows[:300]]


def counts_by_day(app, days=14):
    db = getattr(app.chatlog, "db", None)
    out = defaultdict(lambda: {"theirs": 0, "hers": 0})
    if db is None:
        return []
    tz = app.clock.now().tzinfo
    since = time.time() - days * 86400
    for t, mine in db.execute("SELECT t, mine FROM messages WHERE t > ?", (since,)):
        day = datetime.fromtimestamp(t, tz).date().isoformat()
        out[day]["hers" if mine else "theirs"] += 1
    return [{"day": d, **v} for d, v in sorted(out.items())]


def _eta(app, msg, gid, minutes):
    if app.messages.instant_in(gid):
        return "answering right away (no delays there)"
    if not app.routine.looking(gid):
        doing = app.routine.doing(gid)
        return f"she's {doing}, she'll see it when she checks her phone" if doing else "she'll see it soon"
    if minutes > 0:
        return f"taking her time here ({pace.words(minutes)})"
    return "reading it now"


def waiting(app, limit=30):
    rows = []
    for msg in list(app.state.waiting.values())[-limit:]:
        channel = getattr(msg, "channel", None)
        guild = getattr(channel, "guild", None)
        gid = getattr(guild, "id", None)
        minutes = app.pace.minutes(channel)
        rows.append(
            {
                "author": app.messages.call(msg.author),
                "channel": getattr(channel, "name", None) or "dm",
                "channel_id": str(getattr(channel, "id", "")),
                "guild": getattr(guild, "name", "") or "",
                "guild_id": str(gid) if gid else "",
                "dm": guild is None,
                "text": cut(app.messages.text(msg) or msg.content or "", 200),
                "t": msg.created_at.timestamp(),
                "to_her": bool(app.addressing.talks_to_her(msg)),
                "pace": pace.short(minutes) if minutes else "",
                "eta": _eta(app, msg, gid, minutes),
            }
        )
    rows.sort(key=lambda r: r["t"])
    return rows
