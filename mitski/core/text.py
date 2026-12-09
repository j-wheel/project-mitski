import re

POSITIVE = re.compile(
    r"\b(ty|thx|thanks|thank you|love|ily|cute|pretty|sweet|nice|best|queen|goated|<3)\b|❤|🥰|😊|💕|🥺", re.I
)
NEGATIVE = re.compile(r"\b(stfu|shut up|stupid|dumb|idiot|ugly|annoying|hate you|loser|cringe|trash|bitch)\b", re.I)
SNOWFLAKE = re.compile(r"(?<!\d)\d{15,21}(?!\d)")
WORD_CUT_KEEP = 0.6


def cut(text, limit):
    text = str(text or "")
    if len(text) <= limit:
        return text
    head = text[: limit - 1]
    space = head.rfind(" ")
    if space >= limit * WORD_CUT_KEEP and not text[limit - 1].isspace():
        head = head[:space]
    return head.rstrip(" ,;:-") + "…"


def chunks(text, limit):
    text = str(text or "").strip()
    out = []
    while len(text) > limit:
        head = text[:limit]
        at = max(head.rfind(". "), head.rfind("! "), head.rfind("? "))
        at = at + 1 if at >= limit * 0.5 else head.rfind(" ")
        if at < limit * 0.5:
            at = limit
        out.append(text[:at].strip())
        text = text[at:].strip()
    if text:
        out.append(text)
    return out


def words_only(text, limit, sep=" "):
    words = [w for w in str(text or "").split(sep) if w]
    out = []
    for w in words:
        if len(sep.join([*out, w])) > limit:
            break
        out.append(w)
    return sep.join(out) if out else str(text or "")[:limit]


def squash(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def snowflakes(text):
    return list(dict.fromkeys(int(x) for x in SNOWFLAKE.findall(text or "")))
