import re

SPECIAL = re.compile(
    r"<\|[A-Za-z0-9_]{1,40}\|>|</?think>|\[/?(?:INST|SYSTEM_PROMPT|AVAILABLE_TOOLS|TOOL_RESULTS|"
    r"TOOL_CALLS)\]|</?s>"
)
THINK = re.compile(r"<think>.*?</think>\s*", re.S | re.I)

QWEN_SYS = "<|im_start|>system\n{}<|im_end|>\n"
QWEN_USER = "<|im_start|>user\n{}<|im_end|>\n"
QWEN_REPLY = "<|im_start|>assistant\n<think>\n\n</think>\n\n"
QWEN_END = "<|im_end|>\n"
QWEN_THINK = "<|im_start|>assistant\n<think>\n"
QWEN4_HEAD = "<|im_start|>system\nReasoning effort is set to {}.<|im_end|>\n"
QWEN4_REPLY = "<|im_start|>assistant\n<think></think>"
QWEN4_THINK = "<|im_start|>assistant\n<think>"
QWEN4_THINK_EFFORT = "low"
CHATML = ("qwen", "qwen4")

ALIASES = {
    "chatml": "qwen",
    "qwen3": "qwen",
    "qwen3.8": "qwen",
    "qwen3.5": "qwen",
    "qwen4.0": "qwen4",
    "mistral": "v7",
    "tekken": "v7",
}
PLACEMENTS = ("end", "inline", "after", "start")
STOPS = {
    "qwen": ["<|im_end|>", "<|im_start|>", "<|endoftext|>"],
    "qwen4": ["<|im_end|>", "<|im_start|>", "<|endoftext|>"],
    "v7": ["</s>", "[INST]"],
    "v3": ["</s>", "[INST]"],
}


def scrub(text):
    return SPECIAL.sub("", str(text or ""))


class Prompt(str):
    def __new__(cls, text, messages=(), prefill="", think=False):
        prompt = super().__new__(cls, text)
        prompt.messages = [dict(m) for m in messages]
        prompt.prefill = prefill
        prompt.think = think
        return prompt

    def __add__(self, other):
        return Prompt(str(self) + str(other), self.messages, self.prefill + str(other), self.think)


def chat_messages(system, turns, notes, placement):
    msgs = [{"role": "system", "content": system}] if system else []
    last_user = max((i for i, (r, _) in enumerate(turns) if r == "user"), default=-1) if notes else -1
    for i, (role, text) in enumerate(turns):
        if i == last_user and placement == "inline":
            text = notes + "\n\n" + text
        if i == last_user and placement == "end":
            msgs.append({"role": "system", "content": notes})
        msgs.append({"role": role, "content": text})
        if i == last_user and placement == "after":
            msgs.append({"role": "system", "content": notes})
    return msgs


def strip_thinking(text):
    text = THINK.sub("", str(text or ""))
    if "</think>" in text:
        text = text.rsplit("</think>", 1)[1]
    if "<think>" in text:
        text = text.split("<think>", 1)[0]
    return text


class Format:
    def __init__(self, name="qwen", placement="end"):
        name = str(name or "qwen").strip().lower()
        name = ALIASES.get(name, name)
        if name not in STOPS:
            raise ValueError(f"unknown PROMPT_FORMAT {name!r}, use qwen, qwen4, v7 or v3")
        self.name = name
        self.placement = placement if placement in PLACEMENTS else "end"
        self.stop = list(STOPS[name])

    def __repr__(self):
        return f"Format({self.name!r}, {self.placement!r})"

    @property
    def family(self):
        return "qwen" if self.name in CHATML else self.name

    @property
    def chatml(self):
        return self.name in CHATML

    @property
    def reply_opener(self):
        return QWEN4_REPLY if self.name == "qwen4" else QWEN_REPLY

    def head(self, effort="off"):
        return QWEN4_HEAD.format(effort) if self.name == "qwen4" else ""

    @property
    def label(self):
        return self.name

    def with_placement(self, placement):
        return Format(self.name, placement)

    def chat(self, system, turns, notes=None, reopen=False):
        system = scrub(system).strip()
        notes = scrub(notes).strip() if notes else None
        turns = [[r, scrub(t).strip()] for r, t in turns]
        if notes and self.placement == "start":
            system, notes = (system + "\n\n" + notes).strip(), None
        if self.chatml:
            text = self._qwen(system, turns, notes, reopen)
        else:
            text = self._mistral(system, turns, notes, reopen)
        msgs = chat_messages(system, turns, notes, self.placement)
        if reopen and msgs and msgs[-1]["role"] == "assistant":
            last = msgs.pop()
            return Prompt(text, msgs, prefill=last["content"] + "\n")
        return Prompt(text, msgs)

    def stable_start(self, system, turns, notes):
        if not notes or self.placement == "start":
            return ""
        last_user = max((i for i, (r, _) in enumerate(turns) if r == "user"), default=-1)
        if last_user < 0:
            return ""
        before = self.chat(system, turns[:last_user])
        return before[: -len(self.reply_opener)] if self.chatml else before

    def _last_user(self, turns, notes):
        return max((i for i, (r, _) in enumerate(turns) if r == "user"), default=-1) if notes else -1

    def _qwen(self, system, turns, notes, reopen):
        last_user = self._last_user(turns, notes)
        out = [self.head()] + ([QWEN_SYS.format(system)] if system else [])
        for i, (role, text) in enumerate(turns):
            if role == "user":
                if i == last_user and self.placement == "inline":
                    text = notes + "\n\n" + text
                if i == last_user and self.placement == "end":
                    out.append(QWEN_SYS.format(notes))
                out.append(QWEN_USER.format(text))
                if i == last_user and self.placement == "after":
                    out.append(QWEN_SYS.format(notes))
            else:
                out.append(self.reply_opener + text + QWEN_END)
        if reopen and turns and turns[-1][0] == "assistant":
            out[-1] = out[-1][: -len(QWEN_END)] + "\n"
        else:
            out.append(self.reply_opener)
        return "".join(out)

    def _mistral(self, system, turns, notes, reopen):
        v7 = self.name == "v7"
        last_user = self._last_user(turns, notes)
        inline = not v7 or self.placement == "inline"
        prompt = "[SYSTEM_PROMPT]" + system + "[/SYSTEM_PROMPT]" if v7 else ""
        for i, (role, text) in enumerate(turns):
            if role == "user":
                if i == last_user and inline:
                    text = notes + "\n\n" + text
                if i == last_user and v7 and self.placement == "end":
                    prompt += "[SYSTEM_PROMPT]" + notes + "[/SYSTEM_PROMPT]"
                prompt += "[INST]" + (system + "\n\n" if i == 0 and not v7 else "") + text + "[/INST]"
                if i == last_user and v7 and self.placement == "after":
                    prompt += "[SYSTEM_PROMPT]" + notes + "[/SYSTEM_PROMPT]"
            else:
                prompt += text + "</s>"
        if reopen and turns and turns[-1][0] == "assistant":
            prompt = prompt[: -len("</s>")] + "\n"
        return prompt

    def training_text(self, messages):
        system = ""
        if messages and messages[0]["role"] == "system":
            system, messages = messages[0]["content"], messages[1:]
        turns = [[m["role"], m["content"]] for m in messages]
        if not turns or turns[-1][0] != "assistant":
            raise ValueError("a training example has to end with one of her replies")
        if self.chatml:
            return self.chat(system, turns)[: -len(self.reply_opener)].rstrip("\n")
        return self.chat(system, turns)

    def training_parts(self, messages, notes=None, learn=None):
        system = ""
        if messages and messages[0]["role"] == "system":
            system, messages = messages[0]["content"], messages[1:]
        turns = [[m["role"], m["content"]] for m in messages]
        if not turns or turns[-1][0] != "assistant":
            raise ValueError("a training example has to end with one of her replies")
        text = self.chat(system, turns, notes)
        if self.chatml:
            text = text[: -len(self.reply_opener)].rstrip("\n")
            opener, closer = self.reply_opener, "<|im_end|>"
        else:
            opener, closer = "[/INST]", "</s>"
        n_replies = sum(1 for r, _ in turns if r == "assistant")
        want = set(range(n_replies)) if learn is None else {int(i) for i in learn}
        spans, pos, k = [], 0, 0
        while True:
            at = text.find(opener, pos)
            if at < 0:
                break
            start = at + len(opener)
            end = text.find(closer, start)
            if end < 0:
                break
            if k in want:
                spans.append((start, end + len(closer)))
            k, pos = k + 1, end + len(closer)
        if k != n_replies:
            raise ValueError(f"found {k} replies in the text, expected {n_replies}")
        return text, spans

    def response_parts(self):
        if self.chatml:
            return "<|im_start|>user\n", "<|im_start|>assistant\n"
        return "[INST]", "[/INST]"

    @property
    def can_think(self):
        return self.chatml

    def instruct(self, system, user, think=False):
        system, user = scrub(system).strip(), scrub(user).strip()
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
        if self.name == "qwen4":
            head = self.head(QWEN4_THINK_EFFORT if think else "off")
            head += (QWEN_SYS.format(system) if system else "") + QWEN_USER.format(user)
            return Prompt(head + (QWEN4_THINK if think else QWEN4_REPLY), msgs, think=think)
        if self.name == "qwen":
            head = (QWEN_SYS.format(system) if system else "") + QWEN_USER.format(user)
            return Prompt(head + (QWEN_THINK if think else QWEN_REPLY), msgs, think=think)
        if self.name == "v7":
            return Prompt(f"[SYSTEM_PROMPT]{system}[/SYSTEM_PROMPT][INST]{user}[/INST]", msgs)
        return Prompt(f"[INST]{system}\n\n{user}[/INST]", msgs)

    def after_thinking(self, prompt, thought):
        if self.name == "qwen4":
            return prompt + scrub(thought).strip() + "</think>"
        return prompt + scrub(thought).strip() + "\n</think>\n\n"

    def clean(self, text):
        text = strip_thinking(text)
        for s in self.stop:
            text = text.split(s, 1)[0]
        return SPECIAL.sub("", text)


def wants_auto(cfg):
    return str(cfg.PROMPT_FORMAT or "").strip().lower() == "auto"


def from_config(cfg):
    name = "qwen" if wants_auto(cfg) else cfg.PROMPT_FORMAT
    return Format(name, str(cfg.NOTES_PLACEMENT or "end").lower())
