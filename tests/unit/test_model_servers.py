import asyncio
from types import SimpleNamespace as NS

import aiohttp
from aiohttp import web

from mitski.core.metrics import Metrics
from mitski.llm.client import LlamaClient, from_openai
from mitski.llm.gpu import GpuLock
from mitski.llm.template import Template


def llama3(msgs):
    out = "<|begin_of_text|>"
    for i, m in enumerate(msgs):
        text = m["content"]
        if i == 0 and m["role"] == "system":
            text = "Cutting Knowledge Date: December 2023\n\n" + text
        out += f"<|start_header_id|>{m['role']}<|end_header_id|>\n\n{text}<|eot_id|>"
    return out + "<|start_header_id|>assistant<|end_header_id|>\n\n"


TURNS = [["user", "anna: hi"], ["assistant", "heyy"], ["user", "anna: whats up"]]


class App:
    def __init__(self, cfg):
        self.cfg = cfg
        self.gpu = GpuLock(quiet=0)
        self.metrics = Metrics()
        self.vision = NS(extra={"stale": True})
        self.http = None


async def serving(routes):
    app = web.Application()
    for method, path, handler in routes:
        app.router.add_route(method, path, handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"


def test_an_openai_style_server_gets_chat_messages_and_its_answer_reads_like_llama_servers(make_cfg):
    seen = []

    async def models(request):
        seen.append(("models", request.headers.get("Authorization")))
        return web.json_response({"data": [{"id": "llama3.1:8b"}, {"id": "other"}]})

    async def chat(request):
        body = await request.json()
        seen.append(("chat", body))
        return web.json_response(
            {
                "choices": [{"message": {"content": "<think>hm</think>hiii"}, "finish_reason": "stop"}],
                "usage": {
                    "prompt_tokens": 120,
                    "completion_tokens": 3,
                    "prompt_tokens_details": {"cached_tokens": 100},
                },
            }
        )

    async def go():
        runner, url = await serving([("GET", "/v1/models", models), ("POST", "/v1/chat/completions", chat)])
        client = LlamaClient(App(make_cfg(LLM_URL=url, LLM_API="openai", LLM_KEY="sk-test")))
        client.app.http = aiohttp.ClientSession()
        try:
            await client.probe()
            assert client.info.model == "llama3.1:8b" and client.app.vision.extra == {}
            prompt = client.prompt(TURNS, "you are her", "notes here")
            out = await client.generate(prompt, raw=True, cache_key="c", stable=str(prompt)[:-20])
            reopened = client.prompt([*TURNS, ["assistant", "omg"]], "you are her", reopen=True)
            await client.generate(reopened)
            await client.generate(client.fmt.instruct("sys", "q"), json_schema={"type": "object"}, helper=True)
            return client, out
        finally:
            await client.app.http.close()
            await runner.cleanup()

    client, out = asyncio.run(go())
    assert out["content"] == "hiii" and out["timings"] == {"prompt_n": 20, "cache_n": 100, "predicted_n": 3}
    assert seen[0] == ("models", "Bearer sk-test")
    chats = [b for kind, b in seen if kind == "chat"]
    assert len(chats) == 3
    first = chats[0]
    assert first["model"] == "llama3.1:8b"
    assert [m["role"] for m in first["messages"]] == ["system", "user", "assistant", "system", "user"]
    assert not {"prompt", "lora", "id_slot", "cache_prompt"} & set(first)
    assert chats[1]["messages"][-1] == {"role": "assistant", "content": "omg\n"}
    assert chats[2]["response_format"]["json_schema"]["schema"] == {"type": "object"}
    assert client.cache_stats == {"calls": 2, "prompt": 40, "cached": 200}


def test_llama_server_with_auto_learns_the_models_own_template(make_cfg):
    async def props(request):
        return web.json_response({"total_slots": 1, "bos_token": "<|begin_of_text|>"})

    async def apply_template(request):
        body = await request.json()
        return web.json_response({"prompt": llama3(body["messages"])})

    async def adapters(request):
        return web.json_response([])

    async def go():
        runner, url = await serving(
            [("GET", "/props", props), ("POST", "/apply-template", apply_template), ("GET", "/lora-adapters", adapters)]
        )
        client = LlamaClient(App(make_cfg(LLM_URL=url, PROMPT_FORMAT="auto")))
        client.app.http = aiohttp.ClientSession()
        try:
            await client.probe()
            return client
        finally:
            await client.app.http.close()
            await runner.cleanup()

    client = asyncio.run(go())
    assert isinstance(client.fmt, Template) and client.fmt.placement == "end"
    assert client.fmt_inline.placement == "inline"
    prompt = client.prompt(TURNS, "you are her", "notes here")
    assert prompt.startswith("<|start_header_id|>system<|end_header_id|>\n\nCutting Knowledge Date")
    assert prompt.endswith("anna: whats up<|eot_id|><|start_header_id|>assistant<|end_header_id|>\n\n")


def test_auto_falls_back_to_qwen_when_the_server_cant_show_its_template(make_cfg):
    async def props(request):
        return web.json_response({"total_slots": 1})

    async def nothing(request):
        return web.json_response({"error": "no"}, status=404)

    async def go():
        runner, url = await serving(
            [("GET", "/props", props), ("POST", "/apply-template", nothing), ("GET", "/lora-adapters", nothing)]
        )
        client = LlamaClient(App(make_cfg(LLM_URL=url, PROMPT_FORMAT="auto")))
        client.app.http = aiohttp.ClientSession()
        try:
            await client.probe()
            return client
        finally:
            await client.app.http.close()
            await runner.cleanup()

    client = asyncio.run(go())
    assert client.fmt.name == "qwen" and not isinstance(client.fmt, Template)


def test_an_answer_that_ran_out_of_room_says_so():
    out = from_openai({"choices": [{"message": {"content": "long"}, "finish_reason": "length"}], "usage": {}})
    assert out["stop_type"] == "limit" and out["content"] == "long"
