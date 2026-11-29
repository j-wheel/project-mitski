import random
import time
from collections import defaultdict, deque

from mitski.chat.messages import short_name
from mitski.chat.turns import looks_unfinished
from mitski.core import logs
from mitski.core.component import Component
from mitski.core.text import cut
from mitski.core.texts import say, wording
from mitski.llm import gpu

log = logs.get("thoughts")

WINDOW = 14
GAP_SEC = 45
KEEP_UNSAID = 3
THOUGHT_TOKENS = 360
# a share of the times the gate says no go to the turn log too, with what happened after, to check the gate
GATE_SKIPS_KEPT = 0.1
# where she stands before she decides, like "Speak or Stay Silent" (arxiv.org/abs/2603.11409): being talked about
# isn't being talked to, and a bystander usually keeps reading
ROLES = ("named", "involved", "bystander", "mentioned")
SCHEMA = {
    "type": "object",
    "properties": {
        "role": {"type": "string", "enum": list(ROLES)},
        "reason": {"type": "string", "maxLength": 160},
        "thought": {"type": "string", "maxLength": 200},
        "target": {"type": "integer", "minimum": 0, "maximum": WINDOW},
        "motivation": {"type": "integer", "minimum": 1, "maximum": 5},
    },
    "required": ["role", "reason", "thought", "target", "motivation"],
    "additionalProperties": False,
}


class InnerThoughts(Component):
    def __init__(self, app):
        super().__init__(app)
        self.heard_since = defaultdict(int)
        self.last_at = {}
        self.unsaid = defaultdict(lambda: deque(maxlen=KEEP_UNSAID))
        self.thinking = set()

    @property
    def on(self):
        return bool(self.cfg.INNER_THOUGHTS)

    def heard(self, msg):
        if self.app.maintenance.paused:
            return
        cid = msg.channel.id
        self.heard_since[cid] += 1
        # a trained gate looks at every message (it's cheap), without one she thinks every THOUGHT_EVERY messages
        gated = self.app.gate.on
        if cid in self.thinking or (not gated and self.heard_since[cid] < self._every()):
            return
        now = time.monotonic()
        if now - self.last_at.get(cid, 0) < GAP_SEC * self.app.ambient.busy_factor(cid):
            return
        if self.llm.breaker.open or not self.app.ambient.may_join(cid):
            return
        if looks_unfinished(msg.content):
            # half a thought: she waits for the rest before thinking about it
            return
        self.thinking.add(cid)
        if not gated:
            self._thinking_now(cid)
        self.app.tasks.spawn(self.consider(msg.channel, gated=gated), name=f"thought-{cid}")

    def _every(self):
        return max(1, int(self.cfg.THOUGHT_EVERY))

    def _thinking_now(self, cid):
        self.heard_since[cid] = 0
        self.last_at[cid] = time.monotonic()

    async def _passes_gate(self, channel, window):
        cid = channel.id
        ok, chance = await self.app.gate.decide(window)
        if ok is None:
            # the gate couldn't read the chat (embedding server or llama-server down): the old rhythm instead
            ok = self.heard_since[cid] >= self._every()
        elif not ok and random.random() < GATE_SKIPS_KEPT:
            self.app.turnlog.decided(channel, window, "", 0, 0, False, gate=round(chance, 3))
        if ok:
            self._thinking_now(cid)
        return ok, chance

    @gpu.as_job("thoughts")
    async def consider(self, channel, gated=False):
        cid = channel.id
        try:
            window = await self._window(channel)
            if not window or window[-1].author.id == self.me.id:
                return
            chance = None
            if gated:
                ok, chance = await self._passes_gate(channel, window)
                if not ok:
                    return
            got = await self.app.helper.ask_json(*self._prompt(window, cid), SCHEMA, THOUGHT_TOKENS)
            if not got:
                return
            thought = cut(str(got.get("thought") or "").strip(), 200)
            motivation = int(got.get("motivation") or 1)
            pick = int(got.get("target") or 0)
            role = got.get("role") if got.get("role") in ROLES else ""
            reason = cut(str(got.get("reason") or "").strip(), 160)
            log.info(
                "#%s: (%d/5, %s) %s", getattr(channel, "name", cid), motivation, role or "?", thought or "(nothing)"
            )
            if not thought:
                return
            joined = motivation >= int(self.cfg.THOUGHT_MIN_MOTIVATION) and self.app.ambient.may_join(cid)
            self.app.turnlog.decided(
                channel, window, thought, motivation, pick, joined, role=role, reason=reason, gate=chance
            )
            if joined:
                target = window[pick - 1] if 1 <= pick <= len(window) else None
                if target is None or target.author.id == self.me.id:
                    target = next((m for m in reversed(window) if m.author.id != self.me.id), window[-1])
                self.unsaid[cid].clear()
                self.app.pipeline.join_in(channel, target, inner=thought, aim=target.id)
            elif motivation >= 3:
                self.unsaid[cid].append(thought)
        except Exception:
            log.warning("thinking about #%s failed", getattr(channel, "name", cid), exc_info=True)
        finally:
            self.thinking.discard(cid)

    async def _window(self, channel):
        context = self.app.context
        msgs = await context.recent_history(channel, WINDOW + 6)
        msgs = list(reversed(context.within_gap([m for m in msgs if self.messages.usable(m)])))
        return msgs[-WINDOW:]

    def _prompt(self, window, cid):
        her = short_name(self.me) if self.me else "mitski"
        lines = []
        newest = wording("thoughts.newest")
        for i, m in enumerate(window, 1):
            who = wording("thoughts.you") if m.author.id == self.me.id else self.messages.call(m.author)
            mark = f" {newest}" if i == len(window) else ""
            lines.append(f"[{i}] {who}: {cut(self.messages.text(m), 300)}{mark}")
        unsaid = list(self.unsaid[cid])
        earlier = say("thoughts.earlier", thoughts=" / ".join(unsaid)) + "\n\n" if unsaid else ""
        mood = self.app.feelings.mood_words() or wording("thoughts.mood_normal")
        persona = self.app.policy.tamed(getattr(window[-1], "channel", None), self.cfg.PERSONA)
        system = say("thoughts.system", her=her, persona=persona)
        user = say("thoughts.task", her=her, chat="\n".join(lines), earlier=earlier, mood=mood, newest=newest)
        return system, user
