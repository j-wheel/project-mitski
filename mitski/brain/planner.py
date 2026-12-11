import asyncio
import random
import re
from dataclasses import dataclass, field, replace

from mitski.brain import prompts
from mitski.brain.answers import clean_brief
from mitski.brain.calc import calc
from mitski.chat.messages import short_name
from mitski.core import logs, voice
from mitski.core.collections import BoundedDict
from mitski.core.component import Component
from mitski.core.text import cut, words_only
from mitski.core.texts import fill, say, wording
from mitski.llm import gpu
from mitski.reminders.timing import HINT as REMINDER_HINT

log = logs.get("brain")

ASKED_TO_SEARCH = re.compile(r"\b(google|search|look (it|that|this|them|him|her) up|look up|check online|wiki)\b", re.I)
CURRENT_STUFF = re.compile(
    r"\b(latest|newest|news|patch|patch notes|update|release date|released|come out|coming out|"
    r"trailer|announced|who won|winner|standings|price|prices|cost|tickets|on tour|new season|"
    r"new album|new episode)\b",
    re.I,
)
TRIVIAL = re.compile(r"^\W*(?:\w+\W*){0,3}$")
PICTURE_WORD = re.compile(r"\b(?:pics?|pictures?|photos?|images?|memes?|gifs?|fanart|wallpapers?)\b", re.I)
PICTURE_ASK = re.compile(
    PICTURE_WORD.pattern + r"|\b(?:post|send|drop)\s+(?:it|that|one|them|more)\b|\banother\s+one\b|\bone\s+more\b",
    re.I,
)
PICTURE_REQUEST = re.compile(
    r"\b(?:(?:can|could|would|will)\s+(?:you|u|ya)|pls|plz|please|find|send|post|drop|show|look\s+(?:for|up)|"
    r"get\s+(?:me|us)|give\s+(?:me|us)|gimme|lemme\s+see|let\s+me\s+see|wanna\s+see|want\s+to\s+see|"
    r"need\s+(?:a|an|some|the))\b",
    re.I,
)
PICTURE_FILLER = re.compile(
    r"\b(?:(?:can|could|would|will)\s+(?:you|u|ya)|pls|plz|please|find|look\s+(?:for|up)|search(?:\s+for)?|"
    r"google|get|show|send|post|drop|give|me|us|a|an|the|some|of|it|and|that|this|one|them|again|real\s+quick|"
    r"rn|for|pics?|pictures?|photos?|images?|hey|yo|ok|okay|another|more|different|new|other|else|do|does|did|"
    r"you|u|ya|remember|how|what|whats|looks?|like|know|if|have|has|got|is|was|which|kinda|actually|literally|just|"
    r"also|maybe|ur|your|yours|there|here|ever|already|still|to|in|on|at|with|i|im|i'm|we|guys|asking|ask|asked|"
    r"want|wanted|wanna|need|lemme|let|see)\b|[?!.,]+",
    re.I,
)
PICTURE_MIN_CHARS = 3
PICTURE_MAX_WORDS = 7
PICTURE_MAX_CHARS = 60
PICTURE_WORDS = {
    "type": "object",
    "properties": {"search": {"type": "string", "maxLength": PICTURE_MAX_CHARS}},
    "required": ["search"],
    "additionalProperties": False,
}
SELF_PIC = re.compile(
    r"\b(?:(?:pics?|pictures?|photos?|selfies?|images?)\s+of\s+(?:you|u|urself|yourself|ur\s*face|your\s+face)|"
    r"selfies?|(?:your|ur)\s+face|what\s+(?:do\s+)?(?:you|u)\s+look\s+like|face\s*reveal|show\s+(?:us\s+|me\s+)?"
    r"(?:yourself|urself|ur\s*face|your\s+face))\b",
    re.I,
)
QUIET_TYPES = {"comfort", "no_reply"}

WORTH = re.compile(
    r"\?|\b(what|whats|what's|who|whos|who's|when|where|which|why|how|is it|are there|does|do you know|can you|could you|"
    r"tell me|explain|describe|look at|see this|check this|thoughts|opinion|rate|google|search|look (it |that )?up|"
    r"weather|temperature|forecast|rain|snow|time is it|what time|calculate|solve|math|translate|meaning|means|"
    r"news|latest|update|patch|release|score|won|price|cost|recommend|remind|reminder|show me|"
    r"(?:post|send|find|drop|make)\s+(?:me\s+|us\s+)?(?:a|an|some|the|ur|your)?\s*"
    r"(?:pics?|pictures?|photos?|images?|memes?|gifs?|fanart)|(?:post|send|drop)\s+(?:it|that|one|them)|"
    r"look\s+(?:for|it\s+up)|find\s+(?:it|that|one|me|the|a|some)|can\s+u|could\s+u|can\s+ya|pls\s+find|"
    r"another\s+one|one\s+more|"
    r"pics?|pictures?|photos?|images?|memes?|gifs?|fanart)\b|\d\s*[-+*/x^]\s*\d",
    re.I,
)


@dataclass
class Thought:
    notes: list = field(default_factory=list)
    to_her: str | None = "her"
    reply_type: str = ""
    brief: str = ""
    wants: str = ""
    actions: dict = field(default_factory=dict)
    checked: bool = False
    topics: list | None = None
    length: str = "short"
    ask: str = "none"
    mood: str = "neutral"
    subtext: str = ""
    move: str = ""
    follow_up: str = ""
    situation: str = ""

    def __post_init__(self):
        self.notes = [n for n in self.notes if n]
        self.actions = self.actions or {}

    @property
    def wants_answer(self):
        return self.reply_type in prompts.ANSWERY and bool(self.brief)

    def without_plan(self):
        return replace(self, brief="", wants="", move="", follow_up="")


@dataclass(frozen=True)
class Read:
    wants: str = ""
    mood: str = "neutral"
    subtext: str = ""
    move: str = ""
    follow_up: str = ""
    situation: str = ""


@dataclass
class Question:
    target: object
    msgs: list
    channel: object
    her: str
    name: str
    newest: str
    parts: list
    several: bool
    remind: bool
    explicit: bool
    to_her: str | None
    recent: str
    about: str
    knows: str = ""


def _names_pattern(names):
    names = [n for n in dict.fromkeys(str(n).strip() for n in names) if n]
    return "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))


def search_query(text, her, names=()):
    own = _names_pattern([her, *names])
    query = re.sub(
        r"@\S+|\b(?:" + (own + "|" if own else "") + r"google|search|look (?:it|that|this) up|look up|"
        r"(?:can|could|will|would) (?:you|u|ya)|pls|plz|please|hey|yo|for me)\b|[?!]+",
        " ",
        text,
        flags=re.I,
    )
    return words_only(re.sub(r"\s+", " ", query).strip(" ,."), 100)


def asks_for_picture(text):
    return bool(PICTURE_WORD.search(text) and PICTURE_REQUEST.search(text))


def picture_query(text, names=()):
    own = _names_pattern(names)
    query = re.sub(r"@\S+|<@!?\d+>" + (r"|\b(?:" + own + r")\b" if own else ""), " ", text, flags=re.I)
    words = re.sub(r"\s+", " ", PICTURE_FILLER.sub(" ", query)).strip(" ,.'\"").split()
    return words_only(" ".join(words[:PICTURE_MAX_WORDS]), PICTURE_MAX_CHARS)


class Brain(Component):
    def __init__(self, app):
        super().__init__(app)
        self.done = BoundedDict(500)
        self.thinking = {}

    @property
    def enabled(self):
        return self.cfg.THINKING

    @property
    def always(self):
        return self.cfg.THINK_ALWAYS

    def worth_it(self, mode, target, explicit=True, said=None):
        if not self.enabled or target is None:
            return False
        if not explicit:
            return True
        text = said or self.messages.text(target)
        if "?" not in text and TRIVIAL.match(text) and not WORTH.search(text):
            return False
        if self.always and mode in ("direct", "dm"):
            return True
        return bool(WORTH.search(text)) and (mode in ("direct", "dm") or "?" in text)

    async def think(
        self,
        mode,
        target,
        msgs,
        explicit=True,
        channel=None,
        to_her=None,
        said=None,
        parts=None,
    ):
        if not self.worth_it(mode, target, explicit, said):
            return Thought()
        if target.id in self.done:
            return self.done[target.id]
        running = self.thinking.get(target.id)
        if running is not None:
            try:
                return await asyncio.shield(running)
            except Exception:
                log.debug("the early plan for %s failed, planning again", target.id)
        newest = said or self.messages.text(target)
        life = await self.app.life.relevant(newest, asked=voice.asked_about_her(newest))
        q = self._question(target, msgs, channel, explicit, to_her, said, parts, life)
        task = asyncio.ensure_future(self._plan(q))
        self.thinking[target.id] = task
        try:
            thought = await asyncio.shield(task)
        finally:
            if self.thinking.get(target.id) is task:
                self.thinking.pop(target.id, None)
        self.done[target.id] = thought
        return thought

    def _question(self, target, msgs, channel, explicit, to_her, said, parts, life=()):
        newest = said or self.messages.text(target)
        return Question(
            target=target,
            msgs=list(msgs),
            channel=channel,
            her=short_name(self.me),
            name=self.memory.call_name(target.author) or short_name(target.author),
            newest=newest,
            parts=[p for p in (parts or []) if p],
            several=bool(said) and said != self.messages.text(target),
            remind=bool(REMINDER_HINT.search(newest)),
            explicit=explicit,
            to_her=to_her,
            recent=self._recent_chat(msgs),
            about=self._replying_to(target),
            knows="\n".join(x for x in (self._knows(target.author, newest), self.app.life.note(life)) if x),
        )

    def _knows(self, user, said):
        memory, feelings = self.memory, getattr(self.app, "feelings", None)
        name = memory.call_name(user) or short_name(user)
        out = []
        d = memory.get(user.id) if memory.enabled else None
        if d:
            bits = [memory.slot_summary(d)]
            bits += [f["text"] for f in memory.pick_facts(d, said, 4)]
            plans = sorted((f for f in d["facts"] if f.get("cat") == "plans"), key=lambda f: -f.get("t", 0))[:2]
            bits += [f["text"] + (f" ({f['when']})" if f.get("when") else "") for f in plans]
            bits = [b for b in bits if b]
            if bits:
                out.append((say("thinking.knows_about", name=name) + " ") + "; ".join(bits) + ".")
            if d.get("portrait"):
                out.append(say("thinking.who_they_are", name=name, portrait=cut(d["portrait"], 240)))
            feel = feelings.summary(d, user.id) if feelings is not None else ""
            if feel:
                out.append(say("thinking.how_you_feel", name=name, feel=feel))
            last = memory._last_episodes(d, 1)
            if last:
                out.append(say("thinking.last_time", summary=cut(last[-1]["summary"], 200)))
        mood = feelings.mood_words() if feelings is not None else ""
        if mood:
            out.append(wording("thinking.your_mood") + " " + mood)
        return "\n".join(out)

    def _who_is(self, user):
        return short_name(self.me) if user.id == self.me.id else (self.memory.call_name(user) or short_name(user))

    def _recent_chat(self, msgs):
        by_id = {m.id: m for m in msgs}
        return "\n".join(self._line_for(m, by_id) for m in list(msgs)[-12:])

    def _line_for(self, m, by_id):
        ref = getattr(m, "reference", None)
        parent = by_id.get(ref.message_id) if ref and getattr(ref, "message_id", None) else None
        if parent is None and ref is not None and hasattr(getattr(ref, "resolved", None), "author"):
            parent = ref.resolved
        to = ""
        if parent is not None and parent.author.id != m.author.id:
            to = " " + say("thinking.replying_to", name=self._who_is(parent.author))
        elif m.author.id == self.me.id and self.state.addressed.get(m.id):
            who = self.messages.name_of_id(self.state.addressed[m.id])
            to = (" " + say("chat.marked_to", name=who)) if who else ""
        return f"{self._who_is(m.author)}{to}: {cut(self.messages.text(m), 220)}"

    def _replying_to(self, target):
        ref = target.reference.resolved if getattr(target, "reference", None) else None
        if ref is None or not hasattr(ref, "author"):
            return ""
        who = (
            "her" if ref.author.id == self.me.id else f"{self.memory.call_name(ref.author) or short_name(ref.author)}'s"
        )
        return "\n" + say("thinking.discord_reply", whose=who, message=cut(self.messages.text(ref), 200))

    def _in_her_voice(self, q, brief):
        names = self.messages.own_names()
        others = {self.messages.call(m.author) for m in q.msgs if m.author.id != self.me.id}
        she_too = voice.opens_with_she(brief) and voice.asked_about_her(q.newest, others)
        return voice.to_first_person(brief, names, she_too=she_too)

    def _tools(self, channel):
        return prompts.available_tools(
            search=bool(self.app.search.provider),
            weather=self.cfg.WEATHER,
            vision=self.app.vision.active,
            history=bool(channel),
            picture=self.app.images.able(channel),
        )

    @gpu.as_job("planner")
    async def _plan(self, q):
        tools = self._tools(q.channel)
        system, user, schema, budget = prompts.plan_request(q, tools, self.app.clock.now())
        plan = await self.app.helper.ask_json(system, user, schema, budget)
        if not plan:
            return Thought()
        to_her = q.to_her or (
            plan.get("to_her") if plan.get("to_her") in ("her", "someone_else", "everyone") else "her"
        )
        reply_type = plan.get("reply_type") if plan.get("reply_type") in prompts.REPLY_TYPES else "other"
        length = plan.get("length") if plan.get("length") in prompts.LENGTHS else "short"
        ask = plan.get("ask") if plan.get("ask") in prompts.ASKS else "none"
        own = self.messages.own_names()
        wants = voice.to_you(cut(str(plan.get("wants") or "").strip(), 160), own)
        mood = plan.get("mood") if plan.get("mood") in prompts.MOODS else "neutral"
        subtext = voice.to_you(cut(str(plan.get("subtext") or "").strip(), 160), own)
        situation = voice.to_you(cut(str(plan.get("situation") or "").strip(), 240), own)
        move = voice.to_you(cut(str(plan.get("move") or "").strip(), 180), own)
        follow_up = cut(str(plan.get("follow_up") or "").strip(), 120)
        answer = cut(str(plan.get("answer") or "").strip(), prompts.BRIEF_MAX)
        if not q.explicit and to_her == "someone_else":
            log.info("%s: not for her (%s)", q.name, wants or "talking to someone else")
            return Thought(to_her=to_her, reply_type=reply_type, wants=wants, mood=mood)
        steps, picture_notes = await self._with_picture(q, tools, self._steps(plan, tools), plan, reply_type)
        if not asks_for_picture(q.newest) and self._should_search(q, tools, steps, reply_type):
            query = search_query(q.newest, q.her, self.messages.own_names())
            if len(query) >= 3:
                steps.append({"tool": "search", "input": query})
                answer = ""
        skipped = self._skips_lookup(q, ask, steps)
        if skipped:
            steps = [s for s in steps if s["tool"] != "search"]
            log.info("%s: she could google it but doesn't bother this time", q.name)
        results = await asyncio.gather(
            *(self.run(s["tool"], str(s["input"]).strip(), q.target, q.msgs, q.name, q.channel) for s in steps),
            return_exceptions=True,
        )
        checked = [r for r in results if isinstance(r, str) and r]
        failed = [s["tool"] for s, r in zip(steps, results, strict=True) if not (isinstance(r, str) and r)]
        brief = clean_brief(answer)
        if checked and reply_type in prompts.ANSWERY:
            out = await self.app.helper.ask_json(*prompts.brief_request(q, checked, answer))
            brief = clean_brief((out or {}).get("say")) or brief
        brief = self._in_her_voice(q, brief) if reply_type in prompts.PLANNED else ""
        read = Read(wants, mood, subtext, move, follow_up, situation)
        notes = self._notes(q, to_her, reply_type, read, brief, checked, failed) + picture_notes
        if skipped and not brief and not checked:
            notes.append(prompts.SKIPPED_LOOKUP_NOTE)
        actions = self._actions(q, plan)
        label = [reply_type] + (["longer"] if length == "longer" else []) + ([f"{ask} ask"] if ask != "none" else [])
        await self._report(
            q,
            plan,
            to_her,
            ", ".join(label + (["didn't google"] if skipped else [])),
            read,
            brief,
            steps,
            checked,
            actions,
        )
        return Thought(
            notes,
            to_her,
            reply_type,
            brief,
            wants,
            actions,
            checked=bool(checked),
            topics=self._topics(q, plan),
            length=length,
            ask=ask,
            mood=mood,
            subtext=subtext,
            move=move,
            follow_up=follow_up,
            situation=situation,
        )

    async def _with_picture(self, q, tools, steps, plan, reply_type):
        asked = asks_for_picture(q.newest)
        if "picture" not in tools:
            if not asked or SELF_PIC.search(q.newest):
                return steps, []
            log.info(
                "%s asked for a picture, but she can't post one here: %s",
                q.name,
                self.app.images.why_not(q.channel) or "pictures are off",
            )
            return [s for s in steps if s["tool"] != "search"], [wording("thinking.cant_post_pictures")]
        if SELF_PIC.search(q.newest):
            return [s for s in steps if s["tool"] != "picture"], [wording("thinking.no_self_pics")]
        source, query, again = self._picture_wanted(q) if asked or PICTURE_ASK.search(q.newest) else ("", "", False)
        if not (asked or again):
            return self._maybe_show(q, steps, plan, reply_type), []
        wanted = " ".join([q.newest, source, query, *(str(s["input"]) for s in steps if s["tool"] == "picture")])
        blocked = self.app.images.nsfw_blocked(q.channel, wanted)
        if blocked:
            log.info("%s asked for an nsfw picture, not posting it here: %s", q.name, blocked)
            return [s for s in steps if s["tool"] not in ("picture", "search")], [wording("thinking.no_nsfw_here")]
        if not again and random.random() < float(self.cfg.PICTURE_SKIP_CHANCE):
            log.info("%s asked for a picture, she can't be bothered this time", q.name)
            steps = [s for s in steps if s["tool"] not in ("picture", "search")]
            return steps, [wording("thinking.skipped_picture")]
        if any(s["tool"] == "picture" for s in steps):
            return steps, []
        search = next((s for s in steps if s["tool"] == "search"), None)
        if search is not None:
            words = str(search["input"]).strip()
            if len(words.split()) > PICTURE_MAX_WORDS or len(words) > PICTURE_MAX_CHARS:
                text = source or q.newest
                words = await self._search_words(text, query or picture_query(text, self.messages.own_names()))
            if not words:
                return [s for s in steps if s is not search], []
            log.info("%s asked for a picture, looking for %r instead of googling", q.name, words)
            return [{"tool": "picture", "input": words} if s is search else s for s in steps], []
        if not source:
            return steps, []
        query = await self._search_words(source, query)
        if not query:
            return steps, []
        log.info("%s asked for a picture, looking for %r", q.name, query)
        return [*steps[:2], {"tool": "picture", "input": query}], []

    async def _search_words(self, text, fallback):
        got = await self.app.helper.ask_json(
            wording("thinking.picture_words_system"),
            say("thinking.picture_words", text=cut(text, 300)),
            PICTURE_WORDS,
            40,
        )
        words = str((got or {}).get("search") or "").strip(" \"'`.,")
        words = words_only(" ".join(words.split()[:PICTURE_MAX_WORDS]), PICTURE_MAX_CHARS)
        if len(words) >= PICTURE_MIN_CHARS and not SELF_PIC.search(words):
            return words
        return fallback

    def _maybe_show(self, q, steps, plan, reply_type):
        show = cut(str(plan.get("show") or "").strip(" \"'`."), 80)
        if len(show) < PICTURE_MIN_CHARS or reply_type in QUIET_TYPES or len(steps) >= 3:
            return steps
        if any(s["tool"] == "picture" for s in steps) or SELF_PIC.search(show):
            return steps
        if not self.app.images.free_to_offer(q.channel) or random.random() >= float(self.cfg.SHOW_CHANCE):
            return steps
        log.info("%s: she shows them a picture of %r", q.name, show)
        return [*steps, {"tool": "picture", "input": show}]

    def _picture_wanted(self, q):
        names = self.messages.own_names()
        query = picture_query(q.newest, names) if asks_for_picture(q.newest) else ""
        if len(query) >= PICTURE_MIN_CHARS:
            return q.newest, query, False
        author = getattr(getattr(q.target, "author", None), "id", None)
        for m in reversed(list(q.msgs)):
            if m is q.target or getattr(m.author, "id", None) != author:
                continue
            text = self.messages.text(m)
            if asks_for_picture(text):
                query = picture_query(text, names)
                if len(query) >= PICTURE_MIN_CHARS:
                    return text, query, True
        return "", "", False

    def _skips_lookup(self, q, ask, steps):
        if not any(s["tool"] == "search" for s in steps) or ASKED_TO_SEARCH.search(q.newest):
            return False
        return ask in ("none", "quick", "expert") and random.random() < float(self.cfg.SKIP_LOOKUP_CHANCE)

    @staticmethod
    def _steps(plan, tools):
        steps = [
            s
            for s in plan.get("tools") or []
            if isinstance(s, dict) and s.get("tool") in tools and str(s.get("input") or "").strip()
        ]
        return steps[:3]

    @staticmethod
    def _should_search(q, tools, steps, reply_type):
        if "search" not in tools or len(steps) >= 3 or any(s["tool"] in ("search", "picture") for s in steps):
            return False
        text = q.newest
        return bool(ASKED_TO_SEARCH.search(text) or (reply_type == "answer_question" and CURRENT_STUFF.search(text)))

    @staticmethod
    def _notes(q, to_her, reply_type, read, brief, checked, failed):
        notes = [say("thinking.note_situation", situation=read.situation.rstrip("."))] if read.situation else []
        if read.wants:
            notes.append(say("thinking.note_wants", name=q.name, wants=read.wants.rstrip(".")))
        if read.mood not in ("", "neutral"):
            notes.append(say("thinking.note_mood", name=q.name, mood=read.mood))
        if read.subtext:
            notes.append(say("thinking.note_subtext", subtext=read.subtext.rstrip(".")))
        if read.move:
            notes.append(say("thinking.note_move", move=read.move.rstrip(".")))
        if read.follow_up:
            notes.append(say("thinking.note_follow_up", follow_up=read.follow_up))
        notes += checked
        if "picture" in failed:
            notes.append(wording("thinking.no_picture_found"))
        if failed and not checked and reply_type == "answer_question" and not brief:
            notes.append(wording("thinking.couldnt_find_out"))
        if brief and reply_type in prompts.ANSWERY:
            notes.append(fill(prompts.ANSWER_NOTE, brief=brief.rstrip(".")))
        elif brief and reply_type == "story":
            notes.append(fill(prompts.STORY_NOTE, brief=brief.rstrip(".")))
        elif prompts.REPLY_TYPES.get(reply_type):
            notes.append(prompts.REPLY_TYPES[reply_type])
        if to_her == "everyone" and not q.explicit:
            notes.append(say("thinking.said_to_everyone", name=q.name))
        return notes

    @staticmethod
    def _actions(q, plan):
        actions = {}
        r = plan.get("remind") if q.remind else None
        if isinstance(r, dict) and str(r.get("what") or "").strip():
            actions["remind"] = {k: r.get(k) for k in prompts.REMIND["properties"]}
            actions["remind"]["said"] = q.newest
        return actions

    @staticmethod
    def _topics(q, plan):
        if len(q.parts) < 2 or not isinstance(plan.get("topics"), list):
            return None
        return sorted({int(t) for t in plan["topics"] if isinstance(t, int) and 1 <= t <= len(q.parts)}) or None

    async def _report(self, q, plan, to_her, reply_type, read, brief, steps, checked, actions):
        head = f"{reply_type}, to {to_her}" + (f", {read.mood}" if read.mood not in ("", "neutral") else "")
        parts = [
            ", ".join(f"{s['tool']}({s['input']})" for s in steps),
            f"wants: {read.wants}" if read.wants else "",
            f"going on: {read.situation}" if read.situation else "",
            f"under it: {read.subtext}" if read.subtext else "",
            f"going for: {read.move}" if read.move else "",
            f"could ask: {read.follow_up}" if read.follow_up else "",
            f"answer: {brief}" if brief else "",
            f"do: {actions}" if actions else "",
            f"separate things: {plan.get('topics')}" if len(q.parts) >= 2 else "",
        ]
        log.info("%s: %s", q.name, " | ".join([head, *(p for p in parts if p)]))
        if steps or brief:
            self.app.tasks.spawn(
                self.app.relay.post(
                    f"**thought about {q.name}'s message** ({reply_type}, to {to_her})\n"
                    + "".join(f"- {s['tool']}: `{cut(s['input'], 80)}`\n" for s in steps)
                    + "".join(f"> {cut(c, 300)}\n" for c in checked)
                    + (f"**will say:** {brief}" if brief else ""),
                ),
                name="relay-thought",
            )

    async def _picture(self, query, channel):
        found = await self.app.images.find(query, channel, fresh=True)
        if not found:
            return ""
        self.app.images.hold(channel, query, found)
        seen = say("thinking.picture_shows", seen=cut(found["seen"], 200)) if found.get("seen") else ""
        return say("thinking.found_picture", query=query, seen=seen)

    async def run(self, tool, arg, target, msgs, name, channel=None):
        try:
            if tool == "history":
                return await self.app.tools.history(arg, channel, msgs)
            if tool == "search":
                return await self.app.search.answer(arg, self.messages.text(target), name)
            if tool == "picture":
                return await self._picture(arg, channel or target.channel)
            if tool == "weather":
                return await self.app.tools.weather(arg)
            if tool == "time":
                return await self.app.tools.time_in(arg)
            if tool == "calc":
                out = calc(arg)
                return say("thinking.worked_it_out", result=out) if out else ""
            if tool == "look_closer":
                candidates = [target]
                ref = target.reference.resolved if getattr(target, "reference", None) else None
                if ref is not None and hasattr(ref, "attachments"):
                    candidates.append(ref)
                candidates += list(reversed(list(msgs)))
                text = await self.app.vision.detail(candidates, arg or self.messages.text(target))
                return say("thinking.looked_closely", text=text) if text else ""
            if tool == "recall":
                return self.app.tools.recall(arg, skip_id=target.author.id, channel=channel or target.channel)
            if tool == "remember":
                return await self.memory.remember(target.author, arg, channel=channel or target.channel)
        except Exception:
            log.warning("%s(%r) failed", tool, arg, exc_info=True)
        return ""
