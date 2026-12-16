import asyncio
import re
import time
from datetime import datetime

from mitski.chat import guard
from mitski.chat.messages import short_name
from mitski.chat.policy import FLIRT, explicit
from mitski.core import logs
from mitski.core.component import Component
from mitski.core.storage import JsonFile
from mitski.core.text import cut
from mitski.core.texts import say, wording
from mitski.llm import gpu
from mitski.memory.dates import said_ago
from mitski.memory.heuristics import similar

log = logs.get("mind")

CHECK_EVERY = 300
DAY = 86400
THOUGHTS_MAX = 40
GOALS_ACTIVE_MAX = 6
GOALS_KEPT = 30
LESSONS_MAX = 20
JOURNAL_MAX = 14
GUESSES_MAX = 4
READS_MAX = 150
EPISODES_IN = 14
HER_LINES_IN = 24
FACTS_IN = 14
CHAT_WITH_PERSON = 40
PERSON_FACTS = 10
NARRATIVE_MAX = 600
HEADLINE_MAX = 140
TONE_MAX = 100
TEXT_MAX = 240
DROP_SCORE = 0.3
DECAY_DAYS = 7
REFLECT_TOKENS = 1400
PERSON_TOKENS = 700
NARRATE_TOKENS = 500
NOTE_THOUGHTS = 1
WORD = re.compile(r"[a-z][a-z']{3,}")
STOP = set(
    [
        "that",
        "this",
        "with",
        "what",
        "have",
        "just",
        "like",
        "your",
        "they",
        "them",
        "their",
        "there",
        "then",
        "than",
        "when",
        "were",
        "been",
        "being",
        "about",
        "would",
        "could",
        "should",
        "really",
        "kinda",
        "sorta",
        "maybe",
        "also",
        "some",
        "much",
        "very",
        "more",
        "most",
        "into",
        "from",
        "over",
        "even",
        "still",
        "because",
        "thing",
        "things",
        "going",
        "want",
        "wants",
        "think",
        "know",
        "feel",
        "feels",
        "make",
        "made",
        "doing",
        "done",
        "said",
        "says",
        "lately",
        "right",
        "today",
    ]
)
NOT_HER = re.compile(
    r"\b(?:i'?m|i am|being|as|im) (?:just |only |really )?(?:an? )?(?:ai|a\.i\.|bot|chatbot|language model|llm|program|"
    r"simulation|character|assistant)\b|\b(?:my|the) (?:prompt|training data|model weights|creators?|developers?|"
    r"programming)\b|\bwho (?:made|created|programmed|coded) me\b|\b(?:i was|i'?m) (?:made|created|programmed|coded)\b",
    re.I,
)
ROMANCE = re.compile(
    r"\b(?:cute|hot|pretty|attractive|crush\w*|dat(?:e|ing)|kiss\w*|flirt\w*|romantic\w*|in love|sexy|fine af|"
    r"girlfriend|boyfriend|gf|bf|wifey|hubby|marry|cuddl\w*)\b",
    re.I,
)
EVIDENCE_ID = re.compile(r"\b([EMSGTLC]\d+)\b")
KINDS = ("self", "people", "life", "world")
GUESS_KINDS = ("wants", "feels", "thinks_of_you", "going_on")

_STR = {"type": "string"}
_IDS = {"type": "array", "items": _STR}
REFLECT_SCHEMA = {
    "type": "object",
    "properties": {
        "questions": {"type": "array", "items": _STR},
        "insights": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"text": _STR, "evidence": _IDS, "about": _IDS, "kind": {"enum": list(KINDS)}},
                "required": ["text", "evidence"],
            },
        },
        "musings": {
            "type": "array",
            "items": {"type": "object", "properties": {"text": _STR, "evidence": _IDS}, "required": ["text"]},
        },
        "lessons": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"text": _STR, "about": _STR, "evidence": _IDS},
                "required": ["text", "evidence"],
            },
        },
        "goals": {
            "type": "object",
            "properties": {
                "new": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"text": _STR, "why": _STR, "evidence": _IDS},
                        "required": ["text", "evidence"],
                    },
                },
                "progress": {
                    "type": "array",
                    "items": {"type": "object", "properties": {"id": _STR, "note": _STR}, "required": ["id", "note"]},
                },
                "done": _IDS,
                "dropped": _IDS,
            },
        },
        "diary": _STR,
    },
    "required": ["questions", "insights"],
}
PERSON_SCHEMA = {
    "type": "object",
    "properties": {
        "scores": {
            "type": "array",
            "items": {"type": "object", "properties": {"id": _STR, "score": {"type": "number"}}, "required": ["id"]},
        },
        "guesses": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"text": _STR, "kind": {"enum": list(GUESS_KINDS)}, "evidence": _IDS},
                "required": ["text"],
            },
        },
        "approach": _STR,
    },
    "required": ["guesses"],
}
NARRATE_SCHEMA = {
    "type": "object",
    "properties": {
        "narrative": {"type": "string", "maxLength": NARRATIVE_MAX},
        "headline": {"type": "string", "maxLength": HEADLINE_MAX},
        "tone": {"type": "string", "maxLength": TONE_MAX},
    },
    "required": ["narrative", "headline"],
}


def words_of(text):
    return {w for w in WORD.findall(str(text or "").lower()) if w not in STOP}


def ids_in(values):
    out = []
    for v in values or []:
        out += EVIDENCE_ID.findall(str(v).upper())
    return list(dict.fromkeys(out))


class Mind(Component):
    def __init__(self, app):
        super().__init__(app)
        self.file = JsonFile(app.cfg.paths.data_file("mind.json"))
        self.data = self._fresh()
        self.queued = False
        self.dirty = False
        self.thinking = False

    @staticmethod
    def _fresh():
        return {
            "narrative": "",
            "headline": "",
            "tone": "",
            "narrative_t": 0,
            "thoughts": [],
            "goals": [],
            "lessons": [],
            "reads": {},
            "journal": [],
            "salience": 0.0,
            "last": 0,
            "next_id": 1,
            "cycles": 0,
        }

    @property
    def on(self):
        return bool(self.cfg.MIND)

    def load(self):
        saved = self.file.load()
        data = self._fresh()
        if isinstance(saved, dict):
            data.update({k: v for k, v in saved.items() if k in data})
        self.data = data

    def save(self):
        self.file.save(self.data)
        self.dirty = False

    def _id(self, prefix):
        n = self.data["next_id"]
        self.data["next_id"] = n + 1
        return f"{prefix}{n}"

    def noticed(self, weight=1.0):
        if self.on and weight > 0:
            self.data["salience"] = round(float(self.data.get("salience", 0)) + float(weight), 2)
            self.dirty = True

    def due(self, now=None):
        now = now or time.time()
        since = now - float(self.data.get("last") or 0)
        salience = float(self.data.get("salience") or 0)
        if since < float(self.cfg.MIND_MIN_GAP_H) * 3600:
            return False
        return salience >= float(self.cfg.MIND_SALIENCE) or (since >= DAY and salience > 0)

    async def run(self):
        await asyncio.sleep(60)
        while True:
            try:
                if self.on and not self.queued and not self.thinking and self.due():
                    self.queue()
                if self.dirty:
                    self.save()
            except Exception:
                log.warning("mind check failed", exc_info=True)
            await asyncio.sleep(CHECK_EVERY)

    def queue(self):
        self.queued = True
        self.app.downtime.later("mind", self.think_now, "thinking things over", {"kind": "mind"})

    async def think_now(self, forced=False):
        self.queued = False
        if self.thinking:
            return []
        self.thinking = True
        token = gpu.FORCED.set(True) if forced else None
        try:
            return await self.cycle()
        finally:
            if token is not None:
                gpu.FORCED.reset(token)
            self.thinking = False

    @gpu.as_job("thinking things over")
    async def cycle(self):
        gpu.background()
        now = time.time()
        since = float(self.data.get("last") or 0) or now - DAY
        material, refs = self._material(since, now)
        changes = []
        if material:
            people = self._people_since(since)[: int(self.cfg.MIND_PEOPLE)]
            parts = await asyncio.gather(
                self._reflect(material, refs, now),
                *(self._think_about(uid, name, since, now) for uid, name in people),
                return_exceptions=True,
            )
            for part in parts:
                if isinstance(part, BaseException):
                    log.warning("part of thinking things over failed: %r", part)
                else:
                    changes += part
            changes += await self._narrate(now)
        self.data["salience"] = 0.0
        self.data["last"] = now
        self.data["cycles"] = int(self.data.get("cycles") or 0) + 1
        self._tidy(now)
        self.save()
        if changes:
            log.info("thought things over: %s", " | ".join(changes))
            with_log = getattr(self.memory, "log", None)
            if with_log is not None:
                await with_log("**her mind**\n" + "\n".join(changes))
        else:
            log.info("thought things over, nothing new came of it")
        return changes

    def _her(self):
        return short_name(self.me) if self.me else "mitski"

    def _system(self):
        return say("mind.system", her=self._her(), persona=self.cfg.PERSONA)

    def _material(self, since, now):
        refs, lines = {}, []
        memory = self.memory
        episodes = []
        for uid, d in memory.people.items():
            for e in d.get("episodes") or []:
                t = float(e.get("u") or e.get("t") or 0)
                if t >= since - 6 * 3600:
                    episodes.append((t, uid, d.get("name") or "someone", e))
        episodes.sort(key=lambda x: x[0])
        for i, (t, uid, name, e) in enumerate(episodes[-EPISODES_IN:], 1):
            ref = f"E{i}"
            refs[ref] = {"uid": uid, "t": t}
            where = f", {e['where']}" if e.get("where") else ""
            mood = f" [{e['mood']}]" if e.get("mood") else ""
            lines.append(f"[{ref}] with {name} ({said_ago(t, now)}{where}): {e.get('summary', '')}{mood}")
        for i, (t, text) in enumerate(self._her_lines(since), 1):
            ref = f"M{i}"
            refs[ref] = {"t": t}
            lines.append(f"[{ref}] you said ({said_ago(t, now)}): {cut(text, 200)}")
        if not lines:
            return "", refs
        facts = sorted(memory.own.get("facts") or [], key=lambda f: -float(f.get("u") or f.get("t") or 0))
        for f in facts[:FACTS_IN]:
            ref = f"S{f['id']}"
            refs[ref] = {}
            lines.append(f"[{ref}] about you: {f['text']}")
        for g in self.active_goals():
            refs[g["id"]] = {}
            lines.append(
                f"[{g['id']}] your goal: {g['text']}" + (f" (so far: {g['progress']})" if g.get("progress") else "")
            )
        for t in self.top_thoughts(6, now):
            refs[t["id"]] = {}
            lines.append(f"[{t['id']}] you've thought: {t['text']}")
        for le in self.data["lessons"][-6:]:
            refs[le["id"]] = {}
            lines.append(f"[{le['id']}] you told yourself: {le['text']}")
        state = [
            self.app.life.core_line() if getattr(self.app, "life", None) else "",
            self.app.feelings.mood_words() if getattr(self.app, "feelings", None) else "",
            self.app.body.note() if getattr(self.app, "body", None) and self.cfg.get("BODY") else "",
            self.app.routine.note() if getattr(self.app, "routine", None) else "",
        ]
        state = [s for s in state if s]
        if self.data.get("narrative"):
            state.insert(0, "where your head was at: " + self.data["narrative"])
        head = f"right now: {datetime.now().strftime('%A %H:%M')}" + (" · " + " · ".join(state) if state else "")
        return head + "\n" + "\n".join(lines), refs

    def _her_lines(self, since):
        chatlog = getattr(self.app, "chatlog", None)
        db = getattr(chatlog, "db", None)
        if db is None or not getattr(chatlog, "on", False):
            return []
        rows = db.execute(
            "SELECT t, text FROM messages WHERE mine = 1 AND t >= ? ORDER BY t DESC LIMIT ?", (since, HER_LINES_IN)
        ).fetchall()
        return list(reversed(rows))

    def _with_person(self, uid, since):
        chatlog = getattr(self.app, "chatlog", None)
        db = getattr(chatlog, "db", None)
        if db is None or not getattr(chatlog, "on", False):
            return []
        rows = db.execute(
            "SELECT name, text, t, mine FROM messages WHERE t >= ? AND (author = ? OR (mine = 1 AND channel IN "
            "(SELECT DISTINCT channel FROM messages WHERE author = ? AND t >= ?))) ORDER BY t DESC LIMIT ?",
            (since, int(uid), int(uid), since, CHAT_WITH_PERSON),
        ).fetchall()
        return list(reversed(rows))

    def _people_since(self, since):
        out = []
        memory = self.memory
        for uid, d in memory.people.items():
            if memory.frozen(d) or memory.opted_out(int(uid)):
                continue
            last = max((float(e.get("u") or e.get("t") or 0) for e in d.get("episodes") or []), default=0)
            if last >= since:
                out.append((last, uid, d.get("name") or "someone"))
        out.sort(reverse=True)
        return [(uid, name) for _, uid, name in out]

    def ok(self, text, minors=False):
        text = str(text or "").strip()
        if not text or guard.internal(text) or NOT_HER.search(text):
            return False
        identity = getattr(self.app, "identity", None)
        if identity is not None and identity.wrong(text):
            return False
        if self.app.blacklist.found(text):
            return False
        return not (minors and (explicit(text) or FLIRT.search(text) or ROMANCE.search(text)))

    def _evidence(self, values, refs):
        return [r for r in ids_in(values) if r in refs]

    def _minor_names(self, names):
        ages = getattr(self.app, "ages", None)
        if ages is None:
            return False
        for name in names or []:
            uid, _ = self.memory.find_person(str(name))
            if uid is not None and ages.is_minor(int(uid)):
                return True
        return False

    async def _reflect(self, material, refs, now):
        journal_due = not self.data["journal"] or self.data["journal"][-1].get("day") != time.strftime("%Y-%m-%d")
        task = say("mind.reflect", material=material, journal=("\n" + wording("mind.journal")) if journal_due else "")
        data = await self.app.helper.ask_json(self._system(), task, REFLECT_SCHEMA, REFLECT_TOKENS, think=True)
        if not isinstance(data, dict):
            log.info("her reflection came back empty")
            return []
        changes = []
        for item in data.get("insights") or []:
            about = [str(a) for a in item.get("about") or [] if str(a).strip()]
            kind = item.get("kind") if item.get("kind") in KINDS else ("people" if about else "self")
            changes += self._add_thought(item.get("text"), kind, about, item.get("evidence"), refs, now)
        for item in data.get("musings") or []:
            changes += self._add_thought(item.get("text"), "musing", [], item.get("evidence"), refs, now, need=False)
        for item in data.get("lessons") or []:
            changes += self._add_lesson(item, refs, now)
        changes += self._goals(data.get("goals") or {}, refs, now)
        diary = cut(str(data.get("diary") or "").strip(), 600)
        if journal_due and diary and self.ok(diary):
            self.data["journal"].append({"day": time.strftime("%Y-%m-%d"), "text": diary, "t": now})
            changes.append(f"📓 {cut(diary, 120)}")
        return changes

    def _add_thought(self, text, kind, about, evidence, refs, now, need=True):
        text = cut(str(text or "").strip(), TEXT_MAX)
        ev = self._evidence(evidence, refs)
        if (need and not ev) or not self.ok(text, minors=self._minor_names(about)):
            if text:
                log.debug("dropped a thought (no evidence or not her): %s", text)
            return []
        for t in self.data["thoughts"]:
            if similar(t["text"], text):
                t["weight"] = float(t.get("weight", 1)) + 1
                t["u"] = now
                return []
        tid = self._id("T")
        self.data["thoughts"].append(
            {
                "id": tid,
                "text": text,
                "kind": kind,
                "about": about[:4],
                "evidence": ev,
                "t": now,
                "u": now,
                "weight": 1.0,
            }
        )
        return [f"💭 {tid} {text}"]

    def _add_lesson(self, item, refs, now):
        text = cut(str(item.get("text") or "").strip(), TEXT_MAX)
        about = str(item.get("about") or "").strip()
        ev = self._evidence(item.get("evidence"), refs)
        if not ev or not self.ok(text, minors=self._minor_names([about])):
            return []
        uid = None
        if about:
            uid, _ = self.memory.find_person(about)
        for le in self.data["lessons"]:
            if similar(le["text"], text):
                le["n"] = int(le.get("n", 1)) + 1
                le["u"] = now
                return []
        lid = self._id("L")
        self.data["lessons"].append(
            {
                "id": lid,
                "text": text,
                "about": str(uid) if uid else "",
                "name": about,
                "evidence": ev,
                "t": now,
                "u": now,
            }
        )
        return [f"📝 {lid} {text}" + (f" ({about})" if about else "")]

    def active_goals(self):
        return [g for g in self.data["goals"] if g.get("status") == "active"]

    def _goals(self, ops, refs, now):
        changes = []
        by_id = {g["id"]: g for g in self.data["goals"]}
        for gid in ids_in(ops.get("done")):
            g = by_id.get(gid)
            if g and g.get("status") == "active":
                g.update(status="done", u=now)
                changes.append(f"✓ {gid} {g['text']}")
        for gid in ids_in(ops.get("dropped")):
            g = by_id.get(gid)
            if g and g.get("status") == "active":
                g.update(status="dropped", u=now)
                changes.append(f"✗ {gid} {g['text']}")
        for p in ops.get("progress") or []:
            g = by_id.get(str(p.get("id") or "").strip().upper())
            note = cut(str(p.get("note") or "").strip(), 160)
            if g and g.get("status") == "active" and note and self.ok(note):
                g.update(progress=note, u=now)
                changes.append(f"→ {g['id']} {note}")
        for item in ops.get("new") or []:
            text = cut(str(item.get("text") or "").strip(), 160)
            ev = self._evidence(item.get("evidence"), refs)
            if not ev or not self.ok(text) or len(self.active_goals()) >= GOALS_ACTIVE_MAX:
                continue
            if any(similar(g["text"], text) for g in self.active_goals()):
                continue
            gid = self._id("G")
            why = cut(str(item.get("why") or "").strip(), 160)
            self.data["goals"].append(
                {
                    "id": gid,
                    "text": text,
                    "why": why if self.ok(why) else "",
                    "status": "active",
                    "evidence": ev,
                    "t": now,
                    "u": now,
                }
            )
            changes.append(f"🎯 {gid} {text}")
        return changes

    def _known(self, d):
        bits = []
        for key in ("portrait", "bond", "talk_style"):
            if d.get(key):
                bits.append(cut(str(d[key]), 300))
        facts = sorted(d.get("facts") or [], key=lambda f: -float(f.get("u") or f.get("t") or 0))
        bits += [f"- {f['text']}" for f in facts[:PERSON_FACTS]]
        return "\n".join(bits) or "(not much yet)"

    async def _think_about(self, uid, name, since, now):
        d = self.memory.people.get(str(uid))
        if d is None:
            return []
        rows = self._with_person(uid, max(since - DAY, now - 3 * DAY))
        refs, chat = {}, []
        for i, (who, text, t, mine) in enumerate(rows, 1):
            ref = f"C{i}"
            refs[ref] = {"t": t}
            speaker = "you" if mine else (who or name)
            chat.append(f"[{ref}] {speaker}: {cut(text, 220)}")
        if not any(not row[3] for row in rows):
            return []
        read = self.data["reads"].get(str(uid)) or {}
        old = read.get("guesses") or []
        guesses = "\n".join(
            f"[{g['id']}] ({g.get('kind', 'going_on')}, score {g.get('score', 0.5):.1f}) {g['text']}" for g in old
        )
        task = say(
            "mind.person",
            name=name,
            known=self._known(d),
            chat="\n".join(chat),
            guesses=guesses or wording("mind.no_guesses"),
        )
        data = await self.app.helper.ask_json(self._system(), task, PERSON_SCHEMA, PERSON_TOKENS, think=True)
        if not isinstance(data, dict):
            return []
        minor = bool(getattr(self.app, "ages", None) and self.app.ages.is_minor(int(uid)))
        scores = {str(s.get("id") or "").strip().upper(): s.get("score") for s in data.get("scores") or []}
        kept, changes = [], []
        for g in old:
            score = scores.get(g["id"])
            if isinstance(score, (int, float)):
                g["score"] = round(0.5 * float(g.get("score", 0.5)) + 0.5 * max(0.0, min(1.0, float(score))), 2)
            if g.get("score", 0.5) >= DROP_SCORE:
                kept.append(g)
            else:
                changes.append(f"✗ {name}: no longer thinks {g['text']}")
        others = self.memory.names_of_people(skip=uid)
        own = {n.lower() for n in self.memory._names_in(d)} | {name.lower()}
        for item in data.get("guesses") or []:
            text = cut(str(item.get("text") or "").strip(), TEXT_MAX)
            if not self._evidence(item.get("evidence"), refs) or not self.ok(text, minors=minor):
                continue
            first = (WORD.findall(text.lower()) or [""])[0]
            if first in others and first not in own:
                log.debug("dropped a guess about %s that's about someone else: %s", name, text)
                continue
            if any(similar(g["text"], text) for g in kept):
                continue
            kind = item.get("kind") if item.get("kind") in GUESS_KINDS else "going_on"
            kept.append({"id": self._id("H"), "text": text, "kind": kind, "score": 0.5, "t": now})
            changes.append(f"🔎 {name}: {text}")
        kept.sort(key=lambda g: (-g.get("score", 0.5), -g.get("t", 0)))
        approach = cut(str(data.get("approach") or "").strip(), 200)
        read.update(name=name, guesses=kept[:GUESSES_MAX], t=now)
        if approach and self.ok(approach, minors=minor):
            read["approach"] = approach
        self.data["reads"][str(uid)] = read
        return changes

    async def _narrate(self, now):
        thoughts = "\n".join(f"- {t['text']}" for t in self.top_thoughts(8, now)) or "-"
        goals = (
            "\n".join(
                f"- {g['text']}" + (f" ({g['progress']})" if g.get("progress") else "") for g in self.active_goals()
            )
            or "-"
        )
        lessons = "\n".join(f"- {le['text']}" for le in self.data["lessons"][-5:]) or "-"
        mood = (self.app.feelings.mood_words() if getattr(self.app, "feelings", None) else "") or "normal"
        task = say(
            "mind.narrate",
            narrative=self.data.get("narrative") or "(nothing yet)",
            thoughts=thoughts,
            goals=goals,
            lessons=lessons,
            mood=mood,
        )
        data = await self.app.helper.ask_json(self._system(), task, NARRATE_SCHEMA, NARRATE_TOKENS, think=False)
        if not isinstance(data, dict):
            return []
        narrative = cut(str(data.get("narrative") or "").strip(), NARRATIVE_MAX)
        headline = cut(str(data.get("headline") or "").strip(), HEADLINE_MAX)
        tone = cut(str(data.get("tone") or "").strip(), TONE_MAX)
        if not (narrative and headline and self.ok(narrative) and self.ok(headline)):
            return []
        self.data.update(narrative=narrative, headline=headline, tone=tone if self.ok(tone) else "", narrative_t=now)
        return [f"🌀 {headline}"]

    def weight(self, t, now=None):
        now = now or time.time()
        age = (now - float(t.get("u") or t.get("t") or now)) / DAY
        return float(t.get("weight", 1)) * 0.5 ** (age / DECAY_DAYS)

    def top_thoughts(self, n, now=None):
        return sorted(self.data["thoughts"], key=lambda t: -self.weight(t, now))[:n]

    def _tidy(self, now):
        self.data["thoughts"] = self.top_thoughts(THOUGHTS_MAX, now)
        self.data["lessons"] = sorted(self.data["lessons"], key=lambda le: -float(le.get("u") or le.get("t") or 0))[
            :LESSONS_MAX
        ]
        self.data["lessons"].sort(key=lambda le: float(le.get("t") or 0))
        goals = self.data["goals"]
        active = [g for g in goals if g.get("status") == "active"]
        rest = sorted([g for g in goals if g.get("status") != "active"], key=lambda g: -float(g.get("u") or 0))
        self.data["goals"] = active + rest[: max(0, GOALS_KEPT - len(active))]
        self.data["journal"] = self.data["journal"][-JOURNAL_MAX:]
        reads = self.data["reads"]
        if len(reads) > READS_MAX:
            keep = sorted(reads, key=lambda k: -float(reads[k].get("t") or 0))[:READS_MAX]
            self.data["reads"] = {k: reads[k] for k in keep}

    def headline_note(self):
        headline = self.data.get("headline")
        if not (self.on and headline):
            return ""
        tone = self.data.get("tone")
        return (
            say("mind.on_your_mind", headline=headline, tone=tone)
            if tone
            else say("mind.on_your_mind_plain", headline=headline)
        )

    def note_for(self, user, said="", minors=False):
        if not (self.on and self.cfg.MIND_IN_REPLIES):
            return ""
        parts = []
        head = self.headline_note()
        if head:
            parts.append(head)
        uid = str(getattr(user, "id", "") or "")
        name = self.messages.call(user) if user is not None else ""
        read = self.data["reads"].get(uid) if uid else None
        if read and read.get("guesses"):
            best = read["guesses"][0]
            if self.ok(best["text"], minors=minors):
                parts.append(say("mind.your_read", name=name, guess=best["text"]))
            if read.get("approach") and self.ok(read["approach"], minors=minors):
                parts.append(say("mind.approach", approach=read["approach"]))
        lessons = [le for le in self.data["lessons"] if le.get("about") == uid] if uid else []
        if lessons:
            parts.append(say("mind.lesson", name=name, lesson=lessons[-1]["text"]))
        heard = words_of(said)
        if heard:
            goal = max(self.active_goals(), key=lambda g: len(heard & words_of(g["text"])), default=None)
            if goal is not None and len(heard & words_of(goal["text"])) >= 1:
                parts.append(say("mind.goal", goal=goal["text"]))
            thoughts = [t for t in self.top_thoughts(12) if len(heard & words_of(t["text"])) >= 2]
            for t in thoughts[:NOTE_THOUGHTS]:
                if self.ok(t["text"], minors=minors):
                    parts.append(say("mind.thought", thought=t["text"]))
            general = [le for le in self.data["lessons"] if not le.get("about") and heard & words_of(le["text"])]
            if general and not lessons:
                parts.append(say("mind.lesson_general", lesson=general[-1]["text"]))
        return " ".join(parts)

    def thoughts_mood(self, mood):
        headline = self.data.get("headline")
        if not (self.on and headline):
            return mood
        return say("mind.thoughts_mood", mood=mood, headline=headline)

    def forget(self, what):
        what = str(what or "").strip().upper()
        if what == "ALL":
            self.data = self._fresh()
            self.save()
            return ["her mind is a blank slate again"]
        gone = []
        for key in ("thoughts", "goals", "lessons", "journal"):
            kept = [x for x in self.data[key] if str(x.get("id", "")).upper() != what]
            if len(kept) != len(self.data[key]):
                gone.append(f"forgot {what}")
            self.data[key] = kept
        for uid, read in list(self.data["reads"].items()):
            if uid == what.lower() or str(read.get("name", "")).upper() == what:
                self.data["reads"].pop(uid)
                gone.append(f"forgot her read on {read.get('name')}")
                continue
            guesses = [g for g in read.get("guesses") or [] if g["id"].upper() != what]
            if len(guesses) != len(read.get("guesses") or []):
                read["guesses"] = guesses
                gone.append(f"forgot {what}")
        if gone:
            self.save()
        return gone or [f"nothing called {what} in her mind"]

    def view(self):
        d, now = self.data, time.time()
        reads = sorted(d["reads"].values(), key=lambda r: -float(r.get("t") or 0))[:8]
        return {
            "on": self.on,
            "headline": d.get("headline") or "",
            "tone": d.get("tone") or "",
            "narrative": d.get("narrative") or "",
            "last": d.get("last") or 0,
            "cycles": d.get("cycles") or 0,
            "salience": d.get("salience") or 0,
            "threshold": self.cfg.MIND_SALIENCE,
            "goals": [g for g in d["goals"] if g.get("status") == "active"]
            + sorted([g for g in d["goals"] if g.get("status") != "active"], key=lambda g: -float(g.get("u") or 0))[:5],
            "thoughts": [{**t, "w": round(self.weight(t, now), 2)} for t in self.top_thoughts(10, now)],
            "lessons": d["lessons"][-8:],
            "reads": [
                {
                    "name": r.get("name"),
                    "guesses": r.get("guesses") or [],
                    "approach": r.get("approach") or "",
                    "t": r.get("t"),
                }
                for r in reads
            ],
            "journal": d["journal"][-3:],
        }

    def report(self):
        d = self.data
        now = time.time()
        lines = [
            f"**her mind** {'on' if self.on else 'off'} · {d.get('cycles', 0)} times thought over"
            + (f", last {said_ago(d['last'], now)}" if d.get("last") else "")
            + f" · {d.get('salience', 0):g}/{self.cfg.MIND_SALIENCE} until the next"
        ]
        if d.get("headline"):
            lines.append(f"**on her mind** {d['headline']}" + (f" ({d['tone']})" if d.get("tone") else ""))
        if d.get("narrative"):
            lines.append(f"-# {d['narrative']}")
        for g in self.active_goals():
            lines.append(f"`{g['id']}` 🎯 {g['text']}" + (f" · {g['progress']}" if g.get("progress") else ""))
        for t in self.top_thoughts(6, now):
            lines.append(f"`{t['id']}` {'🌙' if t.get('kind') == 'musing' else '💭'} {t['text']}")
        for le in d["lessons"][-4:]:
            lines.append(f"`{le['id']}` 📝 {le['text']}" + (f" ({le['name']})" if le.get("name") else ""))
        if d["journal"]:
            j = d["journal"][-1]
            lines.append(f"📓 {j['day']}: {j['text']}")
        return ["\n".join(lines)]
