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


def test_every_base_trains_in_a_format_the_bot_can_run():
    for base in BASES.values():
        assert Format(base.fmt).name == base.fmt
    assert QWEN4.fmt == "qwen4" and QWEN4.whole and QWEN38.fmt == "qwen" and not QWEN38.whole
