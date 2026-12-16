import ast
import asyncio
import random
import re
import time
from collections import deque
from dataclasses import dataclass

import discord

from mitski.core import logs
from mitski.core.collections import BoundedDict, window_count
from mitski.core.component import Component
from mitski.core.storage import JsonFile
from mitski.social import profile_read

log = logs.get("ages")

MINOR_AGE = re.compile(
    r"(?<![\d.+])(1[0-7])\s*(?:y/?o\b|yo\b|yrs?\b|years?(?:\s+old)?\b|m\b|f\b|\+)|"
    r"\b(?:age|aged|im|i'm|i am)\s*[:=-]?\s*(1[0-7])(?![\d.+])|"
    r"(?:^|[|•·/,\n(\[{])\s*(1[0-7])\s*(?=$|[|•·/,\n)\]}])",
    re.I,
)
MINOR_RANGE = re.compile(r"(?<![\d.])(1[0-7])\s*[-–~]\s*(1[0-8])(?![\d+])")
MINOR_WORDS = re.compile(
    r"\b(?:minor|underage|under\s*age|under\s*18|u18|not\s*18|sub\s*18|below\s*18|middle\s*school|"
    r"high\s*school(?:er)?|freshman|sophomore|year\s*(?:7|8|9|10|11)|grade\s*(?:[5-9]|1[0-2]))\b|"
    r"(?<![\d+])[-<]\s*18\b|\b18\s*-(?!\s*\d)",
    re.I,
)
ADULT_AGE = re.compile(
    r"(?<![\d.+])(1[89]|[2-9]\d)\s*(?:y/?o\b|yo\b|yrs?\b|years?(?:\s+old)?\b|\+)|"
    r"\b(?:age|aged|im|i'm|i am)\s*[:=-]?\s*(1[89]|[2-9]\d)(?![\d.+%:])|"
    r"(?:^|[|•·/,\n(\[{])\s*(1[89]|[2-9]\d)\s*(?=$|[|•·/,\n)\]}])",
    re.I,
)
ADULT_WORDS = re.compile(r"(?<!\d)18\s*\+|\b(?:adult|over\s*18|18\s*and\s*(?:up|over))\b", re.I)
NOT_AGE = re.compile(
    r"\b(?:level|lvl|lv|rank(?:ed)?|tier|prestige|season|xp|exp|mmr|elo|rating|ilvl|floor|stage|wave|chapter|"
    r"episode|ep|top|page|room|team|squad|no|nr|number|id|streak|wins?|kills?|place)\.?\s*[:#.\-]?\s*\d+\s*\+?"
    r"|#\s*\d+\+?"
    r"|\d+\s*\+?\s*(?:k\b|%|x\b|messages?\b|msgs?\b|invites?\b|boosts?\b|days?\b|weeks?\b|months?\b|hours?\b|"
    r"hrs?\b|mins?\b|followers?\b|subs?\b|wins?\b|kills?\b|games?\b|points?\b|pts\b|xp\b|levels?\b|lvls?\b|"
    r"streak\b|iq\b|cm\b|kg\b|lbs?\b|ms\b|fps\b|hz\b|members?\b|people\b|servers?\b|stars?\b|hearts?\b)"
    r"|\d+(?:st|nd|rd|th)\b",
    re.I,
)
ROLE_WHY = re.compile(r"^their role ('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\") says")
GATE_MAX = 30
AGE_WORD = re.compile(r"\b(?:age[ds]?|years?\s+old|y/?o)\b", re.I)
BORN = re.compile(r"\b(?:born(?:\s+in)?|b\.|est\.?)\s*'?((?:19|20)\d\d)\b", re.I)
PROFILE_TTL = 24 * 3600
HOUR = 3600


@dataclass(frozen=True)
class Signal:
    age: int | None
    why: str


def without_numbers_that_arent_ages(text):
    return re.sub(r"\s+", " ", NOT_AGE.sub(" ", str(text or ""))).strip()


def read_signal(text, where):
    text = without_numbers_that_arent_ages(text)
    if not text:
        return None
    m = MINOR_RANGE.search(text)
    if m:
        return Signal(int(m.group(1)), f'{where} says "{m.group(0).strip()}"')
    m = MINOR_AGE.search(text)
    if m:
        age = next(int(g) for g in m.groups() if g)
        return Signal(age, f'{where} says "{m.group(0).strip(" |•·/,([{)]}")}"')
    m = MINOR_WORDS.search(text)
    if m:
        return Signal(None, f'{where} says "{m.group(0).strip()}"')
    return None


def read_adult(text, where, year=None):
    text = without_numbers_that_arent_ages(text)
    if not text or read_signal(text, where) is not None:
        return None
    for m in ADULT_AGE.finditer(text):
        age = next(int(g) for g in m.groups() if g)
        shown = m.group(0).strip(" |•·/,([{)]}")
        if shown.endswith("+") and age > GATE_MAX and not AGE_WORD.search(text):
            continue
        return Signal(age, f'{where} says "{shown}"')
    m = BORN.search(text)
    if m and year:
        age = year - int(m.group(1))
        if 18 <= age <= 99:
            return Signal(age, f'{where} says "{m.group(0).strip()}"')
    m = ADULT_WORDS.search(text)
    if m:
        return Signal(None, f'{where} says "{m.group(0).strip()}"')
    return None


def strongest(signals):
    found = [s for s in signals if s is not None]
    if not found:
        return None
    with_age = [s for s in found if s.age is not None]
    return min(with_age, key=lambda s: s.age) if with_age else found[0]


class AgeGuard(Component):
    def __init__(self, app):
        super().__init__(app)
        self.file = JsonFile(app.cfg.paths.data_file("age_flags.json"))
        self.adults_file = JsonFile(app.cfg.paths.data_file("age_adults.json"))
        self.flags = {}
        self.adults = {}
        self.role_seen = BoundedDict(5000)
        self.profile_seen = BoundedDict(5000)
        self.fetch_times = deque()
        self.fetch_lock = asyncio.Lock()
        self.next_fetch = 0.0
        self.pending = {}

    def load(self):
        self.flags = {k: v for k, v in self.file.load().items() if isinstance(v, dict)}
        self.adults = {k: v for k, v in self.adults_file.load().items() if isinstance(v, dict)}

    def save(self):
        self.file.save(self.flags)
        self.adults_file.save(self.adults)

    def recheck(self):
        wrong = []
        for store, reader in ((self.flags, read_signal), (self.adults, read_adult)):
            for uid, sources in list(store.items()):
                entry = sources.get("roles") or {}
                m = ROLE_WHY.match(str(entry.get("why") or ""))
                if not m:
                    continue
                try:
                    role = ast.literal_eval(m.group(1))
                except (ValueError, SyntaxError):
                    continue
                again = reader(role, f"their role {role!r}")
                if again is not None and again.age == entry.get("age"):
                    continue
                sources.pop("roles")
                if not sources:
                    store.pop(uid)
                wrong.append((uid, role, entry))
        for uid, role, entry in wrong:
            log.info("%s: their role %r isn't an age after all, dropped %s", uid, role, entry.get("why"))
            self._forget_role_age(uid, entry)
        if wrong:
            self.save()
        return wrong

    def _forget_role_age(self, uid, entry):
        d = self.memory.people.get(str(uid))
        slot = (d or {}).get("slots", {}).get("age")
        if not slot or "their role" not in str(slot.get("q") or ""):
            return
        if entry.get("age") is not None and str(slot.get("v")) != str(entry["age"]):
            return
        del d["slots"]["age"]
        self.memory.dirty = True
        log.info("%s: forgot the age %s their role seemed to say", d.get("name"), entry.get("age"))

    def flag_of(self, uid):
        found = self.flags.get(str(uid)) or {}
        return strongest([Signal(v.get("age"), v.get("why", "")) for v in found.values()])

    def adult_flag_of(self, uid):
        found = self.adults.get(str(uid)) or {}
        signals = [Signal(v.get("age"), v.get("why", "")) for v in found.values()]
        return max(signals, key=lambda s: s.age or 0) if signals else None

    def _age(self, uid):
        d = self.memory.get(uid)
        return self.memory.current_age(d) if d else None

    def known_minor(self, user_or_id):
        uid = getattr(user_or_id, "id", user_or_id)
        if uid is None:
            return False
        if self.flag_of(uid) is not None:
            return True
        age = self._age(uid)
        return age is not None and age < 18

    def known_adult(self, user_or_id):
        uid = getattr(user_or_id, "id", user_or_id)
        if uid is None or self.known_minor(uid):
            return False
        age = self._age(uid)
        if age is not None:
            return age >= 18
        return self.adult_flag_of(uid) is not None

    def _exempt(self, user_or_id):
        uid = getattr(user_or_id, "id", user_or_id)
        if self.me is not None and uid == self.me.id:
            return True
        user = user_or_id if hasattr(user_or_id, "bot") else self.app.get_user(uid) if uid is not None else None
        return bool(getattr(user, "bot", False))

    def is_minor(self, user_or_id):
        uid = getattr(user_or_id, "id", user_or_id)
        if uid is None or self._exempt(user_or_id):
            return False
        if self.known_minor(uid):
            return True
        return bool(self.cfg.AGE_ASSUME_MINOR) and not self.known_adult(uid)

    def any_minor(self, users_or_ids):
        return any(self.is_minor(u) for u in users_or_ids if u is not None)

    def any_known_minor(self, users_or_ids):
        return any(self.known_minor(u) for u in users_or_ids if u is not None)

    def describe(self, user):
        flag = self.flag_of(getattr(user, "id", user))
        if flag is None:
            return ""
        return f"{flag.age}" if flag.age is not None else "under 18"

    def check_member(self, user):
        if not self.cfg.AGE_CHECK or user is None or getattr(user, "bot", False):
            return
        roles = [r.name for r in getattr(user, "roles", None) or [] if not r.is_default()]
        names = [getattr(user, a, None) for a in ("display_name", "global_name", "nick")]
        key = (tuple(roles), tuple(n for n in names if n))
        if self.role_seen.get(user.id) == key:
            return
        self.role_seen[user.id] = key
        signal = strongest([read_signal(r, f"their role {r!r}") for r in roles])
        self._apply(user, "roles", signal)
        name_signal = strongest([read_signal(n, "their name") for n in names if n])
        self._apply(user, "name", name_signal)
        year = time.gmtime().tm_year
        adult = [s for s in [read_adult(r, f"their role {r!r}", year) for r in roles] if s]
        self._apply_adult(user, "roles", max(adult, key=lambda s: s.age or 0, default=None))

    def want_profile(self, user):
        wanted = (self.cfg.AGE_CHECK and self.cfg.AGE_CHECK_BIOS) or self.cfg.PROFILE_READ
        if not wanted or getattr(user, "bot", False):
            return False
        if not callable(getattr(user, "profile", None)):
            return False
        seen = self.profile_seen.get(user.id)
        return seen is None or time.time() - seen > PROFILE_TTL

    def look_up(self, user):
        if user.id in self.pending or not self.want_profile(user):
            return
        task = self.app.tasks.spawn(self.check_profile(user), name=f"profile-{user.id}")
        self.pending[user.id] = task
        task.add_done_callback(lambda _t, uid=user.id: self.pending.pop(uid, None))

    async def settled(self, user, timeout=8.0):
        task = self.pending.get(getattr(user, "id", None))
        if task is not None:
            await asyncio.wait({task}, timeout=timeout)

    async def check_profile(self, user):
        if not self.want_profile(user):
            return
        async with self.fetch_lock:
            if not self.want_profile(user):
                return
            if window_count(self.fetch_times, HOUR, time.monotonic()) >= self.cfg.AGE_CHECK_BIOS_PER_HOUR:
                return
            self.profile_seen[user.id] = time.time()
            wait = self.next_fetch - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self.fetch_times.append(time.monotonic())
            try:
                info, _raw = await self.app.profile_reader.read(user, getattr(user, "guild", None))
            except (discord.HTTPException, TypeError, AttributeError, ValueError) as e:
                log.debug("couldn't read %s's profile: %r", user, e)
                return
            finally:
                self.next_fetch = time.monotonic() + random.uniform(2, 5)
        if self.cfg.AGE_CHECK and self.cfg.AGE_CHECK_BIOS:
            texts = profile_read.bio_texts(info)
            self._apply(user, "bio", strongest([read_signal(t, "their profile") for t in texts]))
            year = time.gmtime().tm_year
            adult = [read_adult(t, "their profile", year) for t in texts]
            self._apply_adult(user, "bio", max((s for s in adult if s), key=lambda s: s.age or 0, default=None))
        if self.cfg.PROFILE_READ:
            self.memory.saw_profile(user, info)

    def _apply_adult(self, user, source, signal):
        key = str(user.id)
        current = self.adults.get(key, {})
        if signal is None:
            if source in current:
                current.pop(source)
                if not current:
                    self.adults.pop(key, None)
                self.save()
            return
        entry = {"age": signal.age, "why": signal.why, "t": time.time()}
        if current.get(source, {}).get("why") == entry["why"]:
            return
        self.adults.setdefault(key, {})[source] = entry
        self.save()
        log.info("%s: counts as an adult, %s", user, signal.why)
        if signal.age is not None and self.memory.get(user.id) is not None:
            self.memory.note_age(user, signal.age, signal.why)

    def _apply(self, user, source, signal):
        key = str(user.id)
        current = self.flags.get(key, {})
        if signal is None:
            if source in current:
                current.pop(source)
                if not current:
                    self.flags.pop(key, None)
                self.save()
                log.info("%s: the %s no longer says they're under 18", user, source)
            return
        entry = {"age": signal.age, "why": signal.why, "t": time.time()}
        if current.get(source, {}).get("why") == entry["why"]:
            return
        self.flags.setdefault(key, {})[source] = entry
        self.save()
        log.info("%s: treating them as a minor, %s", user, signal.why)
        if signal.age is not None:
            self.memory.note_age(user, signal.age, signal.why)
