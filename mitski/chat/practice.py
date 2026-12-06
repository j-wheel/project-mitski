import json
import random
import time

from mitski.chat import guard
from mitski.chat.messages import short_name
from mitski.core import logs
from mitski.core.component import Component
from mitski.core.storage import JsonFile
from mitski.core.text import cut
from mitski.core.texts import say, wording
from mitski.llm import gpu

log = logs.get("practice")

CHAT_CHARS = 2500
CHECKLIST_TOKENS = 220
SAME_CHANNEL = 0
MARGIN = 0.2
WORST_AT_MOST = 0.75
KEPT_DONE = 20000


def her_lines(app, text, channel_id=SAME_CHANNEL):
    return [ln for ln in app.drafts.tidy(text, channel_id) if not guard.gibberish(ln)]


def chats_from(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            messages = row.get("messages") or []
            system = messages[0]["content"] if messages and messages[0]["role"] == "system" else ""
            turns = [[m["role"], m["content"]] for m in messages if m["role"] != "system"]
            last = max((i for i, (role, _) in enumerate(turns) if role == "assistant"), default=-1)
            if last < 1 or turns[last - 1][0] != "user" or not turns[last][1].strip():
                continue
            out.append(
                {
                    "id": n,
                    "system": system,
                    "turns": turns[:last],
                    "notes": row.get("notes"),
                    "real": turns[last][1].strip(),
                }
            )
    return out


def checklist_schema():
    keys = list(wording("practice.good")) + list(wording("practice.bad"))
    return {
        "type": "object",
        "properties": {k: {"type": "boolean"} for k in keys},
        "required": keys,
        "additionalProperties": False,
    }


def human_score(answers):
    good, bad = wording("practice.good"), wording("practice.bad")
    if not isinstance(answers, dict) or not all(k in answers for k in [*good, *bad]):
        return None
    hits = sum(bool(answers[k]) for k in good) + sum(not answers[k] for k in bad)
    return hits / (len(good) + len(bad))


class Practice(Component):
    def __init__(self, app):
        super().__init__(app)
        self.source = app.cfg.paths.style_file("train.jsonl")
        self.file = JsonFile(app.cfg.paths.style_file("practice.json"), {"done": [], "day": "", "today": 0, "pairs": 0})
        self.data = None
        self.chats = None

    @property
    def on(self):
        return bool(self.cfg.PRACTICE and self.cfg.PREFERENCE_LOG) and self.source.exists()

    def _state(self):
        if self.data is None:
            self.data = self.file.load()
        today = time.strftime("%Y-%m-%d")
        if self.data.get("day") != today:
            self.data["day"], self.data["today"] = today, 0
        return self.data

    def wants(self):
        return self.on and self._state()["today"] < int(self.cfg.PRACTICE_PER_DAY)

    def left_today(self):
        return max(0, int(self.cfg.PRACTICE_PER_DAY) - self._state()["today"])

    def problem(self):
        if not self.cfg.PREFERENCE_LOG:
            return "PREFERENCE_LOG is off, so nothing she learns would be kept"
        if not self.source.exists():
            return f"no {self.source.name} to practise on (python -m training.prep_data makes it)"
        return None

    def _pick(self, rng):
        if self.chats is None:
            self.chats = chats_from(self.source)
        done = set(self._state()["done"])
        left = [c for c in self.chats if c["id"] not in done]
        if not left:
            self._state()["done"] = []
            left = self.chats
        return rng.choice(left) if left else None

    @gpu.as_job("practice")
    async def practise(self, rng=None):
        rng = rng or random.Random()
        gpu.background()
        state = self._state()
        chat = self._pick(rng)
        if chat is None:
            return None
        state["done"] = (state["done"] + [chat["id"]])[-KEPT_DONE:]
        state["today"] += 1
        prompt = self.llm.fmt.chat(chat["system"], chat["turns"], chat["notes"])
        tries = []
        background = not gpu.FORCED.get()
        for _ in range(max(1, int(self.cfg.PRACTICE_REPLIES))):
            text = await self.llm.generate(prompt, background=background, cache_key="practice")
            reply = "\n".join(her_lines(self.app, text)).strip()
            if reply and reply.lower() != chat["real"].lower() and reply not in tries:
                tries.append(reply)
        real = await self.score(chat, chat["real"])
        scored = [(s, t) for t in tries if (s := await self.score(chat, t)) is not None]
        self.file.save(state)
        if real is None or not scored:
            return None
        worst, rejected = min(scored)
        if worst > WORST_AT_MOST or real - worst < MARGIN:
            log.debug("practice on chat %s: nothing to learn (real %.2f, worst %.2f)", chat["id"], real, worst)
            return None
        row = {
            "t": round(time.time()),
            "kind": "practice",
            "source": "practice",
            "system": chat["system"],
            "turns": chat["turns"],
            "notes": chat["notes"],
            "rejected": rejected,
            "chosen": chat["real"],
            "scores": {"chosen": round(real, 2), "rejected": round(worst, 2)},
        }
        if not self.app.preferences.add(row):
            return None
        state["pairs"] += 1
        self.file.save(state)
        log.info("practised: %r (%.2f) beats her %r (%.2f)", cut(chat["real"], 50), real, cut(rejected, 50), worst)
        return row

    async def score(self, chat, reply):
        her = short_name(self.me) if self.me else "her"
        lines = []
        for role, text in chat["turns"]:
            lines.append(f"{her}: {text}" if role == "assistant" else text)
        shown = "\n".join(lines)[-CHAT_CHARS:]
        questions = "\n".join(f"{k}: {q}" for part in ("good", "bad") for k, q in wording(f"practice.{part}").items())
        task = say("practice.task", chat=shown, her=her, reply=reply, questions=questions)
        answers = await self.app.helper.ask_json(wording("practice.system"), task, checklist_schema(), CHECKLIST_TOKENS)
        return human_score(answers)

    def report(self):
        if not self.cfg.PRACTICE:
            return "practice: off"
        if not self.source.exists():
            return f"practice: no {self.source.name} to practise on"
        s = self._state()
        last = getattr(self.app.maintenance, "last_practice", "")
        return (
            f"practice: {s['today']} chats today (at most {self.cfg.PRACTICE_PER_DAY}), {s['pairs']} pairs kept so far"
            + (f", last !practice: {last}" if last else "")
        )
