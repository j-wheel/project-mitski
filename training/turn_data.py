import argparse
import hashlib
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import yaml

from mitski.chat.gate import LINES, THEM, YOU, names_her
from mitski.paths import Paths
from training.bases import style_line

PATHS = Paths.discover()
IN_FILE = str(PATHS.style_file("messages.jsonl"))
OUT_FILE = str(PATHS.style_file("turn_points.jsonl"))
TEST_SHARE = 0.15


def her_names():
    path = PATHS.config
    values = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    return [str(n).lower() for n in (values or {}).get("NAME_TRIGGERS") or [] if str(n).strip()]


def role_of(speak, named):
    if speak:
        return "named" if named else "involved"
    return "mentioned" if named else "bystander"


def points(record, names):
    seq = [
        (YOU if c.get("speaker") == "target" else THEM, (c.get("content") or "").strip())
        for c in record.get("context") or []
    ]
    seq.append((YOU, (record.get("content") or "").strip()))
    seq = [(who, text) for who, text in seq if text]
    out = []
    for j in range(1, len(seq)):
        if seq[j - 1][0] != THEM:
            continue
        window = seq[max(0, j - LINES) : j]
        speak = seq[j][0] == YOU
        out.append(
            {"chat": [list(x) for x in window], "speak": speak, "role": role_of(speak, names_her(seq[j - 1][1], names))}
        )
    return out


def build(rows, names):
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: int(r.get("id") or 0)):
        for p in points(r, names):
            key = hashlib.sha1(json.dumps([p["chat"], p["speak"]], ensure_ascii=False).encode()).hexdigest()
            if key in seen:
                continue
            seen.add(key)
            p["src"] = str(r.get("id"))
            out.append(p)
    cut = int(len(out) * (1 - TEST_SHARE))
    for i, p in enumerate(out):
        p["split"] = "train" if i < cut else "test"
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description="turn her scraped chats into speak/stay-quiet decisions")
    parser.add_argument("--input", default=IN_FILE)
    parser.add_argument("--output", default=OUT_FILE)
    parser.add_argument(
        "--names",
        default="",
        help="extra names, comma separated: what people called the person whose messages these are, so being "
        "named or talked about can be told apart (NAME_TRIGGERS are always used)",
    )
    args = parser.parse_args(argv)
    print(style_line(PATHS))
    if not os.path.exists(args.input):
        sys.exit(f"no {args.input}, scrape her messages first (training/message_scraper.py)")
    with open(args.input, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    names = her_names() + [n.strip().lower() for n in args.names.split(",") if n.strip()]
    out = build(rows, names)
    with open(args.output, "w", encoding="utf-8") as f:
        for p in out:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    roles = Counter((p["split"], p["role"]) for p in out)
    speak = sum(p["speak"] for p in out)
    print(f"{len(out)} decisions from {len(rows)} of her messages ({speak} speak, {len(out) - speak} stay quiet)")
    for split in ("train", "test"):
        print(
            f"  {split}: "
            + ", ".join(f"{r} {roles[(split, r)]}" for r in ("named", "involved", "bystander", "mentioned"))
        )
    print(f"her names looked for: {', '.join(names) or '(none, set NAME_TRIGGERS)'}")
    print(f"saved -> {args.output}")


if __name__ == "__main__":
    main()
