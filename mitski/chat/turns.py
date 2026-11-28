import re

# words a message almost never ends on when the person is done ("i was gonna say but", "and my")
OPEN_ENDS = {
    "and", "but", "or", "because", "cuz", "cus", "bc", "like", "if", "also", "plus", "the", "a", "an", "my",
    "your", "ur", "their", "im", "i'm", "um", "uh", "umm", "uhh", "e", "mas", "tipo",
}  # fmt: skip
# whole messages that only open something ("wait", "ok so", "guys")
LEAD_INS = {
    "wait", "ok so", "okay so", "guys", "listen", "ok wait", "wait wait", "hold on", "question",
    "quick question", "ok listen", "so like", "um", "uh", "hmm so", "ok but", "so basically",
}  # fmt: skip
DANGLING = re.compile(r"[,:]$")
FACE = re.compile(r"[:;=][\-^']?[)(dDpP3/\\|oO\]\[]$")
EMOJI = re.compile(r"(?::[\w~-]+:|<a?:\w+:\d+>)$")
WORD = re.compile(r"[a-z0-9à-ÿ']+")
# "like" as a verb ends a message fine ("what do u look like", "the one i don't like")
LIKE_VERB = {
    "look", "looks", "looked", "dont", "don't", "didnt", "didn't", "doesnt", "doesn't", "i", "you", "u", "we",
    "they", "would", "wouldn't", "wouldnt", "really", "actually",
}  # fmt: skip


def looks_unfinished(text):
    text = (text or "").strip().lower().replace("’", "'")
    if not text or text.endswith("?") or "http" in text[-60:] or FACE.search(text) or EMOJI.search(text):
        return False
    if DANGLING.search(text):
        return True
    bare = re.sub(r"[^\w\s']", "", text).strip()
    if bare in LEAD_INS:
        return True
    words = WORD.findall(text)
    if len(words) < 2 or words[-1] not in OPEN_ENDS:
        return False
    return not (words[-1] == "like" and words[-2] in LIKE_VERB)
