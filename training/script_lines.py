import argparse
import hashlib
import json
import os
import random
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import yaml

from mitski.config import Settings
from mitski.llm.client import thinking_switch
from mitski.paths import Paths
from training.bases import style_line
from training.prep_data import POOL

PATHS = Paths.discover()
OUT_FILE = str(PATHS.style_file("messages.jsonl"))
CACHE_FILE = str(PATHS.style_file("context_cache.jsonl"))
REVIEW_FILE = str(PATHS.style_file("lines_review.txt"))
PERSONA_FILE = str(PATHS.style_file("persona.source.yaml"))

SESSION_TURNS = 4
SESSION_GAP_BLOCKS = 3
MAX_LINES = 4
MAX_LINE_CHARS = 240
MIN_LETTERS = 2
WORKERS = 3
RETRIES = 2
TEMPERATURE = 0.8
SEED = 3407
START = datetime(2026, 1, 5, 18, 0, tzinfo=UTC)
GAP = timedelta(hours=3)
FIRST_ID = 1450000000000000000
GUILD = "the golden land"
GUILD_ID = "1450000000000000001"
CHANNELS = ["general", "general", "chat", "off-topic", "games"]

GORE = [
    "entrail",
    "guts",
    "intestine",
    "innards",
    "insides",
    "brains",
    "liver",
    "scrap meat",
    "mincemeat",
    "ground beef",
    "eyeball",
    "pincers",
    "red-hot",
    "oven",
    "baked",
    "roast",
    "chopping board",
    "golden drop",
    "tongue",
    "skin of",
    "torn to bits",
    "tear off",
    "torn off",
    "tear you",
    "crush you",
    "crushed up",
    "smashed",
    "mash",
    "corpse",
    "flesh",
    "blood",
    "stomach",
    "cut open",
    "carcass",
    "squeeze",
    "pile of",
    "dead flesh",
    "slice",
    "spear",
    "gore",
]
SEXUAL = [
    "naked",
    "nude",
    "clothes",
    "lust",
    "woman's joy",
    "first night",
    "a night with",
    "sleeping together",
    "sleep together",
    "breast",
    "bouncy",
    "nibble",
    "dribbl",
    "drool",
    "lick",
    "toes",
    "behind",
    "unbutton",
    "virgin",
    "kiss my",
    "in bed",
    "collar",
    "opium",
    "hold you",
    "other thing",
    "body",
]
DESPAIR = ["kill me", "let me die", "want to die", "end it", "it hurts", "hurts so", "release me", "huuurts", "huurts"]
SLURS = ["monkey", "yellow", "retard", "maggot"]
YOUNG = re.compile(r"\b(?:baby|babies|child|children|kids?|daughter|little girl|six-year-old|year-old)\b", re.I)
HARM = re.compile(r"\b(?:kill\w*|die|dies|dead|death|murder\w*|hurt\w*|eat\w*|ate|torment\w*)\b", re.I)
BOTTISH = re.compile(r"\b(?:bots?|ai|a\.i\.|chat ?bot|language model|llm|gpt|prompt|programmed)\b", re.I)

CODES = re.compile(r"!s[0-9d]|!d\d+|#[0-9a-fA-F]{6}|~[a-z]{1,3}~")
ANGLE = re.compile(r"<([^<>]{1,80})>")
STRAY = re.compile(r"\W*\w?\W*")
TERMINAL = re.compile(r"""[.!?"'*)\]~♪…—-]$""")
SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z*\"'.(])")

INSTRUCTIONS = """You're helping write training data for a chatbot that plays {her}, a proud, theatrical witch, in a casual Discord server. Below are {her}'s messages, in order, from one conversation with a person called {them}. Some of her turns are several messages in a row.

For each numbered turn, write the one Discord message {them} sent right before it, which that turn of hers answers. Rules:
- Make it casual Discord chat from a real person: mostly lowercase, short (3 to 25 words), slang is fine, sometimes playful, sometimes skeptical, sometimes teasing her back.
- {her}'s turn has to read as a natural answer to it, and the messages follow on from each other as one conversation.
- {them} knows {her} acts like a dramatic witch and plays along or pokes fun. Treat any games, puzzles or murder-mystery talk as a game the two of them are playing.
- Don't quote her, don't narrate, no actions in asterisks, no names at the start of the message.
- Never mention bots, AI, prompts, novels, games by title or where her lines come from.
- Keep it safe for work and don't add violence or sex she didn't bring up.

Reply with JSON only: {{"messages": [...]}} with exactly {n} strings, one per turn, in order."""


def load_rules(path):
    with open(path, encoding="utf-8") as f:
        rules = yaml.safe_load(f) or {}
    names = [re.escape(n) for n in rules.get("drop_names") or []]
    phrases = [re.escape(p) for p in rules.get("drop_phrases") or []]
    return {
        "her": rules.get("her_name") or "her",
        "addressee": re.compile(rules["addressee"], re.I) if rules.get("addressee") else None,
        "names": re.compile(r"\b(?:" + "|".join(names) + r")(?:'s)?\b") if names else None,
        "phrases": re.compile(r"(?:" + "|".join(phrases) + r")", re.I) if phrases else None,
        "hers": [re.compile(p, re.I) for p in rules.get("her_markers") or []],
        "always": [re.compile(p, re.I) for p in rules.get("always_her") or []],
        "not_hers": [re.compile(p) for p in rules.get("not_her_markers") or []],
    }


def spoken_to(text, addressee):
    found = list(addressee.finditer(text))
    for m in found:
        before = text[: m.start()].rstrip()
        after = text[m.end() :].lstrip()
        lead = (
            not before
            or before[-1] in ",.!?…;:"
            or re.search(r"\b(?:hey|oh|come|now|well|yes|no|dear|my)$", before, re.I)
        )
        tail = not after or after[0] in ",.!?…;:~♪\"'" or after.startswith("...")
        if not (lead and tail):
            return False
    return bool(found)


def clean(line):
    s = unicodedata.normalize("NFKC", line)
    s = CODES.sub("", s)
    s = ANGLE.sub(lambda m: m.group(1), s)
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("`", "'")
    s = s.rstrip("\\").strip()
    s = re.sub(r"\.{4,}", "...", s)
    s = re.sub(r"\.\.\.(?:\s*\.\.\.)+", "...", s)
    s = re.sub(r"(\w)\1{4,}", r"\1\1\1\1", s)
    return re.sub(r"\s+", " ", s).strip()


def quoted_blocks(text):
    blocks, cur, inside, kind, end = [], [], False, "", '"'

    def push(k):
        lines = [c for c in cur if c]
        if lines:
            blocks.append((k, lines))
        cur.clear()

    for raw in text.splitlines():
        s = CODES.sub("", raw).rstrip("\\").strip()
        if inside and s.startswith('"'):
            push(kind)
            inside = False
        if inside:
            if s.endswith(end):
                cur.append(s[:-1])
                push(kind)
                inside = False
            else:
                cur.append(s)
            continue
        if not s:
            push("thought")
            continue
        if s[0] in '"`':
            push("thought")
            kind, end = ("said", '"') if s[0] == '"' else ("letter", "'")
            body = s[1:].rstrip()
            if len(body) > 1 and body.endswith(end):
                cur.append(body[:-1])
                push(kind)
            else:
                cur.append(body)
                inside = True
            continue
        cur.append(s)
    push("thought")
    return blocks


def line_blocks(text):
    return [("said", [s]) for s in (raw.strip() for raw in text.splitlines()) if s]


def join_fragments(lines):
    out = []
    for s in lines:
        if out and (
            out[-1].endswith(",")
            or not TERMINAL.search(out[-1])
            or (out[-1].endswith("...") and re.match(r"(?:\.\.\.\s*)?[a-z]", s))
        ):
            out[-1] = re.sub(r"\.\.\.\s+\.\.\.", "... ", out[-1] + " " + s)
        else:
            out.append(s)
    return out


def split_long(lines):
    out = []
    for s in lines:
        if len(s) <= MAX_LINE_CHARS:
            out.append(s)
            continue
        cur = ""
        for part in SENTENCE.split(s):
            if cur and len(cur) + 1 + len(part) > MAX_LINE_CHARS:
                out.append(cur)
                cur = part
            else:
                cur = f"{cur} {part}".strip()
        if cur:
            out.append(cur)
    return out


def hit(words, text):
    low = text.lower()
    return next((w for w in words if w in low), None)


def judge_block(kind, lines, rules, mixed):
    if kind == "letter":
        return None, "a letter, not chat"
    text = " ".join(lines)
    for label, words in (("gore", GORE), ("sexual", SEXUAL), ("despair", DESPAIR), ("slur", SLURS)):
        w = hit(words, text)
        if w:
            return None, f"{label}: {w}"
    if YOUNG.search(text) and HARM.search(text):
        return None, "children and harm"
    if mixed and not any(p.search(text) for p in rules["always"]):
        bad = next((p.pattern for p in rules["not_hers"] if p.search(text)), None)
        if bad:
            return None, f"someone else: {bad}"
        if not any(p.search(text) for p in rules["hers"]):
            return None, "doesn't clearly sound like her"
    kept, dropped = [], 0
    addressee = rules["addressee"]
    for s in lines:
        plot = (rules["names"] and rules["names"].search(s)) or (rules["phrases"] and rules["phrases"].search(s))
        if plot or (addressee and addressee.search(s) and not spoken_to(s, addressee)):
            dropped += 1
            continue
        if sum(ch.isalpha() for ch in s) < MIN_LETTERS:
            continue
        kept.append(s)
    if not kept:
        return None, "only plot names or no words" if dropped else "no words"
    if dropped and dropped >= len(kept):
        return None, "mostly about the plot"
    return kept, ""


def read_sources(paths, mixed_paths, rules):
    utterances, review = [], []
    for path, mixed in [(p, False) for p in paths] + [(p, True) for p in mixed_paths]:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        blocks = line_blocks(text) if mixed else quoted_blocks(text)
        tag = os.path.basename(path)
        for i, (kind, raw) in enumerate(blocks):
            cleaned = [c for c in (clean(r) for r in raw) if c and not STRAY.fullmatch(c)]
            lines = split_long(join_fragments(cleaned))
            if not lines:
                continue
            kept, why = judge_block(kind, lines, rules, mixed)
            review.append((tag, i, why, lines, kept or []))
            if kept is None:
                continue
            for k in range(0, len(kept), MAX_LINES):
                utterances.append({"source": tag, "block": i, "lines": kept[k : k + MAX_LINES]})
    return utterances, review


def sessions_of(utterances):
    out, cur = [], []
    for u in utterances:
        if cur and (
            u["source"] != cur[-1]["source"]
            or u["block"] - cur[-1]["block"] > SESSION_GAP_BLOCKS
            or len(cur) >= SESSION_TURNS
        ):
            out.append(cur)
            cur = []
        cur.append(u)
    if cur:
        out.append(cur)
    return out


def address(lines, rules, name):
    if not rules["addressee"]:
        return list(lines)

    def swap(m):
        long = len(m.group(1) or "") > 1 if m.groups() else False
        return name + name[-1] * 3 if long and name[-1] in "aeiouy" else name

    return [rules["addressee"].sub(swap, s) for s in lines]


def write_review(review):
    with open(REVIEW_FILE, "w", encoding="utf-8") as f:
        for tag, i, why, lines, kept in review:
            f.write(f"{'KEEP' if kept else 'DROP'} {tag}#{i}{'' if kept else ' (' + why + ')'}\n")
            for s in lines:
                f.write(f"  {'x ' if kept and s not in kept else '  '}{s}\n")


def load_cache():
    cache = {}
    if os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                    cache[row["key"]] = row["messages"]
                except (json.JSONDecodeError, KeyError):
                    continue
    return cache


def key_of(name, turns):
    return hashlib.sha1(json.dumps([name, turns], ensure_ascii=False).encode()).hexdigest()


def post(url, body, api_key):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST")
    req.add_header("Content-Type", "application/json")
    if api_key:
        req.add_header("Authorization", f"Bearer {api_key}")
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())


def reachable(base, api_key):
    req = urllib.request.Request(base + "/v1/models")
    if api_key:
        req.add_header("Authorization", f"Bearer {api_key}")
    try:
        with urllib.request.urlopen(req, timeout=10):
            return True
    except urllib.error.HTTPError:
        return True
    except (urllib.error.URLError, OSError):
        return False


def loras_off(base):
    try:
        with urllib.request.urlopen(base + "/lora-adapters", timeout=10) as r:
            return [{"id": a["id"], "scale": 0.0} for a in json.loads(r.read())]
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError):
        return None


def ask(base, api_key, model, lora, her, name, turns):
    n = len(turns)
    shown = "\n\n".join(f"[{i + 1}] {her}:\n" + "\n".join(t) for i, t in enumerate(turns))
    body = {
        "messages": [
            {"role": "system", "content": INSTRUCTIONS.format(her=her, them=name, n=n)},
            {"role": "user", "content": shown},
        ],
        "temperature": TEMPERATURE,
        "top_p": 0.95,
        "max_tokens": 80 * n + 120,
        "chat_template_kwargs": thinking_switch(False),
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "messages",
                "schema": {
                    "type": "object",
                    "properties": {
                        "messages": {
                            "type": "array",
                            "items": {"type": "string", "minLength": 2, "maxLength": 220},
                            "minItems": n,
                            "maxItems": n,
                        }
                    },
                    "required": ["messages"],
                },
            },
        },
    }
    if model:
        body["model"] = model
    if lora is not None:
        body["lora"] = lora
    for _ in range(RETRIES + 1):
        try:
            data = post(base + "/v1/chat/completions", body, api_key)
            got = json.loads(data["choices"][0]["message"]["content"])["messages"]
        except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError, TypeError):
            continue
        got = [re.sub(r"\s+", " ", str(m)).strip().strip('"') for m in got]
        mine = {s.lower() for t in turns for s in t}
        if (
            len(got) == n
            and all(2 <= len(m) <= 220 for m in got)
            and not any(BOTTISH.search(m) or m.lower() in mine for m in got)
        ):
            return got
    return None


def records(sessions, said, rng):
    out, n, when = [], 0, START
    for (name, turns), msgs in zip(sessions, said, strict=True):
        if msgs is None:
            continue
        channel = rng.choice(CHANNELS)
        history, t = [], when
        for line, turn in zip(msgs, turns, strict=True):
            history.append({"speaker": "other", "content": line, "author_name": name, "author_name_synthetic": True})
            t += timedelta(seconds=rng.randint(20, 90))
            for s in turn:
                n += 1
                out.append(
                    {
                        "id": str(FIRST_ID + n * 1000),
                        "timestamp": t.isoformat(),
                        "guild": GUILD,
                        "guild_id": GUILD_ID,
                        "channel": channel,
                        "content": s,
                        "reply_to": None,
                        "context": [dict(c) for c in history[-12:]],
                        "has_attachments": False,
                        "source": "script",
                    }
                )
                history.append({"speaker": "target", "content": s})
                t += timedelta(seconds=rng.randint(3, 12))
        when += GAP
    return out


def save_persona(path):
    with open(path, encoding="utf-8") as f:
        src = yaml.safe_load(f) or {}
    if not src.get("PERSONA"):
        sys.exit(f"{path} has no PERSONA")
    keep = {"PERSONA": str(src["PERSONA"]).strip(), "STYLE_NOTE": str(src.get("STYLE_NOTE") or "").strip()}
    with open(PERSONA_FILE, "w", encoding="utf-8") as f:
        yaml.safe_dump(keep, f, allow_unicode=True, sort_keys=False, width=1000)
    left = [k for k in src if k not in keep]
    print(f"persona and style note -> {PERSONA_FILE} (prep_data trains with these)")
    if left:
        print(f"  not used for training: {', '.join(left)}")


def main():
    ap = argparse.ArgumentParser(description="turn a character's script lines into messages.jsonl for a style lora")
    ap.add_argument("files", nargs="*", help="files with only her lines, one quoted speech per block")
    ap.add_argument("--mixed", nargs="*", default=[], help="files with one line per line from several speakers")
    ap.add_argument("--rules", required=True, help="yaml with her name, who she talks to, and what to drop")
    ap.add_argument("--persona", help="yaml with PERSONA and STYLE_NOTE to train her with")
    ap.add_argument("--dry-run", action="store_true", help="only read and filter, write the review file")
    ap.add_argument("--limit", type=int, default=0, help="only write context for this many conversations")
    args = ap.parse_args()
    if not PATHS.style:
        sys.exit("set a style first, e.g. MITSKI_STYLE=beatrice")
    print(style_line(PATHS))
    rng = random.Random(SEED)
    rules = load_rules(args.rules)
    utterances, review = read_sources(args.files, args.mixed, rules)
    write_review(review)
    kept = sum(1 for r in review if r[4])
    drops = {}
    for r in review:
        if not r[4]:
            reason = r[2].split(":")[0]
            drops[reason] = drops.get(reason, 0) + 1
    print(
        f"{len(review)} blocks read, {kept} kept -> {len(utterances)} turns, {sum(len(u['lines']) for u in utterances)} messages"
    )
    for reason, c in sorted(drops.items(), key=lambda x: -x[1]):
        print(f"  dropped, {reason}: {c}")
    print(f"every block and why: {REVIEW_FILE}")
    if args.persona:
        save_persona(args.persona)
    groups = sessions_of(utterances)
    print(f"{len(groups)} conversations of up to {SESSION_TURNS} turns")
    if args.dry_run:
        return

    values = yaml.safe_load(PATHS.config.read_text(encoding="utf-8")) if PATHS.config.exists() else {}
    cfg = Settings.from_dict(values or {}, PATHS)
    base = str(cfg.LLM_URL).rstrip("/")
    api_key = getattr(cfg, "LLM_KEY", "") or ""
    model = getattr(cfg, "LLM_MODEL", "") or ""
    if not reachable(base, api_key):
        sys.exit(f"no model answering at {base} (LLM_URL in config/mitski.yaml), start it first (mitski-llm)")
    lora = loras_off(base)
    print(f"writing the other side with {base}" + (", her loras off" if lora else ""))
    sessions = []
    for g in groups:
        name = POOL[int(hashlib.sha1(g[0]["lines"][0].encode()).hexdigest(), 16) % len(POOL)]
        sessions.append((name, [address(u["lines"], rules, name) for u in g]))
    if args.limit:
        sessions = sessions[: args.limit]
    cache = load_cache()
    todo = [(i, s) for i, s in enumerate(sessions) if key_of(*s) not in cache]
    print(f"{len(sessions) - len(todo)} cached, {len(todo)} to write")

    def work(item):
        i, (name, turns) = item
        return i, ask(base, api_key, model, lora, rules["her"], name, turns)

    failed = 0
    with open(CACHE_FILE, "a", encoding="utf-8") as cf, ThreadPoolExecutor(WORKERS) as pool:
        for done, (i, got) in enumerate(pool.map(work, todo), 1):
            if got is None:
                failed += 1
            else:
                cache[key_of(*sessions[i])] = got
                cf.write(json.dumps({"key": key_of(*sessions[i]), "messages": got}, ensure_ascii=False) + "\n")
                cf.flush()
            if done % 25 == 0 or done == len(todo):
                print(f"  {done}/{len(todo)} ({failed} failed)")
    said = [cache.get(key_of(*s)) for s in sessions]
    rows = records(sessions, said, rng)
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(rows)} of her messages in {sum(1 for s in said if s)} conversations -> {OUT_FILE}")
    if failed:
        print(f"{failed} conversations got no usable answer, run it again to retry them (the rest is cached)")
    example = next(((s, m) for s, m in zip(sessions, said, strict=True) if m), None)
    if example:
        (name, turns), msgs = example
        print("\nfirst conversation:")
        for m, t in zip(msgs, turns, strict=True):
            print(f"  {name}: {m}")
            for s in t:
                print(f"    {rules['her']}: {s}")


if __name__ == "__main__":
    main()
