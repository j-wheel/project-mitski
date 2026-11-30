import re

from mitski.core import logs
from mitski.core.component import Component
from mitski.core.text import cut
from mitski.core.texts import say, wording
from mitski.llm import gpu

log = logs.get("coherence")

# does her draft fit what she's already said in this chat? people change topic, joke, lie, tease and change their
# mind, and all that's fine. what isn't: going against her own words a few lines up for no reason, a sudden 180, or
# the things that give a bot away (forgetting what she just said, asking what was just answered). the helper is only
# asked when the draft says something that could clash: a claim or a stance, sharing words with what she said before
SCHEMA = {
    "type": "object",
    "properties": {
        "problem": {"type": "string", "enum": ["none", "contradicts herself", "sudden 180", "bot-like"]},
        "what": {"type": "string", "maxLength": 160},
    },
    "required": ["problem", "what"],
    "additionalProperties": False,
}
WINDOW = 16
LINE_CHARS = 160
MIN_WORDS = 3
WORDS = re.compile(r"[a-z0-9']+")
CLAIM = re.compile(
    r"\b(i|im|i'm|ive|i've|id|i'd|ill|i'll|my|me|mine|never|always|yes|yeah|yep|ya|no|nope|nah|not|dont|don't|"
    r"didnt|didn't|cant|can't|wont|won't|love|hate|like|liked|think|prefer|actually|honestly|tbh|already|still|"
    r"was|were|have|had)\b",
    re.I,
)
# common words that don't make two lines about the same thing
STOP_WORDS = (
    "that this with what when where which there their they them then than have been were will would could should "
    "about just like really very much some more most also only even into from your yours youre you're dont don't "
    "didnt didn't cant can't wont won't its it's thats that's lol lmao haha yeah okay sure gonna wanna kinda "
    "literally actually honestly though tho because cause cuz well still already being does doing done"
)
STOP = frozenset(STOP_WORDS.split())


def content(text):
    return {w for w in WORDS.findall(str(text or "").lower()) if len(w) >= 4 and w not in STOP}


class Coherence(Component):
    @property
    def on(self):
        return bool(self.cfg.COHERENCE_CHECK)

    def _chat(self, msgs):
        her = self.me.id
        out = []
        for m in list(msgs)[-WINDOW:]:
            text = cut(self.messages.text(m), LINE_CHARS)
            if text:
                out.append((m.author.id == her, self.messages.call(m.author), text))
        return out

    @staticmethod
    def worth_checking(lines, chat):
        draft = " ".join(lines)
        if len(WORDS.findall(draft.lower())) < MIN_WORDS:
            return False
        words = content(draft)
        if "?" in draft and words & content(" ".join(t for hers, _, t in chat if not hers)):
            return True
        return bool(CLAIM.search(draft)) and bool(words & content(" ".join(t for hers, _, t in chat if hers)))

    @gpu.as_job("coherence check")
    async def check(self, lines, msgs):
        if not (self.on and lines):
            return ""
        chat = self._chat(msgs)
        if not any(hers for hers, _, _ in chat) or not self.worth_checking(lines, chat):
            return ""
        you = wording("coherence.you")
        shown = "\n".join(f"{you if hers else name}: {text}" for hers, name, text in chat)
        out = await self.app.helper.ask_json(
            wording("coherence.system"),
            say("coherence.check", chat=shown, reply=cut(" / ".join(lines), 500)),
            SCHEMA,
            80,
        )
        problem = str((out or {}).get("problem") or "none")
        if problem == "none":
            return ""
        what = cut(str(out.get("what") or "").strip(), 160) or problem
        log.info("her draft doesn't fit the chat (%s: %s): %s", problem, what, " | ".join(lines))
        return what
