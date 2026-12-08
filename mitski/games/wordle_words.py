import math
import re
from collections import Counter

GREEN, YELLOW, GREY = "g", "y", "-"
WORD = re.compile(r"^[a-z]{5}$")
OPENERS = ("crane", "slate", "trace", "crate", "stare", "raise", "arise", "salet", "least", "roate")
WORD_LIST_URLS = (
    "https://raw.githubusercontent.com/tabatkins/wordle-list/main/words",
    "https://raw.githubusercontent.com/dwyl/english-words/master/words_alpha.txt",
)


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


def _score(guess, candidates):
    groups = Counter(feedback(guess, w) for w in candidates)
    total = len(candidates)
    return -sum(n / total * math.log2(n / total) for n in groups.values())


def pick(candidates, allowed, history, rng=None, wide=400):
    if not candidates:
        return None
    if len(candidates) <= 2:
        return candidates[0]
    if not history:
        openers = [w for w in OPENERS if w in set(allowed) or w in set(candidates)]
        if openers:
            return (rng.choice(openers) if rng else openers[0]) if len(candidates) > 50 else candidates[0]
    pool = list(candidates)
    if len(candidates) > 3:
        sample = allowed if len(allowed) <= wide else _spread(allowed, wide)
        pool = list(dict.fromkeys(candidates[:wide] + sample))
    sample_candidates = candidates if len(candidates) <= 600 else _spread(candidates, 600)
    in_set = set(candidates)
    return max(pool, key=lambda w: (_score(w, sample_candidates), w in in_set))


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


def read_states(states):
    names = {"correct": GREEN, "present": YELLOW, "absent": GREY}
    return "".join(names.get(str(s).lower(), "?") for s in states)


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
