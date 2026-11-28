import argparse
import asyncio
import json
import math
import random
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

import aiohttp
import yaml

from evals.replay import her_settings, her_typing
from mitski.chat.practice import her_lines
from mitski.config.schema import OPTIONS
from mitski.core import logs
from mitski.paths import Paths
from mitski.testing.world import build_world, instant_sleep

FOLDS = 5
MAX_N = 4
MIN_TELL_COUNT = 5
TELLS_SHOWN = 8
FEW_PAIRS = 100
CAPS = re.compile(r"\b[A-Z]{2,}\b")
EMOJI = re.compile(r":[\w~-]+:|[\U0001F000-\U0001FAFF☀-➿]")
FEATURES = (
    ("ends with ?", lambda t: t.rstrip().endswith("?")),
    ("has a CAPS word", lambda t: bool(CAPS.search(t))),
    ("has an apostrophe", lambda t: "'" in t or "’" in t),
    ("has an emoji", lambda t: bool(EMOJI.search(t))),
    ("ends with a period", lambda t: t.rstrip().endswith(".") and not t.rstrip().endswith("..")),
    ("starts with a capital", lambda t: t[:1].isupper()),
    ("more than one message", lambda t: "\n" in t.strip()),
)


def items_from(path, limit=None, seed=0):
    out = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f):
            if not line.strip():
                continue
            row = json.loads(line)
            messages = row["messages"]
            system = messages[0]["content"] if messages and messages[0]["role"] == "system" else ""
            turns = [[m["role"], m["content"]] for m in messages if m["role"] != "system"]
            hers = [i for i, (role, _) in enumerate(turns) if role == "assistant"]
            learn = row.get("learn")
            for k, i in enumerate(hers):
                if learn is not None and k not in learn:
                    continue
                if i == 0 or not turns[i][1].strip():
                    continue
                out.append(
                    {
                        "id": f"{n}.{k}",
                        "system": system,
                        "turns": turns[:i],
                        "notes": row.get("notes"),
                        "real": turns[i][1].strip(),
                    }
                )
    random.Random(seed).shuffle(out)
    return out[:limit] if limit else out


def parse_overrides(items):
    out = {}
    for item in items:
        key, sep, value = item.partition("=")
        key = key.strip().upper()
        if not sep or key not in OPTIONS:
            raise ValueError(f"--set wants KEY=VALUE with a mitski.yaml option, got {item!r}")
        out[key] = yaml.safe_load(value) if value.strip() else ""
    return out


async def write(app, prompt, channel_id, raw):
    text = await app.llm.generate(prompt)
    if raw:
        return [ln for ln in text.strip().split("\n") if ln.strip()]
    # like the bot: cleaned up, and a broken line never goes out. nothing left = written again
    return her_lines(app, text, channel_id)


async def generate(items, live, raw=False, base=None, progress=sys.stderr):
    pairs = []
    with tempfile.TemporaryDirectory() as root, instant_sleep():
        world = build_world(Paths(Path(root)), {**(base or {}), "LLM_URL": live})
        world.app.http = aiohttp.ClientSession()
        try:
            await world.app.llm.probe()
            app, rng = world.app, random.Random(1)
            for n, item in enumerate(items, 1):
                prompt = app.llm.fmt.chat(item["system"], item["turns"], item["notes"])
                for _ in range(1 if raw else 2):
                    lines = await write(app, prompt, world.channel.id, raw)
                    if lines:
                        break
                if not raw:
                    lines = app.style.reply(lines, rng=rng)
                fake = "\n".join(lines).strip()
                if fake:
                    pairs.append({"id": item["id"], "real": item["real"], "fake": fake})
                if n % 20 == 0:
                    progress.write(f"  {n}/{len(items)} written\n")
        finally:
            await world.app.tasks.cancel_all()
            await world.app.http.close()
    return pairs


def bucket(n, edges):
    return next((i for i, e in enumerate(edges) if n < e), len(edges))


def tokens(text):
    s = "\x02" + text + "\x03"
    out = [s[i : i + n] for n in range(1, MAX_N + 1) for i in range(len(s) - n + 1)]
    out.append(f"\x01len{bucket(len(text), (5, 10, 20, 40, 80))}")
    out.append(f"\x01lines{min(text.count(chr(10)) + 1, 4)}")
    out += [f"\x01{name}" for name, test in FEATURES if test(text)]
    return out


class Bayes:
    def __init__(self, real, fake):
        self.counts = {"real": Counter(), "fake": Counter()}
        for t in real:
            self.counts["real"].update(tokens(t))
        for t in fake:
            self.counts["fake"].update(tokens(t))
        self.vocab = set(self.counts["real"]) | set(self.counts["fake"])
        self.totals = {k: sum(c.values()) + len(self.vocab) for k, c in self.counts.items()}

    def weight(self, token):
        r = (self.counts["real"][token] + 1) / self.totals["real"]
        f = (self.counts["fake"][token] + 1) / self.totals["fake"]
        return math.log(r / f)

    def score(self, text):
        return sum(self.weight(t) for t in tokens(text) if t in self.vocab)


def cross_validate(pairs, seed=0):
    order = list(range(len(pairs)))
    random.Random(seed).shuffle(order)
    right = pair_right = 0
    for fold in range(FOLDS):
        test = set(order[fold::FOLDS])
        train = [p for i, p in enumerate(pairs) if i not in test]
        model = Bayes([p["real"] for p in train], [p["fake"] for p in train])
        for i in test:
            real, fake = model.score(pairs[i]["real"]), model.score(pairs[i]["fake"])
            right += (real > 0) + (fake <= 0)
            pair_right += real > fake
    n = len(pairs)
    return right / (2 * n), pair_right / n


def readable(token):
    if token.startswith("\x01"):
        return token[1:]
    return repr(token.replace("\x02", "^").replace("\x03", "$").replace("\n", "⏎"))


def tells(pairs):
    model = Bayes([p["real"] for p in pairs], [p["fake"] for p in pairs])
    common = [t for t in model.vocab if model.counts["real"][t] + model.counts["fake"][t] >= MIN_TELL_COUNT]
    ranked = sorted(common, key=model.weight)

    def shown(found):
        return [(readable(t), model.counts["real"][t], model.counts["fake"][t]) for t in found]

    return shown(ranked[:TELLS_SHOWN]), shown(ranked[::-1][:TELLS_SHOWN])


def share_of(pairs, side, test):
    return sum(1 for p in pairs if test(p[side])) / len(pairs)


def median_chars(pairs, side):
    return sorted(len(p[side]) for p in pairs)[len(pairs) // 2]


def features(pairs):
    out = [(name, share_of(pairs, "real", test), share_of(pairs, "fake", test)) for name, test in FEATURES]
    return out, median_chars(pairs, "real"), median_chars(pairs, "fake")


def floor(pairs, rounds=3):
    real = [p["real"] for p in pairs]
    if len(real) < 20:
        return None
    got = []
    for seed in range(rounds):
        shuffled = random.Random(seed).sample(real, len(real))
        half = len(shuffled) // 2
        split = [{"real": a, "fake": b} for a, b in zip(shuffled[:half], shuffled[half : 2 * half], strict=True)]
        got.append(cross_validate(split, seed)[0])
    return sum(got) / len(got)


def evaluate(pairs, seed=0):
    accuracy, pairwise = cross_validate(pairs, seed)
    fake_tells, real_tells = tells(pairs)
    feats, real_len, fake_len = features(pairs)
    return {
        "pairs": len(pairs),
        "accuracy": accuracy,
        "accuracy_se": math.sqrt(accuracy * (1 - accuracy) / (2 * len(pairs))),
        "pairwise": pairwise,
        "floor": floor(pairs),
        "copies": sum(p["real"].strip().lower() == p["fake"].strip().lower() for p in pairs),
        "fake_tells": fake_tells,
        "real_tells": real_tells,
        "features": feats,
        "median_chars": (real_len, fake_len),
    }


def verdict(accuracy, base=None):
    gap = accuracy - (base if base is not None else 0.5)
    if gap <= 0.05:
        return "it can barely tell her apart from the real thing"
    if gap <= 0.15:
        return "she has a few tells"
    if gap <= 0.3:
        return "she's fairly easy to tell apart"
    return "she's easy to tell apart"


def report(m, out=sys.stdout, old=None):
    w = out.write
    w(f"{m['pairs']} chats: her real reply next to one her model wrote for the same chat\n\n")
    w(
        f"a classifier tells them apart {m['accuracy']:.0%} of the time (±{1.96 * m['accuracy_se']:.0%}), 50% = it can't\n"
    )
    w(f"shown both, it picks the real one {m['pairwise']:.0%} of the time\n")
    base = m.get("floor")
    if base is not None:
        w(f"her real messages split in two halves score {base:.0%}: that's the best her model can get here\n")
    w(f"-> {verdict(m['accuracy'], base)}\n")
    if m["pairs"] < FEW_PAIRS:
        w(f"(only {m['pairs']} chats, so the number moves a lot between runs; more val data makes it steadier)\n")
    if m["copies"]:
        w(f"{m['copies']} of her model's replies were exactly her real one: it may have seen these chats in training\n")
    real_len, fake_len = m["median_chars"]
    w(f"\nmedian length: real {real_len} characters, her model {fake_len}\n")
    w(f"{'':24}{'real':>8}{'model':>8}\n")
    for name, real, fake in m["features"]:
        flag = "   <-" if abs(real - fake) >= 0.1 else ""
        w(f"{name:24}{real:>8.0%}{fake:>8.0%}{flag}\n")
    w("\nwhat gives her model away (seen in real / in hers):\n")
    for token, real, fake in m["fake_tells"]:
        w(f"  {token:28} {real:>5} / {fake}\n")
    w("what the real her does that her model doesn't:\n")
    for token, real, fake in m["real_tells"]:
        w(f"  {token:28} {real:>5} / {fake}\n")
    if old:
        w(
            f"\ncompared with before: told apart {old['accuracy']:.0%} -> {m['accuracy']:.0%}, "
            f"picked out {old['pairwise']:.0%} -> {m['pairwise']:.0%} (lower is better)\n"
        )


def main(argv=None):
    paths = Paths.discover(create=False)
    parser = argparse.ArgumentParser(
        description="computational turing test: can a classifier tell her real messages from her model's?"
    )
    parser.add_argument("--live", metavar="URL", help="her llama-server, to write the replies")
    parser.add_argument("--file", default=str(paths.data_file("val.jsonl")), help="chats with her real replies")
    parser.add_argument("-n", type=int, default=300, help="at most this many chats")
    parser.add_argument("--raw", action="store_true", help="her model's text as it comes out, without how she types")
    parser.add_argument(
        "--pairs", metavar="JSON", help="grade replies saved earlier with --json instead of writing new ones"
    )
    parser.add_argument("--json", dest="json_out", help="save the replies and the results")
    parser.add_argument("--compare", metavar="JSON", help="compare with results saved earlier with --json")
    parser.add_argument(
        "--set",
        dest="overrides",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="try a setting without editing mitski.yaml, e.g. --set PRESENCE_PENALTY=0 (can be given more than once)",
    )
    args = parser.parse_args(argv)
    try:
        overrides = parse_overrides(args.overrides)
    except ValueError as e:
        parser.error(str(e))
    sys.stdout.reconfigure(encoding="utf-8")
    if args.pairs:
        pairs = json.loads(Path(args.pairs).read_text(encoding="utf-8"))["replies"]
    else:
        if not args.live:
            parser.error("needs --live (her llama-server) to write replies, or --pairs with replies saved earlier")
        if "train" in Path(args.file).name:
            print("note: her lora was trained on these chats, so her model may just remember the real replies")
        logs.setup("WARNING")
        items = items_from(args.file, args.n)
        if not items:
            sys.exit(f"no chats with her replies in {args.file}")
        print(
            f"writing {len(items)} replies with her model at {args.live}"
            + (" (raw)" if args.raw else "")
            + "".join(f", {k}={v}" for k, v in overrides.items())
        )
        base = {**her_settings(), **({} if args.raw else her_typing()), **overrides}
        pairs = asyncio.run(generate(items, args.live, args.raw, base))
    if len(pairs) < 10:
        sys.exit(f"only {len(pairs)} replies, need at least 10 to tell anything")
    m = evaluate(pairs)
    old = json.loads(Path(args.compare).read_text(encoding="utf-8"))["results"] if args.compare else None
    report(m, old=old)
    if args.json_out:
        saved = {"replies": pairs, "results": m, "raw": args.raw, "settings": overrides}
        Path(args.json_out).write_text(json.dumps(saved, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
