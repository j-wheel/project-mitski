import re

# nothing about her being an ai, how she's made or what she runs on ever goes into her memory: not from anyone, not
# in any form. this finds that talk, in chat messages before her memory sees them and in what it writes after

# always about that, whoever it's about
STRONG = re.compile(
    r"\ba\.i\.?(?!\w)|(?<!ai )\bai\b(?!\s+(?:que|meu|minha|deus|credo|n[aã]o|sim|ai|ui|caramba|m[aã]e|pai)\b)"
    r"|artificial intelligence|\bchat\s?bots?\b|\bself-?bots?\b|\brobots?\b|\bclankers?\b|\b\d{2}:\d{2}:\d{2}\s+(?:DEBUG|INFO|WARNING|ERROR|CRITICAL)\s+\w+"
    r"|\btraceback\b|\bmost recent call last\b|\bllms?\b"
    r"|\blanguage models?\b|\b(?:ai|vision|voice|her|the|this|that|base|local)\s+models?\b|\bloras?\b|\bgguf\b"
    r"|\bsafetensors\b|\bllama(?:\.cpp|-?server|-?\d[\w.]*|\s+\d[\w.]*|\s+(?:model|cpp))|\bqwen[\w.-]*|\bmixtral\b|\bdeepseek\b|\bgpt[\w.-]*|\bchat\s?gpt\b|\bopenai\b"
    r"|\banthropic\b|\bclaude\b|\bgoogle gemini\b|\bcopilot\b|\bsystem prompts?\b|\bprompts?\b|\bprompting\b"
    r"|\bjailbr[eo]ak\w*|\bfine[- ]?tun\w*|\btraining (?:data|set)\b|\btrained (?:her|on|it)\b|\bdatasets?\b"
    r"|\bmodel weights\b|\binference\b|\bvram\b|\bcuda\b|\bembeddings?\b|\brerank\w*|\brvc\b|\btts\b"
    r"|\btext.to.speech\b|\bapplio\b|\bmmproj\b|\bquanti[sz]\w*|\bq[2-8]_k\w*|\bcontext (?:window|length)\b"
    r"|\bneural net\w*|\bmachine learning\b|\bdeep learning\b|\bsentien\w*|\bturing test\b"
    r"|\b(?:real|actual) (?:person|girl|human)\b|\bnot (?:a )?real\b|\bfake (?:person|girl)\b"
    r"|\b(?:a|the|this|that|ur|your|you'?re|ure|is|she'?s|shes|such a|real|discord)\s+bot\b|\bbot (?:account|girl)\b"
    r"|\b(?:her|mitski'?s)\s+(?:code|codebase|source code)\b"
    r"|\b(?:your|ur|her|mitski'?s)\s+(?:creator|owner|dev|developer|maker|programmer)\b"
    r"|\b(?:made|built|created|coded|programmed|trained|hosts?|hosting|runs|running)\s+(?:her|mitski)\b"
    r"|\b(?:discord|user)\s+token\b|\bapi keys?\b|\bllama-server\b|\bgpu\s+(?:lock|queue)\b"
    r"|\b(?:runs?|running|ran)\s+on\s+(?:a\s+|an\s+|the\s+|his\s+|my\s+)?(?:\w+\s+)?"
    r"(?:gpu|pc|server|computer|laptop|[345]090|rtx)"
    r"|\bmitski'?s?\s+(?:\w+\s+)?(?:gpu|vram|cpu|ram|hardware|specs|pc|computer|weights)\b",
    re.I,
)
# about that only when it's tied to her: her pc or memory ("your memory", "ur pc", "mitski's settings"), her
# running ("you crashed", "u lagging", "mitski is offline"), or someone working on her ("they updated you")
THINGS = (
    r"(?:gpus?|graphics cards?|rtx\s?\d{4}|\d{4}\s?ti|[345]090|nvidia|cpu|ram|hardware|specs?|pc|computer|models?"
    r"|code|scripts?|memory|memories|settings|config|commands?|versions?|uptime|latency|prompts?)"
)
STATES = (
    r"(?:lagging|laggy|crash(?:ed|es|ing)?|offline|online again|updated|restarted|rebooted|coded|programmed|hosted)"
)
WORK = r"(?:updat(?:e|ed|ing)|restart(?:ed|ing)?|reboot(?:ed|ing)?|cod(?:e|ed|ing)|program(?:med|ming)?|host(?:ed|ing)?|retrain(?:ed)?)"
HER = r"(?:the bot|this bot|ur|your|you|youre|you're|u|her)"


def _tied(her):
    return re.compile(
        rf"\b(?:the bot'?s|ur|your|{her}'?s)\s+(?:\w+\s+)?{THINGS}\b"
        rf"|\b(?:you|u|youre|you're|ur|the bot|{her})\s+(?:\w+\s+){{0,2}}?{STATES}\b"
        rf"|\b{WORK}\s+(?:you|u|her|the bot|{her})\b",
        re.I,
    )


class Machinery:
    def __init__(self, names=None):
        self.names_of = names or (lambda: ())
        self.names = None
        self.tied = _tied("mitski")

    def _refresh(self):
        names = tuple(sorted({str(n).lower() for n in self.names_of() or () if n and len(str(n)) >= 3}, key=len))
        if names == self.names:
            return
        self.names = names
        self.tied = _tied("|".join(re.escape(n) for n in reversed(names)) or "mitski")

    def found(self, text):
        text = str(text or "")
        if not text.strip():
            return False
        if STRONG.search(text):
            return True
        self._refresh()
        return bool(self.tied.search(text))

    def any(self, *texts):
        return any(self.found(t) for t in texts if t)

    def hits(self, value):
        if isinstance(value, str):
            return self.found(value)
        if isinstance(value, dict):
            return any(self.hits(v) for v in value.values())
        if isinstance(value, list):
            return any(self.hits(v) for v in value)
        return False

    def clean_text(self, text):
        if not self.found(text):
            return text
        kept = [s for s in SENTENCE.split(text) if s.strip() and not self.found(s)]
        return " ".join(kept).strip()

    # what her memory model wrote, without any of it: a fact, joke or thread about it goes, a long text like a summary
    # or a portrait only loses the sentences about it
    def scrub(self, value):
        if isinstance(value, str):
            return self.clean_text(value)
        if isinstance(value, list):
            return [self.scrub(v) for v in value if not self.hits(v)]
        if isinstance(value, dict):
            out = {}
            for k, v in value.items():
                if isinstance(v, dict) and FACT_KEYS & set(v) and self.hits(v):
                    continue
                out[k] = self.scrub(v)
            return out
        return value

    def messages(self, msgs, text_of):
        return [m for m in msgs if not self.found(text_of(m))]


SENTENCE = re.compile(r"(?<=[.!?;])\s+")
FACT_KEYS = {"value", "evidence", "fact", "text", "why"}
