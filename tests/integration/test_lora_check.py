import logging


def test_a_style_lora_llama_server_dropped_is_warned_about(world, monkeypatch, tmp_path, caplog):
    lora = tmp_path / "mitski-lora-bf16.gguf"
    lora.write_bytes(b"gguf")
    world.app.cfg.LORA_SCALE = 1.0
    monkeypatch.setattr(
        type(world.app.cfg.paths), "get", lambda self, key, *a: str(lora) if key == "llm_lora" else None
    )
    llm = world.app.llm
    with caplog.at_level(logging.WARNING):
        llm._check_style_lora([])
    assert any(
        "mitski-lora-bf16.gguf is set in paths.yaml but llama-server didn't load it" in r.getMessage()
        for r in caplog.records
    )
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        llm._check_style_lora([{"id": 0, "path": str(lora)}])
    assert not caplog.records
