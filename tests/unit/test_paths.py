from pathlib import Path

from mitski.paths import DEFAULTS, Paths, render


def test_without_a_paths_file_everything_is_in_the_project(tmp_path):
    paths = Paths(tmp_path)
    assert paths.data == tmp_path / "data"
    assert paths.sounds == tmp_path / "mp3"
    assert paths.data_file("memory.db") == tmp_path / "data" / "memory.db"


def test_paths_yaml_moves_things_and_relative_ones_stay_in_the_project(tmp_path, monkeypatch):
    monkeypatch.setenv("MITSKI_HOME", str(tmp_path))
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "paths.yaml").write_text(
        'data: "D:/mitski-data"\nsounds: "audio"\nllm_lora: ""\napplio: "~/Applio"\n', encoding="utf-8"
    )
    paths = Paths.discover()
    assert paths.data == Path("D:/mitski-data")
    assert paths.sounds == tmp_path / "audio"
    assert paths.get("llm_lora") is None
    assert paths.get("applio") == Path.home() / "Applio"


def test_a_missing_paths_file_is_written_with_every_name(tmp_path, monkeypatch):
    monkeypatch.setenv("MITSKI_HOME", str(tmp_path))
    Paths.discover()
    text = (tmp_path / "config" / "paths.yaml").read_text(encoding="utf-8")
    assert text == render()
    assert all(f"{name}:" in text for name in DEFAULTS)


def test_a_bare_llama_server_name_is_found_on_path(tmp_path, monkeypatch):
    monkeypatch.setattr("mitski.paths.shutil.which", lambda name: f"/opt/bin/{name}")
    assert Paths(tmp_path).get("llama_server") == Path("/opt/bin/llama-server")
    monkeypatch.setattr("mitski.paths.shutil.which", lambda name: None)
    assert Paths(tmp_path).get("llama_server") == tmp_path / "llama-server"


def test_the_template_points_nowhere_personal():
    text = render()
    assert ":/" not in text and "~" not in text.split("\n", 2)[2]


SETUPS = (
    'use: "qwen4"\n'
    'llm_model: "models/old.gguf"\n'
    'llm_lora: "out/lora.gguf"\n'
    'embed_model: "models/embed.gguf"\n'
    "qwen4:\n"
    '  llm_model: "models/Qwen4/first.gguf"\n'
    '  llm_lora: ""\n'
)


def test_a_setup_changes_only_what_it_lists(tmp_path, monkeypatch):
    monkeypatch.setenv("MITSKI_HOME", str(tmp_path))
    monkeypatch.delenv("MITSKI_SETUP", raising=False)
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "paths.yaml").write_text(SETUPS, encoding="utf-8")
    paths = Paths.discover()
    assert paths.setup == "qwen4"
    assert paths.get("llm_model") == tmp_path / "models" / "Qwen4" / "first.gguf"
    assert paths.get("llm_lora") is None
    assert paths.get("embed_model") == tmp_path / "models" / "embed.gguf"


def test_mitski_setup_overrides_use_and_an_unknown_one_falls_back(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("MITSKI_HOME", str(tmp_path))
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "paths.yaml").write_text(SETUPS, encoding="utf-8")
    monkeypatch.setenv("MITSKI_SETUP", "default")
    paths = Paths.discover()
    assert paths.setup == "" and paths.get("llm_model") == tmp_path / "models" / "old.gguf"
    monkeypatch.setenv("MITSKI_SETUP", "qwen9")
    paths = Paths.discover()
    assert paths.setup == "" and paths.get("llm_lora") == tmp_path / "out" / "lora.gguf"
    err = capsys.readouterr().err
    assert "no setup called 'qwen9'" in err and "unknown names" not in err


def test_the_template_has_a_use_line(tmp_path, monkeypatch):
    monkeypatch.setenv("MITSKI_HOME", str(tmp_path))
    monkeypatch.delenv("MITSKI_SETUP", raising=False)
    paths = Paths.discover()
    assert paths.setup == "" and 'use: ""' in render()


STYLED = (
    'style: "rene"\n'
    'llm_lora: "out/{style}/lora.gguf"\n'
    'lora_out: "out/{style}"\n'
    "qwen4:\n"
    '  llm_lora: "q4/{style}/lora.gguf"\n'
    '  style: "red"\n'
)


def styled(tmp_path, monkeypatch, style=None, setup=None):
    monkeypatch.setenv("MITSKI_HOME", str(tmp_path))
    for name, value in (("MITSKI_STYLE", style), ("MITSKI_SETUP", setup)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    (tmp_path / "config").mkdir(exist_ok=True)
    (tmp_path / "config" / "paths.yaml").write_text(STYLED, encoding="utf-8")
    return Paths.discover()


def test_a_style_gets_its_own_data_folder_and_lora_paths(tmp_path, monkeypatch, capsys):
    paths = styled(tmp_path, monkeypatch)
    assert paths.style == "rene"
    assert paths.style_file("train.jsonl") == tmp_path / "data" / "styles" / "rene" / "train.jsonl"
    assert paths.data_file("memory.db") == tmp_path / "data" / "memory.db"
    assert paths.get("llm_lora") == tmp_path / "out" / "rene" / "lora.gguf"
    assert paths.get("lora_out") == tmp_path / "out" / "rene"
    assert "unknown names" not in capsys.readouterr().err


def test_mitski_style_and_a_setup_can_pick_the_style(tmp_path, monkeypatch):
    assert styled(tmp_path, monkeypatch, style="red").get("llm_lora") == tmp_path / "out" / "red" / "lora.gguf"
    paths = styled(tmp_path, monkeypatch, setup="qwen4")
    assert paths.style == "red" and paths.get("llm_lora") == tmp_path / "q4" / "red" / "lora.gguf"
    assert styled(tmp_path, monkeypatch, style="../evil").style == ""


def test_without_a_style_everything_stays_straight_in_data(tmp_path, monkeypatch):
    monkeypatch.delenv("MITSKI_STYLE", raising=False)
    paths = Paths(tmp_path)
    assert paths.style == "" and paths.style_file("train.jsonl") == tmp_path / "data" / "train.jsonl"
    assert paths.get("llm_lora") == tmp_path / "out_mitski2" / "mitski-lora-f16.gguf"
    assert paths.get("lora_out") == tmp_path / "out_mitski2"


def test_llm_args_come_out_as_written_and_a_setup_can_change_them(tmp_path, monkeypatch):
    monkeypatch.setenv("MITSKI_HOME", str(tmp_path))
    monkeypatch.delenv("MITSKI_STYLE", raising=False)
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "paths.yaml").write_text(
        'use: "big"\nllm_args: "--n-cpu-moe 4"\nbig:\n  llm_args: "--cpu-moe --moe-cache-mib 8192 -b 2048"\n',
        encoding="utf-8",
    )
    assert Paths.discover().get("llm_args") == "--cpu-moe --moe-cache-mib 8192 -b 2048"
    monkeypatch.setenv("MITSKI_SETUP", "default")
    assert Paths.discover().get("llm_args") == "--n-cpu-moe 4"
    assert Paths(tmp_path).get("llm_args") is None


def test_unknown_names_are_refused(tmp_path):
    try:
        Paths(tmp_path).get("nope")
    except KeyError:
        return
    raise AssertionError("expected a KeyError")
