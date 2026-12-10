import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
FILE = "paths.yaml"

PLACES = (
    ("the bot", None),
    ("data", "data", "memory.db, mood, routine, caches, exports and training data"),
    ("sounds", "mp3", "keyboard sounds for vc (VOICE_ASMR_FILE is looked up in here)"),
    ("prompts", "prompts", "everything she's told: prompts, notes and instructions. a copy elsewhere overrides them"),
    ("llama-server (launch scripts can read these with: python mitski/paths.py <name>)", None),
    ("llama_server", "llama-server", "the llama-server executable, a bare name is looked up on PATH"),
    ("llm_model", "models/RVN-Q4_K_M-multilingual.gguf", "her model"),
    ("llm_mmproj", "models/mmproj-F16.gguf", "its vision projector, so she can see images"),
    (
        "llm_lora",
        "out_mitski2/{style}/mitski-lora-f16.gguf",
        "her lora, left out of the launch if the file isn't there",
    ),
    (
        "llm_turns_lora",
        "out_mitski2/{style}/mitski-turns-lora-f16.gguf",
        "her turn-taking lora (training/train_turns.py), loaded next to llm_lora and only used to decide when to join in",
    ),
    (
        "llm_args",
        "",
        "extra llama-server arguments for this model, like how much of it goes to ram (--n-cpu-moe 8) or "
        "speculative decoding. not a path, it's used as written",
    ),
    ("embed_model", "models/Qwen3-Embedding-0.6B-Q8_0.gguf", "embedding model for memory search"),
    ("rerank_model", "models/qwen3-reranker-0.6b-q8_0.gguf", "reranker for what she remembers (RERANK_URL)"),
    ("her voice (tools/voice_server.py)", None),
    ("applio", "Applio", "the Applio folder, its env/python.exe runs the voice server"),
    ("voice_model", "vmodel/voice.pth", "rvc model, .safetensors or applio .pth"),
    ("voice_index", "vmodel/voice.index", "its .index, empty for none"),
    ("her web proxy (WEB_PROXY in keys.yaml)", None),
    (
        "wireproxy",
        "",
        "wireproxy.exe, for a launch script to start next to her so her web traffic goes out through a wireguard vpn "
        "and nothing else on this pc does. empty = don't start one",
    ),
    ("wireproxy_config", "", "its config file: the vpn's wireguard config and the local socks5 port"),
    ("training", None),
    ("lora_out", "out_mitski2/{style}", "where training/train_qwen.py saves the lora"),
    ("llama_cpp_repo", "llama.cpp", "a llama.cpp checkout, for converting the lora to gguf"),
)
DEFAULTS = {p[0]: p[1] for p in PLACES if p[1] is not None}
COMMANDS = {"llama_server"}
WORDS = {"llm_args"}
USE = "use"
STYLE = "style"
STYLES = "styles"
TOP = {"", "default", "top"}
STYLE_NAME = re.compile(r"[A-Za-z0-9_-]{1,40}")


def render():
    out = [
        "# where things are on this pc. relative paths are from the project folder, ~ is your home folder,",
        "# forward slashes work on windows too. not in git",
        "",
        "# a setup is a named block at the bottom that only lists what it changes, e.g. another model:",
        "#   qwen4:",
        '#     llm_model: "models/Qwen4/model.gguf"',
        '#     llm_lora: ""',
        "# use picks one (empty = just the names below). MITSKI_SETUP=<name> overrides it for one launch",
        f'{USE}: ""',
        "",
        "# whose messages her lora learns from: training data goes in data/styles/<style>/, and {style} in a path",
        "# below becomes this name. empty = everything straight in data/. MITSKI_STYLE=<name> overrides it",
        f'{STYLE}: ""',
    ]
    for place in PLACES:
        if place[1] is None:
            out += ["", f"# {place[0]}"]
            continue
        name, default, doc = place
        out.append(f'{name}: "{default}"  # {doc}')
    return "\n".join(out) + "\n"


def chosen_setup(values):
    picked = os.environ.get("MITSKI_SETUP", "").strip() or str(values.get(USE) or "").strip()
    return "" if picked.lower() in TOP else picked


def chosen_style(values):
    picked = os.environ.get("MITSKI_STYLE", "").strip() or str(values.get(STYLE) or "").strip()
    if picked and not STYLE_NAME.fullmatch(picked):
        print(f"style {picked!r} isn't a plain name (letters, digits, - and _), not using it", file=sys.stderr)
        return ""
    return picked


def read(path):
    if not path.exists():
        return {}, "", chosen_style({})
    import yaml

    values = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(values, dict):
        raise SystemExit(f"{path} should be a list of name: path lines")
    setups = {str(k): v for k, v in values.items() if isinstance(v, dict)}
    flat = {k: v for k, v in values.items() if k not in (USE, STYLE) and str(k) not in setups}
    unknown = {str(k) for k in flat if k not in DEFAULTS}
    for name, setup in setups.items():
        unknown |= {f"{name}.{k}" for k in setup if k not in DEFAULTS and k != STYLE}
    if unknown:
        print(f"unknown names in {path.name} (typos?): {', '.join(sorted(unknown))}", file=sys.stderr)
    setup = chosen_setup(values)
    if setup and setup not in setups:
        known = ", ".join(sorted(setups)) or "none"
        print(
            f"no setup called {setup!r} in {path.name} (setups: {known}), using the names at the top", file=sys.stderr
        )
        setup = ""
    if setup:
        flat = {**flat, **setups[setup]}
        values = {**values, **{k: v for k, v in setups[setup].items() if k == STYLE}}
    places = {k: "" if v is None else str(v) for k, v in flat.items() if k in DEFAULTS}
    return places, setup, chosen_style(values)


@dataclass(frozen=True)
class Paths:
    root: Path
    places: dict = field(default_factory=dict, compare=False)
    setup: str = field(default="", compare=False)
    style: str = field(default="", compare=False)

    @classmethod
    def discover(cls, create=True):
        home = os.environ.get("MITSKI_HOME")
        root = Path(home).resolve() if home else PROJECT
        file = root / "config" / FILE
        if create and not file.exists():
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(render(), encoding="utf-8")
        places, setup, style = read(file)
        return cls(root, places, setup, style)

    def get(self, name):
        if name not in DEFAULTS:
            raise KeyError(f"no path called {name!r} in {FILE}")
        raw = self.places.get(name, DEFAULTS[name]).replace("{style}", self.style)
        if not raw.strip():
            return None
        raw = raw.strip()
        if name in WORDS:
            return raw
        if name in COMMANDS and not any(c in raw for c in "/\\~"):
            found = shutil.which(raw)
            if found:
                return Path(found)
        path = Path(os.path.expandvars(os.path.expanduser(raw)))
        return path if path.is_absolute() else self.root / path

    @property
    def config_dir(self):
        return self.root / "config"

    @property
    def config(self):
        return self.config_dir / "mitski.yaml"

    @property
    def keys(self):
        return self.config_dir / "keys.yaml"

    @property
    def paths_file(self):
        return self.config_dir / FILE

    @property
    def data(self):
        return self.get("data")

    @property
    def sounds(self):
        return self.get("sounds")

    def data_file(self, name):
        return self.data / name

    @property
    def style_dir(self):
        return self.data / STYLES / self.style if self.style else self.data

    def style_file(self, name):
        return self.style_dir / name


def main(argv):
    paths = Paths.discover()
    if not argv or argv[0] in ("-h", "--help"):
        print(f"usage: python -m mitski.paths <name>   (names: {', '.join(DEFAULTS)})")
        print(f"reads {paths.paths_file}, {USE} prints the setup in use and {STYLE} the style")
        return 0 if argv else 2
    if argv[0] in (USE, STYLE):
        sys.stdout.buffer.write(((paths.setup if argv[0] == USE else paths.style) + "\n").encode("utf-8"))
        return 0
    try:
        path = paths.get(argv[0])
    except KeyError as e:
        print(e.args[0], file=sys.stderr)
        return 2
    text = "" if path is None else path if isinstance(path, str) else path.as_posix()
    sys.stdout.buffer.write((text + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
