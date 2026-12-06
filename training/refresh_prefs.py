import argparse
import json
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import yaml

from mitski.paths import Paths
from training.bases import style_line

PATHS = Paths.discover()
PREF_FILE = str(PATHS.style_file("preferences.jsonl"))
PERSONA_FILE = str(PATHS.style_file("persona.yaml"))
LIFE_FILE = str(PATHS.config_dir / "life.yaml")
DROP_WORDS = ["single", "boyfriend", "bf", "girlfriend", "dating"]
OLD_FACTS = {
    "dating": (
        "You're single. You had one boyfriend in 12th grade, Miguel, for about 8 months, and it ended when he got "
        "weird and jealous. You're over it. You're straight, and right now you'd rather game with your friends than "
        "date."
    ),
}


def load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def current_facts():
    entries = (load_yaml(LIFE_FILE).get("entries") or []) if os.path.exists(LIFE_FILE) else []
    facts = {str(e.get("about")): " ".join(str(e.get("fact") or "").split()) for e in entries}
    out = {}
    for about, old in OLD_FACTS.items():
        if about not in facts:
            sys.exit(f"no life entry about {about!r} in {LIFE_FILE}, fix OLD_FACTS")
        out[" ".join(old.split())] = facts[about]
    return out


def with_persona(system, persona):
    if not system:
        return system
    blocks = system.split("\n\n")
    return "\n\n".join([persona, *blocks[persona.count("\n\n") + 1 :]])


def refresh(pairs, persona, facts, drop):
    kept, counts = [], {"dropped": 0, "persona": 0, "facts": 0}
    for p in pairs:
        if drop and (drop.search(p.get("chosen") or "") or drop.search(p.get("rejected") or "")):
            counts["dropped"] += 1
            continue
        system = with_persona(p.get("system") or "", persona)
        counts["persona"] += system != (p.get("system") or "")
        p["system"] = system
        for field in ("system", "notes"):
            text = p.get(field)
            for old, new in facts.items():
                if text and old in text:
                    text = text.replace(old, new)
                    counts["facts"] += 1
            if text is not None:
                p[field] = text
        kept.append(p)
    return kept, counts


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="bring data/preferences.jsonl in line with the current persona and life story"
    )
    parser.add_argument("--dry-run", action="store_true", help="only say what would change")
    args = parser.parse_args(argv)
    print(style_line(PATHS))
    if not os.path.exists(PREF_FILE):
        sys.exit(f"no {PREF_FILE}")
    persona = str(load_yaml(PERSONA_FILE).get("PERSONA") or "").strip()
    if not persona:
        sys.exit(f"no PERSONA in {PERSONA_FILE}, run python -m training.prep_data first")
    with open(PREF_FILE, encoding="utf-8") as f:
        pairs = [json.loads(line) for line in f if line.strip()]
    drop = re.compile(r"\b(?:" + "|".join(map(re.escape, DROP_WORDS)) + r")\b", re.I) if DROP_WORDS else None
    kept, counts = refresh(pairs, persona, current_facts(), drop)
    print(
        f"{len(pairs)} pairs: {counts['dropped']} dropped (replies about {', '.join(DROP_WORDS) or 'nothing'}), "
        f"{counts['persona']} got the current persona, {counts['facts']} old life facts replaced, {len(kept)} left"
    )
    if args.dry_run:
        return
    backup = f"{PREF_FILE}.{time.strftime('%Y%m%d-%H%M%S')}.bak"
    shutil.copy2(PREF_FILE, backup)
    with open(PREF_FILE, "w", encoding="utf-8") as f:
        for p in kept:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    print(f"saved -> {PREF_FILE} (the old one is {backup})")


if __name__ == "__main__":
    main()
