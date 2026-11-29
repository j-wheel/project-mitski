import re

# how much to trust word matches against matches by meaning for one question. an exact thing (a name, a number,
# a title in quotes, a rare word) is best found by its words, a vague one ("that thing we talked about") by meaning
RRF = 60
EXACT = re.compile(r"\"[^\"]{2,}\"|'[^']{3,}'|\b\d{2,}\b|https?://|<@!?\d+>|\b[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]+)*\b")
VAGUE = re.compile(
    r"\b(?:that thing|the thing|something|stuff|what we (?:talked|said)|what (?:you|u) said|remember when|that time"
    r"|how (?:was|is|did)|anything|whatever)\b",
    re.I,
)
COMMON = set(
    [
        "the",
        "a",
        "an",
        "and",
        "or",
        "but",
        "so",
        "to",
        "of",
        "in",
        "on",
        "at",
        "for",
        "with",
        "from",
        "about",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "am",
        "i",
        "you",
        "u",
        "me",
        "my",
        "your",
        "ur",
        "we",
        "us",
        "our",
        "they",
        "them",
        "their",
        "he",
        "she",
        "him",
        "her",
        "it",
        "its",
        "this",
        "that",
        "these",
        "those",
        "what",
        "when",
        "where",
        "why",
        "how",
        "who",
        "do",
        "did",
        "does",
        "done",
        "have",
        "has",
        "had",
        "can",
        "could",
        "would",
        "should",
        "will",
        "just",
        "like",
        "really",
        "very",
        "so",
        "too",
        "not",
        "no",
        "yes",
        "lol",
        "lmao",
        "omg",
        "haha",
        "ok",
        "okay",
        "remember",
        "said",
        "say",
        "tell",
        "told",
        "talk",
        "talked",
        "thing",
        "things",
        "time",
        "something",
    ]
)


def weights(query):
    q = str(query or "")
    words = [w for w in re.findall(r"[a-z0-9']+", q.lower()) if w not in COMMON]
    rare = [w for w in words if len(w) >= 7 or any(c.isdigit() for c in w)]
    exact = bool(EXACT.search(q[1:] if q[:1].isupper() else q)) or len(rare) >= 2
    vague = bool(VAGUE.search(q)) or len(words) <= 2
    if exact and not vague:
        return {"words": 1.6, "meaning": 1.0, "time": 1.3}
    if vague and not exact:
        return {"words": 0.7, "meaning": 1.5, "time": 1.3}
    return {"words": 1.0, "meaning": 1.0, "time": 1.3}


def fuse(rankings, weights_by_list):
    scores = {}
    for name, ranked in rankings.items():
        w = weights_by_list.get(name, 1.0)
        for rank, key in enumerate(ranked):
            scores[key] = scores.get(key, 0.0) + w / (RRF + rank)
    return sorted(scores, key=lambda k: -scores[k])
