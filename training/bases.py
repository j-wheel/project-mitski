import os
from dataclasses import dataclass

from mitski.llm.prompt_format import ALIASES

ENV = "MITSKI_TRAIN_BASE"


@dataclass(frozen=True)
class Base:
    name: str
    repo: str
    config_repo: str
    fmt: str
    bf16_gb: int
    whole: bool
    low_vram: str
    gguf: str


QWEN38 = Base(
    name="qwen3.8",
    repo="0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored",
    config_repo="Qwen/Qwen3.8-27B",
    fmt="qwen",
    bf16_gb=60,
    whole=False,
    low_vram=(
        "not enough for a bf16 lora of a 27B (~56GB), training in 4-bit instead.\n"
        "qwen3.8 loses more quality from 4-bit training than most models. it's fine for a style tune, but an\n"
        '80GB cloud gpu with PRECISION = "bf16" gives a better result. if this runs out of memory, lower\n'
        "LORA_RANK to 16 (prep_data's MAX_CHARS to 3000 for shorter examples)."
    ),
    gguf=(
        "the heretic gguf her lora goes on, if you don't have it yet (your mmproj-F16.gguf still works for her eyes):\n"
        "  hf download 0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF RVN-Q4_K_M-multilingual.gguf "
        "--local-dir models"
    ),
)

QWEN4 = Base(
    name="qwen4",
    repo="Qwen/Qwen4-35B-A3B",
    config_repo="Qwen/Qwen4-35B-A3B",
    fmt="qwen4",
    bf16_gb=120,
    whole=True,
    low_vram=(
        "qwen4-35b-a3b is 57B weights with its n-gram embedding (114GB in bf16). unsloth's guide trains it in bf16\n"
        "with the experts, engram and vision frozen, on a 96GB+ gpu with lots of system ram. trying 4-bit here,\n"
        "which unsloth doesn't document for qwen4: it may not load or may not fit. for a run that works, use a\n"
        '96GB+ cloud gpu with PRECISION = "bf16"'
    ),
    gguf=(
        "the model her lora goes on (the lora works on any quant of it):\n"
        '  hf download unsloth/Qwen4-35B-A3B-GGUF --include "UD-IQ4_XS/*" "mmproj-BF16.gguf" --local-dir models/Qwen4'
    ),
)

BASES = {b.name: b for b in (QWEN38, QWEN4)}
NAMES = {"qwen": QWEN38, "qwen3": QWEN38, "qwen3.8": QWEN38, "qwen4": QWEN4, "qwen4.0": QWEN4}


def style_line(paths):
    if paths.style:
        return f"style {paths.style}: {paths.style_dir}"
    return f"no style set (style: in paths.yaml or MITSKI_STYLE), using {paths.data}"


def for_format(prompt_format):
    name = str(prompt_format or "").strip().lower()
    return QWEN4 if ALIASES.get(name, name) == "qwen4" else QWEN38


def read_format(config_path):
    if not os.path.exists(config_path):
        return ""
    try:
        import yaml

        with open(config_path, encoding="utf-8") as f:
            return (yaml.safe_load(f) or {}).get("PROMPT_FORMAT", "")
    except Exception:
        return ""


def choose(config_path):
    forced = os.environ.get(ENV, "").strip().lower()
    if forced:
        if forced not in NAMES:
            raise SystemExit(f"{ENV}={forced!r}, use one of: {', '.join(BASES)}")
        return NAMES[forced]
    return for_format(read_format(config_path))
