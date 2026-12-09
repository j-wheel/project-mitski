# Setup

[Back to the README](../README.md)

## Table of Contents

- [Requirements](#requirements)
- [Choosing her model](#choosing-her-model)
- [Install and run](#install-and-run)

## Requirements

- Python 3.11 or newer
- A model server: llama.cpp's llama-server (every feature), or anything with an OpenAI-style API (see
  [Choosing her model](#choosing-her-model))
- ffmpeg on PATH (for voice and videos, optional otherwise)

`pip install -r requirements.txt` installs everything. For less, `pip install -e .` installs only what she needs to
chat, and the extras add the rest:

- `voice`, voice chat and calls (`VOICE_MODE`)
- `media`, seeing images, emoji names, youtube transcripts, the cleanest text out of web pages, and how long the
  typing sound is
- `search`, free web search through ddgs
- `memory`, finding memories by meaning (`MEMORY_EMBED_URL`)
- `all`, all of the above

For example `pip install -e .[media,search]`. Without an extra, the things it's for are just skipped.

## Choosing her model

Her model is whatever `LLM_URL` points at. The default setup is Qwen3.8 27B (Q4) on llama-server, which fits a 24 GB
card, but nothing in her is tied to it.

Any GGUF model on llama-server works with `PROMPT_FORMAT: auto` (the default). When she starts, she reads the chat
template the model came with from llama-server: a few made-up chats go through `/apply-template`, she works out how
that model wraps each part, and she only uses it once her own rendering of a different chat matches the template's
exactly. If the template has no system messages mid chat (Qwen3.x, Gemma, Mistral), her notes for a reply go in with
the last message instead (`NOTES_PLACEMENT`). If the template can't be read she falls back to `qwen` and says so in
the log. A lora you trained needs the format it was trained with, so set that one (`qwen`, `v7` or `v3`) instead of
`auto`.

Any server with an OpenAI-style `/v1/chat/completions` works with `LLM_API: openai`:

1. Point `LLM_URL` at it, like `http://127.0.0.1:11434` for Ollama or `http://127.0.0.1:1234` for LM Studio. vLLM,
   koboldcpp and hosted APIs work the same way.
2. Set `LLM_MODEL` to the model's name, or leave it empty for the server's first one.
3. For a hosted API, put its key in `config/keys.yaml` as `LLM_KEY`.
4. Set `LLM_CONTEXT` to the model's context size, so long chats get cut to fit.

Some things only llama-server can do, so with `LLM_API: openai` they're off: her style lora and the turn lora (both
need per-request lora scales), separate cache slots per chat, sending the start of her prompt ahead for the prompt
cache, and thinking before memory notes. Everything else works the same.

### Qwen4 35B-A3B

Qwen4-35B-A3B is a mixture of experts: 35B weights, 3B used per token, plus an 11.5 GB n-gram embedding (the
"engram") that only needs RAM. It needs a llama.cpp build from #33626 or later. Set `PROMPT_FORMAT: qwen4`: Qwen4's
own chat format with thinking off, the same one a Qwen4 lora is trained with (see
[Training her lora](training.md#qwen4-loras)).

With 32 GB+ of RAM, the best way to run it keeps the engram and all 256 experts in RAM and only caches the experts
she uses most on the GPU, so its VRAM use is a number you pick:

```
hf download unsloth/Qwen4-35B-A3B-GGUF --include "UD-IQ4_XS/*" "mmproj-BF16.gguf" --local-dir models/Qwen4
llama-server -m models/Qwen4/UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf --mmproj models/Qwen4/mmproj-BF16.gguf -ot per_layer_token_embd=CPU --load-mode mmap --lazy-mode on --cpu-moe --moe-cache-mib 8192 --moe-cache-cpu-share 0.9 -b 2048 -ub 2048 --spec-type draft-mtp --spec-draft-n-max 2 -ngl 99 -np 3 -c 61440 -fa on -ctk q8_0 -ctv q8_0 --jinja --host 127.0.0.1 --port 5111
```

- `-ot per_layer_token_embd=CPU` keeps the 11.5 GB engram in RAM (it only reads a few rows per token)
- `--cpu-moe` keeps every expert in RAM, and `--moe-cache-mib` is how much of the GPU caches the busy ones. On a 3090
  with 64 GB of RAM: about 14 GB of VRAM in all with 8192, against about 20.5 GB keeping all but 4 layers of experts
  on the GPU (`--n-cpu-moe 4`), at the same writing speed (about 95 tokens a second). Prompts read about 40% slower
  once warm, and the first one after a start is slow while the cache fills. A bigger cache wasn't faster there
- `--moe-cache-cpu-share 0.9`: most experts that aren't cached run on the CPU, the rest get uploaded so the cache
  keeps up with what she talks about
- `-b 2048 -ub 2048` sends the experts over once per 2048 prompt tokens instead of every 512
- the model has its own MTP head, so `--spec-type draft-mtp` drafts tokens with no second model
- its cache is small (10 of 40 layers keep one), so `-c 61440` costs little

`UD-Q4_K_XL` (36 GB) writes a little better and, with the experts in RAM, takes no more VRAM. With `mitski-llm` these
flags live in the setup's `llm_args` in `paths.yaml` (see below). Qwen's own sampling for chat without thinking is
`TEMPERATURE: 0.7`, `TOP_P: 0.8`, `TOP_K: 20`, `MIN_P: 0` and `PRESENCE_PENALTY: 1.5`; with a style lora, see the
comment next to them in `mitski.yaml`.

The Qwen3 embedding model and reranker below don't change: they're separate servers.

Her other models each have their own server, so any of them can be swapped or moved to another machine:

- `NOTES_URL` and `NOTES_MODEL`, the helper model for memory notes, planning and searching (empty = her model)
- `VISION_URL` and `VISION_MODEL`, the model that looks at images (empty = her model, which then needs to see images)
- `MEMORY_EMBED_URL` and `MEMORY_EMBED_MODEL`, the embedding model for memory by meaning
- `RERANK_URL`, the reranker

## Install and run

1. Run `python -m mitski` once. It creates `config/mitski.yaml`, `config/keys.yaml` and `config/paths.yaml` and
   exits.
2. Put your discord token in `config/keys.yaml`. Any api keys (giphy, search, etc.) go there too.
3. In `config/mitski.yaml` set at least `CHANNELS` (channel ids she talks in), `LOG_CHANNEL`, `COMMAND_CHANNEL` and `OWNER_ID`, and
   give her a personality (see [Make her your own](personality.md)).
4. Download the model and start llama-server:

```
hf download 0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF RVN-Q4_K_M-multilingual.gguf --local-dir models
hf download unsloth/Qwen3.8-27B-GGUF mmproj-F16.gguf --local-dir models
llama-server -m models/RVN-Q4_K_M-multilingual.gguf --mmproj models/mmproj-F16.gguf -ngl 99 -np 3 -c 36864 -fa on -ctk q8_0 -ctv q8_0 --jinja --host 127.0.0.1 --port 5111
```

   `-np 3` gives three slots of 12288 tokens each (`-c` is split between them). She keeps each channel on its
   own chat slot, and helper jobs (notes, planning, checks) always use the last one. That way the long start of
   her prompt, which stays the same from reply to reply, is read from llama-server's cache instead of again
   every time. `!stats` shows how much of her prompts came from the cache. The q8 KV cache (`-ctk`/`-ctv`) halves
   the memory the context takes, for almost no loss. If you have the VRAM, a bigger quant of the same model
   (`RVN-Q5_K_M` or `RVN-Q6_K`) writes a little better. A Q8 mmproj saves about half a GB over the F16 one.

   If you trained a lora (see [Training her lora](training.md)), also pass
   `--lora out_mitski2/mitski-lora-f16.gguf --lora-init-without-apply`. The startup log names the lora llama-server
   loaded and when that file was made, so you can check it's the one you just trained. With the turn lora too, give
   both in one `--lora`, separated by a comma (`--lora style.gguf,turns.gguf`): newer llama-server builds only keep
   the last of several `--lora` flags.

5. Optional: a small embedding model so memory search works by meaning (set `MEMORY_EMBED_URL` to port 5112):

```
llama-server -m Qwen3-Embedding-0.6B-Q8_0.gguf --embedding --pooling last -ngl 99 -c 8192 -b 2048 -ub 2048 --port 5112
```

   And optionally a reranker that sorts what she remembers by how well it fits before it goes in her prompt (set
   `RERANK_URL` to port 5114). Use the ggml-org file: some other conversions give every document the same score, and
   she turns reranking off when she sees that:

```
hf download ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF --local-dir models
llama-server -m models/qwen3-reranker-0.6b-q8_0.gguf --reranking -ngl 99 -c 8192 -b 2048 -ub 2048 --port 5114
```

   Both are small (about 1 GB of VRAM each), and on the GPU they're many times faster. Start them after her main
   model, so it gets its VRAM first. If the GPU is full, run them on the CPU instead with `--device none -ngl 0`:
   Windows doesn't fail when VRAM runs out, it quietly spills into system RAM and slows everything down.

6. Optional: put an `asmr.mp3` with keyboard sounds in `mp3/` for voice chat.
7. Optional: start the voice server so she can talk in vc (see [Talking in vc](voice.md)).
8. Optional: hide your ip from every site she opens or searches by putting `WEB_PROXY` in `config/keys.yaml`
   (`pip install aiohttp-socks`), a SOCKS5 or HTTP proxy like `socks5://user:pass@host:1080`. With a WireGuard VPN
   such as Mullvad, [wireproxy](https://github.com/windtf/wireproxy) runs the VPN for her alone: point its config at
   the VPN's `.conf` with a `[Socks5]` section on `127.0.0.1:25344` and use `socks5://127.0.0.1:25344`. Discord stays
   direct. If the proxy is down, her lookups fail rather than going around it, and the startup log shows the ip her
   traffic leaves from.
9. Run `python -m mitski` (or `mitski` after `pip install -e .`). `--voice voice|typing|off` overrides `VOICE_MODE`
   for that run.

Everything in `mitski.yaml` has a comment next to it explaining what it does. Set `MITSKI_HOME` to run her from
a different folder than the project (config is looked up there).

Every file and folder outside the settings lives in `config/paths.yaml` (not in git): her `data` and `sounds`
folders, llama-server and its model, mmproj, lora and embedding files, the Applio folder and voice model for
[Talking in vc](voice.md), `wireproxy` and its config for her web proxy (a launch script can start it when it's
set), and the lora output and llama.cpp checkout for training. Relative paths are from the
project folder and `~` is your home folder. The bot, `tools/voice_server.py` and the training scripts all read it,
and launch scripts can too: `python mitski/paths.py llm_model` prints that path.

To keep two models side by side, add a setup at the bottom of `paths.yaml`: a named block that only lists what it
changes. `use:` picks one (empty = just the names at the top), and `MITSKI_SETUP=<name>` overrides it for one
launch. `python mitski/paths.py use` prints the setup in use.

```yaml
use: "qwen4"
qwen4:
  llama_server: "C:/llama-qwen4/llama-server.exe"
  llm_model: "models/Qwen4/UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf"
  llm_mmproj: "models/Qwen4/mmproj-BF16.gguf"
  llm_lora: ""
  llm_turns_lora: ""
  llm_args: "-ot per_layer_token_embd=CPU --cpu-moe --moe-cache-mib 8192 -c 61440"
```

Switching models also means switching `PROMPT_FORMAT` in `mitski.yaml` (`qwen4` or `qwen3.8`).

`llm_args` holds the llama-server flags that belong to one model (what goes to RAM, speculative decoding, its
context), so launch scripts stay the same for every model. It's used as written, not as a path. `mitski-llm` puts it
after its own flags, so it can change those too; `MITSKI_LLM_ARGS` adds more for one launch and `MITSKI_CTX` still
sets the context.

`style:` picks whose messages her lora was trained on when there's more than one: `{style}` in a path becomes that
name (`llm_lora: "out_qwen4/{style}/mitski-lora-f16.gguf"`), and her training data, preference pairs and turn gate
come from `data/styles/<style>/`. See [Styles](training.md#styles).
