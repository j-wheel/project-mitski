import pytest

from mitski.llm.prompt_format import Format
from training.bases import BASES, QWEN4, QWEN38, choose


@pytest.mark.parametrize(
    ("prompt_format", "base"),
    [("qwen4", QWEN4), ("Qwen4.0", QWEN4), ("qwen", QWEN38), ("qwen3.8", QWEN38), ("auto", QWEN38), ("", QWEN38)],
)
def test_training_follows_prompt_format(tmp_path, monkeypatch, prompt_format, base):
    monkeypatch.delenv("MITSKI_TRAIN_BASE", raising=False)
    config = tmp_path / "mitski.yaml"
    config.write_text(f'PROMPT_FORMAT: "{prompt_format}"\n', encoding="utf-8")
    assert choose(str(config)) is base


def test_the_env_picks_a_base_without_any_config(tmp_path, monkeypatch):
    monkeypatch.setenv("MITSKI_TRAIN_BASE", "qwen4")
    assert choose(str(tmp_path / "missing.yaml")) is QWEN4
    monkeypatch.setenv("MITSKI_TRAIN_BASE", "llama")
    with pytest.raises(SystemExit):
        choose(str(tmp_path / "missing.yaml"))
    monkeypatch.delenv("MITSKI_TRAIN_BASE")
    assert choose(str(tmp_path / "missing.yaml")) is QWEN38


def test_the_heretic_base_is_picked_by_name_and_trains_like_qwen4(monkeypatch, tmp_path):
    from training.bases import QWEN4_HERETIC

    for name in ("qwen4-heretic", "qwen4h", "heretic"):
        monkeypatch.setenv("MITSKI_TRAIN_BASE", name)
        assert choose(str(tmp_path / "missing.yaml")) is QWEN4_HERETIC
    assert QWEN4_HERETIC.repo == "synthetic0x/Qwen4-35B-A3B-Heretic"
    assert QWEN4_HERETIC.fmt == "qwen4" and QWEN4_HERETIC.whole


def test_every_base_trains_in_a_format_the_bot_can_run():
    for base in BASES.values():
        assert Format(base.fmt).name == base.fmt
    assert QWEN4.fmt == "qwen4" and QWEN4.whole and QWEN38.fmt == "qwen" and not QWEN38.whole


def test_qwen35_9b_is_its_own_base_and_trains_its_mlp_too(monkeypatch, tmp_path):
    import re

    from training.bases import QWEN35_9B

    monkeypatch.delenv("MITSKI_TRAIN_BASE", raising=False)
    config = tmp_path / "mitski.yaml"
    config.write_text('PROMPT_FORMAT: "qwen3.5"\n', encoding="utf-8")
    assert choose(str(config)) is QWEN35_9B
    for name in ("qwen3.5", "qwen3.5-9b", "qwen35"):
        monkeypatch.setenv("MITSKI_TRAIN_BASE", name)
        assert choose(str(tmp_path / "missing.yaml")) is QWEN35_9B
    assert QWEN35_9B.repo == "Qwen/Qwen3.5-9B" and QWEN35_9B.fmt == "qwen" and QWEN35_9B.whole
    hits = re.compile(QWEN35_9B.targets)
    for part in (
        "self_attn.q_proj",
        "linear_attn.in_proj_qkv",
        "linear_attn.in_proj_z",
        "linear_attn.out_proj",
        "mlp.down_proj",
    ):
        assert hits.fullmatch(f"model.language_model.layers.3.{part}")
    for part in ("mtp.layers.0.mlp.down_proj", "model.visual.blocks.0.mlp.down_proj", "lm_head"):
        assert not hits.fullmatch(part)
    assert not QWEN4.targets
