import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml

from mitski.paths import Paths

BURST_GAP = 60
TYPED_GAP = (0.6, 30)
MIN_BREAKS = 50
SENTENCE = re.compile(r"[.!?]+\s+(?=\S)")
CONTRACTED = re.compile(
    r"\b(?:i'm|i've|don't|can't|won't|isn't|didn't|doesn't|that's|what's|you're|they're|wasn't|couldn't|wouldn't|"
    r"shouldn't|it's|there's|let's|aren't|haven't)\b"
)
BARE = re.compile(
    r"\b(?:im|ive|dont|cant|wont|isnt|didnt|doesnt|thats|whats|youre|theyre|wasnt|couldnt|wouldnt|shouldnt|"
    r"theres|lets|arent|havent)\b"
)
SHORT = re.compile(r"\b(?:u|ur|bc|cuz|idk|rn|tbh|ngl|fr|lmk|ppl|pls|plz|ty|thx|nvm|ik|wdym|wyd|hbu|smth|bf|gf)\b")
LONG = re.compile(
    r"\b(?:you|your|because|i don't know|i dont know|right now|to be honest|not gonna lie|for real|let me know|"
    r"people|please|thank you|thanks|never mind|i know|what do you mean|something)\b"
)
STRETCHED = re.compile(r"([a-z])\1{2,}\W*$")
FLAIR = re.compile(r"(?:~|>\.<|:3|hehe)\s*$")
CAPS_WORD = re.compile(r"\b[A-Z]{2,}\b")
TITLE_WORD = re.compile(r"\b[A-Z][a-z]+\b")
EMOJI_ONLY = re.compile(r"^(?::[\w~-]+:|\W)+$")


def percentile(values, p):
    if not values:
        return 0.0
    values = sorted(values)
    k = (len(values) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def load(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("content"):
                r["at"] = datetime.fromisoformat(r["timestamp"])
                rows.append(r)
    rows.sort(key=lambda r: (r.get("guild_id", ""), r["channel"], r["at"]))
    return rows


def bursts(rows):
    out, current = [], []
    for r in rows:
        if current:
            prev = current[-1]
            gap = (r["at"] - prev["at"]).total_seconds()
            ctx = r.get("context") or []
            nobody = not ctx or ctx[-1]["speaker"] == "target"
            same = (r.get("guild_id"), r["channel"]) == (prev.get("guild_id"), prev["channel"])
            if same and nobody and 0 <= gap <= BURST_GAP:
                r["gap"] = gap
                current.append(r)
                continue
            out.append(current)
        current = [r]
    if current:
        out.append(current)
    return out


def share(hits, total):
    return hits / total if total else 0.0


def measure(rows, tz=None):
    groups = bursts(rows)
    texts = [r["content"] for r in rows]
    words = [t for t in texts if not EMOJI_ONLY.match(t)]
    low = [t.replace("’", "'").lower() for t in words]
    sizes = [len(g) for g in groups]
    gaps = [r["gap"] for g in groups for r in g[1:]]
    speeds = [
        len(r["content"]) / (r["gap"] - 0.5) for g in groups for r in g[1:] if TYPED_GAP[0] <= r["gap"] <= TYPED_GAP[1]
    ]
    splits = sum(s - 1 for s in sizes)
    joined = sum(len(SENTENCE.findall(t)) for t in words)
    with_contraction = [t for t in low if CONTRACTED.search(t) or BARE.search(t)]
    bare_only = [t for t in with_contraction if BARE.search(t) and not CONTRACTED.search(t)]
    short, long_ = sum(len(SHORT.findall(t)) for t in low), sum(len(LONG.findall(t)) for t in low)
    titled = [t for t in words if TITLE_WORD.search(t.replace("I ", "").replace("I'", ""))]
    capsy = [t for t in words if CAPS_WORD.search(t)]
    ends_period = [t for t in words if t.rstrip().endswith(".") and not t.rstrip().endswith("..")]
    hours = Counter((r["at"].astimezone(tz) if tz else r["at"]).hour for r in rows)
    return {
        "messages": len(rows),
        "replies": len(groups),
        "burst_sizes": Counter(sizes),
        "burst_p50": percentile(sizes, 50),
        "burst_p95": percentile(sizes, 95),
        "burst_p99": percentile(sizes, 99),
        "sentence_breaks": joined,
        "multi_share": share(sum(1 for s in sizes if s > 1), len(sizes)),
        "gap_p50": percentile(gaps, 50),
        "gap_p90": percentile(gaps, 90),
        "typing_cps": percentile(speeds, 50),
        "typing_n": len(speeds),
        "chars_p50": percentile([len(t) for t in texts], 50),
        "chars_p90": percentile([len(t) for t in texts], 90),
        "split_chance": share(splits, splits + joined),
        "lowercase": 1 - share(len(titled), len(words)),
        "caps_share": share(len(capsy), len(words)),
        "no_apostrophes": share(len(bare_only), len(with_contraction)),
        "slang": share(short, short + long_),
        "stretch": share(sum(1 for t in low if STRETCHED.search(t)), len(low)),
        "flair": share(sum(1 for t in low if FLAIR.search(t)), len(low)),
        "period_end": share(len(ends_period), len(words)),
        "emoji_only": share(len(texts) - len(words), len(texts)),
        "hours": hours,
        "sleep": quietest(hours),
    }


def quietest(hours, length=8):
    if not hours:
        return None
    best = min(range(24), key=lambda h: sum(hours.get((h + i) % 24, 0) for i in range(length)))
    return f"{best:02d}:00", f"{(best + length) % 24:02d}:00"


def suggestions(m):
    return {
        "TYPING_CPS": round(m["typing_cps"]) if m["typing_n"] >= 20 else None,
        "MAX_LINES": max(2, round(m["burst_p99"])),
        "SPLIT_CHANCE": round(m["split_chance"], 2) if m["sentence_breaks"] >= MIN_BREAKS else None,
        "LOWERCASE": m["lowercase"] >= 0.85,
        "NO_APOSTROPHES": round(m["no_apostrophes"], 2),
        "SLANG": round(m["slang"], 2),
        "STRETCH_CHANCE": round(m["stretch"], 2),
        "FLAIR_CHANCE": round(m["flair"], 2),
        "STRIP_PERIODS": m["period_end"] < 0.15,
        "ROUTINE_SLEEP": list(m["sleep"]) if m["sleep"] else None,
    }


def current_config(paths):
    path = paths.config
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def report(m, config, out=sys.stdout):
    w = out.write
    w(f"{m['messages']} of her messages, {m['replies']} replies (messages sent in a row count as one)\n\n")
    sizes = ", ".join(f"{k}: {v}" for k, v in sorted(m["burst_sizes"].items())[:8])
    w(
        f"messages per reply: p50 {m['burst_p50']:.0f}, p95 {m['burst_p95']:.0f} ({m['multi_share']:.0%} are more than one) [{sizes}]\n"
    )
    w(f"seconds between messages in a row: p50 {m['gap_p50']:.1f}, p90 {m['gap_p90']:.1f}\n")
    w(f"typing speed: {m['typing_cps']:.1f} characters a second (from {m['typing_n']} messages in a row)\n")
    w(f"message length: p50 {m['chars_p50']:.0f} characters, p90 {m['chars_p90']:.0f}\n")
    w(
        f"lowercase {m['lowercase']:.0%} · CAPS words in {m['caps_share']:.0%} · no apostrophes {m['no_apostrophes']:.0%}"
        f" · slang {m['slang']:.0%} · stretched {m['stretch']:.0%} · flair {m['flair']:.0%}"
        f" · ends with a period {m['period_end']:.0%} · only emoji {m['emoji_only']:.0%}\n"
    )
    if m["sentence_breaks"] < MIN_BREAKS:
        w(
            f"she almost never puts two sentences in one message ({m['sentence_breaks']} times), so there's nothing to "
            f"set SPLIT_CHANCE from: she sends them as separate messages already\n"
        )
    if m["sleep"]:
        peak = max(m["hours"], key=m["hours"].get)
        zone = config.get("TIMEZONE") or "utc"
        w(f"quietest 8 hours: {m['sleep'][0]} to {m['sleep'][1]} {zone} time (busiest hour {peak:02d}:00)\n")
    w("\nsuggested for config/mitski.yaml (now -> measured):\n")
    for key, value in suggestions(m).items():
        if value is None:
            continue
        now = config.get(key, "(default)")
        mark = "" if now == value else "   <- differs"
        w(f"  {key}: {json.dumps(value)}   (now {json.dumps(now)}){mark}\n")
    slang = config.get("SLANG")
    if isinstance(slang, (int, float)) and slang > 1:
        w(f"\nSLANG is {slang} in your config, but it goes from 0 to 1\n")
    sleep = config.get("ROUTINE_SLEEP")
    if isinstance(sleep, list) and len(sleep) == 2 and sleep[0][:2] == sleep[1][:2]:
        w(f"ROUTINE_SLEEP is {sleep}, which is barely any sleep at all\n")
    w(
        "\nher reply delay to other people can't be measured: the scraper doesn't keep when their messages were sent,\n"
        "so READ_DELAY, READ_CPS and DEBOUNCE_SEC stay as you set them. the typing speed counts thinking time too,\n"
        "which is what you want for how long she takes between messages.\n"
    )


def main(argv=None):
    paths = Paths.discover(create=False)
    parser = argparse.ArgumentParser(description="measure how she really types and times her messages")
    parser.add_argument("file", nargs="?", default=str(paths.style_file("messages.jsonl")))
    parser.add_argument("--json", dest="json_out", help="also write the numbers to this file")
    args = parser.parse_args(argv)
    if not Path(args.file).exists():
        sys.exit(f"no {args.file}, scrape her messages first (training/message_scraper.py)")
    config = current_config(paths)
    tz = None
    if config.get("TIMEZONE"):
        try:
            tz = ZoneInfo(config["TIMEZONE"])
        except ZoneInfoNotFoundError:
            print(f"unknown TIMEZONE {config['TIMEZONE']!r}, using utc for the hours")
    m = measure(load(args.file), tz)
    sys.stdout.reconfigure(encoding="utf-8")
    report(m, config)
    if args.json_out:
        data = {k: (dict(v) if isinstance(v, Counter) else v) for k, v in m.items()}
        data["suggested"] = suggestions(m)
        Path(args.json_out).write_text(json.dumps(data, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
