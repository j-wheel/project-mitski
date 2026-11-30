from dataclasses import dataclass

from mitski.llm.prompt_format import Format, Prompt, chat_messages, scrub

# PROMPT_FORMAT: auto. instead of a hand-written format, she learns the one the loaded model was made for: a few
# made-up chats with marker words go through llama-server's /apply-template (the model's own jinja template), and
# what's around each marker is how that model wraps a system message, a user message, her reply and so on. the
# pieces only get used when rendering a different chat with them gives exactly what the template gives
MARK = {
    "system": "Qz7SYSTEMqz",
    "notes": "Qz7NOTESqz",
    "u1": "Qz7USERONEqz",
    "a1": "Qz7HERONEqz",
    "u2": "Qz7USERTWOqz",
    "a2": "Qz7HERTWOqz",
    "u3": "Qz7USERTHREEqz",
}


class TemplateError(ValueError):
    pass


@dataclass(frozen=True)
class Pieces:
    start_sys: str
    sys_user: str
    start_user: str
    user_asst: str
    asst_user: str
    gen: str
    gen_think: str | None
    asst_sys: str | None
    midsys_user: str | None
    asst_end: str


def _between(text, *marks):
    out, pos = [], 0
    for mark in marks:
        at = text.find(mark, pos)
        if at < 0 or text.count(mark) != 1:
            raise TemplateError(f"the template dropped or repeated {mark}")
        out.append(text[pos:at])
        pos = at + len(mark)
    out.append(text[pos:])
    return out


def _msgs(*pairs):
    return [{"role": role, "content": MARK[key]} for role, key in pairs]


def _no_bos(text, bos):
    return text[len(bos) :] if bos and text.startswith(bos) else text


def _special(text):
    text = text.strip()
    return text if text and any(c in text for c in "<[|") else ""


async def learn(apply, bos=""):
    full = await apply(
        _msgs(
            ("system", "system"),
            ("user", "u1"),
            ("assistant", "a1"),
            ("user", "u2"),
            ("assistant", "a2"),
            ("user", "u3"),
        )
    )
    start_sys, sys_user, user_asst, asst_user, user_asst2, asst_user2, gen = _between(
        full, MARK["system"], MARK["u1"], MARK["a1"], MARK["u2"], MARK["a2"], MARK["u3"]
    )
    if (user_asst, asst_user) != (user_asst2, asst_user2):
        raise TemplateError("the template wraps later turns differently from earlier ones")
    no_system = await apply(_msgs(("user", "u1"), ("assistant", "a1"), ("user", "u2")))
    start_user, _, _, _ = _between(no_system, MARK["u1"], MARK["a1"], MARK["u2"])
    start_sys, start_user = _no_bos(start_sys, bos), _no_bos(start_user, bos)
    try:
        thinking = await apply(_msgs(("system", "system"), ("user", "u1")), think=True)
        gen_think = _between(thinking, MARK["system"], MARK["u1"])[-1]
    except Exception:
        gen_think = None
    if gen_think == gen or (gen_think is not None and "<think>" not in gen_think):
        gen_think = None
    try:
        mid = await apply(
            _msgs(("system", "system"), ("user", "u1"), ("assistant", "a1"), ("system", "notes"), ("user", "u2"))
        )
        _, _, _, asst_sys, midsys_user, _ = _between(
            mid, MARK["system"], MARK["u1"], MARK["a1"], MARK["notes"], MARK["u2"]
        )
    except Exception:
        asst_sys = midsys_user = None
    user_open = start_user
    asst_end = asst_user[: -len(user_open)] if user_open and asst_user.endswith(user_open) else asst_user
    pieces = Pieces(
        start_sys, sys_user, start_user, user_asst, asst_user, gen, gen_think, asst_sys, midsys_user, asst_end
    )
    _check(pieces, full, bos)
    return pieces


def _check(pieces, full, bos):
    mine = Template(pieces, "end")._render(
        _msgs(
            ("system", "system"),
            ("user", "u1"),
            ("assistant", "a1"),
            ("user", "u2"),
            ("assistant", "a2"),
            ("user", "u3"),
        )
    )
    if mine != _no_bos(full, bos):
        raise TemplateError("rendering a chat with the learned pieces doesn't match the template")


class Template(Format):
    def __init__(self, pieces, placement="end"):
        self.name = "auto"
        self.p = pieces
        placement = "end" if placement == "after" else placement
        if placement == "end" and pieces.asst_sys is None:
            placement = "inline"
        self.placement = placement if placement in ("end", "inline", "start") else "end"
        self.stop = [s for s in dict.fromkeys((_special(pieces.asst_end), _special(pieces.start_user))) if s]

    def __repr__(self):
        return f"Template({self.family!r}, {self.placement!r})"

    @property
    def family(self):
        p = self.p
        return "qwen" if "<|im_start|>" in p.gen else "auto"

    @property
    def label(self):
        return "auto"

    def with_placement(self, placement):
        return Template(self.p, placement)

    @property
    def can_think(self):
        return self.p.gen_think is not None

    def _merged(self, msgs):
        out = []
        for m in msgs:
            if out and m["role"] == "system" and out[-1]["role"] == "system":
                out[-1] = {"role": "system", "content": out[-1]["content"] + "\n\n" + m["content"]}
            else:
                out.append(dict(m))
        return out

    def _render(self, msgs, gen=True, think=False):
        p, out, prev, first_sys = self.p, [], None, True
        for m in self._merged(msgs):
            role, text = m["role"], m["content"]
            if prev is None:
                out.append(p.start_sys if role == "system" else p.start_user)
            elif (prev, role) == ("system", "user"):
                out.append(p.sys_user if first_sys else p.midsys_user)
            elif (prev, role) == ("user", "assistant"):
                out.append(p.user_asst)
            elif (prev, role) == ("assistant", "user"):
                out.append(p.asst_user)
            elif (prev, role) == ("assistant", "system") and p.asst_sys is not None:
                out.append(p.asst_sys)
                first_sys = False
            else:
                raise TemplateError(f"this model's template can't put {role} after {prev}")
            out.append(text)
            prev = role
        if gen:
            if prev == "assistant":
                out.append(p.asst_user)
            out.append(p.gen_think if think and p.gen_think is not None else p.gen)
        return "".join(out)

    def chat(self, system, turns, notes=None, reopen=False):
        system = scrub(system).strip()
        notes = scrub(notes).strip() if notes else None
        turns = [[r, scrub(t).strip()] for r, t in turns]
        if notes and self.placement == "start":
            system, notes = (system + "\n\n" + notes).strip(), None
        msgs = chat_messages(system, turns, notes, self.placement)
        if reopen and msgs and msgs[-1]["role"] == "assistant":
            last = msgs.pop()
            text = self._render(msgs) + last["content"] + "\n"
            return Prompt(text, msgs, prefill=last["content"] + "\n")
        return Prompt(self._render(msgs), msgs)

    def stable_start(self, system, turns, notes):
        if not notes or self.placement == "start":
            return ""
        last_user = max((i for i, (r, _) in enumerate(turns) if r == "user"), default=-1)
        if last_user < 0:
            return ""
        system = scrub(system).strip()
        before = [[r, scrub(t).strip()] for r, t in turns[:last_user]]
        return self._render(chat_messages(system, before, None, self.placement), gen=False)

    def instruct(self, system, user, think=False):
        system, user = scrub(system).strip(), scrub(user).strip()
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
        return Prompt(self._render(msgs, think=think), msgs, think=think)

    def training_text(self, messages):
        raise TemplateError("training needs a fixed PROMPT_FORMAT (qwen, v7 or v3), not auto")

    def training_parts(self, messages, notes=None, learn=None):
        raise TemplateError("training needs a fixed PROMPT_FORMAT (qwen, v7 or v3), not auto")

    def response_parts(self):
        raise TemplateError("training needs a fixed PROMPT_FORMAT (qwen, v7 or v3), not auto")
