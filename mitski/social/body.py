import datetime as dt
import random
import re
from dataclasses import dataclass, field

from mitski.core import logs
from mitski.core.component import Component
from mitski.core.storage import JsonFile
from mitski.core.texts import say, wording

log = logs.get("body")

# how her body feels day to day: her cycle (BODY_CYCLE, only when HER_GENDER is a woman's), the odd headache or
# cold, and getting hungry. it nudges her mood, how her day gets planned, and gets one quiet line in her notes.
# the cycle numbers follow what's common: 26-31 days, 4-6 days of period, the worst of it on days 1-2, and the last
# few days before it the usual cravings, bloating and a shorter fuse. mostly mild, now and then rough
CYCLE_DAYS = (26, 31)
PERIOD_DAYS = (4, 6)
CYCLE_JITTER = 2
LUTEAL_DAYS = 14
BEFORE_DAYS = 4
SEVERITY = {"mild": 1, "moderate": 2, "rough": 3}
SEVERITY_ODDS = (("mild", 6), ("moderate", 3), ("rough", 1))
WORSE_CYCLE_CHANCE = 0.2
CRAVINGS = ("sweet", "salty", "carbs")
HEADACHE_CHANCE = 0.03
COLD_CHANCE = 0.012
COLD_DAYS = (3, 5)
MEALS = (9.0, 13.5, 20.0)
HUNGRY_AFTER_H = 4.5
STARVING_AFTER_H = 6.5
AWAKE_FROM_H = 8
CACHE_DAYS = 8
FOOD = re.compile(
    r"\b(breakfast|brunch|lunch|dinner|supper|snack|snacks|eat|eating|food|meal|cook|cooking|cafe|café|pizza|"
    r"sushi|ramen|bakery|restaurant|takeaway|takeout|pastel|pastéis|francesinha|bifana)\b",
    re.I,
)
# what's private about it: only with people she's close to, in dms, and never with anyone under 18 around
PRIVATE = {"period", "bloated"}
# how much each thing pushes her mood baseline, per level (1-3)
MOOD = {
    "tired": {"tired": 0.1},
    "cramps": {"tired": 0.06, "irritated": 0.04},
    "moody": {"irritated": 0.08, "sad": 0.03},
    "cold": {"tired": 0.12, "content": -0.05},
    "headache": {"irritated": 0.06, "tired": 0.04},
    "energetic": {"happy": 0.05, "excited": 0.04},
}
ORDER = ("cold", "headache", "cramps", "tired", "bloated", "moody", "cravings", "energetic")


@dataclass
class Day:
    date: dt.date
    cycle_day: int = 0
    cycle_len: int = 0
    phase: str = ""
    symptoms: dict = field(default_factory=dict)

    @property
    def on_period(self):
        return self.phase == "period"


def _date(text):
    try:
        return dt.date.fromisoformat(str(text))
    except (TypeError, ValueError):
        return None


class Body(Component):
    def __init__(self, app):
        super().__init__(app)
        self.file = JsonFile(app.cfg.paths.data_file("body.json"))
        self.data = {}
        self._days = {}

    @property
    def on(self):
        return bool(self.cfg.BODY)

    @property
    def cycles(self):
        return self.on and bool(self.cfg.BODY_CYCLE) and getattr(self.app.identity, "female", False)

    @property
    def seed(self):
        return f"{self.cfg.OWNER_ID}:body"

    def today(self):
        return self.app.clock.now().date()

    def load(self):
        self.data = self.file.load()
        if not self._profile_ok():
            self.reset(save=False)
        self._days = {}

    def _profile_ok(self):
        d = self.data
        return (
            isinstance(d, dict)
            and _date(d.get("start"))
            and CYCLE_DAYS[0] - CYCLE_JITTER <= int(d.get("length") or 0) <= CYCLE_DAYS[1] + CYCLE_JITTER
            and PERIOD_DAYS[0] <= int(d.get("period") or 0) <= PERIOD_DAYS[1]
            and d.get("severity") in SEVERITY
        )

    def _save(self):
        self.file.save(self.data)

    # a new body: how long her cycle runs, how heavy it usually is, what she craves, and where in it she is today
    def reset(self, save=True):
        rng = random.Random()
        length = rng.randint(*CYCLE_DAYS)
        names, weights = zip(*SEVERITY_ODDS, strict=True)
        self.data = {
            "length": length,
            "period": rng.randint(*PERIOD_DAYS),
            "severity": rng.choices(names, weights)[0],
            "craving": rng.choice(CRAVINGS),
            "start": (self.today() - dt.timedelta(days=rng.randrange(length))).isoformat(),
        }
        self._days = {}
        if save:
            self._save()
        return self.data

    def set_day(self, n):
        self.data["start"] = (self.today() - dt.timedelta(days=int(n) - 1)).isoformat()
        self._days = {}
        self._save()

    def _length_from(self, start):
        rng = random.Random(f"{self.seed}:cycle:{start.isoformat()}")
        return int(self.data["length"]) + rng.randint(-CYCLE_JITTER, CYCLE_JITTER)

    # the cycle a day falls in: (its first day, how long it runs). every cycle's length wobbles a little, the same
    # way every time it's asked
    def _cycle(self, day):
        start = _date(self.data.get("start"))
        length = self._length_from(start)
        while day >= start + dt.timedelta(days=length):
            start += dt.timedelta(days=length)
            length = self._length_from(start)
        while day < start:
            start -= dt.timedelta(days=int(self.data["length"]))
            length = int(self.data["length"])
        if start.isoformat() != self.data.get("start") and day == self.today():
            self.data["start"] = start.isoformat()
            self._save()
        return start, length

    def day(self, day=None):
        day = day or self.today()
        if day not in self._days:
            if len(self._days) > CACHE_DAYS:
                self._days = {}
            self._days[day] = self._work_out(day)
        return self._days[day]

    def _work_out(self, day):
        out = Day(day)
        if not self.on:
            return out
        rng = random.Random(f"{self.seed}:{day.isoformat()}")
        if self.cycles and self._profile_ok():
            self._cycle_day(out, rng)
        if rng.random() < HEADACHE_CHANCE + (0.03 if out.phase in ("period", "before") else 0):
            out.symptoms["headache"] = 1
        for back in range(COLD_DAYS[1]):
            started = day - dt.timedelta(days=back)
            cold = random.Random(f"{self.seed}:cold:{started.isoformat()}")
            if cold.random() < COLD_CHANCE and back < cold.randint(*COLD_DAYS):
                out.symptoms["cold"] = 2 if back < 2 else 1
                break
        return out

    def _cycle_day(self, out, rng):
        start, length = self._cycle(out.date)
        n = (out.date - start).days + 1
        period = int(self.data["period"])
        worse = random.Random(f"{self.seed}:worse:{start.isoformat()}").random() < WORSE_CYCLE_CHANCE
        sev = min(3, SEVERITY[self.data["severity"]] + (1 if worse else 0))
        out.cycle_day, out.cycle_len = n, length
        s = out.symptoms
        if n <= period:
            out.phase = "period"
            s["period"] = 1
            if n == 1 and rng.random() < (0.55, 0.8, 0.95)[sev - 1]:
                s["cramps"] = sev
            elif n == 2 and rng.random() < (0.4, 0.65, 0.85)[sev - 1]:
                s["cramps"] = max(1, sev - 1)
            elif n == 3 and rng.random() < 0.25:
                s["cramps"] = 1
            if n <= 2 and rng.random() < 0.6:
                s["tired"] = 2 if sev == 3 else 1
            if n == 1 and rng.random() < 0.3:
                s["cravings"] = 1
        elif n > length - BEFORE_DAYS:
            out.phase = "before"
            if rng.random() < 0.65:
                s["cravings"] = 1
            if rng.random() < 0.4:
                s["bloated"] = 1
            if rng.random() < 0.35:
                s["moody"] = 2 if sev >= 2 and rng.random() < 0.3 else 1
            if rng.random() < 0.35:
                s["tired"] = 1
            if n == length and rng.random() < 0.2 * sev:
                s["cramps"] = 1
        elif abs(n - (length - LUTEAL_DAYS)) <= 1:
            out.phase = "middle"
            if rng.random() < 0.55:
                s["energetic"] = 1
        else:
            out.phase = "after" if n < length - LUTEAL_DAYS else "later"
            if out.phase == "after" and rng.random() < 0.25:
                s["energetic"] = 1

    # ---- hunger, from when she last ate in her plan for the day (or the usual meal times) ----

    def hours_since_food(self, now=None):
        now = now or self.app.clock.now()
        meals = []
        for back in (1, 0):
            day = now.date() - dt.timedelta(days=back)
            meals += [dt.datetime.combine(day, dt.time(int(h), int(h % 1 * 60)), now.tzinfo) for h in MEALS]
            routine = getattr(self.app, "routine", None)
            if routine is not None and routine.on:
                try:
                    meals += [s.end for s in routine._day(day, now.tzinfo) if FOOD.search(s.what or "")]
                except Exception:
                    log.debug("couldn't read her plan for meals", exc_info=True)
        before = [m for m in meals if m <= now]
        return (now - max(before)).total_seconds() / 3600 if before else 0.0

    def hunger(self, now=None):
        if not self.on:
            return 0
        now = now or self.app.clock.now()
        routine = getattr(self.app, "routine", None)
        if now.hour < AWAKE_FROM_H or (routine is not None and routine.level == "asleep"):
            return 0
        hours = self.hours_since_food(now)
        return 2 if hours >= STARVING_AFTER_H else 1 if hours >= HUNGRY_AFTER_H else 0

    # ---- what it does to her ----

    def mood_push(self, name, when=None):
        if not self.on:
            return 0.0
        day = self.day(when.date() if when is not None else None)
        return sum(MOOD.get(sym, {}).get(name, 0.0) * level for sym, level in day.symptoms.items())

    def feeling(self, private=False, now=None):
        now = now or self.app.clock.now()
        day = self.day(now.date())
        words = wording("body.feels")
        out = []
        for sym in ORDER:
            level = day.symptoms.get(sym)
            if not level:
                continue
            if sym == "cramps" and not private:
                out.append(words["achy"])
            elif sym in PRIVATE and not private:
                continue
            elif sym == "cravings":
                out.append(say("body.craving", what=words["craving_" + self.data.get("craving", "sweet")]))
            else:
                out.append(words[sym][min(level, len(words[sym])) - 1])
        hungry = self.hunger(now)
        if hungry:
            out.append(words["hungry"][hungry - 1])
        if private and day.on_period:
            out.insert(0, say("body.period_day", n=day.cycle_day))
        return ", ".join(dict.fromkeys(out))

    # the line in her notes for a reply. private: a dm or someone she's close to, and nobody under 18 around
    def note(self, private=False):
        if not self.on:
            return ""
        feeling = self.feeling(private)
        if not feeling:
            return ""
        return say("body.note", feeling=feeling) + (" " + wording("body.private") if private else "")

    def public_line(self):
        feeling = self.feeling(private=False) if self.on else ""
        return say("body.public", feeling=feeling) if feeling else ""

    # for planning her day: a heavy day 1 or a cold means she'd rather keep it easy
    def plan_line(self, day):
        if not self.on:
            return ""
        d = self.day(day)
        easy = d.symptoms.get("cold") or d.symptoms.get("cramps", 0) >= 2 or d.symptoms.get("tired", 0) >= 2
        bits = []
        if d.on_period:
            bits.append(say("body.plan_period", n=d.cycle_day))
        feeling = ", ".join(
            wording("body.feels")[s][0] for s in ORDER if s in d.symptoms and s not in ("cravings", "energetic")
        )
        if feeling:
            bits.append(feeling)
        if not bits:
            return ""
        return say("body.plan", how="; ".join(bits)) + (" " + wording("body.plan_easy") if easy else "")

    def report(self):
        if not self.on:
            return "BODY is off"
        d = self.day()
        lines = []
        if self.cycles:
            nxt = d.cycle_len - d.cycle_day + 1
            lines.append(
                f"**body** day {d.cycle_day} of {d.cycle_len} ({d.phase})"
                + ("" if d.on_period else f" · period in ~{nxt} days")
            )
            lines.append(
                f"-# usually {self.data['length']} days, {self.data['period']} days of period, "
                f"{self.data['severity']}, craves {self.data['craving']}"
            )
        else:
            lines.append("**body** (no cycle: BODY_CYCLE is off or HER_GENDER isn't a woman's)")
        felt = ", ".join(f"{s} {v}" for s, v in d.symptoms.items() if s != "period") or "nothing much"
        hungry = ("", " · hungry", " · starving")[self.hunger()]
        lines.append(f"today: {felt}{hungry}")
        return "\n".join(lines)
