import asyncio
import json
import random
import time
from datetime import date, datetime

import discord

from mitski.core import logs
from mitski.core.component import Component
from mitski.core.safefetch import Refused
from mitski.core.storage import JsonFile
from mitski.core.texts import say
from mitski.games import wordle_words as ww
from mitski.games.board import TURNS, BoardLost, WordleGame
from mitski.games.browser import BrowserMissing, DiscordBrowser, LaunchRefused

log = logs.get("wordle")

CHECK_EVERY = (15 * 60, 35 * 60)
TRIES_PER_DAY = 4
SESSIONS = 3
SESSION_MAX = 8 * 60
REFUSALS_MAX = 30
REFUSED_FOR = 3 * 86400
LISTS_FRESH = 30 * 86400
PLAY_CHANCE = 0.35
HURRY_HOURS = 2
VERSION = 2
PERMISSIONS = (
    ("see it", "view_channel"),
    ("send messages", "send_messages"),
    ("use activities", "use_embedded_activities"),
    ("use apps", "use_application_commands"),
)
NYT = "https://www.nytimes.com/svc/wordle/v2/{day}.json"


def unstripped(channel, member):
    if not isinstance(channel, discord.abc.GuildChannel):
        return None
    try:
        return discord.abc.GuildChannel.permissions_for(channel, member)
    except Exception:
        return None


class WordlePlayer(Component):
    def __init__(self, app):
        super().__init__(app)
        self.file = JsonFile(app.cfg.paths.data_file("wordle.json"))
        self.data = {}
        self.words = None
        self.weights = {}
        self.lock = asyncio.Lock()
        self.missing = None

    def load(self):
        self.data = self.file.load() or {}
        last = (self.data.get("results") or [{}])[-1]
        if self.played_today() and last.get("already") and not last.get("v"):
            log.info("wordle: today's result was read off someone else's board, she still gets to play")
            self.data.pop("last")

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
                if not self.app.routine.free_in(g.id) or self.cant_play(ch) or self.refused_in(ch):
                    continue
                out.append(ch)
        return out

    def refused_in(self, channel):
        return time.time() - float((self.data.get("refused") or {}).get(str(channel.id)) or 0) < REFUSED_FOR

    def due(self):
        if not self.cfg.WORDLE or self.played_today() or self.lock.locked() or self.missing:
            return False
        tries = self.data.get("tries", {}).get(self.today, 0)
        if tries >= TRIES_PER_DAY:
            return False
        lo, hi = (list(self.cfg.WORDLE_HOURS or [10, 23]) + [10, 23])[:2]
        hour = self.app.clock.now().hour
        if not lo <= hour < hi:
            return False
        return bool(tries) or hour >= hi - HURRY_HOURS or random.random() < PLAY_CHANCE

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

    async def _list(self, name, urls, parse, least):
        path = self.cfg.paths.data_file(name)
        kept = parse(path.read_text(encoding="utf-8")) if path.exists() else []
        if len(kept) >= least and time.time() - path.stat().st_mtime < LISTS_FRESH:
            return kept
        for url in urls:
            try:
                found = parse((await self.app.fetcher.get(url)).text)
            except Refused as e:
                log.debug("couldn't get %s: %s", url, e)
                continue
            if len(found) >= least:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("\n".join(found), encoding="utf-8")
                return found
        return kept

    async def word_list(self):
        if self.words:
            return self.words
        words = await self._list("wordle_words.txt", ww.WORD_LIST_URLS, ww.clean_words, 2000)
        if not words:
            raise RuntimeError("couldn't get a word list for wordle")
        answers = await self._list("wordle_answers.txt", ww.ANSWER_LIST_URLS, ww.clean_words, 2000)
        common = await self._list("wordle_common.txt", ww.COMMON_URLS, ww.common_words, 1000)
        self.weights = ww.weigh(words, answers, common)
        self.words = words
        return words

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
        known = None
        if self.cfg.WORDLE_CHEAT:
            known = await self.answer(words)
            log.info("wordle: she looked up today's answer" + (" (found it)" if known else " (didn't find it)"))
        shots = self.cfg.paths.data_file("wordle") / self.today
        result = {"v": VERSION, "day": self.today, "channel": channel.id, "cheated": bool(known), "t": time.time()}
        board, problem = None, None
        for session in range(SESSIONS):
            try:
                board = await asyncio.wait_for(self._session(channel, words, known, shots, result), SESSION_MAX)
                break
            except BrowserMissing as e:
                self.missing = str(e)
                log.warning("wordle needs a browser, not trying again until she restarts: %s", e)
                return str(e)
            except LaunchRefused as e:
                self.data.setdefault("refused", {})[str(channel.id)] = time.time()
                problem = e
                break
            except Exception as e:
                problem = e
                log.info("wordle: attempt %d of %d didn't work (%s)", session + 1, SESSIONS, str(e) or type(e).__name__)
                await asyncio.sleep(5 * (session + 1))
        if board is None:
            return self._didnt_work(channel, problem, result, shots)
        return await self._finish(channel, board, result)

    def _didnt_work(self, channel, problem, result, shots):
        why = str(problem) or type(problem).__name__
        log.warning("wordle in #%s didn't work: %s (screenshots in %s)", channel.name, why, shots)
        result["error"] = why[:200]
        self.data["last_error"] = result
        tries = self.data.setdefault("tries", {})
        tries[self.today] = tries.get(self.today, 0) + 1
        self.data["tries"] = {k: v for k, v in tries.items() if k >= self.today}
        self.save()
        return f"didn't work: {why}"

    async def _session(self, channel, words, known, shots, result):
        timezone = str(self.cfg.TIMEZONE or "") if self.app.clock.zone else None
        profile = self.cfg.paths.data_file("browser")
        async with DiscordBrowser(profile, shots, bool(self.cfg.WORDLE_HEADLESS), timezone) as browser:
            await browser.login(self.cfg.TOKEN)
            await browser.open_channel(channel.guild.id, channel.id)
            await browser.launch("Wordle")
            game = WordleGame(browser)
            try:
                board = await game.ready()
                await browser.shot("ready", game.frame)
                if board.others:
                    log.info("wordle: %d other player(s) in there, she only looks at her own board", board.others)
                if "already" not in result:
                    result["already"] = board.over
                if board.over:
                    log.info("wordle: her own board is already finished")
                else:
                    if board.history:
                        log.info("wordle: picking up her board after %d guess(es)", len(board.history))
                    board = await self._solve(game, words, known)
                    await asyncio.sleep(3)
            except Exception:
                await browser.shot("stuck", game.frame)
                raise
            await browser.shot("done", game.frame)
            return board

    async def _finish(self, channel, board, result):
        history, done = board.history, bool(result.get("already"))
        result.update(
            guesses=[g for g, _ in history],
            won=board.won,
            score=len(history) if board.won else "X",
            cheated=result["cheated"] and not done,
        )
        (self.data.get("refused") or {}).pop(str(channel.id), None)
        self.data.pop("last_error", None)
        self.data["last"] = result["day"]
        self.data.setdefault("results", []).append(result)
        self.data["results"] = self.data["results"][-60:]
        self.save()
        log.info(
            "wordle %s: %s/6%s in #%s\n%s",
            result["day"],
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

    def _next_guess(self, words, history, refused, known, strict, rng):
        usable = [w for w in words if w not in refused]
        candidates = ww.narrow(usable, history)
        if known and known not in refused and (history or rng.random() < 0.6):
            if all(ww.fits(known, g, p) for g, p in history):
                return known
            log.info("wordle: the answer she looked up doesn't fit her board, working it out instead")
        if candidates:
            return ww.pick(candidates, usable, history, rng, self.weights, TURNS, strict)
        return next((w for w in ww.spell(history, words, 400) if w not in refused), None)

    async def _solve(self, game, words, known):
        rng, refused, strict = random.Random(), set(), False
        while True:
            board = await game.read()
            history = board.history
            if board.over:
                return board
            guess = await asyncio.to_thread(self._next_guess, words, history, refused, known, strict, rng)
            if not guess:
                raise BoardLost("no word fits the colours on her board")
            outcome = await game.guess(guess, len(history))
            if outcome == "played":
                await game.browser.shot(f"guess-{len(history) + 1}-{guess}", game.frame)
                continue
            if outcome == "moved":
                continue
            refused.add(guess)
            strict = strict or outcome == "hard mode"
            log.info("wordle: the game didn't take %r (%s)", guess, outcome)
            await game.browser.shot(f"refused-{guess}", game.frame)
            if len(refused) > REFUSALS_MAX:
                raise BoardLost("the game keeps refusing her guesses")
            if len((await game.read()).history) == len(history):
                await game.clear(len(history))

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
