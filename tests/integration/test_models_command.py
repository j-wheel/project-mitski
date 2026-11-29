import aiohttp
from aiohttp import web

from mitski.testing.fakes import FakeChannel, FakeMessage, settle

STYLE = "C:/x/out_mitski2/mitski-lora-f16.gguf"
TURNS = "C:/x/out_mitski2/mitski-turns-lora-f16.gguf"


async def fake_llama(adapters):
    async def props(_request):
        return web.json_response(
            {
                "model_path": "C:/llama/models/RVN-Q4_K_M.gguf",
                "total_slots": 3,
                "default_generation_settings": {"n_ctx": 8192},
                "modalities": {"vision": True},
            }
        )

    async def models(_request):
        return web.json_response({"data": [{"id": "RVN", "meta": {"n_params": 27.1e9, "size": 16.5e9}}]})

    async def loras(_request):
        return web.json_response(adapters)

    app = web.Application()
    app.router.add_get("/props", props)
    app.router.add_get("/v1/models", models)
    app.router.add_get("/lora-adapters", loras)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"


async def models_reply(world, adapters):
    runner, url = await fake_llama(adapters)
    world.app.cfg.LLM_URL = url
    world.app.http = aiohttp.ClientSession()
    try:
        channel = FakeChannel(world.client, world.guild, "her-log")
        await world.app.router.route(FakeMessage(channel, world.owner, "!models"))
        await settle(world.app)
        return "\n".join(m.content for m in channel.messages)
    finally:
        await world.app.http.close()
        world.app.http = None
        await runner.cleanup()


async def test_it_names_her_model_and_what_each_lora_is_for(world):
    llm = world.app.llm
    llm.info.lora, llm.info.turns = [0], [1]
    llm.info.turn_tokens = ((101, "speak"), (202, "quiet"))
    world.app.cfg.TURN_GATE = True
    out = await models_reply(world, [{"id": 0, "path": STYLE, "scale": 0}, {"id": 1, "path": TURNS, "scale": 0}])
    assert "RVN-Q4_K_M.gguf" in out and "27.1B params" in out and "3 slot(s) × 8192 tokens" in out
    assert "sees images" in out
    assert "lora 0: mitski-lora-f16.gguf" in out and "her style: on for her replies" in out
    assert "lora 1: mitski-turns-lora-f16.gguf" in out and "says when she joins in" in out
    assert "helper jobs" in out and "embeddings: off" in out and "reranker: off" in out
    assert "127.0.0.1" not in out and "http" not in out


async def test_no_address_is_shown_even_inside_an_error(world):
    world.app.memory.embed.url = "http://192.168.1.50:5112"
    world.app.memory.embed.broken = "failed 5 times, last: Cannot connect to host 192.168.1.50:5112"
    out = await models_reply(world, [])
    assert "192.168" not in out and "embeddings:" in out and "Cannot connect to host a server" in out


async def test_a_lora_loaded_after_she_started_says_to_reload(world):
    llm = world.app.llm
    llm.info.lora, llm.info.turns = [0], []
    world.app.cfg.TURN_GATE = True
    out = await models_reply(world, [{"id": 0, "path": STYLE, "scale": 0}, {"id": 1, "path": TURNS, "scale": 0}])
    assert "loaded after she started" in out


async def test_without_a_server_it_says_so(world):
    world.app.cfg.LLM_URL = "http://127.0.0.1:9"
    channel = FakeChannel(world.client, world.guild, "her-log")
    await world.app.router.route(FakeMessage(channel, world.owner, "!models"))
    await settle(world.app)
    assert "isn't answering" in "\n".join(m.content for m in channel.messages)
