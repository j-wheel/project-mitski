import re

from mitski.chat import guard
from mitski.chat.patterns import (
    ANY_URL,
    CHANNEL_MENTION,
    EVERYONE_MENTION,
    IMAGE_TAG,
    JUST_HI,
    LIST_LINE,
    LONE_TAG,
    REACTION_TAG,
    ROBOTIC,
    ROLE_MENTION,
    SERVILE,
    STICKER_TAG,
    USER_MENTION,
    close_tags,
)
from mitski.chat.policy import explicit
from mitski.core import voice
from mitski.core.component import Component
from mitski.core.metrics import Metrics
from mitski.core.text import chunks

AT_NAME = re.compile(r"(?<![\w@])@[A-Za-z][\w.]{1,31}")
FILE_NAME = re.compile(r"\b[\w-]+\.(?:mp4|mov|webm|mkv|png|jpe?g|gif|webp|mp3|wav|ogg)\b", re.I)
SPEAKER_PREFIX = re.compile(r"^\s*(?:assistant|user|bot)\s*:\s+", re.I)
ECHO_WORDS = 4
ECHO_GRAM = 4
ECHO_STITCHED_WORDS = 8
ECHO_COVER = 0.6
LINE_MAX = 1900
LEAK_WORDS = 6
LEAK_COVER = 0.5
MEDIA_TAG = re.compile(
    r"\[(?:youtube video|video|link|gif|image|img|pic|picture|photo|meme|media|screenshot|sticker|file|attachment|"
    r"audio|react(?:ion|s|ed|ing)?|search(?:ing)?|google(?:d|ing)?|query|tool|notes?|memory|memories|thinking|"
    r"recall(?:ing)?|plan)\b"
    r"[^\]]*\]",
    re.I,
)


def _norm(text):
    return re.sub(r"[^\w]+", " ", text.lower()).strip()


def _grams(words, n=ECHO_GRAM):
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


class DraftFilter(Component):
    def tidy(self, text, channel_id, others=()):
        text = self.llm.fmt.clean(text)
        said_before = {s.lower() for s in self.state.recent_said[channel_id]}
        keep_at = {str(n).lower() for n in others}
        other_prefix = None
        if others:
            other_prefix = re.compile(
                r"^\s*(" + "|".join(re.escape(n) for n in others) + r")\s*(?:\([^)]{0,60}\))?\s*:\s", re.I
            )
        own = self.messages.own_names()
        own_prefix = None
        if own:
            own_prefix = re.compile(
                r"^\s*(?:" + "|".join(re.escape(n) for n in own) + r")\s*(?:\([^)]{0,60}\))?\s*:\s+", re.I
            )
        lines, reacted, pictured = [], False, False
        images = getattr(self.app, "images", None)
        can_post = images is not None and images.able(self.app.get_channel(channel_id))
        for line in text.split("\n"):
            if other_prefix and other_prefix.match(line):
                break
            line = close_tags(line)
            stickers = [f"[sticker: {s.strip()}]" for s in STICKER_TAG.findall(line)]
            line = STICKER_TAG.sub("", line)
            reaction = [] if reacted else [f"[reaction: {r.strip()}]" for r in REACTION_TAG.findall(line)][:1]
            reacted = reacted or bool(reaction)
            line = REACTION_TAG.sub("", line)
            image = [] if pictured or not can_post else [f"[image: {q.strip()}]" for q in IMAGE_TAG.findall(line)][:1]
            pictured = pictured or bool(image)
            reaction += image
            line = IMAGE_TAG.sub("", line)
            line = MEDIA_TAG.sub("", line)
            line = ANY_URL.sub("", line)
            line = USER_MENTION.sub("", line)
            line = ROLE_MENTION.sub("", line)
            line = CHANNEL_MENTION.sub("", line)
            line = EVERYONE_MENTION.sub("", line)
            line = AT_NAME.sub(lambda m: m.group(0) if m.group(0)[1:].rstrip(".").lower() in keep_at else "", line)
            line = FILE_NAME.sub("", line)
            line = SPEAKER_PREFIX.sub("", line)
            if own_prefix:
                line = own_prefix.sub("", line)
            line = re.sub(r"^\s*\((?:replying|reply|answering) to [^)]{0,60}\)\s*:?\s*", "", line, flags=re.I)
            line = re.sub(r"[ \t]+", " ", line).strip()
            if LONE_TAG.fullmatch(line):
                line = ""
            line = re.sub(r"^(?:[,;]\s*|:\s+)(?=\w)", "", line)
            line = self._own_voice(line, own)
            line = guard.calm(line)
            if self.cfg.STRIP_PERIODS and line.endswith(".") and not line.endswith(".."):
                line = line[:-1].rstrip()
            for piece in [line] + stickers[:1] + reaction:
                if not piece or piece in {",", ";", "-", "*", '"', "'"}:
                    continue
                if lines and lines[-1].lower() == piece.lower():
                    continue
                if piece.lower() in said_before and piece not in reaction:
                    continue
                lines.extend(chunks(piece, LINE_MAX) if piece not in reaction else [piece])
        return lines[: self.cfg.MAX_LINES]

    @staticmethod
    def _own_voice(line, own):
        fixed = voice.to_first_person(line, own)
        if fixed != line:
            Metrics.event("third person fixed")
        return fixed

    def greeting(self, said):
        names = [re.escape(n) for n in self.messages.own_names() if n]
        own = re.compile(r"\b(?:" + "|".join(names) + r")\b", re.I) if names else None
        for part in said.split(" / "):
            part = USER_MENTION.sub("", part)
            part = own.sub("", part) if own else part
            if part.strip() and not JUST_HI.match(part.strip()):
                return False
        return True

    def echoed(self, lines, msgs):
        theirs = list(dict.fromkeys(self.messages.text(m) for m in list(msgs) if m.author.id != self.me.id))[-40:]
        whole = {_norm(t) for t in theirs} | {_norm(line) for t in theirs for line in t.split("\n")}
        blob = " " + " ".join(_norm(t) for t in theirs) + " "
        grams = set().union(*(_grams(_norm(t).split()) for t in theirs)) if theirs else set()
        out = []
        for ln in lines:
            norm = _norm(ln)
            if len(norm) < 8:
                continue
            words = norm.split()
            mine = _grams(words)
            stitched = len(words) >= ECHO_STITCHED_WORDS and mine and len(mine & grams) / len(mine) >= ECHO_COVER
            if norm in whole or f" {norm} " in blob or stitched:
                out.append(ln)
        return out

    def leaked(self, lines, internal, msgs=()):
        if not internal:
            return []
        chat = set().union(*(_grams(_norm(self.messages.text(m)).split()) for m in msgs)) if msgs else set()
        told = _grams(_norm(internal).split()) - chat
        out = []
        for ln in lines:
            words = _norm(ln).split()
            mine = _grams(words)
            if len(words) >= LEAK_WORDS and mine and len(mine & told) / len(mine) >= LEAK_COVER:
                out.append(ln)
        return out

    def repeated(self, lines, channel):
        if channel is None:
            return []
        recent = list(self.state.recent_said.get(channel.id, ()))[-8:]
        return [ln for ln in lines if guard.repeats(ln, recent)]

    def problem(
        self,
        lines,
        msgs,
        honest=False,
        adult=True,
        direct=False,
        channel=None,
        minors=False,
        said=None,
        work=False,
        joking=False,
        baited=False,
        internal="",
    ):
        if self.app.blacklist.found_in(lines):
            return "blacklisted"
        if self.leaked(lines, internal, msgs):
            return "leaked notes"
        if any(guard.internal(ln) for ln in lines):
            return "internal stuff"
        if any(guard.gibberish(ln) for ln in lines):
            return "gibberish"
        if said and guard.laughing_at_nothing(lines, said, joking):
            return "laughing at nothing"
        if baited and guard.plays_the_ai_game(lines):
            return "ai game"
        if self.repeated(lines, channel):
            return "repetitive"
        if any(ROBOTIC.search(ln) for ln in lines):
            return "robotic"
        if guard.does_the_work(lines, asked=work):
            return "doing the work"
        if any(self.app.identity.wrong(ln) for ln in lines):
            return "out of character"
        if said and lines and all(JUST_HI.match(ln) for ln in lines) and not self.greeting(said):
            return "off topic"
        if any(SERVILE.search(ln) for ln in lines) or sum(1 for ln in lines if LIST_LINE.match(ln)) >= 2:
            return "servile"
        if not adult and any(explicit(ln) for ln in lines):
            return "explicit"
        if channel is not None and any(self.app.policy.breaks(ln, channel, minors) for ln in lines):
            return "not safe"
        if direct and any(voice.opens_with_she(ln) for ln in lines):
            return "third person"
        copied = self.echoed(lines, msgs)
        total = sum(len(ln) for ln in lines) or 1
        if (
            len(copied) >= 2
            or sum(len(ln) for ln in copied) >= 0.5 * total
            or any(len(_norm(ln).split()) >= ECHO_WORDS for ln in copied)
        ):
            return "echo"
        return None
