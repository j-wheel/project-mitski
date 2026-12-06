import importlib.util
from pathlib import Path

import pytest

from mitski.paths import Paths

spec = importlib.util.spec_from_file_location("move_to_style", Path(__file__).parents[2] / "tools" / "move_to_style.py")
move_to_style = importlib.util.module_from_spec(spec)
spec.loader.exec_module(move_to_style)


def project(tmp_path, monkeypatch):
    monkeypatch.setenv("MITSKI_HOME", str(tmp_path))
    monkeypatch.delenv("MITSKI_STYLE", raising=False)
    data = tmp_path / "data"
    data.mkdir()
    for name in ("messages-rene.jsonl", "messages-red.jsonl", "train.jsonl", "preferences.jsonl", "memory.db"):
        (data / name).write_text(name, encoding="utf-8")
    (data / "preferences.jsonl.20260101-000000.bak").write_text("old", encoding="utf-8")
    lora = tmp_path / "out_mitski2"
    (lora / "lora").mkdir(parents=True)
    (lora / "mitski-lora-bf16.gguf").write_text("lora", encoding="utf-8")
    return data, lora


def test_moving_a_style_takes_its_files_and_leaves_the_rest(tmp_path, monkeypatch):
    data, lora = project(tmp_path, monkeypatch)
    move_to_style.main(["rene", "--flat", "--lora", "out_mitski2"])
    rene = data / "styles" / "rene"
    assert (rene / "messages.jsonl").read_text(encoding="utf-8") == "messages-rene.jsonl"
    assert (rene / "train.jsonl").exists() and (rene / "preferences.jsonl").exists()
    assert (rene / "preferences.jsonl.20260101-000000.bak").exists()
    assert (lora / "rene" / "mitski-lora-bf16.gguf").exists() and (lora / "rene" / "lora").is_dir()
    assert (data / "memory.db").exists() and (data / "messages-red.jsonl").exists()
    move_to_style.main(["red"])
    assert (data / "styles" / "red" / "messages.jsonl").read_text(encoding="utf-8") == "messages-red.jsonl"
    assert Paths.discover().data == data


def test_it_never_overwrites_and_a_dry_run_moves_nothing(tmp_path, monkeypatch):
    data, _ = project(tmp_path, monkeypatch)
    move_to_style.main(["rene", "--dry-run"])
    assert (data / "messages-rene.jsonl").exists()
    (data / "styles" / "rene").mkdir(parents=True)
    (data / "styles" / "rene" / "messages.jsonl").write_text("already", encoding="utf-8")
    with pytest.raises(SystemExit):
        move_to_style.main(["rene"])
    assert (data / "messages-rene.jsonl").exists()
