import argparse
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mitski.paths import STYLE_NAME, STYLES, Paths

PER_STYLE = (
    "train.jsonl",
    "val.jsonl",
    "preview.txt",
    "persona.yaml",
    "preferences.jsonl",
    "turn_points.jsonl",
    "turn_gate.json",
    "turn_gate_vectors.npz",
    "practice.json",
    "progress.json",
)


def moves(paths, style, flat, loras):
    data, home = paths.data, paths.data / STYLES / style
    out = []
    named = data / f"messages-{style}.jsonl"
    if named.exists():
        out.append((named, home / "messages.jsonl"))
    if flat:
        out += [(data / "messages.jsonl", home / "messages.jsonl")] if (data / "messages.jsonl").exists() else []
        out += [(data / n, home / n) for n in PER_STYLE if (data / n).exists()]
        out += [(p, home / p.name) for p in sorted(data.glob("preferences.jsonl.*.bak"))]
    for folder in loras:
        folder = Path(folder) if Path(folder).is_absolute() else paths.root / folder
        if folder.is_dir():
            out += [(p, folder / style / p.name) for p in sorted(folder.iterdir()) if p.name != style]
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description="move training files into data/styles/<style>/")
    parser.add_argument("style", help="the name, e.g. rene. data/messages-<style>.jsonl is always moved in")
    parser.add_argument(
        "--flat", action="store_true", help="also move train/val/preview/persona/preferences/... from data/"
    )
    parser.add_argument(
        "--lora", action="append", default=[], help="a lora folder whose files go into <folder>/<style>/"
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if not STYLE_NAME.fullmatch(args.style):
        sys.exit(f"{args.style!r} isn't a plain name (letters, digits, - and _)")
    plan = moves(Paths.discover(), args.style, args.flat, args.lora)
    if not plan:
        print("nothing to move")
        return
    taken = [dst for _, dst in plan if dst.exists()]
    if taken:
        sys.exit("already there, not overwriting: " + ", ".join(str(t) for t in taken))
    for src, dst in plan:
        print(f"{src} -> {dst}")
        if not args.dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
    print("(dry run, nothing moved)" if args.dry_run else f"moved {len(plan)}")


if __name__ == "__main__":
    main()
