import os
import re

import aiohttp

from mitski.llm.client import is_turns_lora, lora_label

TIMEOUT = aiohttp.ClientTimeout(total=5)
# error texts (a broken embedder, a vision server that can't see) can carry a server's address, none are shown
ADDRESS = re.compile(
    r"\b[a-z][a-z0-9+.-]*://[^\s)'\"]+|\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b|\blocalhost(?::\d+)?\b", re.I
)


def hide_addresses(text):
    return ADDRESS.sub("a server", text)


async def _get(http, url, key=""):
    if http is None:
        return None
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        async with http.get(url, timeout=TIMEOUT, headers=headers) as r:
            return await r.json(content_type=None) if r.status == 200 else None
    except (aiohttp.ClientError, TimeoutError, ValueError):
        return None


async def _up(http, url):
    if http is None:
        return False
    try:
        async with http.get(url, timeout=TIMEOUT) as r:
            return r.status == 200
    except (aiohttp.ClientError, TimeoutError):
        return False


# what a server says it has loaded: llama-server answers /props, ollama and cloud apis only /v1/models
async def server(http, url, key=""):
    props = await _get(http, f"{url}/props", key)
    models = await _get(http, f"{url}/v1/models", key)
    if not isinstance(props, dict) and not isinstance(models, dict):
        return None
    rows = (models or {}).get("data") if isinstance(models, dict) else None
    first = rows[0] if rows and isinstance(rows[0], dict) else {}
    props = props if isinstance(props, dict) else {}
    path = str(props.get("model_path") or first.get("id") or "")
    return {"name": os.path.basename(path) or "?", "meta": first.get("meta") or {}, "props": props}


def _sizes(meta):
    out = []
    if meta.get("n_params"):
        out.append(f"{meta['n_params'] / 1e9:.1f}B params")
    if meta.get("size"):
        out.append(f"{meta['size'] / 1e9:.1f} GB")
    return out


def _named(found, model=""):
    if found is None:
        return "not answering"
    return " · ".join([model or found["name"], *_sizes(found["meta"])])


def _main_line(app, found):
    llm = app.llm
    props = found["props"]
    slots = int(props.get("total_slots") or llm.info.slots or 1)
    ctx = int((props.get("default_generation_settings") or {}).get("n_ctx") or llm.info.n_ctx or 0)
    parts = [found["name"], *_sizes(found["meta"])]
    if ctx:
        parts.append(f"{slots} slot(s) × {ctx} tokens")
    parts.append(f"{llm.fmt.label} format")
    sees = (props.get("modalities") or {}).get("vision")
    if sees is not None:
        parts.append("sees images" if sees else "can't see images")
    return "**her model**: " + " · ".join(parts)


def _lora_line(app, adapter):
    llm, gate, cfg = app.llm, app.gate, app.cfg
    i, path = int(adapter["id"]), str(adapter.get("path") or "?")
    known = i in llm.info.lora or i in llm.info.turns
    if is_turns_lora(path):
        if not cfg.TURN_GATE:
            role = "turn gate, but TURN_GATE is off"
        elif llm.has_turns_lora:
            role = f"turn gate: says when she joins in (threshold {gate.threshold:.2f})"
        elif known:
            role = "turn gate, not used (its answer words couldn't be told apart)"
        else:
            role = "turn gate, loaded after she started (`reload` to use it)"
    elif cfg.LORA_SCALE <= 0:
        role = "her style, off (LORA_SCALE 0)"
    elif known:
        role = f"her style: on for her replies at {cfg.LORA_SCALE}, off for helper jobs"
    else:
        role = "her style, loaded after she started (`reload` to use it)"
    return f"  lora {i}: {lora_label(path)} · {role}"


def _helper_line(app):
    helper, cfg = app.helper, app.cfg
    if helper.external:
        return None
    think = f", thinks first (up to {cfg.MEMORY_THINK_TOKENS} tokens)" if helper.think_on else ""
    return f"helper jobs (notes, planning, search): her model with every lora off{think}"


def _vision_line(app, main):
    vision = app.vision
    if not vision.active:
        return f"vision: {vision.status()}"
    if vision.url == app.llm.url:
        sees = ((main or {}).get("props", {}).get("modalities") or {}).get("vision")
        warn = " (but it can't see images: start llama-server with --mmproj)" if sees is False else ""
        return f"vision: her own model{warn}"
    return None


def _gate_line(app):
    gate, cfg = app.gate, app.cfg
    if not cfg.TURN_GATE:
        return "turn gate: off (TURN_GATE false)"
    if gate.model is None:
        cheap = "no numpy gate (data/turn_gate.json)"
    elif gate.numpy_on:
        reads = "structure + embedded chat" if gate.model.reads_chat else "structure only"
        cheap = f"numpy gate ({reads}, threshold {gate.numpy_threshold:.2f})"
    else:
        cheap = "numpy gate needs embeddings, off"
    then = ", then the turn lora when unsure" if gate.lora_on else ""
    return f"turn gate: {cheap}{then}"


async def describe(app):
    http, llm, cfg = app.http, app.llm, app.cfg
    main = await server(http, llm.url)
    lines = []
    if main is None:
        lines.append("**her model**: llama-server isn't answering")
    else:
        lines.append(_main_line(app, main))
        adapters = await _get(http, f"{llm.url}/lora-adapters")
        adapters = [a for a in adapters or [] if isinstance(a, dict) and "id" in a]
        lines += [_lora_line(app, a) for a in adapters] or ["  no lora loaded (a merged model, or none)"]
        live = {int(a["id"]) for a in adapters}
        gone = [i for i in llm.info.lora + llm.info.turns if i not in live]
        if gone:
            lines.append(f"  she still uses lora {', '.join(map(str, gone))}, which is gone now (`reload`)")

    helper = app.helper
    if helper.external:
        found = await server(http, helper.url, helper.key)
        lines.append(f"helper jobs (its own server): {_named(found, helper.model)}")
    else:
        lines.append(_helper_line(app))

    vision = app.vision
    line = _vision_line(app, main)
    if line is None:
        found = await server(http, vision.url, vision.client.key)
        line = f"vision (its own server): {_named(found, vision.client.model)}"
    lines.append(line)

    embed = app.memory.embed
    if not embed.url:
        lines.append("embeddings: off, memories are found by keywords + tags")
    else:
        found = await server(http, embed.url, embed.key)
        dims = f" · cut to {embed.dims} dims" if embed.dims else ""
        broken = f" · turned off: {embed.broken}" if embed.broken else ""
        lines.append(f"embeddings: {_named(found, embed.model)}{dims}{broken}")

    rerank = app.memory.rerank
    if not rerank.url:
        lines.append("reranker: off")
    else:
        found = await server(http, rerank.url)
        broken = f" · turned off: {rerank.broken}" if rerank.broken else ""
        lines.append(f"reranker: {_named(found)}{broken}")

    lines.append(_gate_line(app))

    talk = getattr(getattr(app, "voice", None), "talk", None)
    if talk is not None and talk.on:
        up = await _up(http, f"{talk.url}/health")
        lines.append(f"voice: tools/voice_server.py, {'up' if up else 'not answering'}")
    else:
        lines.append(f"voice: off (VOICE_MODE {cfg.VOICE_MODE or 'off'})")
    return [hide_addresses(line) for line in lines]
