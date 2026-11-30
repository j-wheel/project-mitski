import asyncio
import base64
import datetime as dt
import hashlib
import hmac
import random
import re
import secrets
import time
from urllib.parse import quote

import aiohttp

from mitski.chat.policy import explicit, tame, tone_problem
from mitski.core import logs
from mitski.core.component import Component
from mitski.core.storage import JsonFile
from mitski.core.texts import say, wording
from mitski.llm import gpu
from mitski.social.routine import ASLEEP

log = logs.get("twitter")

# her X (twitter) account, through X's official api with the account labelled as automated there (settings ->
# your account -> account information -> automation). she posts a few times a day from her own life
API = "https://api.x.com/2/tweets"
TIMEOUT = aiohttp.ClientTimeout(total=20)
KEYS = ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")
TICK_SEC = 600
AWAKE_HOURS = 16
TRIES = 3
MAX_CHARS = 260
RECENT_KEPT = 40
TOKENS = 120
LINK = re.compile(r"https?://\S+|www\.\S+", re.I)
MENTION = re.compile(r"(?<!\w)@\w+")
HASHTAG = re.compile(r"(?<!\w)#\w+")
WORDS = re.compile(r"[a-z0-9']+")
# what X's errors mean for whoever set the account up
FIXES = (
    (
        "oauth1-permissions",
        "the X app is read-only: set it to read and write in user authentication settings, "
        "then regenerate the access token and secret",
    ),
    ("Unauthorized", "X doesn't accept the keys: check all four X_ keys in keys.yaml"),
)


def _pct(value):
    return quote(str(value), safe="~-._")


# OAuth 1.0a (HMAC-SHA1) for X's user context. for a json body only the query and oauth_ values are signed
def oauth_header(method, url, keys, params=None, nonce=None, stamp=None):
    api_key, api_secret, token, token_secret = keys
    oauth = {
        "oauth_consumer_key": api_key,
        "oauth_nonce": nonce or secrets.token_hex(16),
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": str(stamp or int(time.time())),
        "oauth_token": token,
        "oauth_version": "1.0",
    }
    signed = {**(params or {}), **oauth}
    pairs = "&".join(f"{k}={v}" for k, v in sorted((_pct(k), _pct(v)) for k, v in signed.items()))
    base = "&".join((method.upper(), _pct(url), _pct(pairs)))
    key = f"{_pct(api_secret)}&{_pct(token_secret)}".encode()
    oauth["oauth_signature"] = base64.b64encode(hmac.new(key, base.encode(), hashlib.sha1).digest()).decode()
    return "OAuth " + ", ".join(f'{_pct(k)}="{_pct(v)}"' for k, v in sorted(oauth.items()))


def phrases(text, n=3):
    words = WORDS.findall(text.lower())
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


def tidy(text):
    text = str(text or "").strip().strip('"“”').strip()
    text = re.sub(r"^(?:tweet|post)\s*:\s*", "", text, flags=re.I)
    text = LINK.sub("", MENTION.sub("", text))
    tags = HASHTAG.findall(text)
    for tag in tags[1:]:
        text = text.replace(tag, "")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n") if ln.strip()]
    return "\n".join(lines[:3]).strip()


class Twitter(Component):
    def __init__(self, app):
        super().__init__(app)
        self.file = JsonFile(app.cfg.paths.data_file("twitter.json"))
        self.data = {}
        self.broken = ""
        self.paused_until = 0.0

    @property
    def keys(self):
        return tuple(str(self.cfg.get(k) or "").strip() for k in KEYS)

    @property
    def ready(self):
        return all(self.keys)

    @property
    def on(self):
        return bool(self.cfg.TWITTER) and self.ready and not self.broken

    def load(self):
        self.data = self.file.load()

    def _save(self):
        self.file.save(self.data)

    def _today(self):
        return self.app.clock.now().date().isoformat()

    def _new_day(self):
        today = self._today()
        if self.data.get("day") != today:
            low, high = (round(n) for n in self.cfg.TWITTER_PER_DAY)
            self.data.update(day=today, count=0, goal=random.randint(low, high))

    def _schedule(self):
        goal = max(1, int(self.data.get("goal") or 1))
        gap = AWAKE_HOURS * 3600 / goal
        self.data["next_at"] = time.time() + random.uniform(0.6, 1.4) * gap

    def due(self):
        if not self.on or time.time() < self.paused_until:
            return False
        self._new_day()
        if self.data.get("count", 0) >= self.data.get("goal", 0):
            return False
        if time.time() < self.data.get("next_at", 0):
            return False
        return getattr(self.app.routine, "level", None) != ASLEEP

    async def run(self):
        await asyncio.sleep(random.uniform(60, 300))
        while True:
            try:
                if self.due():
                    await self.post()
            except Exception:
                log.warning("twitter check failed", exc_info=True)
            await asyncio.sleep(TICK_SEC)

    def _names(self):
        out = set()
        for d in self.memory.people.values():
            out |= {str(d.get("name", "")).lower(), str(d.get("username", "")).lower()}
        return {n for n in out if len(n) >= 3}

    def problem(self, text):
        recent = [r["text"] for r in self.data.get("recent") or []]
        if not text:
            return "empty"
        if len(text) > MAX_CHARS:
            return "too long"
        if self.app.blacklist.found(text):
            return "a blacklisted word"
        if self.app.identity.wrong(text):
            return "gets herself wrong"
        if self.memory.machinery.found(text):
            return "ai talk"
        if explicit(text) or tone_problem(text):
            return "not for everyone"
        words = set(WORDS.findall(text.lower()))
        if words & self._names():
            return "names someone she knows"
        if any(text.lower() == r.lower() for r in recent) or phrases(text) & set().union(*map(phrases, recent or [""])):
            return "repeats an old tweet"
        return None

    def _prompt(self, angle):
        app = self.app
        persona = "\n\n".join(
            p
            for p in (
                tame(self.cfg.PERSONA),
                app.identity.line(),
                app.life.core_line(),
                self.cfg.get("STYLE_NOTE"),
                wording("twitter.public"),
            )
            if p
        )
        background = [say("twitter.day", day=f"{app.clock.now():%A}")]
        spell = app.routine.spell() if app.routine.on else None
        if spell is not None:
            background.append(say("twitter.doing", doing=spell.what))
        mood = app.feelings.mood_words() if app.feelings.mood_on else ""
        if mood:
            background.append(say("twitter.mood", mood=mood))
        body = app.body.public_line()
        if body:
            background.append(body)
        recent = [r["text"] for r in (self.data.get("recent") or [])[-6:]]
        task = say("twitter.task", angle=angle, background="; ".join(background))
        if recent:
            task += "\n" + say("twitter.not_again", recent=" / ".join(recent))
        return self.llm.prompt([["user", task]], persona)

    @gpu.as_job("tweet")
    async def write(self):
        angles = list(wording("twitter.angles"))
        for _ in range(TRIES):
            angle = random.choice(angles)
            text = tidy(await self.llm.generate(self._prompt(angle), n_predict=TOKENS))
            why = self.problem(text)
            if why is None:
                return text
            log.info("her tweet was %s, trying again: %r", why, text)
        return ""

    async def post(self, text=None):
        text = text or await self.write()
        if not text:
            self._schedule()
            self._save()
            return None
        try:
            tweet_id = await self._send(text)
        except RuntimeError as e:
            log.warning("couldn't tweet: %s", e)
            return None
        self._new_day()
        self.data["count"] = self.data.get("count", 0) + 1
        self.data["recent"] = [*(self.data.get("recent") or []), {"text": text, "id": tweet_id, "t": time.time()}][
            -RECENT_KEPT:
        ]
        self._schedule()
        self._save()
        log.info("tweeted: %s", text)
        await self.app.relay.post(
            f"**tweeted**\n{text}" + (f"\n<https://x.com/i/status/{tweet_id}>" if tweet_id else "")
        )
        return tweet_id

    async def _send(self, text):
        headers = {"Authorization": oauth_header("POST", API, self.keys), "Content-Type": "application/json"}
        async with self.app.http.post(API, json={"text": text}, headers=headers, timeout=TIMEOUT) as r:
            body = await r.json(content_type=None) if r.content_type and "json" in r.content_type else {}
            if r.status in (200, 201):
                return str(((body or {}).get("data") or {}).get("id") or "")
            if r.status == 429:
                reset = float(r.headers.get("x-rate-limit-reset") or 0)
                self.paused_until = max(time.time() + 900, reset)
                raise RuntimeError("rate limited, waiting")
            said = f"x said {r.status}: {str(body)[:200]}"
            if r.status in (401, 403) and "duplicate" not in str(body).lower():
                self.broken = next((fix for kind, fix in FIXES if kind in str(body)), said)
                log.warning("twitter turned off until a reload: %s (%s)", self.broken, said)
            raise RuntimeError(said)

    def report(self):
        if not self.cfg.TWITTER:
            return "twitter: off"
        if not self.ready:
            return "twitter: on but the X_ keys in keys.yaml are missing"
        if self.broken:
            return f"twitter: stopped ({self.broken})"
        self._new_day()
        nxt = self.data.get("next_at")
        when = f", next <t:{int(nxt)}:R>" if nxt and nxt > time.time() else ""
        return f"twitter: {self.data.get('count', 0)}/{self.data.get('goal', 0)} tweets today{when}"

    def listing(self):
        recent = (self.data.get("recent") or [])[-5:]
        lines = [self.report()]
        lines += [f"- {r['text']} ({dt.datetime.fromtimestamp(r['t']):%b %d %H:%M})" for r in reversed(recent)]
        return "\n".join(lines)
