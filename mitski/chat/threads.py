import asyncio
from collections import defaultdict

from mitski.chat.messages import short_name
from mitski.core import logs
from mitski.core.collections import BoundedDict
from mitski.core.component import Component
from mitski.core.text import cut
from mitski.core.texts import say, wording
from mitski.llm import gpu

log = logs.get("threads")

WINDOW = 20
ASK_RECENT = 10
BUSY_PEOPLE = 3
# json mode lets the model spread its answer over lines with indents, about 25-30 tokens per link
TOKENS_BASE = 60
TOKENS_PER_LINE = 32


class Threads(Component):
    def __init__(self, app):
        super().__init__(app)
        self.links = BoundedDict(5000)
        self.locks = defaultdict(asyncio.Lock)

    @property
    def on(self):
        return bool(self.cfg.THREAD_LINKS)

    def parent_id(self, msg_id):
        return self.links.get(msg_id) or None

    def busy(self, msgs):
        me = getattr(self.me, "id", None)
        return len({m.author.id for m in msgs if m.author.id != me}) >= BUSY_PEOPLE

    @gpu.as_job("thread links")
    async def link(self, msgs):
        msgs = list(msgs)[-WINDOW:]
        if not self.on or not msgs or not self.busy(msgs):
            return
        # her early look while reading and the real build can ask at the same time: the second waits and reuses it
        async with self.locks[msgs[-1].channel.id]:
            await self._link(msgs)

    async def _link(self, msgs):
        me = getattr(self.me, "id", None)
        todo = [
            i
            for i, m in enumerate(msgs)
            if i > 0
            and i >= len(msgs) - ASK_RECENT
            and m.author.id != me
            and not m.reference
            and m.id not in self.links
        ]
        if not todo:
            return
        schema = {
            "type": "object",
            "properties": {
                "links": {
                    "type": "array",
                    "maxItems": len(todo),
                    "items": {
                        "type": "object",
                        "properties": {
                            "line": {"type": "integer", "minimum": 1, "maximum": len(msgs)},
                            "to": {"type": "integer", "minimum": 0, "maximum": len(msgs)},
                        },
                        "required": ["line", "to"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["links"],
            "additionalProperties": False,
        }
        her = short_name(self.me) if self.me else "her"
        chat = "\n".join(
            f"[{i}] {her if m.author.id == me else self.messages.call(m.author)}: {cut(self.messages.text(m), 160)}"
            for i, m in enumerate(msgs, 1)
        )
        task = say("threads.task", chat=chat, lines=", ".join(str(i + 1) for i in todo))
        budget = TOKENS_BASE + TOKENS_PER_LINE * len(todo)
        got = await self.app.helper.ask_json(wording("threads.system"), task, schema, budget)
        for i in todo:
            self.links[msgs[i].id] = 0
        found = 0
        for item in (got or {}).get("links") or []:
            line, to = item.get("line"), item.get("to")
            if not isinstance(line, int) or not isinstance(to, int) or not 1 <= to < line <= len(msgs):
                continue
            child, parent = msgs[line - 1], msgs[to - 1]
            if line - 1 in todo and parent.author.id != child.author.id:
                self.links[child.id] = parent.id
                found += 1
        if found:
            log.debug("linked %d of %d new lines", found, len(todo))
