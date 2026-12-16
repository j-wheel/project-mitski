import math
import re
from collections import Counter

GREEN, YELLOW, GREY = "g", "y", "-"
WORD = re.compile(r"^[a-z]{5}$")
OPENERS = ("salet", "crate", "trace", "slate", "crane")
WORD_LIST_URLS = (
    "https://raw.githubusercontent.com/tabatkins/wordle-list/main/words",
    "https://raw.githubusercontent.com/dwyl/english-words/master/words_alpha.txt",
)
ANSWER_LIST_URLS = (
    "https://gist.githubusercontent.com/cfreshman/a03ef2cba789d8cf00c08f767e0fad7b/raw/wordle-answers-alphabetical.txt",
)
COMMON_URLS = ("https://raw.githubusercontent.com/hermitdave/FrequencyWords/master/content/2018/en/en_50k.txt",)
LIKELY, RARE = 1.0, 0.002
COMMON_MOST, COMMON_LEAST = 0.3, 0.03
INFLECTED = 0.1
SCORED_AGAINST = 300
POOL_MAX = 2600
LOOK_AHEAD = 24


def clean_words(text):
    return sorted({w.strip().lower() for w in str(text or "").split() if WORD.match(w.strip().lower())})


def feedback(guess, answer):
    guess, answer = guess.lower(), answer.lower()
    out = [GREY] * 5
    left = Counter()
    for i, (g, a) in enumerate(zip(guess, answer, strict=True)):
        if g == a:
            out[i] = GREEN
        else:
            left[a] += 1
    for i, g in enumerate(guess):
        if out[i] != GREEN and left[g] > 0:
            out[i] = YELLOW
            left[g] -= 1
    return "".join(out)


def fits(word, guess, pattern):
    return feedback(guess, word) == pattern


def narrow(words, history):
    return [w for w in words if all(fits(w, g, p) for g, p in history)]


def common_words(text):
    return [w for w in (ln.split(" ")[0].strip().lower() for ln in str(text or "").splitlines()) if WORD.match(w)]


def weigh(words, answers=(), common=()):
    known, answers = set(words), set(answers)
    place = {w: i for i, w in enumerate(common)}
    out = {}
    for w in known | (answers & known):
        if w in answers:
            out[w] = LIKELY
            continue
        if w not in place:
            out[w] = RARE if answers or common else LIKELY
            continue
        share = 1 - place[w] / max(1, len(place))
        out[w] = COMMON_LEAST + (COMMON_MOST - COMMON_LEAST) * share
        if (w[-1] == "s" and w[-2] not in "su") or w[-2:] == "ed":
            out[w] *= INFLECTED
    return out


def _groups(guess, candidates, weights):
    groups = {}
    for w in candidates:
        groups.setdefault(feedback(guess, w), []).append(weights.get(w, RARE))
    return groups


def _bits(groups, total):
    out = 0.0
    for members in groups.values():
        share = sum(members) / total
        out -= share * math.log2(share)
    return out


def _best(candidates, weights):
    return max(candidates, key=lambda w: (weights.get(w, RARE), w))


def _win_with_two(candidates, pool, weights):
    if len(candidates) <= 2:
        return sum(weights.get(w, RARE) for w in candidates)
    most = sum(weights.get(w, RARE) for w in candidates)
    best = 0.0
    for g in dict.fromkeys([*candidates, *pool]):
        won = sum(max(m) for m in _groups(g, candidates, weights).values())
        if won > best:
            best = won
            if best >= most - 1e-9:
                break
    return best


def pick(candidates, allowed, history, rng=None, weights=None, turns=6, strict=False):
    if not candidates:
        return None
    weights = weights or {}
    left = turns - len(history)
    if left <= 1 or len(candidates) <= 2:
        return _best(candidates, weights)
    if not history and len(candidates) > 50:
        openers = [w for w in OPENERS if w in set(allowed)]
        if openers:
            return rng.choice(openers) if rng else openers[0]
    ranked = sorted(candidates, key=lambda w: (-weights.get(w, RARE), w))
    against = ranked[:SCORED_AGAINST]
    total = sum(weights.get(w, RARE) for w in against)
    pool = list(ranked[:SCORED_AGAINST])
    if not strict:
        others = sorted((w for w in allowed if weights.get(w, RARE) > RARE), key=lambda w: (-weights[w], w))
        if len(others) < 100:
            others = _spread(list(allowed), POOL_MAX)
        pool = list(dict.fromkeys(pool + others[:POOL_MAX]))
    inside = set(candidates)
    scored = []
    for g in pool:
        groups = _groups(g, against, weights)
        won = sum(max(m) for m in groups.values()) / total
        own = weights.get(g, RARE) / total if g in inside else 0.0
        scored.append((won if left == 2 else 0.0, _bits(groups, total) + own, g))
    scored.sort(key=lambda x: (-x[0], -x[1], x[2]))
    if left == 3 and len(against) <= 60:
        rated = []
        short = [g for _, _, g in scored[:LOOK_AHEAD]]
        for _, bits, g in scored[:LOOK_AHEAD]:
            groups = {}
            for w in against:
                groups.setdefault(feedback(g, w), []).append(w)
            win = sum(
                weights.get(g, RARE) if p == GREEN * 5 else _win_with_two(ws, short + pool[:200], weights)
                for p, ws in groups.items()
            )
            rated.append((win / total, bits, g))
        scored = sorted(rated, key=lambda x: (-round(x[0], 6), -x[1], x[2]))
    return scored[0][2]


def spell(history, words, n=60):
    if not history:
        return []
    pairs = Counter(w[i : i + 2] for w in words for i in range(4))
    ends = Counter((i, c) for w in words for i, c in enumerate(w))
    beam = [("", 0.0)]
    for i in range(5):
        grown = []
        for stem, score in beam:
            for c in "abcdefghijklmnopqrstuvwxyz":
                if any((p[i] == GREEN) != (g[i] == c) for g, p in history if p[i] == GREEN or g[i] == c):
                    continue
                bonus = math.log1p(ends[(i, c)]) + (math.log1p(pairs[stem[-1] + c]) if stem else 0)
                grown.append((stem + c, score + bonus))
        grown.sort(key=lambda x: -x[1])
        beam = grown[:20000]
    return [w for w, _ in beam if all(fits(w, g, p) for g, p in history)][:n]


def _spread(words, n):
    step = max(1, len(words) // n)
    return words[::step][:n]


ANSWER_SAID = re.compile(
    r"(?:answer|solution)(?:\s+(?:is|was|for|to|today'?s?|of|the|day|wordle|#?\d+))*\s*[:\-–]?\s*[\"'“*]*"
    r"([A-Za-z]{5})\b",
    re.I,
)


def answer_from(text, words):
    known = set(words)
    found = []
    for w in re.findall(r"\b[A-Za-z]{5}\b", str(text or "")):
        low = w.lower()
        if low in known and low not in found and w.isupper():
            found.append(low)
    for w in ANSWER_SAID.findall(str(text or "")):
        low = w.lower()
        if low in known and low not in found:
            found.insert(0, low)
    return found[0] if found else None


TILE_LABEL = re.compile(
    r"\b([a-z])\b[^a-z]{0,6}(correct|present|absent|in the wrong (?:spot|place|position)|not in (?:the )?word|"
    r"in the (?:right|correct) (?:spot|place|position))",
    re.I,
)


def read_label(label):
    m = TILE_LABEL.search(str(label or ""))
    if not m:
        return None, None
    word = m.group(2).lower()
    if "correct" in word or "right" in word:
        state = GREEN
    elif word == "present" or "wrong" in word:
        state = YELLOW
    else:
        state = GREY
    return m.group(1).lower(), state


def grid(history):
    squares = {GREEN: "🟩", YELLOW: "🟨", GREY: "⬛"}
    return "\n".join("".join(squares[c] for c in p) for _, p in history)
