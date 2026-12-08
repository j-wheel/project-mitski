import asyncio
import json
import random
import re
import time
from datetime import date, datetime

import discord

from mitski.core import logs
from mitski.core.component import Component
from mitski.core.safefetch import Refused
from mitski.core.storage import JsonFile
from mitski.core.texts import say
from mitski.games import wordle_words as ww
from mitski.games.browser import BrowserMissing, DiscordBrowser

log = logs.get("wordle")

CHECK_EVERY = (15 * 60, 35 * 60)
TURNS = 6
TRIES_PER_DAY = 2
PERMISSIONS = (
    ("see it", "view_channel"),
    ("send messages", "send_messages"),
    ("use activities", "use_embedded_activities"),
    ("use apps", "use_application_commands"),
)
DONE_SCREEN = re.compile(
    r"next wordle|come back tomorrow|already (?:played|solved|completed)|see you tomorrow|you(?:'ve| have) solved",
    re.I,
)
START_BUTTONS = ("Play", "Start", "Continue", "Got it", "Let's go", "Play as guest", "Continue as guest", "Play Wordle")
CLOSE_BUTTONS = (r"^\s*close\s*$", r"^\s*×\s*$")
FLIP_WAIT = 2.8
NYT = "https://www.nytimes.com/svc/wordle/v2/{day}.json"
TILE_STATES = {"correct", "present", "absent", "empty", "tbd"}
TILES_JS = """() => Array.from(document.querySelectorAll('[data-state], [aria-label]')).map(e => ({
  s: (e.getAttribute('data-state') || '').toLowerCase(),
  l: e.getAttribute('aria-label') || '',
  k: e.getAttribute('data-key') || '',
  t: (e.textContent || '').trim().slice(0, 3),
}))"""
ROWS_SCHEMA = re.compile(r"\b([gy\-]{5})\b")


def unstripped(channel, member):
    if not isinstance(channel, discord.abc.GuildChannel):
        return None
    try:
        return discord.abc.GuildChannel.permissions_for(channel, member)
    except Exception:
        return None


def rows_from_tiles(tiles):
    found = [t for t in tiles if not t.get("k") and t.get("s") in TILE_STATES and len(t.get("t") or "") <= 1]
    if len(found) >= 30:
        found = found[:30]
        return [(found[i : i + 5]) for i in range(0, 30, 5)]
    labelled = []
    for t in tiles:
        if t.get("k"):
            continue
        letter, state = ww.read_label(t.get("l"))
        if letter:
            labelled.append({"s": {"g": "correct", "y": "present", "-": "absent"}[state], "t": letter})
    return [labelled[i : i + 5] for i in range(0, len(labelled) - len(labelled) % 5, 5)]


def row_pattern(row):
    if len(row) != 5 or any(t.get("s") not in ("correct", "present", "absent") for t in row):
        return None
    return ww.read_states([t["s"] for t in row])


class WordlePlayer(Component):
    def __init__(self, app):
        super().__init__(app)
        self.file = JsonFile(app.cfg.paths.data_file("wordle.json"))
        self.data = {}
        self.words = None
        self.lock = asyncio.Lock()
        self.missing = None

    def load(self):
        self.data = self.file.load() or {}

    def save(self):
        self.file.save(self.data)

    @property
    def today(self):
        return self.app.clock.now().date().isoformat()

    def played_today(self):
        return self.data.get("last") == self.today

    def cant_play(self, channel):
        guild = getattr(channel, "guild", None)
        if guild is None:
            return "it needs a server channel (activities only run there)"
        if self.messages.muted(channel):
            return f"#{channel.name} is muted"
        me = getattr(guild, "me", None)
        perms = channel.permissions_for(me) if me is not None else None
        if perms is None or perms.administrator:
            return None
        full = unstripped(channel, me) or perms
        missing = [
            name
            for name, needed in PERMISSIONS
            if not getattr(full if needed == "use_embedded_activities" else perms, needed, True)
        ]
        return f"she can't {', '.join(missing)} in #{channel.name}" if missing else None

    def channels(self):
        wanted = {int(c) for c in self.cfg.WORDLE_CHANNELS or []}
        out = []
        for g in self.app.guilds:
            for ch in getattr(g, "text_channels", []):
                if wanted and ch.id not in wanted:
                    continue
                if not wanted and ch.id not in self.cfg.channels:
                    continue
                if not self.app.routine.free_in(g.id) or self.cant_play(ch):
                    continue
                out.append(ch)
        return out

    def due(self):
        if not self.cfg.WORDLE or self.played_today() or self.lock.locked() or self.missing:
            return False
        if self.data.get("tries", {}).get(self.today, 0) >= TRIES_PER_DAY:
            return False
        lo, hi = (list(self.cfg.WORDLE_HOURS or [10, 23]) + [10, 23])[:2]
        hour = self.app.clock.now().hour
        return lo <= hour < hi and random.random() < 0.35

    async def run(self):
        await asyncio.sleep(120)
        while True:
            try:
                if self.due():
                    choices = self.channels()
                    if choices:
                        await self.play(random.choice(choices))
            except Exception:
                log.warning("wordle failed", exc_info=True)
            await asyncio.sleep(random.uniform(*CHECK_EVERY))

    async def word_list(self):
        if self.words:
            return self.words
        path = self.cfg.paths.data_file("wordle_words.txt")
        if path.exists():
            self.words = ww.clean_words(path.read_text(encoding="utf-8"))
        if not self.words or len(self.words) < 2000:
            for url in ww.WORD_LIST_URLS:
                try:
                    got = await self.app.fetcher.get(url)
                except Refused:
                    continue
                words = ww.clean_words(got.text)
                if len(words) >= 2000:
                    self.words = words
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("\n".join(words), encoding="utf-8")
                    break
        if not self.words:
            raise RuntimeError("couldn't get a word list for wordle")
        return self.words

    async def answer(self, words):
        try:
            got = await self.app.fetcher.get(NYT.format(day=self.today), json=True)
            solution = str(json.loads(got.text).get("solution") or "").lower()
            if ww.WORD.match(solution):
                return solution
        except (Refused, ValueError, json.JSONDecodeError) as e:
            log.info("couldn't look today's wordle up directly (%r), googling it", e)
        found = await self.app.search.search(say("games.wordle_search", day=datetime.now().strftime("%B %d %Y")))
        return ww.answer_from(found, words)

    async def play(self, channel, forced=False, again=False):
        if self.lock.locked():
            return "she's already playing"
        if self.played_today() and not again:
            last = (self.data.get("results") or [{}])[-1]
            return f"she already played today's wordle ({last.get('score', '?')}/6), `wordle force` plays anyway"
        problem = self.cant_play(channel)
        if problem:
            log.info("wordle: not playing, %s", problem)
            return problem
        async with self.lock:
            return await self._play(channel)

    async def _play(self, channel):
        words = await self.word_list()
        cheat = bool(self.cfg.WORDLE_CHEAT)
        known = await self.answer(words) if cheat else None
        if cheat:
            log.info("wordle: she looked up today's answer" + (" (found it)" if known else " (didn't find it)"))
        shots = self.cfg.paths.data_file("wordle") / self.today
        profile = self.cfg.paths.data_file("browser")
        result = {"day": self.today, "channel": channel.id, "cheated": bool(known), "t": time.time()}
        try:
            async with DiscordBrowser(profile, shots, headless=bool(self.cfg.WORDLE_HEADLESS)) as browser:
                await browser.login(self.cfg.TOKEN)
                await browser.open_channel(channel.guild.id, channel.id)
                await browser.launch("Wordle")
                await browser.frame()
                if await browser.authorize():
                    await asyncio.sleep(3)
                frame = await browser.frame()
                await asyncio.sleep(4)
                frame = await self._start(browser, frame)
                history, done = await self._already(frame)
                result["already"] = done
                if done:
                    log.info("wordle: today's was already solved on her account, not playing it again")
                    await browser.shot("already-solved", frame)
                else:
                    history = await self._solve(browser, frame, words, known)
                await browser.shot("done", await browser.frame())
        except BrowserMissing as e:
            self.missing = str(e)
            log.warning("wordle needs a browser, not trying again until she restarts: %s", e)
            return str(e)
        except Exception as e:
            log.warning("wordle in #%s didn't work: %s (screenshots in %s)", channel.name, e, shots)
            result["error"] = str(e)[:200]
            self.data["last_error"] = result
            tries = self.data.setdefault("tries", {})
            tries[self.today] = tries.get(self.today, 0) + 1
            self.data["tries"] = {k: v for k, v in tries.items() if k >= self.today}
            self.save()
            return f"didn't work: {e}"
        done = result.get("already", False)
        won = bool(history) and history[-1][1] == ww.GREEN * 5
        score = len(history) if won else "X" if history else "?"
        result.update(guesses=[g for g, _ in history], won=won, score=score, cheated=bool(known) and not done)
        self.data["last"] = self.today
        self.data.setdefault("results", []).append(result)
        self.data["results"] = self.data["results"][-60:]
        self.save()
        log.info(
            "wordle %s: %s/6%s in #%s\n%s",
            self.today,
            result["score"],
            " (already solved earlier)" if done else " (cheated)" if result["cheated"] else "",
            channel.name,
            ww.grid(history),
        )
        if done:
            return f"today's was already solved on her account ({result['score']}/6), she didn't play it again"
        if self.cfg.WORDLE_COMMENT:
            await self._comment(channel, result, history)
        return f"{result['score']}/6" + (" (cheated)" if result["cheated"] else "")

    async def _start(self, browser, frame):
        for name in START_BUTTONS:
            if frame.is_detached():
                frame = await browser.frame()
            try:
                button = frame.get_by_role("button", name=re.compile(rf"^\s*{re.escape(name)}\s*$", re.I))
                if await button.count() and await button.first.is_visible():
                    await button.first.click()
                    await asyncio.sleep(1.5)
            except Exception:
                continue
        for name in CLOSE_BUTTONS:
            try:
                button = frame.get_by_role("button", name=re.compile(name, re.I))
                if await button.count() and await button.first.is_visible():
                    await button.first.click()
                    await asyncio.sleep(1)
            except Exception:
                continue
        await browser.shot("ready", frame)
        return frame

    async def _already(self, frame):
        try:
            tiles = await frame.evaluate(TILES_JS)
            text = await frame.evaluate("() => document.body ? document.body.innerText : ''")
        except Exception as e:
            log.info("couldn't look at the board before playing: %r", e)
            return [], False
        history = []
        for row in rows_from_tiles(tiles):
            pattern = row_pattern(row)
            if not pattern:
                break
            history.append(("".join((t.get("t") or "?").lower() for t in row), pattern))
        finished = bool(history) and (history[-1][1] == ww.GREEN * 5 or len(history) >= TURNS)
        return history, finished or bool(DONE_SCREEN.search(text or ""))

    async def _type(self, browser, frame, word):
        keys = frame.locator("button[data-key]")
        if await keys.count() >= 26:
            for ch in word:
                await frame.locator(f'button[data-key="{ch}"]').first.click()
                await asyncio.sleep(random.uniform(0.08, 0.2))
            enter = frame.locator('button[data-key="↵"], button[data-key="enter" i], button[aria-label*="enter" i]')
            await enter.first.click()
            return
        await frame.locator("body").focus()
        await browser.page.keyboard.type(word, delay=random.randint(70, 160))
        await browser.page.keyboard.press("Enter")

    async def _erase(self, browser, frame):
        for _ in range(5):
            await browser.page.keyboard.press("Backspace")
            await asyncio.sleep(0.05)

    async def _row(self, browser, frame, turn):
        tiles = await frame.evaluate(TILES_JS)
        rows = rows_from_tiles(tiles)
        if rows:
            return row_pattern(rows[turn]) if turn < len(rows) else None
        return await self._row_by_eye(browser, frame, turn)

    async def _row_by_eye(self, browser, frame, turn):
        vision = self.app.vision
        if not vision.active:
            return None
        path = await browser.shot(f"row-{turn + 1}")
        try:
            image, _ = await vision.grabber.picture("image", path.read_bytes())
            text = await vision.client.describe(say("games.wordle_read", row=turn + 1), image, 60)
        except Exception as e:
            log.info("couldn't read the board by looking at it: %r", e)
            return None
        m = ROWS_SCHEMA.search(str(text or "").lower().replace("⬛", "-").replace("🟩", "g").replace("🟨", "y"))
        return m.group(1) if m else None

    async def _solve(self, browser, frame, words, known):
        rng = random.Random()
        history, candidates, allowed = [], list(words), list(words)
        rejected = 0
        while len(history) < TURNS:
            if frame is not None and frame.is_detached():
                frame = await browser.frame()
            if known and (history or rng.random() < 0.6):
                guess = known
            else:
                guess = await asyncio.to_thread(ww.pick, candidates, allowed, list(history), rng)
            if not guess:
                break
            await self._type(browser, frame, guess)
            await asyncio.sleep(FLIP_WAIT)
            pattern = await self._row(browser, frame, len(history))
            if pattern is None:
                rejected += 1
                await browser.shot(f"rejected-{guess}", frame)
                await self._erase(browser, frame)
                allowed = [w for w in allowed if w != guess]
                candidates = [w for w in candidates if w != guess]
                if rejected > 8:
                    raise RuntimeError("couldn't read the board or get a word accepted")
                continue
            history.append((guess, pattern))
            await browser.shot(f"guess-{len(history)}-{guess}", frame)
            if pattern == ww.GREEN * 5:
                break
            candidates = await asyncio.to_thread(ww.narrow, candidates, list(history))
        return history

    async def _comment(self, channel, result, history):
        if self.messages.muted(channel):
            return
        score = result["score"]
        task = say(
            "games.wordle_comment",
            score=score,
            grid=ww.grid(history),
            word=history[-1][0] if result.get("won") else "",
        )
        try:
            prompt = self.llm.fmt.chat(self.cfg.PERSONA, [["user", task]])
            text = self.llm.fmt.clean(await self.llm.generate(prompt, n_predict=60, background=True)).strip()
        except Exception as e:
            log.info("no comment on her wordle: %r", e)
            return
        lines = self.app.drafts.tidy(text, channel.id)[:2] if text else []
        if lines:
            await asyncio.sleep(random.uniform(4, 12))
            await self.app.sender.send(channel, lines)

    def report(self):
        d = self.data
        last = (d.get("results") or [None])[-1]
        lines = [
            f"**wordle** {'on' if self.cfg.WORDLE else 'off'}, cheating {'on' if self.cfg.WORDLE_CHEAT else 'off'}, "
            f"between {(self.cfg.WORDLE_HOURS or [10, 23])[0]}:00 and {(self.cfg.WORDLE_HOURS or [10, 23])[-1]}:00",
            f"**today** {'played' if self.played_today() else 'not played yet'}",
        ]
        if last:
            when = date.fromisoformat(last["day"]).strftime("%b %d")
            lines.append(
                f"**last game** {when}: {last.get('score', '?')}/6"
                + (" (cheated)" if last.get("cheated") else "")
                + (f" ({', '.join(last.get('guesses') or [])})" if last.get("guesses") else "")
            )
        if d.get("last_error"):
            lines.append(f"**last problem** {d['last_error'].get('error')} (screenshots in data/wordle/)")
        return lines
